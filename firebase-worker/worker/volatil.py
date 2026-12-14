"""Modo volátil do lado do servidor: pedidos com o cabeçalho ``X-Volatil: 1`` em /v1/chat/completions.

Usado pelo cofre do chat (conversa só na RAM, pasta cofre/ do projeto) para conversar com o modelo deste PC
sem deixar rastro aqui. Num pedido volátil o worker:
- não deixa o motor reaproveitar nada (cache_prompt=false);
- escolhe um slot ocioso do llama-server (id_slot) e, assim que a resposta termina ou o cliente cai, troca o
  conteúdo desse slot por um espaço: a conversa não fica no KV do motor esperando o próximo pedido;
- não grava nada: a rota OpenAI não tem memória em disco, e erros e logs não levam o texto do modelo nem do motor;
- confirma com ``X-Volatil: 1`` na resposta (o cofre descarta a resposta se não vier).

O llama-server aberto pelo worker roda com ``--cache-ram 0`` (engine_boot.py). Sem isso ele guarda cópias das
conversas num cache de prompts na RAM dele (até 8 GB) e uma conversa limpa do slot voltava do cache.
``GET /v1/volatil`` faz um teste real disso (com texto aleatório, nunca com conversa de ninguém) e informa o
resultado e os avisos do sistema deste PC (paginação sem criptografia, hibernação, máquina virtual).

Recusa (409) o modo volátil quando o motor deste worker está com log detalhado (``-v`` ou ``-lv 4`` ou mais em
LLAMACPP_EXTRA_ARGS): nesse nível o llama-server escreve os pedidos, com o texto das conversas, no llama-server.log.

Pela rede, o cofre usa https:// na mesma porta (worker/tls.py) com o certificado deste worker fixado; a resposta
de ``GET /v1/volatil`` diz se a conexão que perguntou chegou cifrada (campo ``tls``).

Limite: o texto passa pela memória do worker (Python) e do llama-server. Ela é liberada depois da resposta, mas
não é sobrescrita; parar o modelo (ou o worker) devolve essa memória ao Windows, que a zera antes de reusar.
"""
from __future__ import annotations

import logging
import os
import secrets
import shlex
import sys
import threading
import time

import httpx

from . import verificacoes_sistema

log = logging.getLogger("worker.volatil")
CABECALHO = "X-Volatil"
GARANTIAS = ["não grava a conversa em disco nem em log", "o motor não reaproveita cache (cache_prompt=false)",
             "o slot do motor é limpo logo depois da resposta"]
LIMITES = ["o texto passa pela RAM do worker e do llama-server: é liberado, não sobrescrito"]
CIFRADA = "esta conexão é criptografada (TLS)"
SEM_TLS = "esta conexão vai sem criptografia (HTTP)"


def _nivel(valor: str) -> int:
    try:
        return int(str(valor).strip())
    except ValueError:
        return -1


def log_detalhado(extra_args: str, env=None) -> bool:
    """O llama-server grava o corpo dos pedidos (as conversas) no log dele em modo de depuração: ``-v``/``--verbose``
    ou ``-lv``/``--verbosity`` 4 (trace) ou mais, também pela variável LLAMA_ARG_LOG_VERBOSITY."""
    env = os.environ if env is None else env
    try:
        args = shlex.split(extra_args or "")
    except ValueError:
        args = (extra_args or "").split()
    for i, a in enumerate(args):
        nome, _, valor = a.partition("=")
        if nome in ("-v", "--verbose", "--log-verbose"):
            return True
        if nome in ("-lv", "--verbosity", "--log-verbosity"):
            if _nivel(valor or (args[i + 1] if i + 1 < len(args) else "")) >= 4:
                return True
    return _nivel(env.get("LLAMA_ARG_LOG_VERBOSITY", "")) >= 4


def pedido_volatil(headers) -> bool:
    return str(headers.get(CABECALHO, "")).strip().lower() in ("1", "true", "sim", "yes")


def sem_dumps_de_falha() -> bool:
    """Desliga o Relatório de Erros do Windows para este processo e os filhos (o llama-server herda o modo):
    se o worker ou o motor travar, nenhum dump com conversas na memória é gravado em disco."""
    if sys.platform != "win32":
        try:
            import resource
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            return True
        except (ImportError, ValueError, OSError):
            return False
    import ctypes
    k32 = ctypes.WinDLL("kernel32")
    k32.SetErrorMode(k32.GetErrorMode() | 0x0001 | 0x0002 | 0x8000)   # FAILCRITICAL | NOGPFAULTERRORBOX | NOOPENFILE
    return bool(k32.GetErrorMode() & 0x0002)


class Volatil:
    def __init__(self, settings):
        self.s = settings
        raiz = settings.engine_url.rstrip("/")
        self.raiz = raiz[:-3] if raiz.endswith("/v1") else raiz
        headers = {"Authorization": f"Bearer {settings.engine_api_key}"} if settings.engine_api_key else {}
        self.cliente = httpx.Client(base_url=self.raiz, headers=headers, timeout=httpx.Timeout(30.0, connect=5.0))
        self._trava = threading.Lock()
        self._trava_slots = threading.Lock()
        self._reservados: set[int] = set()       # slots presos a pedidos voláteis em andamento
        self._teste: dict | None = None
        self._sistema: tuple[float, list] | None = None
        # só vale para o motor que o próprio worker sobe (com ENGINE_URL externo não dá para saber)
        self.log_detalhado = bool(settings.start_engine) and log_detalhado(settings.llamacpp_extra_args)
        if self.log_detalhado:
            log.warning("volátil: o motor está com log detalhado (-v ou -lv 4+): pedidos X-Volatil serão recusados "
                        "porque o llama-server.log guardaria as conversas")

    # ---- slots do llama-server
    def _slots(self) -> list[dict] | None:
        try:
            r = self.cliente.get("/slots", timeout=5.0)
            dados = r.json() if r.status_code == 200 else None
            return dados if isinstance(dados, list) else None
        except (httpx.HTTPError, ValueError):
            return None

    def escolher_slot(self) -> int | None:
        """Um slot ocioso, e ainda não reservado por outro pedido volátil, para este pedido (assim dá para limpar
        exatamente ele depois). None se não houver: o motor escolhe e no fim são limpos todos os ociosos."""
        slots = self._slots() or []
        with self._trava_slots:
            for s in slots:
                i = s.get("id") if isinstance(s, dict) else None
                if isinstance(i, int) and not s.get("is_processing") and i not in self._reservados:
                    self._reservados.add(i)
                    return i
        return None

    def limpar_slot(self, slot: int | None) -> int:
        """Troca o conteúdo do slot (ou de todos os ociosos, se não souber qual) por um espaço. Nunca levanta."""
        try:
            return self._limpar(slot)
        finally:
            if slot is not None:
                with self._trava_slots:
                    self._reservados.discard(slot)

    def _limpar(self, slot: int | None) -> int:
        if slot is None:
            slots = self._slots()
            if slots is None:
                try:
                    total = int((self.cliente.get("/props", timeout=5.0).json() or {}).get("total_slots") or 1)
                except (httpx.HTTPError, ValueError, AttributeError, TypeError):
                    total = 1
                ids = list(range(total))
            else:
                ids = [s.get("id") for s in slots if isinstance(s, dict) and not s.get("is_processing")]
        else:
            ids = [slot]
        feitos = 0
        for i in ids:
            if not isinstance(i, int):
                continue
            try:
                r = self.cliente.post("/completion", json={"prompt": " ", "n_predict": 0, "id_slot": i,
                                                           "cache_prompt": False})
                feitos += r.status_code == 200
            except httpx.HTTPError:
                pass
        if feitos < len(ids):
            log.warning("volátil: só %d de %d slots do motor foram limpos", feitos, len(ids))
        return feitos

    # ---- teste do motor (texto aleatório, nunca conversa de ninguém)
    def _completar(self, prompt: str) -> dict:
        r = self.cliente.post("/completion", json={"prompt": prompt, "n_predict": 0, "cache_prompt": True})
        r.raise_for_status()
        return r.json()

    def testar_motor(self) -> dict:
        with self._trava:
            if self._teste is not None:
                return self._teste
            p = " ".join(secrets.token_hex(3) for _ in range(48))
            q = " ".join(secrets.token_hex(3) for _ in range(48))
            try:
                self._completar(p)
                self.limpar_slot(None)
                self._completar(q)
                r = self._completar(p)
                self.limpar_slot(None)
                cache = (r.get("timings") or {}).get("cache_n", r.get("tokens_cached"))
                estado = "ligado" if isinstance(cache, int) and cache >= 16 else (
                    "desligado" if isinstance(cache, int) else "desconhecido")
            except (httpx.HTTPError, ValueError) as exc:
                log.warning("volátil: não deu para testar o motor (%s)", type(exc).__name__)
                estado = "desconhecido"
            teste = {"cache_ram": estado, "limpeza_de_slots": estado != "desconhecido", "testado_em": int(time.time())}
            if estado == "ligado":
                log.warning("volátil: o motor guarda cópias das conversas na RAM (cache de prompts). Inicie o "
                            "llama-server com --cache-ram 0 (o worker faz isso sozinho quando abre o motor).")
            if estado != "desconhecido":
                self._teste = teste                    # "desconhecido" (motor carregando, fora do ar) testa de novo
            return teste

    def sistema(self) -> list:
        agora = time.time()
        if self._sistema is None or agora - self._sistema[0] > 600:
            self._sistema = (agora, verificacoes_sistema.verificar())
        return self._sistema[1]

    def estado(self, admission, cifrado: bool = False, tls_disponivel: bool = False) -> dict:
        """Resposta de GET /v1/volatil. `admission` reserva uma vaga do motor para o teste não atrapalhar ninguém.
        `cifrado` diz se ESTA conexão chegou por https; `tls_disponivel`, se o worker oferece https na mesma porta."""
        teste = self._teste
        if teste is None:
            with admission(None):
                teste = self.testar_motor()
        motor = dict(teste, log_detalhado=self.log_detalhado)
        garantias = GARANTIAS + ([CIFRADA] if cifrado else [])
        limites = LIMITES + ([] if cifrado else
                             [SEM_TLS + ("; use https:// neste mesmo endereço" if tls_disponivel else "")])
        return {"volatil": True, "versao": 1, "cabecalho": CABECALHO, "aceita": not self.log_detalhado,
                "motor": motor, "sistema": {"avisos": self.sistema()}, "garantias": garantias, "limites": limites,
                "tls": {"disponivel": tls_disponivel, "nesta_conexao": cifrado}}
