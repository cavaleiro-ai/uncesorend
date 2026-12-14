"""API direta (BACKEND=api): o cliente fala com o worker por HTTP, sem Firebase.

    POST   /v1/chat                  {"codigo_chat": 1001, "prompt": "...", "stream": false}  -> resposta na hora
    GET    /v1/memory/<codigo_chat>  memória do chat (trocas + resumo) guardada em disco
    DELETE /v1/memory/<codigo_chat>  apaga a memória do chat
    GET    /v1/health                estado, modelo e capacidade (ativos, fila)
    GET    /v1/system                uso de GPU/VRAM, CPU e RAM deste PC (o chat de outro PC mostra no topo)
    GET    /v1/volatil               modo volátil (conversa só na RAM, usado pelo cofre do chat): testa se o motor
                                     guarda cópias das conversas e lista os avisos do sistema; ver worker/volatil.py
    GET    /healthz                  {"status":"ok"} sem chave, para monitores de uptime
    POST   /mcp                      servidor MCP (Cursor, Claude Desktop...): ver worker/mcp_server.py
    GET    /v1/models                } compatíveis com a OpenAI (Cursor, SDK openai, Open WebUI...):
    POST   /v1/chat/completions      } ver worker/openai_compat.py (com ``X-Volatil: 1``: modo volátil)

HTTPS: com API_TLS=true (padrão) a MESMA porta aceita http:// e https://. O tipo de cada conexão é decidido pelo 1º
byte (worker/tls.py); o certificado é próprio e os clientes do projeto o fixam (pinning). API_LAN_REQUIRE_TLS=true
recusa (403 tls_required) http:// vindo de outro computador.

Autenticação: ``Authorization: Bearer <API_KEY>`` (ou ``X-API-Key``). A memória por chat usa o MESMO RAG do
modo Firebase (trocas recentes + trechos antigos relevantes + resumo), só que gravada em
``<LOCAL_DATA_DIR>/storage/<RAG_PREFIX><codigo_chat>.json``. Mensagens do mesmo ``codigo_chat`` são
respondidas uma por vez (trava por chat); chats diferentes rodam em paralelo até o número de slots do motor.
Só biblioteca padrão + httpx (para falar com a LLM).
"""
from __future__ import annotations

import hmac
import ipaddress
import itertools
import json
import logging
import re
import secrets
import ssl
import threading
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterator
from urllib.parse import urlparse

from .agent import AgentOptions, AgentRun, AgentRunner
from .agent_tools import ToolResult, ToolSpec, builtin_tools
from .backends.base import Task
from .backends.disk_storage import DiskStorage
from .config import ENV_FILE, Settings
from .llm import LLMClient, LLMError
from .mcp_server import McpService, handle_http as mcp_handle_http
from .openai_compat import OpenAICompat, handle_http as openai_handle_http
from .volatil import Volatil
from .rag import ChatMemory, RagManager
from . import sysinfo, tls

log = logging.getLogger("worker.api")
MAX_BODY_BYTES = 2 * 1024 * 1024
MAX_PROMPT_CHARS = 200_000


class Busy(Exception):
    """Fila cheia ou tempo de espera esgotado: o cliente deve tentar de novo em alguns segundos (HTTP 503)."""


class BadRequest(ValueError):
    """Corpo inválido (HTTP 400)."""


class NotFound(Exception):
    """Execução/rota inexistente (HTTP 404)."""


class Conflict(Exception):
    """Estado incompatível com a operação (HTTP 409)."""


BUILTIN_TOOL_NAMES = frozenset(builtin_tools())


def _as_bool(v) -> bool:
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("1", "true", "yes", "sim", "on")


# --------------------------------------------------------------------------- pedido
@dataclass
class ChatRequest:
    codigo_chat: int
    prompt: str
    request_id: str
    stream: bool = False
    max_tokens: int | None = None
    temperature: float | None = None
    system_prompt: str | None = None

    @classmethod
    def from_body(cls, body) -> "ChatRequest":
        if not isinstance(body, dict):
            raise BadRequest("o corpo deve ser um objeto JSON")
        try:
            codigo_chat = int(str(body.get("codigo_chat", "")).strip())
        except ValueError:
            raise BadRequest("codigo_chat é obrigatório e deve ser um número inteiro") from None
        if codigo_chat <= 0:
            raise BadRequest("codigo_chat deve ser um inteiro positivo")
        prompt = body.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise BadRequest("prompt é obrigatório e não pode ser vazio")
        if len(prompt) > MAX_PROMPT_CHARS:
            raise BadRequest(f"prompt acima de {MAX_PROMPT_CHARS} caracteres")
        request_id = str(body.get("request_id") or secrets.token_hex(8))[:128]
        max_tokens = body.get("max_tokens")
        if max_tokens is not None:
            try:
                max_tokens = int(max_tokens)
            except (TypeError, ValueError):
                raise BadRequest("max_tokens deve ser um número inteiro") from None
            if max_tokens <= 0:
                raise BadRequest("max_tokens deve ser positivo")
        temperature = body.get("temperature")
        if temperature is not None:
            try:
                temperature = float(temperature)
            except (TypeError, ValueError):
                raise BadRequest("temperature deve ser um número") from None
        system_prompt = body.get("system_prompt")
        if system_prompt is not None and not isinstance(system_prompt, str):
            raise BadRequest("system_prompt deve ser texto")
        return cls(codigo_chat, prompt.strip(), request_id, bool(body.get("stream", False)),
                   max_tokens, temperature, system_prompt)


@dataclass
class AgentRequest:
    """POST /v1/agent: tarefa para o agente (campos extras: max_steps, verify, allowed_tools, tools do cliente, workspace)."""
    codigo_chat: int
    task: str
    request_id: str
    stream: bool
    options: AgentOptions

    @classmethod
    def from_body(cls, body, s: Settings) -> "AgentRequest":
        if not isinstance(body, dict):
            raise BadRequest("o corpo deve ser um objeto JSON")
        task = body.get("task", body.get("prompt"))
        if not isinstance(task, str) or not task.strip():
            raise BadRequest("task é obrigatório e não pode ser vazio")
        base = ChatRequest.from_body({**body, "prompt": task})
        raw_steps = body.get("max_steps")
        try:
            steps = s.agent_max_steps if raw_steps in (None, "") else int(raw_steps)
        except (TypeError, ValueError):
            raise BadRequest("max_steps deve ser um número inteiro") from None
        if not 1 <= steps <= 100:
            raise BadRequest("max_steps deve estar entre 1 e 100")
        allowed = body.get("allowed_tools")
        if allowed is not None and (not isinstance(allowed, list) or not all(isinstance(x, str) for x in allowed)):
            raise BadRequest("allowed_tools deve ser uma lista de nomes de ferramentas")
        client_tools: dict[str, ToolSpec] = {}
        for item in body.get("tools") or []:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str) \
                    or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}", item["name"]):
                raise BadRequest("cada item de tools precisa de 'name' (letras, números, _ e -), 'description' e 'parameters'")
            if item["name"] in BUILTIN_TOOL_NAMES:
                raise BadRequest(f"a ferramenta '{item['name']}' já existe no worker; dê outro nome à sua")
            params = item.get("parameters") or {"type": "object", "properties": {}}
            if not isinstance(params, dict):
                raise BadRequest("parameters deve ser um objeto (JSON Schema)")
            client_tools[item["name"]] = ToolSpec(item["name"], str(item.get("description") or "ferramenta do cliente"),
                                                  params, None, client=True)
        ws = body.get("workspace")
        if ws is not None and (not isinstance(ws, str) or len(ws) > 64):
            raise BadRequest("workspace deve ser um nome curto de subpasta")
        opts = AgentOptions(max_steps=steps, temperature=base.temperature, max_tokens=base.max_tokens,
                            verify=_as_bool(body.get("verify", s.agent_verify)), allowed_tools=allowed,
                            client_tools=client_tools, system_prompt=base.system_prompt, workspace=ws or None)
        return cls(base.codigo_chat, base.prompt, base.request_id, base.stream, opts)


# --------------------------------------------------------------------------- serviço
class ApiService:
    """Recebe pedidos de chat, controla fila/slots/trava por chat, usa o RAG e a LLM e devolve a resposta."""

    def __init__(self, settings: Settings, llm: LLMClient, worker_id: int, storage: DiskStorage | None = None,
                 max_active: int | None = None):
        self.s, self.llm, self.worker_id = settings, llm, worker_id
        self.storage = storage or DiskStorage(Path(settings.local_data_dir) / "storage")
        self.rag = RagManager(self.storage, settings, llm)  # type: ignore[arg-type]  (usa só a parte de storage)
        self.agent_runner: AgentRunner | None = AgentRunner(settings, llm, self.rag, worker_id) if settings.agent_enabled else None
        self.max_active = max(1, max_active or settings.worker_concurrency)
        self._slots = threading.BoundedSemaphore(self.max_active)
        self._state_lock = threading.Lock()
        self._chat_locks: dict[int, threading.Lock] = {}
        self.active = 0
        self.queued = 0
        self.processed = 0
        self.failed = 0
        self.started_at = time.time()
        self.volatil = Volatil(settings)        # pedidos X-Volatil: 1 (slot limpo depois, nada em disco nem em log)
        self.tls_impressao: str | None = None   # impressão digital do certificado quando o HTTPS está no ar (serve())

    # ---- estado
    def capacity(self) -> dict:
        with self._state_lock:
            active, queued = self.active, self.queued
        return {"max_active": self.max_active, "active": active, "queued": queued, "max_queue": self.s.api_max_queue,
                "available_slots": max(0, self.max_active - active),
                "accepting": active < self.max_active or queued < self.s.api_max_queue}

    def health(self) -> dict:
        reachable = self.llm.health()
        return {"status": "ok" if reachable else "degraded", "mode": "api", "worker_id": self.worker_id,
                "model": self.s.engine_model, "model_file": Path(self.s.resolved_model_path).name,
                "uptime_s": round(time.time() - self.started_at),
                "engine": {"url": self.s.engine_url, "reachable": reachable},
                "capacity": self.capacity(), "processed": self.processed, "failed": self.failed,
                "memory_dir": str(self.storage.root),
                "tls": {"enabled": self.tls_impressao is not None, "fingerprint": self.tls_impressao,
                        "lan_require_tls": self.s.api_lan_require_tls},
                "agent": {"enabled": self.agent_runner is not None,
                          "tools": sorted(self.agent_runner.tools) if self.agent_runner else [],
                          "workspace": str(self.agent_runner.workspace) if self.agent_runner else None}}

    def allowed_networks(self) -> list:
        nets = []
        for item in str(self.s.api_allowed_ips or "").split(","):
            item = item.strip()
            if item:
                nets.append(ipaddress.ip_network(item, strict=False))
        return nets

    # ---- fila
    def _chat_lock(self, codigo_chat: int) -> threading.Lock:
        with self._state_lock:
            lock = self._chat_locks.get(codigo_chat)
            if lock is None:
                lock = self._chat_locks[codigo_chat] = threading.Lock()
            return lock

    @contextmanager
    def admission(self, codigo_chat: int | None) -> Iterator[float]:
        """Entra na fila: espera a vez do chat (uma mensagem por vez por codigo_chat) e um slot do motor.
        Levanta Busy se não há slot livre e a fila já está cheia, ou se a espera passa de API_QUEUE_TIMEOUT_S.
        Devolve o tempo gasto em fila (ms)."""
        t0 = time.perf_counter()
        with self._state_lock:
            if self.active >= self.max_active and self.queued >= self.s.api_max_queue:
                raise Busy(f"fila cheia: {self.active} em geração e {self.queued} em espera (limite {self.s.api_max_queue})")
            self.queued += 1
        lock = self._chat_lock(codigo_chat) if codigo_chat is not None else None   # None = sem trava por chat
        got_lock = got_slot = False
        try:
            timeout = max(0.0, float(self.s.api_queue_timeout_s))
            deadline = time.monotonic() + timeout
            got_lock = lock.acquire(timeout=timeout) if lock is not None else True
            if not got_lock:
                raise Busy("tempo de espera esgotado: outra mensagem deste chat ainda está sendo respondida")
            got_slot = self._slots.acquire(timeout=max(0.0, deadline - time.monotonic()))
            if not got_slot:
                raise Busy("tempo de espera esgotado: todos os slots do motor continuam ocupados")
            with self._state_lock:
                self.queued -= 1
                self.active += 1
            yield (time.perf_counter() - t0) * 1000
        finally:
            if got_slot:
                self._slots.release()
                with self._state_lock:
                    self.active -= 1
            else:
                with self._state_lock:
                    self.queued -= 1
            if got_lock and lock is not None:
                lock.release()

    # ---- geração
    def _build(self, req: ChatRequest) -> tuple[ChatMemory, list[dict]]:
        mem = self.rag.load(req.codigo_chat)
        messages = self.rag.build_messages(mem, req.prompt)
        if req.system_prompt is not None:
            messages[0] = {"role": "system", "content": req.system_prompt}
        return mem, messages

    def _finish(self, req: ChatRequest, mem: ChatMemory, resposta: str, queued_ms: float, generation_ms: float) -> dict:
        task = Task(id=req.request_id, codigo_chat=req.codigo_chat, prompt=req.prompt, status="api",
                    id_worker=self.worker_id, rag_storage_link="")
        self.rag.record(mem, task, req.prompt, resposta)
        link = self.rag.save(mem)
        with self._state_lock:
            self.processed += 1
        log.info("chat %s pedido %s: %d chars de resposta em %.1fs (fila %.0f ms); memória com %d trocas",
                 req.codigo_chat, req.request_id, len(resposta), generation_ms / 1000, queued_ms, len(mem.turns))
        return {"request_id": req.request_id, "codigo_chat": req.codigo_chat, "worker_id": self.worker_id,
                "resposta": resposta, "model": self.s.engine_model,
                "memory": {"turns": len(mem.turns), "has_summary": bool(mem.summary), "file": link},
                "timings": {"queued_ms": round(queued_ms), "generation_ms": round(generation_ms),
                            "total_ms": round(queued_ms + generation_ms)}}

    def chat(self, req: ChatRequest) -> dict:
        """Resposta completa em uma chamada."""
        with self.admission(req.codigo_chat) as queued_ms:
            mem, messages = self._build(req)
            t1 = time.perf_counter()
            try:
                resposta = self.llm.chat(messages, max_tokens=req.max_tokens, temperature=req.temperature)
            except LLMError:
                with self._state_lock:
                    self.failed += 1
                raise
            return self._finish(req, mem, resposta, queued_ms, (time.perf_counter() - t1) * 1000)

    def chat_stream(self, req: ChatRequest) -> Iterator[tuple[str, dict]]:
        """Eventos: ("start", {...}) ao entrar em geração; ("delta", {"content"}) por trecho;
        ("done", resultado completo) ou ("error", {...}) no fim. Busy/BadRequest saem antes do primeiro evento."""
        with self.admission(req.codigo_chat) as queued_ms:
            mem, messages = self._build(req)
            yield "start", {"request_id": req.request_id, "codigo_chat": req.codigo_chat,
                            "worker_id": self.worker_id, "queued_ms": round(queued_ms)}
            t1 = time.perf_counter()
            parts: list[str] = []
            try:
                for delta in self.llm.chat_stream(messages, max_tokens=req.max_tokens, temperature=req.temperature):
                    parts.append(delta)
                    yield "delta", {"content": delta}
            except LLMError as exc:
                with self._state_lock:
                    self.failed += 1
                log.error("chat %s pedido %s: LLM falhou no streaming: %s", req.codigo_chat, req.request_id, exc)
                yield "error", {"error": "llm", "detail": str(exc), "retryable": exc.retryable, "partial": "".join(parts)}
                return
            resposta = "".join(parts).strip()
            yield "done", self._finish(req, mem, resposta, queued_ms, (time.perf_counter() - t1) * 1000)

    # ---- agente
    def _require_agent(self) -> AgentRunner:
        if self.agent_runner is None:
            raise NotFound("agente desativado neste worker (AGENT_ENABLED=false)")
        return self.agent_runner

    def agent_tools_info(self) -> dict:
        if self.agent_runner is None:
            return {"enabled": False, "tools": []}
        s = self.s
        return {"enabled": True, "tools": self.agent_runner.public_tools(), "workspace": str(self.agent_runner.workspace),
                "allow_any_path": s.agent_allow_any_path, "max_steps": s.agent_max_steps, "verify": s.agent_verify,
                "tool_timeout_s": s.agent_tool_timeout_s, "http_allowed_hosts": s.agent_http_allowed_hosts,
                "runs_waiting_client": sum(1 for r in list(self.agent_runner.runs.values()) if r.status == "needs_tool")}

    def agent_run_summary(self, run_id: str) -> dict:
        run = self._require_agent().get(run_id)
        if run is None:
            raise NotFound(f"execução {run_id} não existe ou expirou (AGENT_RUN_TTL_S)")
        return run.summary(self.worker_id, self.s.engine_model)

    def agent_events(self, req: AgentRequest) -> Iterator[tuple[str, dict]]:
        """Executa a tarefa emitindo eventos (start, step, text, tool_call, tool_result, verify, needs_tool, done, error)."""
        runner = self._require_agent()
        with self.admission(req.codigo_chat) as queued_ms:
            run = runner.start(req.codigo_chat, req.task, req.request_id, req.options)
            run.queued_ms = queued_ms
            log.info("agente run %s (chat %s, pedido %s): %d chars de tarefa, %d ferramentas", run.run_id, req.codigo_chat,
                     req.request_id, len(req.task), len(run.tools))
            yield from runner.events(run)

    def agent(self, req: AgentRequest) -> dict:
        """Modo síncrono: roda até terminar (ou até precisar de uma ferramenta do cliente) e devolve o resumo."""
        runner = self._require_agent()
        with self.admission(req.codigo_chat) as queued_ms:
            run = runner.start(req.codigo_chat, req.task, req.request_id, req.options)
            run.queued_ms = queued_ms
            log.info("agente run %s (chat %s, pedido %s): %d chars de tarefa, %d ferramentas", run.run_id, req.codigo_chat,
                     req.request_id, len(req.task), len(run.tools))
            for _ in runner.events(run):
                pass
            return run.summary(self.worker_id, self.s.engine_model)

    def _resume_run(self, runner: AgentRunner, run_id: str, result: ToolResult) -> AgentRun:
        run = runner.get(run_id)
        if run is None:
            raise NotFound(f"execução {run_id} não existe ou expirou (AGENT_RUN_TTL_S)")
        if run.status != "needs_tool" or not run.pending:
            raise Conflict(f"a execução {run_id} não está aguardando resultado de ferramenta (status: {run.status})")
        runner.resume(run, result)
        return run

    def agent_continue_events(self, run_id: str, result: ToolResult) -> Iterator[tuple[str, dict]]:
        runner = self._require_agent()
        run = runner.get(run_id)
        if run is None:
            raise NotFound(f"execução {run_id} não existe ou expirou (AGENT_RUN_TTL_S)")
        with self.admission(run.codigo_chat) as queued_ms:
            run = self._resume_run(runner, run_id, result)
            run.queued_ms += queued_ms
            yield from runner.events(run)

    def agent_continue(self, run_id: str, result: ToolResult) -> dict:
        runner = self._require_agent()
        run = runner.get(run_id)
        if run is None:
            raise NotFound(f"execução {run_id} não existe ou expirou (AGENT_RUN_TTL_S)")
        with self.admission(run.codigo_chat) as queued_ms:
            run = self._resume_run(runner, run_id, result)
            run.queued_ms += queued_ms
            for _ in runner.events(run):
                pass
            return run.summary(self.worker_id, self.s.engine_model)

    # ---- memória
    def memory(self, codigo_chat: int) -> dict | None:
        data = self.storage.storage_download(self.rag.path_for(codigo_chat))
        if data is None:
            return None
        try:
            mem = ChatMemory.from_json(data)
        except (ValueError, KeyError, TypeError) as exc:
            return {"codigo_chat": codigo_chat, "error": f"memória ilegível: {exc}", "turns": [], "summary": ""}
        mem.codigo_chat = codigo_chat
        return asdict(mem)

    def forget(self, codigo_chat: int) -> bool:
        lock = self._chat_lock(codigo_chat)
        if not lock.acquire(timeout=max(0.0, float(self.s.api_queue_timeout_s))):
            raise Busy("este chat está sendo respondido agora; tente apagar a memória depois")
        try:
            deleted = self.storage.storage_delete(self.rag.path_for(codigo_chat))
            log.info("chat %s: memória %s", codigo_chat, "apagada" if deleted else "não existia")
            return deleted
        finally:
            lock.release()


# --------------------------------------------------------------------------- HTTP
def make_handler(service: ApiService):
    allowed = service.allowed_networks()
    api_key = service.s.api_key
    mcp = McpService(service)
    compat = OpenAICompat(service)
    openai_paths = ("/v1/chat/completions", "/chat/completions", "/v1/models", "/models")
    proxy_headers = ("Cf-Connecting-Ip", "X-Forwarded-For", "Forwarded", "Tailscale-Funnel-Request", "Ngrok-Trace-Id")

    class Handler(BaseHTTPRequestHandler):
        server_version = "uncesorend-worker-api/1.0"

        def log_message(self, fmt, *args):  # silencioso: o log útil é o do serviço
            log.debug(fmt, *args)

        # ---- respostas
        def _send_json(self, payload, code: int = 200, extra_headers: dict | None = None) -> None:
            body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _busy(self, exc: Busy) -> None:
            self._send_json({"error": "busy", "detail": str(exc), "capacity": service.capacity()},
                            HTTPStatus.SERVICE_UNAVAILABLE, {"Retry-After": "5"})

        # ---- proteção
        def _ip_allowed(self) -> bool:
            if not allowed:
                return True
            try:
                ip = ipaddress.ip_address(self.client_address[0])
            except ValueError:
                return False
            return any(ip in net for net in allowed)

        def _authorized(self) -> bool:
            if not api_key:
                return True
            auth = self.headers.get("Authorization", "")
            given = auth[7:].strip() if auth.lower().startswith("bearer ") else self.headers.get("X-API-Key", "").strip()
            return bool(given) and hmac.compare_digest(given, api_key)

        def _deny(self, code: HTTPStatus, error: str, detail: str) -> bool:
            if urlparse(self.path).path in openai_paths:     # clientes OpenAI esperam {"error": {"message": ...}}
                etype = "authentication_error" if code == HTTPStatus.UNAUTHORIZED else "permission_error"
                self._send_json({"error": {"message": detail, "type": etype, "param": None, "code": error}}, code)
            else:
                self._send_json({"error": error, "detail": detail}, code)
            return False

        def _via_proxy(self) -> bool:
            return any(self.headers.get(h) for h in proxy_headers)

        def _cifrado(self) -> bool:
            return isinstance(self.connection, ssl.SSLSocket)

        def _mesmo_pc(self) -> bool:
            try:
                proprio = self.connection.getsockname()[0]
            except OSError:
                proprio = None
            return _eh_local(self.client_address[0], proprio)

        def _guard(self) -> bool:
            if not self._ip_allowed():
                return self._deny(HTTPStatus.FORBIDDEN, "forbidden", "IP não permitido (API_ALLOWED_IPS)")
            if service.s.api_lan_require_tls and not self._cifrado() and not self._mesmo_pc():
                return self._deny(HTTPStatus.FORBIDDEN, "tls_required",
                                  "este worker só aceita https:// da rede local (API_LAN_REQUIRE_TLS=true)")
            if not self._authorized():
                return self._deny(HTTPStatus.UNAUTHORIZED, "unauthorized", "use Authorization: Bearer <API_KEY>")
            path = urlparse(self.path).path
            if (path.startswith(("/v1/agent", "/agent", "/mcp", "/v1/mcp")) and not service.s.api_public_agent
                    and self._via_proxy()):
                return self._deny(HTTPStatus.FORBIDDEN, "forbidden",
                                  "o agente e o MCP só atendem a rede local (API_PUBLIC_AGENT=false)")
            if path in openai_paths and not service.s.openai_enabled:
                self._send_json({"error": {"message": "rotas OpenAI desativadas (OPENAI_ENABLED=false)",
                                           "type": "invalid_request_error", "param": None, "code": "disabled"}},
                                HTTPStatus.NOT_FOUND)
                return False
            return True

        def _read_body(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                raise BadRequest("Content-Length inválido") from None
            if n > MAX_BODY_BYTES:
                raise BadRequest(f"corpo acima de {MAX_BODY_BYTES // 1024} KiB")
            raw = self.rfile.read(n) if n else b""
            if not raw:
                raise BadRequest("corpo vazio: envie JSON com codigo_chat e prompt")
            try:
                return json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                raise BadRequest(f"JSON inválido: {exc}") from None

        @staticmethod
        def _chat_from_path(path: str) -> int | None:
            prefix = "/v1/memory/"
            if path.startswith(prefix) and path[len(prefix):].isdigit():
                return int(path[len(prefix):])
            return None

        # ---- rotas
        def do_GET(self):  # noqa: N802
            path = urlparse(self.path).path
            if path == "/healthz":
                self._send_json({"status": "ok"})
                return
            if not self._guard():
                return
            try:
                if path in ("/v1/health", "/health"):
                    self._send_json(service.health())
                elif path == "/v1/capacity":
                    self._send_json(service.capacity())
                elif path == "/v1/system":           # uso de GPU/VRAM, CPU e RAM deste PC (barra do topo do chat)
                    self._send_json(sysinfo.snapshot())
                elif path == "/v1/volatil":          # o cofre do chat pergunta antes de conversar só na RAM
                    self._send_json(service.volatil.estado(service.admission, cifrado=self._cifrado(),
                                                            tls_disponivel=service.tls_impressao is not None))
                elif path == "/v1/agent/tools":
                    self._send_json(service.agent_tools_info())
                elif path in ("/v1/models", "/models"):
                    self._send_json(compat.models())
                elif path in ("/mcp", "/v1/mcp"):
                    self._send_json({"error": "method_not_allowed", "detail": "use POST /mcp"}, HTTPStatus.METHOD_NOT_ALLOWED,
                                    {"Allow": "POST"})
                elif (run_id := self._run_from_path(path)) is not None:
                    self._send_json(service.agent_run_summary(run_id))
                elif (chat := self._chat_from_path(path)) is not None:
                    mem = service.memory(chat)
                    if mem is None:
                        self._send_json({"error": "not_found", "detail": f"chat {chat} não tem memória"}, HTTPStatus.NOT_FOUND)
                    else:
                        self._send_json(mem)
                else:
                    self._send_json({"error": "not_found", "detail": "rota desconhecida"}, HTTPStatus.NOT_FOUND)
            except NotFound as exc:
                self._send_json({"error": "not_found", "detail": str(exc)}, HTTPStatus.NOT_FOUND)
            except Busy as exc:
                self._busy(exc)
            except Exception as exc:  # noqa: BLE001
                log.exception("GET %s", path)
                self._send_json({"error": "internal", "detail": f"{type(exc).__name__}: {exc}"}, 500)

        def do_DELETE(self):  # noqa: N802
            path = urlparse(self.path).path
            if not self._guard():
                return
            try:
                chat = self._chat_from_path(path)
                if chat is None:
                    self._send_json({"error": "not_found", "detail": "rota desconhecida"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_json({"ok": True, "codigo_chat": chat, "deleted": service.forget(chat)})
            except Busy as exc:
                self._busy(exc)
            except Exception as exc:  # noqa: BLE001
                log.exception("DELETE %s", path)
                self._send_json({"error": "internal", "detail": f"{type(exc).__name__}: {exc}"}, 500)

        def do_POST(self):  # noqa: N802
            path = urlparse(self.path).path
            if not self._guard():
                return
            label = path
            try:
                body = self._read_body()
                if path in ("/v1/chat/completions", "/chat/completions"):
                    label = "openai chat/completions"
                    openai_handle_http(self, compat, body)
                elif path in ("/mcp", "/v1/mcp"):
                    label = f"MCP {body.get('method') if isinstance(body, dict) else 'lote'}"
                    mcp_handle_http(self, mcp, body)
                elif path in ("/v1/chat", "/chat"):
                    req = ChatRequest.from_body(body)
                    label = f"chat {req.codigo_chat} pedido {req.request_id}"
                    if req.stream:
                        self._stream_events(service.chat_stream(req))
                    else:
                        self._send_json(service.chat(req))
                elif path in ("/v1/agent", "/agent"):
                    areq = AgentRequest.from_body(body, service.s)
                    label = f"agente chat {areq.codigo_chat} pedido {areq.request_id}"
                    if areq.stream:
                        self._stream_events(service.agent_events(areq))
                    else:
                        self._send_agent(service.agent(areq))
                elif (run_id := self._run_from_path(path, "/continue")) is not None:
                    if not isinstance(body, dict):
                        raise BadRequest("o corpo deve ser um objeto JSON com 'output' (e opcionalmente 'ok')")
                    output = body.get("output", body.get("result", ""))
                    if not isinstance(output, str):
                        output = json.dumps(output, ensure_ascii=False, indent=2)
                    result = ToolResult(_as_bool(body.get("ok", True)), output)
                    label = f"agente run {run_id} (continuação)"
                    if _as_bool(body.get("stream", False)):
                        self._stream_events(service.agent_continue_events(run_id, result))
                    else:
                        self._send_agent(service.agent_continue(run_id, result))
                else:
                    self._send_json({"error": "not_found", "detail": "rota desconhecida (POST /v1/chat, /v1/agent ou /v1/agent/<run_id>/continue)"},
                                    HTTPStatus.NOT_FOUND)
            except BadRequest as exc:
                self._send_json({"error": "bad_request", "detail": str(exc)}, HTTPStatus.BAD_REQUEST)
            except NotFound as exc:
                self._send_json({"error": "not_found", "detail": str(exc)}, HTTPStatus.NOT_FOUND)
            except Conflict as exc:
                self._send_json({"error": "conflict", "detail": str(exc)}, HTTPStatus.CONFLICT)
            except Busy as exc:
                self._busy(exc)
            except LLMError as exc:
                self._send_json({"error": "llm", "detail": str(exc), "retryable": exc.retryable}, HTTPStatus.BAD_GATEWAY)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                log.info("%s: cliente desconectou", label)
            except Exception as exc:  # noqa: BLE001
                log.exception("POST %s (%s)", path, label)
                try:
                    self._send_json({"error": "internal", "detail": f"{type(exc).__name__}: {exc}"}, 500)
                except OSError:
                    pass

        def _send_agent(self, summary: dict) -> None:
            if summary.get("status") == "error":
                code = HTTPStatus.BAD_GATEWAY if any(str(w).startswith("LLM:") for w in summary.get("warnings", [])) else 500
                self._send_json(dict(summary, error="agent_failed"), code)
            else:
                self._send_json(summary)

        @staticmethod
        def _run_from_path(path: str, suffix: str = "") -> str | None:
            prefix = "/v1/agent/"
            if not path.startswith(prefix) or not path.endswith(suffix):
                return None
            rid = path[len(prefix): len(path) - len(suffix)] if suffix else path[len(prefix):]
            return rid if re.fullmatch(r"[0-9a-f]{16}", rid) else None

        def _stream_events(self, gen) -> None:
            """SSE: cada evento vira `event: <kind>` + `data: <json>`. O 1º evento é lido antes dos cabeçalhos para que
            Busy/400/404/LLMError ainda saiam como resposta HTTP normal."""
            first = next(gen)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                for kind, payload in itertools.chain((first,), gen):
                    self.wfile.write(f"event: {kind}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n".encode("utf-8"))
                    self.wfile.flush()
            finally:
                gen.close()                        # cliente caiu no meio: encerra a geração no motor

    return Handler


def _eh_local(ip: str, proprio: str | None = None) -> bool:
    """Pedido feito neste próprio PC: 127.0.0.1/::1 (inclui o túnel, que fala com 127.0.0.1) ou o IP de rede deste PC
    chamando a si mesmo (origem igual ao destino: o pacote nem sai da máquina)."""
    if proprio and ip == proprio:
        return True
    try:
        return ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128
    tls_ctx: ssl.SSLContext | None = None      # definido em serve() quando API_TLS=true e há certificado

    def finish_request(self, request, client_address):
        """http e https na mesma porta: com TLS ligado, o 1º byte de cada conexão decide (tls.talvez_tls).
        Roda na thread da conexão, então um cliente lento no handshake não segura os outros."""
        if self.tls_ctx is None:
            return super().finish_request(request, client_address)
        conexao = tls.talvez_tls(request, self.tls_ctx)
        if conexao is None:
            return
        try:
            self.RequestHandlerClass(conexao, client_address, self)
        finally:
            if conexao is not request:
                tls.encerrar(conexao)


def ligar_tls(server: _Server, service: ApiService) -> None:
    """Prepara o HTTPS (API_TLS=true): certificado próprio em <LOCAL_DATA_DIR>/tls, criado na primeira vez.
    Se algo falhar o worker continua só com http:// e avisa no log."""
    if not service.s.api_tls:
        return
    par = tls.garantir(service.s.local_data_dir)
    if par is None:
        return
    try:
        server.tls_ctx = tls.contexto_servidor(*par)
    except (ssl.SSLError, OSError, ValueError) as exc:
        log.warning("HTTPS desligado: certificado ou chave inválidos em %s (%s); apague a pasta para gerar outro",
                    par[0].parent, type(exc).__name__)
        return
    service.tls_impressao = tls.impressao_do_arquivo(par[0])


def serve(service: ApiService, host: str, port: int) -> ThreadingHTTPServer:
    server = _Server((host, port), make_handler(service))
    ligar_tls(server, service)
    if service.s.api_lan_require_tls and server.tls_ctx is None:
        log.warning("API_LAN_REQUIRE_TLS=true, mas o HTTPS não está no ar: pedidos de outros PCs vão receber 403")
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True, name="api-http").start()
    return server


def ensure_api_key(s: Settings, env_file: Path = ENV_FILE) -> str:
    """Sem API_KEY no worker.env, gera uma aleatória, grava no arquivo e avisa (a API nunca sobe aberta sem querer)."""
    if s.api_key:
        return s.api_key
    s.api_key = secrets.token_hex(32)
    if env_file.exists():
        from .envfile import write_env
        write_env(env_file, {"API_KEY": s.api_key})
        log.warning("API_KEY não estava definida: gerei uma e gravei em %s", env_file.name)
    else:
        log.warning("API_KEY não definida e %s não existe: usando chave temporária só nesta execução", env_file.name)
    return s.api_key
