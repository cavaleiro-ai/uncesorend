"""Laço principal do worker.

    python -m worker.main            (ou start_worker.bat)

1. Cria/carrega a identificação única (18 dígitos) em worker_id.txt.
2. Sobe o llama-server local (START_ENGINE=true) ou usa ENGINE_URL.
3. Conforme BACKEND:
   - firebase: fica vigiando a coleção: pega um documento pending sem dono (transação), responde com a LLM
     usando a memória do chat (Storage), grava resposta + rag_storage_link, libera e busca o próximo.
   - api: sobe a API direta (worker/api_server.py): o cliente faz POST /v1/chat e recebe a resposta na hora,
     com a memória do chat em disco. Sem Firebase.
"""
from __future__ import annotations

import logging
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .backends.base import Backend, Task
from .config import Settings
from .identity import load_or_create_worker_id
from .llm import LLMClient, LLMError
from .rag import RagManager

log = logging.getLogger("worker")


def make_backend(s: Settings) -> Backend:
    statuses = {"pending": s.status_pending, "processing": s.status_processing, "done": s.status_done, "error": s.status_error}
    if s.backend == "local":
        from .backends.local_backend import LocalBackend
        return LocalBackend(s.local_data_dir, statuses, s.stale_minutes)
    if s.backend == "api":
        raise ValueError("BACKEND=api não usa fila de documentos: o cliente chama POST /v1/chat direto no worker "
                         "(veja docs/GUIA_API_DIRETA.md)")
    try:
        from .backends.firebase_backend import FirebaseBackend
    except ImportError as exc:
        raise RuntimeError("BACKEND=firebase precisa de bibliotecas que o instalador não instala. Na pasta firebase-worker: "
                           r".venv\Scripts\python -m pip install -r requirements-firebase.txt") from exc
    if not Path(s.firebase_credentials).exists():
        raise FileNotFoundError(f"credencial do Firebase não encontrada: {s.firebase_credentials} "
                                "(baixe o JSON da conta de serviço no console do Firebase)")
    if not s.firebase_storage_bucket:
        raise ValueError("FIREBASE_STORAGE_BUCKET não definido no worker.env (ex.: meu-projeto.appspot.com)")
    return FirebaseBackend.from_service_account(s.firebase_credentials, s.firebase_storage_bucket, s.collection,
                                                s.locks_collection, statuses, s.stale_minutes, s.firebase_project_id)


class Heartbeat:
    """Renova worker_updated_at/trava do chat enquanto uma tarefa longa roda."""

    def __init__(self, backend: Backend, task: Task, worker_id: int, every_s: float = 60.0):
        self.backend, self.task, self.worker_id, self.every = backend, task, worker_id, every_s
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.wait(self.every):
            try:
                self.backend.heartbeat(self.task, self.worker_id)
            except Exception as exc:  # noqa: BLE001
                log.warning("heartbeat falhou: %s", exc)

    def __enter__(self):
        self._t.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()


class Worker:
    """Processa até `concurrency` documentos ao mesmo tempo (um por thread; o llama-server atende em paralelo pelos slots)."""

    def __init__(self, settings: Settings, backend: Backend, llm: LLMClient, worker_id: int, concurrency: int | None = None):
        self.s, self.backend, self.llm, self.worker_id = settings, backend, llm, worker_id
        self.rag = RagManager(backend, settings, llm)
        self.concurrency = max(1, concurrency or settings.worker_concurrency)
        self._pool = ThreadPoolExecutor(max_workers=self.concurrency, thread_name_prefix="tarefa")
        self._active: dict[str, Task] = {}
        self._active_lock = threading.Lock()
        self._last_reap = 0.0
        self._skipped_empty: set[str] = set()
        self.processed = 0

    @property
    def active_count(self) -> int:
        with self._active_lock:
            return len(self._active)

    @property
    def current(self) -> Task | None:  # compatibilidade: primeira tarefa em andamento
        with self._active_lock:
            return next(iter(self._active.values()), None)

    @current.setter
    def current(self, task: Task | None) -> None:
        with self._active_lock:
            self._active.clear()
            if task is not None:
                self._active[task.id] = task

    # ------------------------------------------------------------------ uma tarefa
    def process(self, task: Task) -> None:
        t0 = time.perf_counter()
        mem = self.rag.load(task.codigo_chat, task.rag_storage_link)
        messages = self.rag.build_messages(mem, task.prompt)
        resposta = self.llm.chat(messages)
        self.rag.record(mem, task, task.prompt, resposta)
        link = self.rag.save(mem)
        self.backend.complete(task, self.worker_id, resposta, link)
        self.processed += 1
        log.info("tarefa %s (chat %s) concluída em %.1fs: %d chars de resposta, memória com %d trocas",
                 task.id, task.codigo_chat, time.perf_counter() - t0, len(resposta), len(mem.turns))

    def handle_task(self, task: Task) -> None:
        with self._active_lock:
            self._active[task.id] = task
        try:
            with Heartbeat(self.backend, task, self.worker_id):
                self.process(task)
        except LLMError as exc:
            retry = exc.retryable and task.tentativas + 1 < self.s.max_attempts
            log.error("tarefa %s falhou na LLM (%s): %s", task.id, "vai tentar de novo" if retry else "desistindo", exc)
            self.backend.fail(task, self.worker_id, f"LLM: {exc}", retry=retry)
        except Exception as exc:  # noqa: BLE001
            retry = task.tentativas + 1 < self.s.max_attempts
            log.exception("tarefa %s: erro interno", task.id)
            self.backend.fail(task, self.worker_id, f"{type(exc).__name__}: {exc}", retry=retry)
        finally:
            with self._active_lock:
                self._active.pop(task.id, None)

    # ------------------------------------------------------------------ laço
    def run_once(self) -> bool:
        """Assume tarefas até preencher os slots livres e as despacha para as threads. True se assumiu alguma."""
        now = time.time()
        if now - self._last_reap > 60:
            self._last_reap = now
            try:
                n = self.backend.reap_stale(self.s.stale_minutes)
                if n:
                    log.warning("%d tarefa(s) de workers parados devolvidas à fila", n)
            except Exception as exc:  # noqa: BLE001
                log.warning("reap falhou: %s", exc)
        free = self.concurrency - self.active_count
        if free <= 0:
            return False
        claimed = 0
        for task in self.backend.find_pending(self.s.claim_batch):
            if claimed >= free:
                break
            if not task.prompt.strip():
                if task.id not in self._skipped_empty:
                    self._skipped_empty.add(task.id)
                    log.info("documento %s ignorado: prompt vazio (fica pendente)", task.id)
                continue
            with self._active_lock:
                if task.id in self._active:
                    continue
            if self.backend.claim(task, self.worker_id):
                task.id_worker = self.worker_id
                log.info("tarefa %s (chat %s) assumida: %d chars de prompt, link=%s (%d/%d em andamento)",
                         task.id, task.codigo_chat, len(task.prompt), "sim" if task.rag_storage_link else "não",
                         self.active_count + 1, self.concurrency)
                with self._active_lock:
                    self._active[task.id] = task
                self._pool.submit(self.handle_task, task)
                claimed += 1
        return claimed > 0

    def wait_idle(self, timeout_s: float = 60.0) -> bool:
        """Espera as tarefas em andamento terminarem (usado em testes e no encerramento)."""
        deadline = time.time() + timeout_s
        while self.active_count and time.time() < deadline:
            time.sleep(0.02)
        return self.active_count == 0

    def run_forever(self) -> None:
        interval = self.s.poll_interval_s
        while True:
            try:
                worked = self.run_once()
            except Exception as exc:  # noqa: BLE001
                log.exception("erro no laço: %s", exc)
                worked = False
            if worked:
                interval = self.s.poll_interval_s
                continue
            time.sleep(interval if self.active_count == 0 else self.s.poll_interval_s)
            if self.active_count == 0:
                interval = min(interval * 1.5, self.s.poll_interval_max_s)

    def requeue_current(self) -> None:
        """Ao encerrar no meio de tarefas, devolve-as à fila para outro worker."""
        with self._active_lock:
            tasks = list(self._active.values())
        for task in tasks:
            try:
                self.backend.fail(task, self.worker_id, "worker encerrado durante a tarefa", retry=True)
                log.info("tarefa %s devolvida à fila", task.id)
            except Exception as exc:  # noqa: BLE001
                log.warning("não foi possível devolver a tarefa %s: %s", task.id, exc)
        self._pool.shutdown(wait=False, cancel_futures=True)


def parse_args(argv: list[str] | None = None):
    import argparse

    ap = argparse.ArgumentParser(description="Worker LLM para a coleção do Firebase")
    ap.add_argument("--model", "-m", default=None,
                    help="modelo a iniciar (número do menu, nome do arquivo ou trecho único); pula o menu")
    ap.add_argument("--no-menu", action="store_true", help="não perguntar: usa GGUF_FILE do worker.env")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    s = Settings.load()
    from .config import WORKER_DIR
    (WORKER_DIR / "logs").mkdir(exist_ok=True)
    logging.basicConfig(
        level=s.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(),
                  logging.FileHandler(WORKER_DIR / "logs" / "worker.log", encoding="utf-8")],  # histórico em logs\worker.log
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)   # sem uma linha por requisição HTTP
    from .volatil import sem_dumps_de_falha
    if sem_dumps_de_falha():   # antes do motor: o llama-server herda e também não grava dump com conversas se travar
        log.info("dumps de falha desligados para o worker e o motor (nenhuma conversa vai para disco se travar)")
    worker_id = load_or_create_worker_id(s.worker_id_file)
    print("=" * 72)
    print(f" worker_llm  id = {worker_id}")
    if s.backend == "api":
        print(f" modo       = API direta em http://{s.api_host}:{s.api_port}  (sem Firebase; memória em {s.local_data_dir})")
    else:
        print(f" backend    = {s.backend}  coleção = {s.collection}  status: {s.status_pending} -> {s.status_processing} -> {s.status_done}")
    print("=" * 72)

    if s.start_engine and not s.model_path:
        from .model_menu import choose_model
        try:
            chosen = choose_model(s, choice=args.model, interactive=False if args.no_menu else None)
        except (FileNotFoundError, ValueError) as exc:
            print(f"[erro] {exc}")
            return 1
        s.gguf_file, s.model_path = chosen.name, str(chosen)
        print(f" modelo     = {chosen.name}  ({chosen.stat().st_size / 1024**3:.2f} GiB)")
        if chosen.name != Settings.load().gguf_file:
            print("             (para tornar este o padrão, ajuste GGUF_FILE no worker.env)")
    print(f" LLM        = {s.engine_url}  (nome na API: {s.engine_model}; motor local: {'sim' if s.start_engine else 'não'})")
    print("=" * 72)

    engine = None
    if s.start_engine:
        from .engine_boot import EngineProcess
        engine = EngineProcess(s)
        engine.start()

    llm = LLMClient(s.engine_url, s.engine_model, s.engine_api_key, s.engine_timeout_s,
                    s.temperature, s.top_p, s.max_tokens,
                    s.repeat_penalty, s.frequency_penalty, s.presence_penalty)
    for _ in range(30):
        if llm.health():
            break
        log.info("aguardando a LLM em %s ...", s.engine_url)
        time.sleep(2)
    else:
        log.error("LLM não respondeu em %s", s.engine_url)
        if engine:
            engine.stop()
        return 1

    def _graceful(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, _graceful)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _graceful)

    if s.backend == "api":
        return _run_api(s, llm, worker_id, engine)

    backend = make_backend(s)
    worker = Worker(s, backend, llm, worker_id)
    log.info("vigiando a coleção '%s' a cada %.0f-%.0f s, até %d documento(s) ao mesmo tempo (Ctrl+C para sair)",
             s.collection, s.poll_interval_s, s.poll_interval_max_s, worker.concurrency)
    try:
        worker.run_forever()
        return 0
    except KeyboardInterrupt:
        log.info("encerrando (%d tarefas processadas nesta sessão)", worker.processed)
        worker.requeue_current()
        return 0
    finally:
        backend.close()
        llm.close()
        if engine:
            engine.stop()


def _run_api(s: Settings, llm: LLMClient, worker_id: int, engine) -> int:
    """BACKEND=api: sobe a API direta e fica no ar até Ctrl+C / fechar a janela."""
    from .api_server import ApiService, ensure_api_key, serve

    ensure_api_key(s)
    service = ApiService(s, llm, worker_id)
    try:
        server = serve(service, s.api_host, s.api_port)
    except OSError as exc:
        log.error("não foi possível abrir a API em %s:%d: %s (porta em uso? ajuste API_PORT no worker.env)",
                  s.api_host, s.api_port, exc)
        llm.close()
        if engine:
            engine.stop()
        return 1
    shown_host = "127.0.0.1" if s.api_host in ("0.0.0.0", "") else s.api_host
    log.info("API direta no ar: POST http://%s:%d/v1/chat  (chave: %s…; %d resposta(s) ao mesmo tempo, fila de %d; "
             "memória em %s; Ctrl+C para sair)", shown_host, s.api_port, s.api_key[:6], service.max_active,
             s.api_max_queue, service.storage.root)
    if s.api_host in ("0.0.0.0", ""):
        log.info("clientes de outras máquinas: libere a porta %d no Firewall do Windows (firewall_api.bat como administrador)", s.api_port)
    if getattr(server, "tls_ctx", None) is not None and service.tls_impressao:
        from . import tls
        rede = next((ip for ip in tls.ips_locais() if not ip.startswith("127.")), shown_host)
        host_tls = rede if s.api_host in ("0.0.0.0", "") else shown_host
        log.info("HTTPS na mesma porta: https://%s:%d/v1  (certificado próprio, impressão digital %s…; o chat e o cofre "
                 "de outros PCs fixam este certificado)%s", host_tls, s.api_port, tls.impressao_curta(service.tls_impressao),
                 "; http:// da rede é recusado (API_LAN_REQUIRE_TLS)" if s.api_lan_require_tls else "")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        log.info("encerrando a API (%d pedidos respondidos nesta sessão)", service.processed)
        return 0
    finally:
        server.shutdown()
        server.server_close()
        llm.close()
        if engine:
            engine.stop()


if __name__ == "__main__":
    sys.exit(main())
