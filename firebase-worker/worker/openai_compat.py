"""Rotas compatíveis com a API da OpenAI, para usar o worker como um provedor de modelo comum
(Cursor, Continue, Open WebUI, SDK `openai`, LangChain, n8n...):

    GET  /v1/models              lista com o modelo carregado
    POST /v1/chat/completions    chat no formato OpenAI, com ou sem streaming, com chamadas de ferramentas

Ferramentas (``tools``): o Dolphin não tem tokens nativos de tool calling, então o worker descreve as ferramentas no
system prompt, pede ao modelo o mesmo protocolo de texto do agente (``<tool_call>{"name":..,"arguments":{..}}</tool_call>``),
para a geração no fechamento e devolve ``message.tool_calls`` / ``finish_reason: "tool_calls"`` como a OpenAI.
Os resultados (mensagens ``role: "tool"``) voltam ao modelo como ``<tool_result>``. Uma chamada por resposta.

Sem memória do lado do servidor: como na OpenAI, o cliente manda o histórico inteiro a cada pedido.
Proxies como o Cloudflare cortam conexões silenciosas (100 s): o streaming manda ``: ping`` a cada 15 s e a resposta
sem streaming manda espaços (JSON aceita espaços antes do objeto) enquanto o modelo trabalha.
"""
from __future__ import annotations

import json
import logging
import queue
import secrets
import threading
import time
from typing import Any, Callable, Iterator

from .agent import TOOL_CLOSE, TOOL_OPEN, parse_tool_calls
from .volatil import CABECALHO as CABECALHO_VOLATIL, pedido_volatil

log = logging.getLogger("worker.openai")

FIRST_WAIT_S = 20.0     # espera pelo 1º resultado antes de abrir a resposta (para erros saírem com o status HTTP certo)
PING_S = 15.0
MAX_DESC_CHARS = 1200   # descrição de cada ferramenta no prompt
PASSTHROUGH = ("temperature", "top_p", "seed", "presence_penalty", "frequency_penalty", "response_format",
               "logit_bias", "top_k", "min_p", "repeat_penalty", "stream_options")


class OpenAIError(Exception):
    def __init__(self, status: int, message: str, etype: str = "invalid_request_error", code: str | None = None):
        super().__init__(message)
        self.status, self.message, self.etype, self.code = status, message, etype, code

    def body(self) -> dict:
        return {"error": {"message": self.message, "type": self.etype, "param": None, "code": self.code}}


# --------------------------------------------------------------------------- conversão de mensagens
def _text_of(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for p in content:
            if isinstance(p, str):
                parts.append(p)
            elif isinstance(p, dict):
                if p.get("type") in ("text", "input_text") or "text" in p:
                    parts.append(str(p.get("text") or ""))
                elif p.get("type") in ("image_url", "input_image", "image"):
                    parts.append("[imagem omitida: este modelo só lê texto]")
        return "\n".join(x for x in parts if x)
    return str(content)


def _render_call(name: str, args: Any) -> str:
    if isinstance(args, str):
        try:
            args = json.loads(args) if args.strip() else {}
        except ValueError:
            pass
    return f"{TOOL_OPEN}{json.dumps({'name': name, 'arguments': args}, ensure_ascii=False)}{TOOL_CLOSE}"


def tools_prompt(tools: list[dict], tool_choice: Any) -> str:
    lines = [
        "# Tools",
        "You can call the tools below. To call one, reply with EXACTLY this format and nothing after it:",
        f'{TOOL_OPEN}{{"name": "tool_name", "arguments": {{...}}}}{TOOL_CLOSE}',
        "Rules:",
        "- \"arguments\" must be a valid JSON object that follows the tool's parameter schema (use \\n for newlines in strings).",
        "- Call at most ONE tool per reply. You may write one short sentence before the call explaining why.",
        f"- After the call, stop: the result comes back in the next message inside <tool_result>.",
        "- When no tool is needed, or the task is complete, answer normally without any tool_call block.",
        "- Never invent tool results. Never call a tool that is not listed.",
        "",
        "Available tools:",
    ]
    for t in tools:
        fn = t.get("function") if isinstance(t.get("function"), dict) else t
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        desc = " ".join(str(fn.get("description") or "").split())
        if len(desc) > MAX_DESC_CHARS:
            desc = desc[:MAX_DESC_CHARS] + "…"
        params = json.dumps(fn.get("parameters") or {"type": "object", "properties": {}}, ensure_ascii=False,
                            separators=(",", ":"))
        lines.append(f"## {name}\n{desc}\nparameters: {params}")
    if tool_choice == "required":
        lines.append("\nYou MUST call one of the tools in this reply.")
    elif isinstance(tool_choice, dict):
        forced = ((tool_choice.get("function") or {}).get("name")) or tool_choice.get("name")
        if forced:
            lines.append(f"\nYou MUST call the tool \"{forced}\" in this reply.")
    return "\n".join(lines)


def convert_messages(messages: list, tools: list[dict] | None, tool_choice: Any) -> list[dict]:
    """Mensagens OpenAI -> mensagens que o template do modelo aceita: um system no início, user/assistant alternados."""
    if not isinstance(messages, list) or not messages:
        raise OpenAIError(400, "'messages' deve ser uma lista não vazia", code="invalid_messages")
    system: list[str] = []
    convo: list[dict] = []
    call_names: dict[str, str] = {}

    def push(role: str, text: str) -> None:
        if convo and convo[-1]["role"] == role:
            convo[-1]["content"] += "\n\n" + text
        else:
            convo.append({"role": role, "content": text})

    for m in messages:
        if not isinstance(m, dict):
            raise OpenAIError(400, "cada mensagem deve ser um objeto", code="invalid_messages")
        role = m.get("role")
        text = _text_of(m.get("content"))
        if role in ("system", "developer"):
            if text.strip():
                system.append(text.strip())
        elif role == "user":
            push("user", text)
        elif role == "assistant":
            parts = [text.strip()] if text.strip() else []
            for tc in m.get("tool_calls") or []:
                fn = (tc or {}).get("function") or {}
                if fn.get("name"):
                    call_names[str(tc.get("id") or "")] = fn["name"]
                    parts.append(_render_call(fn["name"], fn.get("arguments")))
            if m.get("function_call"):                                  # formato antigo
                fc = m["function_call"]
                parts.append(_render_call(fc.get("name", ""), fc.get("arguments")))
            push("assistant", "\n".join(parts) if parts else "(sem texto)")
        elif role in ("tool", "function"):
            tid = str(m.get("tool_call_id") or "")
            name = m.get("name") or call_names.get(tid) or "tool"
            push("user", f'<tool_result name="{name}" id="{tid}">\n{text}\n</tool_result>')
        else:
            raise OpenAIError(400, f"role desconhecido: {role!r}", code="invalid_messages")

    if tools and tool_choice != "none":
        system.append(tools_prompt(tools, tool_choice))
    if not convo or convo[0]["role"] != "user":
        convo.insert(0, {"role": "user", "content": "(início da conversa)"})
    if convo[-1]["role"] == "assistant":                               # pedido de continuação: o template exige user no fim
        convo.append({"role": "user", "content": "Continue."})
    out = [{"role": "system", "content": "\n\n".join(system)}] if system else []
    return out + convo


def extract_call(text: str, tool_names: set[str]) -> tuple[str, list[dict]] | None:
    """Texto gerado -> (conteúdo antes da chamada, [chamada]) se houver uma chamada válida para uma ferramenta conhecida."""
    i = text.find(TOOL_OPEN)
    body = text[i:] if i >= 0 else text
    if i >= 0 and TOOL_CLOSE not in body:
        body += TOOL_CLOSE
    calls, _errors = parse_tool_calls(body)
    calls = [c for c in calls if c.get("name") in tool_names]
    if not calls:
        return None
    before = text[:i].strip() if i >= 0 else ""
    out = [{"id": "call_" + secrets.token_hex(12), "type": "function",
            "function": {"name": c["name"], "arguments": json.dumps(c.get("arguments") or {}, ensure_ascii=False)}}
           for c in calls[:1]]
    return before, out


def _tool_names(tools: list[dict] | None) -> set[str]:
    names = set()
    for t in tools or []:
        fn = t.get("function") if isinstance(t, dict) and isinstance(t.get("function"), dict) else t
        if isinstance(fn, dict) and fn.get("name"):
            names.add(str(fn["name"]))
    return names


def _prefix_hold(buf: str) -> int:
    """Quantos caracteres do fim de ``buf`` podem ser o começo de TOOL_OPEN (seguramos para não vazar a tag)."""
    for k in range(min(len(buf), len(TOOL_OPEN) - 1), 0, -1):
        if TOOL_OPEN.startswith(buf[-k:]):
            return k
    return 0


# --------------------------------------------------------------------------- serviço
class OpenAICompat:
    def __init__(self, api):  # api: ApiService
        self.api = api
        self.s = api.s

    @property
    def model_name(self) -> str:
        return self.s.openai_model_name or self.s.engine_model or "dolphin"

    def models(self) -> dict:
        return {"object": "list", "data": [{"id": self.model_name, "object": "model", "created": int(self.api.started_at),
                                            "owned_by": "uncesorend"}]}

    def _prepare(self, body: Any, volatil: bool = False) -> tuple[dict, dict]:
        if not isinstance(body, dict):
            raise OpenAIError(400, "o corpo deve ser um objeto JSON")
        tools = body.get("tools") or []
        if not isinstance(tools, list):
            raise OpenAIError(400, "'tools' deve ser uma lista")
        if not tools and body.get("functions"):                        # formato antigo
            tools = [{"type": "function", "function": f} for f in body["functions"] if isinstance(f, dict)]
        tool_choice = body.get("tool_choice", "auto")
        names = _tool_names(tools) if tool_choice != "none" else set()
        messages = convert_messages(body.get("messages"), tools if names else None, tool_choice)
        max_tokens = body.get("max_completion_tokens") or body.get("max_tokens") or self.s.openai_max_tokens
        try:
            max_tokens = max(1, int(max_tokens))
        except (TypeError, ValueError):
            raise OpenAIError(400, "max_tokens deve ser um inteiro") from None
        stop = body.get("stop") or []
        stop = [stop] if isinstance(stop, str) else [str(x) for x in stop if x]
        if names:
            stop.append(TOOL_CLOSE)
        payload: dict = {"model": self.s.engine_model, "messages": messages, "max_tokens": max_tokens,
                         "frequency_penalty": 0.0, "presence_penalty": 0.0}
        if self.s.openai_repeat_penalty and self.s.openai_repeat_penalty > 0:
            payload["repeat_penalty"] = self.s.openai_repeat_penalty
        for k in PASSTHROUGH:
            if body.get(k) is not None:
                payload[k] = body[k]
        if stop:
            payload["stop"] = stop
        if volatil:
            payload["cache_prompt"] = False            # modo volátil: o motor não reaproveita nem casa com cache
        ctx = {"id": "chatcmpl-" + secrets.token_hex(12), "created": int(time.time()),
               "model": str(body.get("model") or self.model_name), "names": names,
               "include_usage": bool((body.get("stream_options") or {}).get("include_usage"))}
        return payload, ctx

    # ---- sem streaming
    def _slot_volatil(self, payload: dict) -> int | None:
        """Modo volátil: prende o pedido a um slot ocioso para limpar exatamente ele depois."""
        slot = self.api.volatil.escolher_slot()
        if slot is not None:
            payload["id_slot"] = slot
        return slot

    def complete(self, body: Any, volatil: bool = False) -> Iterator[dict]:
        """Gerador de um item só (a resposta), para passar pelo mesmo mecanismo de espera/ping do streaming."""
        payload, ctx = self._prepare(body, volatil)
        with self.api.admission(None):
            slot = self._slot_volatil(payload) if volatil else None
            try:
                raw = self.api.llm.raw_completion(payload)
            finally:
                if volatil:
                    self.api.volatil.limpar_slot(slot)
        choice = (raw.get("choices") or [{}])[0]
        text = ((choice.get("message") or {}).get("content")) or ""
        finish = choice.get("finish_reason") or "stop"
        message: dict = {"role": "assistant", "content": text}
        if ctx["names"]:
            got = extract_call(text, ctx["names"])
            if got:
                before, calls = got
                message = {"role": "assistant", "content": before or None, "tool_calls": calls}
                finish = "tool_calls"
        yield {"id": ctx["id"], "object": "chat.completion", "created": ctx["created"], "model": ctx["model"],
               "choices": [{"index": 0, "message": message, "finish_reason": finish, "logprobs": None}],
               "usage": raw.get("usage") or {}, "system_fingerprint": "uncesorend"}

    # ---- streaming
    def stream(self, body: Any, volatil: bool = False) -> Iterator[dict]:
        payload, ctx = self._prepare(body, volatil)
        names = ctx["names"]

        def chunk(delta: dict, finish: str | None = None, usage: dict | None = None) -> dict:
            c = {"id": ctx["id"], "object": "chat.completion.chunk", "created": ctx["created"], "model": ctx["model"],
                 "system_fingerprint": "uncesorend",
                 "choices": [{"index": 0, "delta": delta, "finish_reason": finish, "logprobs": None}]}
            if usage is not None:
                c["usage"] = usage
            return c

        with self.api.admission(None):
            slot = self._slot_volatil(payload) if volatil else None
            motor = self.api.llm.raw_stream(payload)
            try:
                yield chunk({"role": "assistant", "content": ""})
                buf, captured, capturing = "", "", False
                finish, usage = "stop", None
                for obj in motor:
                    if obj.get("usage"):
                        usage = obj["usage"]
                    choices = obj.get("choices") or []
                    if not choices:
                        continue
                    if choices[0].get("finish_reason"):
                        finish = choices[0]["finish_reason"]
                    delta = (choices[0].get("delta") or {}).get("content") or ""
                    if not delta:
                        continue
                    if not names:
                        yield chunk({"content": delta})
                        continue
                    if capturing:
                        captured += delta
                        continue
                    buf += delta
                    i = buf.find(TOOL_OPEN)
                    if i >= 0:
                        if buf[:i]:
                            yield chunk({"content": buf[:i]})
                        captured, buf, capturing = buf[i:], "", True
                        continue
                    hold = _prefix_hold(buf)
                    emit = buf[:len(buf) - hold] if hold else buf
                    if emit:
                        yield chunk({"content": emit})
                    buf = buf[len(emit):]
            finally:
                motor.close()                          # aborta a geração no motor antes de limpar o slot
                if volatil:
                    self.api.volatil.limpar_slot(slot)

        if capturing:
            got = extract_call(captured, names)
            if got:
                _before, calls = got
                c = calls[0]
                yield chunk({"tool_calls": [{"index": 0, "id": c["id"], "type": "function",
                                             "function": {"name": c["function"]["name"], "arguments": ""}}]})
                yield chunk({"tool_calls": [{"index": 0, "function": {"arguments": c["function"]["arguments"]}}]})
                finish = "tool_calls"
            else:
                buf += captured
        if buf:
            yield chunk({"content": buf})
        yield chunk({}, finish)
        if ctx["include_usage"]:
            c = chunk({}, None, usage or {})
            c["choices"] = []
            yield c


# --------------------------------------------------------------------------- HTTP
def map_error(exc: BaseException, volatil: bool = False) -> OpenAIError:
    """Exceção -> erro no formato OpenAI. No modo volátil a mensagem nunca leva o texto do motor/modelo
    (LLMError carrega até 300 caracteres da resposta do motor) nem o da exceção: só o tipo do problema."""
    from .api_server import BadRequest, Busy
    from .llm import LLMError
    if isinstance(exc, OpenAIError):
        return exc
    if isinstance(exc, Busy):
        return OpenAIError(429, f"servidor ocupado: {exc}", "rate_limit_error", "server_busy")
    if isinstance(exc, BadRequest):
        return OpenAIError(400, str(exc))
    if isinstance(exc, LLMError):
        text = str(exc)
        if exc.status == 400 or "context" in text.lower() and "exceed" in text.lower():
            return OpenAIError(400, "o pedido não coube no contexto do modelo" + ("" if volatil else f": {text}"),
                               "invalid_request_error", "context_length_exceeded")
        return OpenAIError(502, "o modelo falhou" + (" (detalhes omitidos no modo volátil)" if volatil else f": {text}"),
                           "api_error", "engine_error")
    if volatil:
        return OpenAIError(500, f"erro interno ({type(exc).__name__}; detalhes omitidos no modo volátil)", "api_error",
                           "internal_error")
    return OpenAIError(500, f"{type(exc).__name__}: {exc}", "api_error", "internal_error")


def _pump(make: Callable[[], Iterator[dict]]):
    """Roda o gerador numa thread; devolve (fila, evento de parada)."""
    q: queue.Queue = queue.Queue()
    stop = threading.Event()

    def run() -> None:
        gen = None
        try:
            gen = make()
            for item in gen:
                if stop.is_set():
                    break
                q.put(("item", item))
        except BaseException as exc:  # noqa: BLE001
            q.put(("exc", exc))
        finally:
            if gen is not None:
                try:
                    gen.close()
                except Exception:  # noqa: BLE001
                    pass
            q.put(("end", None))

    threading.Thread(target=run, daemon=True, name="openai-req").start()
    return q, stop


def handle_http(handler, compat: OpenAICompat, body: Any) -> None:
    stream = isinstance(body, dict) and bool(body.get("stream"))
    volatil = pedido_volatil(handler.headers)
    extra = {CABECALHO_VOLATIL: "1"} if volatil else {}

    def send_error(err: OpenAIError) -> None:
        handler._send_json(err.body(), err.status, {**extra, **({"Retry-After": "5"} if err.status == 429 else {})})

    if volatil and compat.api.volatil.log_detalhado:
        send_error(OpenAIError(409, "modo volátil recusado: o motor deste PC está com log detalhado (-v ou -lv 4 ou "
                                    "mais em LLAMACPP_EXTRA_ARGS) e gravaria a conversa no llama-server.log",
                               "invalid_request_error", "volatile_unavailable"))
        return
    q, stop = _pump(lambda: (compat.stream(body, volatil) if stream else compat.complete(body, volatil)))

    try:
        first = q.get(timeout=FIRST_WAIT_S)
    except queue.Empty:
        first = None                                   # ainda na fila ou processando o prompt: abre a resposta e pinga
    if first is not None and first[0] == "exc":
        send_error(map_error(first[1], volatil))
        return
    if first is not None and first[0] == "end":
        send_error(OpenAIError(500, "resposta vazia", "api_error"))
        return

    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8" if stream else "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Accel-Buffering", "no")
    handler.send_header("Connection", "close")
    for k, v in extra.items():
        handler.send_header(k, v)                      # X-Volatil: 1 confirma ao cliente que o modo foi aplicado
    handler.end_headers()

    def write(data: bytes) -> bool:
        try:
            handler.wfile.write(data)
            handler.wfile.flush()
            return True
        except OSError:
            stop.set()                                 # cliente caiu: a thread para no próximo trecho e aborta a geração
            return False

    pending = [first] if first is not None else []
    while True:
        if pending:
            kind, val = pending.pop()
        else:
            try:
                kind, val = q.get(timeout=PING_S)
            except queue.Empty:
                if not write(b": ping\n\n" if stream else b" "):
                    return
                continue
        if kind == "end":
            if stream:
                write(b"data: [DONE]\n\n")
            return
        if kind == "exc":
            err = map_error(val, volatil)
            if volatil:
                log.warning("openai (volátil): erro depois de aberta a resposta (%s)", err.code or err.etype)
            else:
                log.warning("openai: erro depois de aberta a resposta: %s", err.message)
            write((f"data: {json.dumps(err.body(), ensure_ascii=False)}\n\n" if stream
                   else json.dumps(err.body(), ensure_ascii=False)).encode("utf-8"))
            if stream:
                write(b"data: [DONE]\n\n")
            return
        data = json.dumps(val, ensure_ascii=False, default=str)
        if not write((f"data: {data}\n\n" if stream else data).encode("utf-8")):
            return
