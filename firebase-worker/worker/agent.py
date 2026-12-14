"""Agente: laço pensar → chamar ferramenta → observar → … → responder (ReAct), em cima da LLM local.

Protocolo com o modelo (independe do template do GGUF, funciona com qualquer modelo instruct):
  - o modelo escreve um raciocínio curto e UM bloco
        <tool_call>{"name": "...", "arguments": {...}}</tool_call>
    a geração para no fechamento do bloco (sequência de parada), o worker executa a ferramenta e devolve
        <tool_result name="..." ok="true|false" ms="123">…saída…</tool_result>
    como mensagem do usuário; o modelo continua.
  - sem bloco de ferramenta = resposta final ao usuário.
Extras: plano no 1º passo, detecção de repetição, erros de formato devolvidos ao modelo, compressão de resultados
antigos quando o contexto cresce, passo de autoverificação no fim, limite de passos com resumo, ferramentas do
CLIENTE (o worker pausa, devolve `needs_tool`, o cliente executa e chama /continue) e memória por chat (RAG).
"""
from __future__ import annotations

import json
import logging
import platform
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterator

from .agent_tools import ToolContext, ToolResult, ToolSpec, builtin_tools, run_tool, truncate
from .backends.base import Task
from .config import Settings
from .llm import LLMClient, LLMError
from .rag import ChatMemory, RagManager

log = logging.getLogger("worker.agent")

TOOL_OPEN, TOOL_CLOSE = "<tool_call>", "</tool_call>"
MAX_CALLS_PER_STEP = 5
HOLDBACK = len(TOOL_OPEN) + 2          # caracteres segurados no streaming para não vazar um "<tool_call>" pela metade
PREVIEW_CHARS = 1500

# ferramenta interna: guardada pelo próprio agente na memória do chat (não roda em agent_tools)
REMEMBER_SPEC = ToolSpec("remember", "Guarda uma anotação durável neste chat (fato, preferência do usuário, caminho importante, "
                                     "decisão) para as próximas tarefas. Use quando descobrir algo que vale lembrar além desta tarefa.",
                         {"type": "object", "properties": {"note": {"type": "string", "description": "anotação curta e objetiva"}},
                          "required": ["note"]}, None, internal=True)

_BARE_JSON = re.compile(r"^\s*(\{.*\})\s*$", re.S)
_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.S)
_BAD_ESCAPE = re.compile(r'\\(?!["\\/bfnrtu])')
_FENCE_LINE = re.compile(r"^\s*```[A-Za-z0-9_-]*\s*$", re.M)


def _loads_lenient(s: str):
    """JSON como os modelos escrevem: aceita quebras de linha reais dentro de strings (strict=False) e conserta
    escapes inválidos (\\' vira ', \\d vira \\\\d, caminho Windows com uma barra só) antes de desistir."""
    dec = json.JSONDecoder(strict=False)
    try:
        return dec.raw_decode(s)[0]
    except ValueError as first:
        fixed = _BAD_ESCAPE.sub(r"\\\\", s.replace("\\'", "'"))
        try:
            return dec.raw_decode(fixed)[0]
        except ValueError:
            raise first


# --------------------------------------------------------------------------- parsing
def parse_tool_calls(text: str) -> tuple[list[dict], list[str]]:
    """Extrai chamadas `<tool_call>{json}</tool_call>` (fechamento opcional, cercas ``` toleradas, JSON bruto aceito).
    Devolve (chamadas válidas, erros de formato)."""
    calls: list[dict] = []
    errors: list[str] = []
    pos = 0
    found = False
    while True:
        i = text.find(TOOL_OPEN, pos)
        if i < 0:
            break
        found = True
        j = text.find(TOOL_CLOSE, i)
        body = text[i + len(TOOL_OPEN): j if j >= 0 else len(text)]
        pos = (j + len(TOOL_CLOSE)) if j >= 0 else len(text)
        call, err = _parse_call(body)
        (calls.append(call) if call else errors.append(err))  # type: ignore[arg-type]
    if not found:
        m = _BARE_JSON.match(text) or _FENCE.match(text)
        if m:
            call, err = _parse_call(m.group(1))
            if call:
                calls.append(call)
    return calls, errors


def _parse_call(body: str) -> tuple[dict | None, str]:
    s = body.strip()
    fm = _FENCE.match(s)
    if fm:
        s = fm.group(1).strip()
    start = s.find("{")
    if start < 0:
        return None, "bloco sem JSON"
    try:
        obj = _loads_lenient(s[start:])
    except ValueError as exc:
        return None, f"JSON inválido ({exc})"
    if not isinstance(obj, dict):
        return None, "o JSON deve ser um objeto"
    name = obj.get("name") or obj.get("tool") or obj.get("function")
    if isinstance(name, dict):                       # formato OpenAI: {"function": {"name":..., "arguments":...}}
        obj = {"name": name.get("name"), "arguments": name.get("arguments")}
        name = obj["name"]
    if not isinstance(name, str) or not name.strip():
        return None, "falta o campo \"name\""
    args = obj.get("arguments", obj.get("parameters", obj.get("args", {})))
    if isinstance(args, str):
        try:
            args = json.loads(args) if args.strip() else {}
        except ValueError:
            return None, "\"arguments\" é uma string que não é JSON válido"
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return None, "\"arguments\" deve ser um objeto"
    return {"name": name.strip(), "arguments": args}, ""


def strip_tool_blocks(text: str) -> str:
    out = re.sub(re.escape(TOOL_OPEN) + r".*?(" + re.escape(TOOL_CLOSE) + r"|$)", "", text, flags=re.S)
    out = _FENCE_LINE.sub("", out)          # cercas ``` soltas que o modelo às vezes põe em volta do bloco
    return out.strip()


# --------------------------------------------------------------------------- prompts
def build_system_prompt(persona: str, tools: list[ToolSpec], workspace: Path, listing: str, extra: str,
                        allow_any_path: bool, max_steps: int = 12) -> str:
    tool_text = "\n".join(t.describe() for t in tools) or "(nenhuma ferramenta disponível: responda só com texto)"
    scope = ("Você pode ler e gravar arquivos em qualquer caminho do PC."
             if allow_any_path else
             "As ferramentas de arquivo só alcançam a pasta de trabalho (use caminhos relativos a ela).")
    return f"""Você é um agente autônomo que executa tarefas para o usuário usando FERRAMENTAS. Você roda no computador \
"{platform.node()}" ({platform.system()} {platform.release()}), data/hora local {datetime.now():%d/%m/%Y %H:%M}.

## Perfil
{persona.strip()}

## Ferramentas
{tool_text}

## Como chamar uma ferramenta
Escreva (se ajudar) um raciocínio curto e então EXATAMENTE um bloco neste formato, e pare:
{TOOL_OPEN}
{{"name": "nome_da_ferramenta", "arguments": {{"parametro": "valor"}}}}
{TOOL_CLOSE}
O resultado chega em seguida dentro de <tool_result>. NUNCA escreva o resultado você mesmo nem finja ter executado algo.
"arguments" é JSON válido: código e textos longos vão em UMA string, com \\n para quebra de linha, \\" para aspas duplas \
e \\\\ para barra invertida; aspas simples não precisam de escape. Não coloque o bloco dentro de cercas ```.

## Regras
1. Tarefa com mais de um passo: comece com um plano curto (1 a 3 linhas) e siga-o, ajustando conforme os resultados.
2. Uma ferramenta por vez. Leia o resultado antes de decidir o próximo passo. Não repita uma chamada idêntica que já falhou: \
analise o erro e tente outra abordagem.
3. Pasta de trabalho: {workspace}. {scope}
   Conteúdo atual: {listing}
4. Seja eficiente: cada passo custa tempo. Não faça chamadas desnecessárias e não peça confirmação para passos óbvios.
5. Quando a tarefa estiver concluída, ou se for impossível continuar sem uma informação do usuário, responda em texto \
normal SEM bloco {TOOL_OPEN}: o que foi feito, os resultados relevantes (números, trechos, caminhos) e o que ficou pendente. \
Essa resposta final é a única coisa que o usuário vê diretamente, então ela deve ser completa.
6. Responda no idioma do usuário.
7. Orçamento: no máximo {max_steps} chamadas de ferramenta nesta tarefa; o worker informa quantas restam a cada passo. \
Se estiver acabando, conclua com o que já tem em vez de começar algo novo.
8. Memória: anotações e ações de tarefas anteriores deste chat aparecem no contexto; use-as. Se existir a ferramenta remember, \
guarde com ela fatos que valem para tarefas futuras (caminhos, preferências do usuário, decisões).{(chr(10) + chr(10) + '## Instruções adicionais' + chr(10) + extra.strip()) if extra.strip() else ''}"""


def format_result(name: str, result: ToolResult, ms: int) -> str:
    return f'<tool_result name="{name}" ok="{str(result.ok).lower()}" ms="{ms}">\n{result.output}\n</tool_result>'


NEXT_HINT = ("Continue a tarefa a partir desses resultados. Se precisar de outra ferramenta, chame-a; se a tarefa "
             "estiver concluída, responda ao usuário em texto normal (sem <tool_call>).")
REPEAT_WARNING = ("\nATENÇÃO: você repetiu exatamente a mesma chamada e obteve o mesmo resultado. Mude a abordagem ou "
                  "conclua com o que já tem.")
VERIFY_PROMPT = ("Revisão final antes de entregar: releia a tarefa original e o que foi feito. A tarefa foi cumprida por "
                 "completo e a resposta está correta e completa? Se fizer sentido, confira o resultado com uma ferramenta "
                 "(ex.: read_file no arquivo gerado) antes de decidir. Se SIM, responda apenas: OK. Se faltou algo, continue "
                 "(chame a ferramenta necessária ou escreva a resposta corrigida).")
FAIL_HINT = ("\nAo menos uma ferramenta FALHOU (ok=\"false\"): leia a mensagem de erro, corrija os argumentos ou mude a "
             "abordagem; não repita a mesma chamada.")
TRUNCATED_HINT = (" Sua resposta anterior foi CORTADA pelo limite de tokens: seja mais conciso ou divida o conteúdo em partes "
                  "menores (ex.: write_file em pedaços com append=true).")
MAX_STEPS_PROMPT = ("Limite de passos atingido. NÃO chame mais ferramentas. Resuma para o usuário, em texto normal: o que foi "
                    "feito, o que foi descoberto e o que ficou pendente (e como ele pode concluir).")


def format_error_prompt(errors: list[str], tool_names: list[str]) -> str:
    return (f"Não consegui interpretar sua chamada de ferramenta: {'; '.join(errors)}. Envie novamente UM bloco "
            f"{TOOL_OPEN}{{\"name\": \"...\", \"arguments\": {{...}}}}{TOOL_CLOSE} com JSON válido. Dentro das strings use "
            "\\n para quebra de linha, \\\" para aspas duplas e \\\\ para barra invertida; aspas simples não se escapam "
            f"(nunca \\'). Ferramentas: {', '.join(tool_names)}. Ou, se a tarefa já estiver concluída, responda em texto normal.")


def _action_label(name: str, args: dict) -> str:
    """Rótulo curto 'ferramenta(alvo)' para a memória do chat e para o cliente."""
    if isinstance(args, dict):
        for key in ("path", "command", "url", "query", "pattern", "note", "code"):
            v = args.get(key)
            if isinstance(v, str) and v.strip():
                v = " ".join(v.split())
                return f"{name}({v if len(v) <= 60 else v[:57] + '…'})"
    return name


# --------------------------------------------------------------------------- estado de uma execução
@dataclass
class AgentOptions:
    max_steps: int = 12
    temperature: float | None = None
    max_tokens: int | None = None
    verify: bool = True
    allowed_tools: list[str] | None = None            # subconjunto das ferramentas do worker (None = todas ativas)
    client_tools: dict[str, ToolSpec] = field(default_factory=dict)
    system_prompt: str | None = None
    workspace: str | None = None                      # subpasta da pasta de trabalho (opcional)


@dataclass
class AgentRun:
    run_id: str
    request_id: str
    codigo_chat: int
    task: str
    options: AgentOptions
    messages: list[dict]
    mem: ChatMemory
    ctx: ToolContext
    tools: dict[str, ToolSpec]
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    step: int = 0
    status: str = "running"                           # running | needs_tool | completed | max_steps | error
    final: str = ""
    candidate: str = ""
    verifying: bool = False
    verified: bool = False
    summarizing: bool = False
    format_errors: int = 0
    pending: dict | None = None                       # chamada de ferramenta do cliente aguardando resultado
    partial_results: list[str] = field(default_factory=list)
    trace: list[dict] = field(default_factory=list)
    tools_used: list[str] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)   # "ferramenta(alvo)" por chamada; vai para a memória do chat
    step_failed: bool = False
    warnings: list[str] = field(default_factory=list)
    last_call_key: str = ""
    last_output: str = ""
    llm_ms: float = 0.0
    tools_ms: float = 0.0
    queued_ms: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock)

    def summary(self, worker_id: int, model: str) -> dict:
        return {"request_id": self.request_id, "run_id": self.run_id, "codigo_chat": self.codigo_chat, "worker_id": worker_id,
                "status": self.status, "resposta": self.final, "model": model, "steps": self.trace,
                "pending_tool_call": self.pending, "tools_used": self.tools_used, "warnings": self.warnings,
                "timings": {"queued_ms": round(self.queued_ms), "llm_ms": round(self.llm_ms), "tools_ms": round(self.tools_ms),
                            "total_ms": round((time.time() - self.created_at) * 1000)},
                "memory": {"turns": len(self.mem.turns), "has_summary": bool(self.mem.summary)}}


class AgentRunner:
    def __init__(self, settings: Settings, llm: LLMClient, rag: RagManager, worker_id: int,
                 tools: dict[str, ToolSpec] | None = None):
        self.s, self.llm, self.rag, self.worker_id = settings, llm, rag, worker_id
        enabled = [t.strip() for t in str(settings.agent_tools).split(",") if t.strip()]
        all_tools = tools if tools is not None else builtin_tools()
        self.tools = {n: t for n, t in all_tools.items() if not enabled or n in enabled}
        if (not enabled or "remember" in enabled) and "remember" not in self.tools:
            self.tools["remember"] = REMEMBER_SPEC
        self.blocked_patterns: tuple = ()
        pats = []
        for pat in str(settings.agent_blocked_commands or "").split(";"):
            pat = pat.strip()
            if not pat:
                continue
            try:
                pats.append(re.compile(pat, re.I))
            except re.error as exc:
                log.warning("AGENT_BLOCKED_COMMANDS: regex inválida ignorada %r (%s)", pat, exc)
        self.blocked_patterns = tuple(pats)
        self.workspace = Path(settings.agent_workspace)
        self.runs: dict[str, AgentRun] = {}
        self._runs_lock = threading.Lock()

    # ---- ciclo de vida das execuções
    def start(self, codigo_chat: int, task: str, request_id: str, options: AgentOptions) -> AgentRun:
        self.purge()
        ws = self.workspace
        if options.workspace:
            sub = re.sub(r"[^A-Za-z0-9_.-]+", "_", options.workspace).strip("._") or "default"
            ws = ws / sub
        ws.mkdir(parents=True, exist_ok=True)
        ctx = ToolContext(workspace=ws, allow_any_path=self.s.agent_allow_any_path, timeout_s=self.s.agent_tool_timeout_s,
                          output_chars=self.s.agent_tool_output_chars,
                          http_allowed_hosts=tuple(h.strip().lower() for h in str(self.s.agent_http_allowed_hosts).split(",") if h.strip()),
                          blocked_patterns=self.blocked_patterns)
        tools = dict(self.tools)
        if options.allowed_tools is not None:
            tools = {n: t for n, t in tools.items() if n in options.allowed_tools}
        tools.update(options.client_tools)
        mem = self.rag.load(codigo_chat)
        messages = self.rag.build_messages(mem, task)
        persona = options.system_prompt if options.system_prompt is not None else self.s.system_prompt
        messages[0] = {"role": "system", "content": build_system_prompt(persona, list(tools.values()), ws, self._listing(ws),
                                                                         self.s.agent_extra_prompt, ctx.allow_any_path,
                                                                         options.max_steps)}
        run = AgentRun(run_id=secrets.token_hex(8), request_id=request_id, codigo_chat=codigo_chat, task=task,
                       options=options, messages=messages, mem=mem, ctx=ctx, tools=tools)
        with self._runs_lock:
            self.runs[run.run_id] = run
        return run

    def get(self, run_id: str) -> AgentRun | None:
        with self._runs_lock:
            return self.runs.get(run_id)

    def purge(self) -> None:
        cutoff = time.time() - self.s.agent_run_ttl_s
        with self._runs_lock:
            for k in [k for k, r in self.runs.items() if r.updated_at < cutoff]:
                del self.runs[k]

    def resume(self, run: AgentRun, result: ToolResult) -> None:
        """O cliente executou a ferramenta pendente e devolveu o resultado."""
        if not run.pending:
            raise ValueError("esta execução não está aguardando resultado de ferramenta")
        name = run.pending["name"]
        ms = int((time.time() - run.pending.get("since", time.time())) * 1000)
        run.trace.append({"step": run.step, "tool": name, "arguments": run.pending["arguments"], "client": True,
                          "ok": result.ok, "output": truncate(result.output, PREVIEW_CHARS), "duration_ms": ms})
        run.partial_results.append(format_result(name, result, ms))
        run.pending = None
        run.status = "running"
        self._finish_step(run)

    # ---- laço principal (gerador de eventos; serve ao modo síncrono e ao SSE)
    def events(self, run: AgentRun) -> Iterator[tuple[str, dict]]:
        with run.lock:
            run.updated_at = time.time()
            yield "start", {"run_id": run.run_id, "request_id": run.request_id, "codigo_chat": run.codigo_chat,
                            "worker_id": self.worker_id, "step": run.step, "max_steps": run.options.max_steps,
                            "tools": sorted(run.tools), "workspace": str(run.ctx.workspace), "queued_ms": round(run.queued_ms)}
            try:
                yield from self._loop(run)
            except LLMError as exc:
                run.status = "error"
                run.warnings.append(f"LLM: {exc}")
                log.error("agente run %s (chat %s): LLM falhou: %s", run.run_id, run.codigo_chat, exc)
                yield "error", {"error": "llm", "detail": str(exc), "retryable": exc.retryable, "run_id": run.run_id}
            except Exception as exc:  # noqa: BLE001
                run.status = "error"
                run.warnings.append(f"{type(exc).__name__}: {exc}")
                log.exception("agente run %s: erro interno", run.run_id)
                yield "error", {"error": "internal", "detail": f"{type(exc).__name__}: {exc}", "run_id": run.run_id}
            finally:
                run.updated_at = time.time()

    def _loop(self, run: AgentRun) -> Iterator[tuple[str, dict]]:
        opts = run.options
        tool_names = sorted(run.tools)
        while True:
            if run.step >= opts.max_steps and not run.summarizing:
                run.summarizing = True
                run.messages.append({"role": "user", "content": MAX_STEPS_PROMPT})
                yield "max_steps", {"step": run.step}
            run.step += 1
            yield "step", {"step": run.step}
            text = yield from self._generate(run)
            calls, errors = parse_tool_calls(text)
            cut = getattr(self.llm, "last_finish_reason", None) == "length"

            if run.summarizing:
                run.final = strip_tool_blocks(text) or "(o modelo não produziu um resumo)"
                run.status = "max_steps"
                run.trace.append({"step": run.step, "text": truncate(run.final, 4000), "final": True})
                break

            if run.verifying:
                run.verifying = False
                if not calls and re.match(r"^\W*ok\b", text.strip(), re.I):
                    run.final, run.status = run.candidate, "completed"
                    run.trace.append({"step": run.step, "text": "OK", "verify": "confirmado"})
                    yield "verify", {"step": run.step, "result": "confirmado"}
                    break
                yield "verify", {"step": run.step, "result": "corrigindo" if calls else "resposta revisada"}

            if not calls:
                if errors:
                    run.format_errors += 1
                    run.trace.append({"step": run.step, "text": truncate(text, 2000), "format_error": errors})
                    if run.format_errors >= 3:
                        run.final = strip_tool_blocks(text) or ("Não consegui executar a tarefa: o modelo não conseguiu "
                                                                "formatar a chamada de ferramenta. Tente reformular o pedido.")
                        run.status = "completed"
                        run.warnings.append("o modelo não seguiu o formato de ferramenta 3 vezes seguidas; entreguei o texto como resposta")
                        break
                    run.messages += [{"role": "assistant", "content": text},
                                     {"role": "user", "content": format_error_prompt(errors, tool_names) + (TRUNCATED_HINT if cut else "")}]
                    yield "format_error", {"step": run.step, "errors": errors}
                    continue
                if opts.verify and run.tools_used and not run.verified:
                    run.verified, run.verifying, run.candidate = True, True, text
                    run.trace.append({"step": run.step, "text": truncate(text, 4000), "candidate": True})
                    run.messages += [{"role": "assistant", "content": text}, {"role": "user", "content": VERIFY_PROMPT}]
                    continue
                if cut:
                    run.warnings.append("resposta final cortada pelo limite de tokens (aumente max_tokens / AGENT_MAX_TOKENS)")
                run.final, run.status = text.strip(), "completed"
                run.trace.append({"step": run.step, "text": truncate(run.final, 4000), "final": True})
                break

            run.format_errors = 0
            thought = strip_tool_blocks(text.split(TOOL_OPEN, 1)[0]) if TOOL_OPEN in text else ""
            run.messages.append({"role": "assistant", "content": text if text.rstrip().endswith(TOOL_CLOSE) else text.rstrip() + "\n" + TOOL_CLOSE})
            for call in calls[:MAX_CALLS_PER_STEP]:
                name, args = call["name"], call["arguments"]
                spec = run.tools.get(name)
                if spec is not None and spec.client:
                    run.pending = {"run_id": run.run_id, "step": run.step, "name": name, "arguments": args, "since": time.time(),
                                   "continue_url": f"/v1/agent/{run.run_id}/continue"}
                    run.status = "needs_tool"
                    yield "tool_call", {"step": run.step, "name": name, "arguments": args, "client": True, "thought": thought}
                    yield "needs_tool", dict(run.pending, worker_id=self.worker_id)
                    return
                yield "tool_call", {"step": run.step, "name": name, "arguments": args, "client": False, "thought": thought}
                t0 = time.perf_counter()
                if spec is None:
                    result = ToolResult(False, f"ferramenta desconhecida ou não permitida: '{name}'. Disponíveis: {', '.join(tool_names)}")
                elif spec.internal:
                    result = self._internal_tool(run, name, args)
                else:
                    result = run_tool(spec, args, run.ctx)
                if spec is not None:
                    run.actions.append(_action_label(name, args))
                if not result.ok:
                    run.step_failed = True
                ms = int((time.perf_counter() - t0) * 1000)
                run.tools_ms += ms
                if spec is not None and name not in run.tools_used:
                    run.tools_used.append(name)
                key = name + json.dumps(args, sort_keys=True, ensure_ascii=False)
                repeated = key == run.last_call_key and result.output == run.last_output
                run.last_call_key, run.last_output = key, result.output
                run.trace.append({"step": run.step, "thought": thought, "tool": name, "arguments": args, "ok": result.ok,
                                  "output": truncate(result.output, PREVIEW_CHARS), "duration_ms": ms, "client": False})
                run.partial_results.append(format_result(name, result, ms) + (REPEAT_WARNING if repeated else ""))
                log.info("agente run %s passo %d: %s ok=%s em %d ms", run.run_id, run.step, name, result.ok, ms)
                yield "tool_result", {"step": run.step, "name": name, "ok": result.ok, "duration_ms": ms,
                                      "output": truncate(result.output, PREVIEW_CHARS), "repeated": repeated}
            self._finish_step(run)

        self._record_memory(run)
        yield "done", run.summary(self.worker_id, self.s.engine_model)

    # ---- apoio
    def _generate(self, run: AgentRun) -> Iterator[tuple[str, dict]]:
        """Gera um passo em streaming; emite eventos ("text") sem vazar o bloco de ferramenta; devolve o texto completo."""
        opts = run.options
        t0 = time.perf_counter()
        buf, sent, tool_seen = "", 0, False
        for delta in self.llm.chat_stream(run.messages, max_tokens=opts.max_tokens or self.s.agent_max_tokens,
                                          temperature=self.s.agent_temperature if opts.temperature is None else opts.temperature,
                                          stop=[TOOL_CLOSE]):
            buf += delta
            if tool_seen:
                continue
            idx = buf.find(TOOL_OPEN)
            if idx >= 0:
                tool_seen = True
                if idx > sent:
                    yield "text", {"step": run.step, "content": buf[sent:idx]}
                    sent = idx
                continue
            limit = len(buf) - HOLDBACK
            if limit > sent:
                yield "text", {"step": run.step, "content": buf[sent:limit]}
                sent = limit
        if not tool_seen and len(buf) > sent:
            yield "text", {"step": run.step, "content": buf[sent:]}
        run.llm_ms += (time.perf_counter() - t0) * 1000
        run.updated_at = time.time()
        return buf

    def _finish_step(self, run: AgentRun) -> None:
        remaining = max(0, run.options.max_steps - run.step)
        feedback = "\n".join(run.partial_results) + "\n\n" + NEXT_HINT + f" Passos restantes: {remaining}."
        if run.step_failed:
            feedback += FAIL_HINT
        run.partial_results = []
        run.step_failed = False
        run.messages.append({"role": "user", "content": feedback})
        self._compress(run)

    def _internal_tool(self, run: AgentRun, name: str, args: dict) -> ToolResult:
        if name == "remember":
            note = args.get("note") if isinstance(args, dict) else None
            if not isinstance(note, str) or not note.strip():
                return ToolResult(False, "informe 'note' (texto curto e objetivo do que deve ser lembrado)")
            added = run.mem.add_note(note)
            try:
                self.rag.save(run.mem)
            except Exception as exc:  # noqa: BLE001
                return ToolResult(False, f"não consegui gravar a anotação: {exc}")
            return ToolResult(True, f"anotação {'guardada' if added else 'já existia'} ({len(run.mem.notes)} no total); "
                                    "ela aparecerá nas próximas tarefas deste chat.")
        return ToolResult(False, f"ferramenta interna desconhecida: {name}")

    def _compress(self, run: AgentRun) -> None:
        """Contexto crescendo demais: encurta os resultados de ferramenta mais antigos (mantém o começo de cada um)."""
        limit = self.s.agent_context_chars
        total = sum(len(m["content"]) for m in run.messages)
        for i, m in enumerate(run.messages):
            if total <= limit:
                break
            if i < 2 or m["role"] != "user" or "<tool_result" not in m["content"] or len(m["content"]) <= 700:
                continue
            short = m["content"][:500] + "\n[... resultado antigo encurtado para liberar contexto ...]\n</tool_result>"
            total -= len(m["content"]) - len(short)
            m["content"] = short
        if total > limit:
            run.warnings.append("contexto longo: resultados antigos foram encurtados")

    def _record_memory(self, run: AgentRun) -> None:
        if len(run.final.strip()) < 3:
            return
        task = Task(id=run.request_id, codigo_chat=run.codigo_chat, prompt=run.task, status="agent",
                    id_worker=self.worker_id, rag_storage_link="")
        meta = {"kind": "agent", "status": run.status, "steps": run.step, "actions": run.actions[:25]}
        try:
            self.rag.record(run.mem, task, run.task, run.final, meta=meta)
            self.rag.save(run.mem)
        except Exception as exc:  # noqa: BLE001
            run.warnings.append(f"memória não gravada: {exc}")
            log.warning("agente run %s: memória não gravada: %s", run.run_id, exc)

    @staticmethod
    def _listing(ws: Path) -> str:
        try:
            names = [(e.name + "/") if e.is_dir() else e.name for e in sorted(ws.iterdir(), key=lambda e: e.name.lower())
                     if e.name != ".agent_tmp"][:30]
        except OSError:
            return "(não foi possível listar)"
        return (", ".join(names) + (" …" if len(names) == 30 else "")) if names else "(vazia)"

    def public_tools(self) -> list[dict]:
        return [t.public() for t in self.tools.values()]
