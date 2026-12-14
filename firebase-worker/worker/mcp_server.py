"""Servidor MCP (Model Context Protocol) embutido na API direta: o Cursor, o Claude Desktop ou qualquer cliente MCP
usa o agente e a LLM deste worker como ferramentas.

Transporte "Streamable HTTP" na MESMA porta e com a MESMA proteção da API (Authorization: Bearer <API_KEY> e
API_ALLOWED_IPS):

    POST /mcp   mensagem JSON-RPC 2.0 (ou lote). Resposta em JSON; em tools/call, se o cliente aceitar
                text/event-stream, a resposta vem em SSE com notificações de progresso a cada passo do agente
                e um comentário ": ping" a cada MCP_PING_S segundos de silêncio (mantém proxies e o cliente vivos).
    GET  /mcp   405 (este servidor não abre fluxo de eventos espontâneos).

Ferramentas expostas:
    agente_executar    tarefa para o agente (shell, python, arquivos, web... NO PC DO WORKER)
    dolphin_perguntar  pergunta direta à LLM, com a memória do chat
    agente_memoria     anotações, resumo e últimas trocas de um chat
    agente_esquecer    apaga a memória de um chat
    agente_status      modelo, fila, ferramentas e pasta de trabalho do worker
"""
from __future__ import annotations

import json
import logging
import queue
import threading
from typing import Any, Callable, Iterator

log = logging.getLogger("worker.mcp")

SUPPORTED_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SERVER_INFO = {"name": "uncesorend-agente", "title": "Agente uncesorend (Dolphin 24B)", "version": "1.0.0"}
DEFAULT_CHAT = 9000
PING_S = 15.0

INSTRUCTIONS = (
    "Este servidor dá acesso a um agente autônomo rodando num PC com GPU (modelo Dolphin Mistral 24B local, sem censura). "
    "Use agente_executar para tarefas que devem ser EXECUTADAS no PC do worker (rodar comandos PowerShell e Python, criar e "
    "editar arquivos na pasta de trabalho de lá, pesquisar na web, chamar APIs). Os arquivos ficam no PC do worker, não no "
    "seu projeto local: se precisar do conteúdo, peça ao agente que o mostre na resposta. Use dolphin_perguntar para uma "
    "resposta direta do modelo, sem ferramentas. Reutilize o mesmo codigo_chat para o agente lembrar do que já foi feito."
)

# erros JSON-RPC
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS, INTERNAL_ERROR = -32700, -32600, -32601, -32602, -32603

_CHAT_PROP = {"type": "integer", "minimum": 1,
              "description": f"Número da conversa. Mesmo número = o agente lembra das tarefas anteriores. Padrão {DEFAULT_CHAT}."}

TOOLS: list[dict] = [
    {
        "name": "agente_executar",
        "title": "Executar tarefa no agente",
        "description": (
            "Envia uma TAREFA ao agente autônomo do PC com GPU. Ele planeja e executa sozinho, em vários passos, usando "
            "PowerShell, Python, leitura/escrita/edição de arquivos, busca em arquivos, HTTP, busca na web e leitura de "
            "páginas, confere o resultado e devolve a resposta final com a lista de ações. Tudo roda NO PC DO WORKER, "
            "dentro da pasta de trabalho dele. Descreva o objetivo e o critério de pronto; tarefas longas podem levar minutos."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tarefa": {"type": "string", "description": "O que o agente deve fazer, com o máximo de contexto."},
                "codigo_chat": _CHAT_PROP,
                "max_passos": {"type": "integer", "minimum": 1, "maximum": 100,
                               "description": "Limite de passos (padrão do worker: AGENT_MAX_STEPS)."},
                "subpasta": {"type": "string", "maxLength": 64,
                             "description": "Subpasta da pasta de trabalho para isolar esta tarefa (opcional)."},
                "ferramentas": {"type": "array", "items": {"type": "string"},
                                "description": "Restringe às ferramentas listadas, ex.: [\"read_file\",\"list_dir\"] (opcional)."},
                "verificar": {"type": "boolean", "description": "Autoverificação no fim (padrão: AGENT_VERIFY)."},
            },
            "required": ["tarefa"],
        },
        "annotations": {"title": "Executar tarefa no agente", "readOnlyHint": False, "destructiveHint": True,
                        "idempotentHint": False, "openWorldHint": True},
    },
    {
        "name": "dolphin_perguntar",
        "title": "Perguntar ao Dolphin",
        "description": "Pergunta direta ao modelo Dolphin 24B do worker, sem ferramentas, com a memória do chat. Rápido.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pergunta": {"type": "string", "description": "Mensagem para o modelo."},
                "codigo_chat": _CHAT_PROP,
                "max_tokens": {"type": "integer", "minimum": 16, "maximum": 8192, "description": "Tamanho máximo da resposta."},
            },
            "required": ["pergunta"],
        },
        "annotations": {"title": "Perguntar ao Dolphin", "readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "agente_memoria",
        "title": "Memória do chat",
        "description": "Mostra as anotações duráveis, o resumo e as últimas trocas (com as ações do agente) de um chat.",
        "inputSchema": {"type": "object", "properties": {"codigo_chat": _CHAT_PROP,
                                                          "ultimas": {"type": "integer", "minimum": 1, "maximum": 50,
                                                                      "description": "Quantas trocas recentes mostrar (padrão 5)."}}},
        "annotations": {"title": "Memória do chat", "readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "agente_esquecer",
        "title": "Apagar memória do chat",
        "description": "Apaga toda a memória (trocas, resumo e anotações) de um chat. Não dá para desfazer.",
        "inputSchema": {"type": "object", "properties": {"codigo_chat": _CHAT_PROP}, "required": ["codigo_chat"]},
        "annotations": {"title": "Apagar memória do chat", "readOnlyHint": False, "destructiveHint": True,
                        "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "agente_status",
        "title": "Estado do worker",
        "description": "Modelo carregado, fila, ferramentas habilitadas e pasta de trabalho do agente.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"title": "Estado do worker", "readOnlyHint": True, "openWorldHint": False},
    },
]


class ToolFailure(Exception):
    """Falha esperada de uma ferramenta: vira resultado com isError=true (o modelo do cliente lê e se ajusta)."""


def _rpc_result(mid, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _rpc_error(mid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def _text_result(text: str, is_error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _chat_of(args: dict) -> int:
    raw = args.get("codigo_chat", DEFAULT_CHAT)
    try:
        chat = int(raw)
    except (TypeError, ValueError):
        raise ToolFailure("codigo_chat deve ser um número inteiro positivo") from None
    if chat <= 0:
        raise ToolFailure("codigo_chat deve ser um número inteiro positivo")
    return chat


def _seconds(ms) -> str:
    return f"{(ms or 0) / 1000:.1f} s"


class McpService:
    """Lógica MCP sem HTTP: recebe a mensagem JSON-RPC e devolve a resposta (ou None para notificações)."""

    def __init__(self, api):  # api: ApiService (import tardio evita ciclo)
        self.api = api

    # ---- despacho
    def handle(self, msg: Any, progress: Callable[[str], None] | None = None) -> dict | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            return _rpc_error(msg.get("id") if isinstance(msg, dict) else None, INVALID_REQUEST, "mensagem JSON-RPC 2.0 inválida")
        mid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
        if "id" not in msg:                     # notificação (initialized, cancelled...): nada a responder
            return None
        try:
            if method == "initialize":
                asked = str(params.get("protocolVersion") or "")
                version = asked if asked in SUPPORTED_VERSIONS else SUPPORTED_VERSIONS[0]
                return _rpc_result(mid, {"protocolVersion": version, "capabilities": {"tools": {"listChanged": False}},
                                         "serverInfo": SERVER_INFO, "instructions": INSTRUCTIONS})
            if method == "ping":
                return _rpc_result(mid, {})
            if method == "tools/list":
                return _rpc_result(mid, {"tools": self.tools()})
            if method == "tools/call":
                name = params.get("name")
                args = params.get("arguments") or {}
                if not isinstance(args, dict):
                    return _rpc_error(mid, INVALID_PARAMS, "arguments deve ser um objeto")
                fn = self._dispatch().get(name)
                if fn is None:
                    return _rpc_error(mid, INVALID_PARAMS, f"ferramenta desconhecida: {name}")
                try:
                    return _rpc_result(mid, fn(args, progress or (lambda _m: None)))
                except ToolFailure as exc:
                    return _rpc_result(mid, _text_result(str(exc), True))
            if method in ("resources/list", "prompts/list"):
                key = method.split("/")[0]
                return _rpc_result(mid, {key: []})
            return _rpc_error(mid, METHOD_NOT_FOUND, f"método não suportado: {method}")
        except Exception as exc:  # noqa: BLE001
            log.exception("MCP %s", method)
            return _rpc_error(mid, INTERNAL_ERROR, f"{type(exc).__name__}: {exc}")

    def tools(self) -> list[dict]:
        if self.api.agent_runner is None:
            return [t for t in TOOLS if not t["name"].startswith("agente_executar")]
        return TOOLS

    def _dispatch(self) -> dict[str, Callable[[dict, Callable[[str], None]], dict]]:
        d = {"dolphin_perguntar": self._perguntar, "agente_memoria": self._memoria,
             "agente_esquecer": self._esquecer, "agente_status": self._status}
        if self.api.agent_runner is not None:
            d["agente_executar"] = self._executar
        return d

    # ---- ferramentas
    def _executar(self, args: dict, progress: Callable[[str], None]) -> dict:
        from .agent import _action_label
        from .api_server import AgentRequest, BadRequest, Busy
        from .llm import LLMError

        tarefa = args.get("tarefa")
        if not isinstance(tarefa, str) or not tarefa.strip():
            raise ToolFailure("informe 'tarefa'")
        body: dict = {"task": tarefa, "codigo_chat": _chat_of(args)}
        if args.get("max_passos") not in (None, ""):
            body["max_steps"] = args["max_passos"]
        if args.get("subpasta"):
            body["workspace"] = args["subpasta"]
        if args.get("ferramentas"):
            body["allowed_tools"] = args["ferramentas"]
        if args.get("verificar") is not None:
            body["verify"] = args["verificar"]
        try:
            req = AgentRequest.from_body(body, self.api.s)
        except BadRequest as exc:
            raise ToolFailure(str(exc)) from None

        actions: list[str] = []
        summary: dict | None = None
        error: dict | None = None
        try:
            for kind, payload in self.api.agent_events(req):
                if kind == "start":
                    progress("agente começou")
                elif kind == "step":
                    progress(f"passo {payload.get('step')}")
                elif kind == "tool_call":
                    label = _action_label(payload.get("name", ""), payload.get("arguments") or {})
                    actions.append(label)
                    progress(f"passo {payload.get('step')}: {label}")
                elif kind == "tool_result" and not payload.get("ok"):
                    progress(f"passo {payload.get('step')}: {payload.get('name')} falhou, corrigindo")
                elif kind == "verify":
                    progress(f"autoverificação: {payload.get('result')}")
                elif kind == "done":
                    summary = payload
                elif kind == "error":
                    error = payload
                elif kind == "needs_tool":
                    error = {"detail": "o agente pediu uma ferramenta do cliente, o que não é suportado via MCP"}
        except Busy as exc:
            raise ToolFailure(f"worker ocupado: {exc}. Tente de novo em alguns segundos.") from None
        except LLMError as exc:
            raise ToolFailure(f"a LLM do worker falhou: {exc}") from None

        if summary is None:
            detail = (error or {}).get("detail") or "execução terminou sem resposta"
            raise ToolFailure(f"o agente falhou: {detail}")
        t = summary.get("timings") or {}
        lines = [str(summary.get("resposta") or "(sem resposta)").strip(), "", "---",
                 f"status: {summary.get('status')} · {len(actions)} chamada(s) de ferramenta · {_seconds(t.get('total_ms'))}"
                 f" · chat {summary.get('codigo_chat')} · run {summary.get('run_id')}"]
        if actions:
            lines.append("ações: " + "; ".join(actions[:40]))
        ws = self.api.agent_runner.workspace / (req.options.workspace or "")
        lines.append(f"pasta de trabalho no PC do worker: {ws}")
        for w in summary.get("warnings") or []:
            lines.append(f"aviso: {w}")
        return _text_result("\n".join(lines), summary.get("status") == "error")

    def _perguntar(self, args: dict, progress: Callable[[str], None]) -> dict:
        from .api_server import BadRequest, Busy, ChatRequest
        from .llm import LLMError

        pergunta = args.get("pergunta")
        if not isinstance(pergunta, str) or not pergunta.strip():
            raise ToolFailure("informe 'pergunta'")
        body: dict = {"prompt": pergunta, "codigo_chat": _chat_of(args)}
        if args.get("max_tokens"):
            body["max_tokens"] = args["max_tokens"]
        try:
            req = ChatRequest.from_body(body)
            progress("gerando resposta")
            out = self.api.chat(req)
        except BadRequest as exc:
            raise ToolFailure(str(exc)) from None
        except Busy as exc:
            raise ToolFailure(f"worker ocupado: {exc}. Tente de novo em alguns segundos.") from None
        except LLMError as exc:
            raise ToolFailure(f"a LLM do worker falhou: {exc}") from None
        return _text_result(str(out.get("resposta") or "").strip() or "(resposta vazia)")

    def _memoria(self, args: dict, progress: Callable[[str], None]) -> dict:
        chat = _chat_of(args)
        mem = self.api.memory(chat)
        if mem is None:
            return _text_result(f"O chat {chat} ainda não tem memória.")
        try:
            n = max(1, min(50, int(args.get("ultimas") or 5)))
        except (TypeError, ValueError):
            n = 5
        out = [f"Chat {chat}: {len(mem.get('turns') or [])} troca(s) guardadas."]
        notes = mem.get("notes") or []
        if notes:
            out += ["", "Anotações:"] + [f"- {x}" for x in notes]
        if mem.get("summary"):
            out += ["", "Resumo:", str(mem["summary"]).strip()]
        turns = (mem.get("turns") or [])[-n:]
        if turns:
            out += ["", f"Últimas {len(turns)} troca(s):"]
            for t in turns:
                out.append(f"> {str(t.get('prompt', '')).strip()[:500]}")
                acts = ((t.get("meta") or {}).get("actions")) or []
                if acts:
                    out.append(f"  ações: {'; '.join(acts[:15])}")
                out.append(f"  {str(t.get('resposta', '')).strip()[:800]}")
        return _text_result("\n".join(out))

    def _esquecer(self, args: dict, progress: Callable[[str], None]) -> dict:
        from .api_server import Busy
        chat = _chat_of(args)
        try:
            deleted = self.api.forget(chat)
        except Busy as exc:
            raise ToolFailure(str(exc)) from None
        return _text_result(f"Memória do chat {chat} apagada." if deleted else f"O chat {chat} não tinha memória.")

    def _status(self, args: dict, progress: Callable[[str], None]) -> dict:
        h = self.api.health()
        info = self.api.agent_tools_info()
        tools = ", ".join(t.get("name", "") for t in info.get("tools") or []) or "agente desativado"
        lines = [f"estado: {h.get('status')} · modelo: {h.get('model_file') or h.get('model')} · worker {h.get('worker_id')}",
                 f"capacidade: {json.dumps(self.api.capacity(), ensure_ascii=False)}",
                 f"ferramentas do agente: {tools}"]
        if info.get("enabled"):
            lines.append(f"pasta de trabalho: {info.get('workspace')} · até {info.get('max_steps')} passos · "
                         f"autoverificação {'ligada' if info.get('verify') else 'desligada'}")
        return _text_result("\n".join(lines))


# --------------------------------------------------------------------------- HTTP
def _wants_sse(handler) -> bool:
    return "text/event-stream" in (handler.headers.get("Accept") or "")


def handle_http(handler, mcp: McpService, body: Any) -> None:
    """POST /mcp já autenticado. ``handler`` é o BaseHTTPRequestHandler da API."""
    if isinstance(body, list):                           # lote: sem streaming
        replies = [r for r in (mcp.handle(m) for m in body) if r is not None]
        if replies:
            handler._send_json(replies)
        else:
            _accepted(handler)
        return
    if not isinstance(body, dict):
        handler._send_json(_rpc_error(None, INVALID_REQUEST, "mensagem JSON-RPC inválida"), 400)
        return
    if "id" not in body:                                 # notificação
        mcp.handle(body)
        _accepted(handler)
        return
    if body.get("method") == "tools/call" and _wants_sse(handler):
        _stream_call(handler, mcp, body)
        return
    handler._send_json(mcp.handle(body))


def _accepted(handler) -> None:
    handler.send_response(202)
    handler.send_header("Content-Length", "0")
    handler.end_headers()


def _stream_call(handler, mcp: McpService, msg: dict) -> None:
    """tools/call em SSE: progresso a cada passo, ': ping' no silêncio e a resposta JSON-RPC como último evento."""
    token = ((msg.get("params") or {}).get("_meta") or {}).get("progressToken")
    events: queue.Queue = queue.Queue()
    count = [0]

    def progress(message: str) -> None:
        if token is None:
            return
        count[0] += 1
        events.put({"jsonrpc": "2.0", "method": "notifications/progress",
                    "params": {"progressToken": token, "progress": count[0], "message": message}})

    def work() -> None:
        try:
            events.put(mcp.handle(msg, progress))
        finally:
            events.put(None)

    threading.Thread(target=work, daemon=True, name="mcp-call").start()
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Accel-Buffering", "no")
    handler.send_header("Connection", "close")
    handler.end_headers()
    alive = True
    while True:
        try:
            item = events.get(timeout=PING_S)
        except queue.Empty:
            item = ...
        if item is None:
            break
        if not alive:
            continue                                     # cliente caiu: deixa a tarefa terminar e descarta a saída
        try:
            if item is ...:
                handler.wfile.write(b": ping\n\n")
            else:
                handler.wfile.write(f"event: message\ndata: {json.dumps(item, ensure_ascii=False, default=str)}\n\n".encode("utf-8"))
            handler.wfile.flush()
        except OSError:
            alive = False
            log.info("MCP: cliente desconectou durante tools/call; a tarefa segue até o fim")


def iter_sse_messages(lines: Iterator[str]) -> Iterator[dict]:
    """Utilitário para testes/clientes: extrai os JSON das linhas 'data:' de um fluxo SSE."""
    for line in lines:
        if line.startswith("data:"):
            yield json.loads(line[5:].strip())
