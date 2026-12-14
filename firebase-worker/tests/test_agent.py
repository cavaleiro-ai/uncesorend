"""Testes do agente: parser do protocolo, laço com ferramentas (LLM roteirizada), ferramentas reais na pasta de
trabalho (arquivos, python, shell, HTTP contra um servidor local), ferramentas do cliente e a API HTTP."""
from __future__ import annotations

import http.server
import json
import sys
import threading
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from worker.agent import TOOL_CLOSE, TOOL_OPEN, AgentOptions, AgentRunner, parse_tool_calls, strip_tool_blocks  # noqa: E402
from worker.agent_tools import ToolContext, builtin_tools, html_to_text, parse_ddg_html, run_tool  # noqa: E402
from worker.api_server import ApiService, serve  # noqa: E402
from worker.backends.disk_storage import DiskStorage  # noqa: E402
from worker.config import Settings  # noqa: E402
from worker.engine_boot import find_free_port  # noqa: E402
from worker.rag import RagManager  # noqa: E402

WID = 111111111111111111


def call(name: str, **args) -> str:
    return f"{TOOL_OPEN}{json.dumps({'name': name, 'arguments': args}, ensure_ascii=False)}{TOOL_CLOSE}"


class ScriptedLLM:
    """Devolve respostas pré-definidas em ordem (ou funções das mensagens); registra tudo o que recebeu."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls: list[list[dict]] = []
        self.kwargs: list[dict] = []

    def _next(self, messages, **kw) -> str:
        self.calls.append([dict(m) for m in messages])
        self.kwargs.append(kw)
        if not self.replies:
            return "Fim."
        r = self.replies.pop(0)
        return r(messages) if callable(r) else r

    def chat(self, messages, max_tokens=None, temperature=None, stop=None):
        return self._next(messages, max_tokens=max_tokens, temperature=temperature, stop=stop)

    def chat_stream(self, messages, max_tokens=None, temperature=None, stop=None):
        text = self._next(messages, max_tokens=max_tokens, temperature=temperature, stop=stop)
        for i in range(0, len(text), 5):
            yield text[i:i + 5]

    def health(self):
        return True

    def close(self):
        pass


def make_settings(tmp_path, **over) -> Settings:
    s = Settings()
    s.backend, s.api_key = "api", "segredo"
    s.local_data_dir, s.agent_workspace = str(tmp_path / "data"), str(tmp_path / "ws")
    s.recent_turns, s.retrieve_top_k, s.summary_trigger_turns = 3, 2, 2
    s.agent_tool_timeout_s = 30
    for k, v in over.items():
        setattr(s, k, v)
    return s


def make_runner(tmp_path, llm, **over):
    s = make_settings(tmp_path, **over)
    rag = RagManager(DiskStorage(Path(s.local_data_dir) / "storage"), s, llm)  # type: ignore[arg-type]
    return AgentRunner(s, llm, rag, WID), s


def drain(runner, run):
    return list(runner.events(run))


# ------------------------------------------------------------------ parser
def test_parse_tool_calls_variants():
    c, e = parse_tool_calls('Vou listar.\n<tool_call>\n{"name": "list_dir", "arguments": {"path": "."}}\n</tool_call>')
    assert c == [{"name": "list_dir", "arguments": {"path": "."}}] and e == []
    c, e = parse_tool_calls('<tool_call>{"name": "shell", "arguments": {"command": "dir"}}')          # sem fechamento (stop)
    assert c[0] == {"name": "shell", "arguments": {"command": "dir"}} and e == []
    c, e = parse_tool_calls('<tool_call>```json\n{"name":"x","arguments":"{\\"a\\": 1}"}\n```</tool_call>')  # cerca + args string
    assert c == [{"name": "x", "arguments": {"a": 1}}]
    c, e = parse_tool_calls('{"name": "python", "arguments": {"code": "print(1)"}}')                 # JSON bruto
    assert c[0]["name"] == "python"
    c, e = parse_tool_calls('<tool_call>{"function": {"name": "f", "arguments": {}}}</tool_call>')    # formato OpenAI
    assert c == [{"name": "f", "arguments": {}}]
    c, e = parse_tool_calls('<tool_call>{"name": "x", "arguments": {oops}}</tool_call>')
    assert c == [] and len(e) == 1 and "JSON inválido" in e[0]
    c, e = parse_tool_calls('<tool_call>{"arguments": {}}</tool_call>')
    assert c == [] and "name" in e[0]
    c, e = parse_tool_calls("Resposta final sem ferramenta.")
    assert c == [] and e == []
    c, e = parse_tool_calls(call("a", x=1) + "\n" + call("b", y=2))
    assert [x["name"] for x in c] == ["a", "b"]
    assert strip_tool_blocks("texto " + call("a")) == "texto"
    assert strip_tool_blocks("fim <tool_call>{\"name\": \"a\"") == "fim"


def test_parse_tool_calls_lenient_json_like_models_write():
    bs = chr(92)
    # \' (inválido em JSON), \n (válido) e \d (inválido): como o Dolphin escreveu código Python no teste real
    raw = ('<tool_call>{"name": "python", "arguments": {"code": "print(' + bs + "'oi" + bs + "')" + bs + 'nx = '
           + bs + 'd+"}}</tool_call>')
    c, e = parse_tool_calls(raw)
    assert e == [] and c[0]["name"] == "python"
    assert c[0]["arguments"]["code"] == "print('oi')\nx = " + bs + "d+"
    # quebra de linha REAL dentro da string JSON
    c, e = parse_tool_calls('<tool_call>{"name": "write_file", "arguments": {"path": "a.txt", "content": "linha1\nlinha2"}}</tool_call>')
    assert e == [] and c[0]["arguments"]["content"] == "linha1\nlinha2"
    # caminho Windows com barra simples
    c, e = parse_tool_calls('<tool_call>{"name": "read_file", "arguments": {"path": "C:' + bs + 'Users' + bs + 'x.txt"}}</tool_call>')
    assert e == [] and c[0]["arguments"]["path"] == "C:" + bs + "Users" + bs + "x.txt"
    # bloco dentro de cercas ``` e cercas soltas no texto
    c, e = parse_tool_calls("```\n" + call("list_dir") + "\n```")
    assert c == [{"name": "list_dir", "arguments": {}}]
    assert strip_tool_blocks("```\n" + call("a") + "\n```") == ""
    assert strip_tool_blocks("```json\ntexto\n```") == "texto"
    # JSON realmente quebrado continua sendo erro
    c, e = parse_tool_calls('<tool_call>{"name": "x", "arguments": {"a": }}</tool_call>')
    assert c == [] and len(e) == 1


# ------------------------------------------------------------------ laço do agente
def test_agent_uses_tool_then_answers_and_records_memory(tmp_path):
    llm = ScriptedLLM("Plano: gravar o arquivo.\n" + call("write_file", path="a.txt", content="olá"),
                      "Arquivo a.txt criado com 'olá'.", "OK")
    runner, s = make_runner(tmp_path, llm)
    run = runner.start(1001, "crie a.txt com olá", "r1", AgentOptions(max_steps=5))
    ev = drain(runner, run)
    kinds = [k for k, _ in ev]
    assert kinds[0] == "start" and kinds[-1] == "done"
    assert kinds.count("tool_call") == 1 and kinds.count("tool_result") == 1 and "verify" in kinds
    assert (Path(s.agent_workspace) / "a.txt").read_text(encoding="utf-8") == "olá"
    assert run.status == "completed" and run.final == "Arquivo a.txt criado com 'olá'." and run.tools_used == ["write_file"]
    fb = llm.calls[1][-1]["content"]
    assert '<tool_result name="write_file" ok="true"' in fb and "gravados" in fb and "Continue a tarefa" in fb
    assert "Revisão final" in llm.calls[2][-1]["content"]
    texts = "".join(p["content"] for k, p in ev if k == "text" and p["step"] == 1)
    assert "Plano: gravar o arquivo." in texts and TOOL_OPEN not in texts
    tc = next(p for k, p in ev if k == "tool_call")
    assert tc["thought"].startswith("Plano") and tc["client"] is False and tc["arguments"]["path"] == "a.txt"
    sysmsg = llm.calls[0][0]["content"]
    assert "write_file" in sysmsg and str(Path(s.agent_workspace)) in sysmsg and "## Perfil" in sysmsg and "Conteúdo atual: (vazia)" in sysmsg
    assert llm.kwargs[0]["stop"] == [TOOL_CLOSE] and llm.kwargs[0]["temperature"] == s.agent_temperature
    mem = json.loads((Path(s.local_data_dir) / "storage" / "rag" / "1001.json").read_text(encoding="utf-8"))
    assert mem["turns"][0]["prompt"] == "crie a.txt com olá" and mem["turns"][0]["resposta"].startswith("Arquivo a.txt")
    done = ev[-1][1]
    assert done["status"] == "completed" and done["steps"][0]["tool"] == "write_file" and done["steps"][0]["ok"] is True
    assert done["memory"]["turns"] == 1 and done["tools_used"] == ["write_file"] and done["timings"]["tools_ms"] >= 0


def test_verify_can_correct_and_runs_once(tmp_path):
    llm = ScriptedLLM(call("write_file", path="b.txt", content="1"), "Pronto.",
                      call("write_file", path="b.txt", content="2"), "Agora sim: b.txt contém 2.")
    runner, s = make_runner(tmp_path, llm)
    run = runner.start(1, "grave 2 em b.txt", "r", AgentOptions(max_steps=6))
    ev = drain(runner, run)
    assert run.final == "Agora sim: b.txt contém 2." and (Path(s.agent_workspace) / "b.txt").read_text() == "2"
    assert [p["result"] for k, p in ev if k == "verify"] == ["corrigindo"]
    assert len(llm.calls) == 4 and run.status == "completed"


def test_no_verify_without_tools_or_when_disabled(tmp_path):
    llm = ScriptedLLM("Olá! Como posso ajudar?")
    runner, s = make_runner(tmp_path, llm)
    run = runner.start(2, "oi", "r", AgentOptions())
    ev = drain(runner, run)
    assert run.final == "Olá! Como posso ajudar?" and len(llm.calls) == 1 and "verify" not in [k for k, _ in ev]
    llm2 = ScriptedLLM(call("list_dir"), "Listado.")
    runner2, _ = make_runner(tmp_path, llm2)
    run2 = runner2.start(3, "liste", "r", AgentOptions(verify=False))
    drain(runner2, run2)
    assert run2.final == "Listado." and len(llm2.calls) == 2


def test_unknown_tool_format_errors_and_repetition(tmp_path):
    llm = ScriptedLLM(call("teleport", x=1), '<tool_call>{"name": "list_dir", "arguments": {oops}}</tool_call>',
                      call("list_dir"), call("list_dir"), "Listei.", "OK")
    runner, s = make_runner(tmp_path, llm)
    run = runner.start(4, "liste a pasta", "r", AgentOptions(max_steps=8))
    ev = drain(runner, run)
    assert "ferramenta desconhecida" in llm.calls[1][-1]["content"]
    assert "Não consegui interpretar" in llm.calls[2][-1]["content"]
    assert "ATENÇÃO: você repetiu" in llm.calls[4][-1]["content"]
    assert any(p.get("repeated") for k, p in ev if k == "tool_result")
    assert run.status == "completed" and run.final == "Listei." and run.tools_used == ["list_dir"]
    assert any(t.get("format_error") for t in run.trace)

    llm2 = ScriptedLLM(*(["<tool_call>{bad}</tool_call> texto"] * 3))
    runner2, _ = make_runner(tmp_path, llm2)
    run2 = runner2.start(5, "x", "r", AgentOptions())
    drain(runner2, run2)
    assert run2.status == "completed" and run2.final == "texto" and run2.warnings and len(llm2.calls) == 3


def test_max_steps_asks_for_summary(tmp_path):
    llm = ScriptedLLM(call("list_dir"), call("list_dir", pattern="*.txt"), "Resumo: listei duas vezes; falta X.")
    runner, s = make_runner(tmp_path, llm)
    run = runner.start(6, "faça algo longo", "r", AgentOptions(max_steps=2, verify=False))
    ev = drain(runner, run)
    assert run.status == "max_steps" and run.final.startswith("Resumo") and "max_steps" in [k for k, _ in ev]
    assert "Limite de passos" in llm.calls[2][-1]["content"] and len(llm.calls) == 3


def test_context_compression_and_workspace_subfolder(tmp_path):
    big = "x" * 3000
    llm = ScriptedLLM(call("write_file", path="big.txt", content=big), call("read_file", path="big.txt"),
                      call("read_file", path="big.txt"), "fim")
    runner, s = make_runner(tmp_path, llm, agent_context_chars=4000, agent_tool_output_chars=5000)
    run = runner.start(7, "leia", "r", AgentOptions(verify=False, workspace="cliente A!"))
    drain(runner, run)
    assert run.ctx.workspace.name == "cliente_A" and (run.ctx.workspace / "big.txt").exists()
    assert any("encurtado" in m["content"] for m in run.messages[:-1])
    assert run.messages[-1]["content"].count("x" * 100) >= 1          # o resultado mais recente fica inteiro
    assert run.status == "completed"


def test_agent_tools_filter_and_allowed_tools(tmp_path):
    llm = ScriptedLLM(call("shell", command="dir"), "Não pude.")
    runner, s = make_runner(tmp_path, llm, agent_tools="read_file,list_dir")
    assert sorted(runner.tools) == ["list_dir", "read_file"]
    run = runner.start(8, "x", "r", AgentOptions(verify=False))
    drain(runner, run)
    assert run.trace[0]["ok"] is False and "não permitida" in run.trace[0]["output"] and run.tools_used == []
    llm.replies = [call("read_file", path="nada.txt"), "ok"]
    run2 = runner.start(9, "x", "r", AgentOptions(verify=False, allowed_tools=["list_dir"]))
    drain(runner, run2)
    assert run2.trace[0]["ok"] is False and "Disponíveis: list_dir" in run2.trace[0]["output"]


# ------------------------------------------------------------------ ferramentas reais
def test_file_python_and_shell_tools(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    ctx = ToolContext(workspace=ws, timeout_s=30, output_chars=2000)
    tools = builtin_tools()
    r = run_tool(tools["write_file"], {"path": "sub/x.txt", "content": "abc"}, ctx)
    assert r.ok and (ws / "sub" / "x.txt").read_text(encoding="utf-8") == "abc"
    r = run_tool(tools["write_file"], {"path": "sub/x.txt", "content": "def", "append": True}, ctx)
    assert r.ok and (ws / "sub" / "x.txt").read_text(encoding="utf-8") == "abcdef"
    r = run_tool(tools["read_file"], {"path": "sub/x.txt"}, ctx)
    assert r.ok and "abcdef" in r.output and "6 caracteres" in r.output
    r = run_tool(tools["read_file"], {"path": "sub/x.txt", "offset": 3, "max_chars": 2}, ctx)
    assert r.output.endswith("de")
    r = run_tool(tools["list_dir"], {"path": ".", "recursive": True}, ctx)
    assert r.ok and "x.txt" in r.output and "[DIR]" in r.output
    r = run_tool(tools["read_file"], {"path": "../fora.txt"}, ctx)
    assert not r.ok and "fora da pasta de trabalho" in r.output
    (tmp_path / "fora.txt").write_text("x", encoding="utf-8")
    assert not run_tool(tools["read_file"], {"path": str(tmp_path / "fora.txt")}, ctx).ok
    assert run_tool(tools["read_file"], {"path": str(tmp_path / "fora.txt")}, ToolContext(workspace=ws, allow_any_path=True)).ok
    r = run_tool(tools["read_file"], {"path": "nao_existe.txt"}, ctx)
    assert not r.ok and "não existe" in r.output
    assert not run_tool(tools["write_file"], {"path": "y.txt"}, ctx).ok                     # sem content

    r = run_tool(tools["python"], {"code": "import os\nprint('cwd ok', os.path.basename(os.getcwd()))\nprint(2**10)"}, ctx)
    assert r.ok and "1024" in r.output and "cwd ok ws" in r.output
    r = run_tool(tools["python"], {"code": "raise SystemExit(3)"}, ctx)
    assert not r.ok and "exit code 3" in r.output
    r = run_tool(tools["python"], {"code": "import time; time.sleep(5)", "timeout_s": 1}, ctx)
    assert not r.ok and "tempo esgotado" in r.output
    assert not list((ws / ".agent_tmp").glob("*.py"))

    r = run_tool(tools["shell"], {"command": "echo ola_shell"}, ctx)
    assert r.ok and "ola_shell" in r.output and "exit code 0" in r.output
    r = run_tool(tools["shell"], {"command": ""}, ctx)
    assert not r.ok and "erro de uso" in r.output
    assert not run_tool(tools["shell"], "não é dict", ctx).ok

    run_tool(tools["write_file"], {"path": "big.txt", "content": "y" * 5000}, ctx)
    r = run_tool(tools["read_file"], {"path": "big.txt", "max_chars": 100}, ctx)
    assert r.ok and len(r.output) < 400


class _LocalHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body: bytes, ctype: str, code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api"):
            self._send(json.dumps({"ok": True, "path": self.path}).encode(), "application/json")
        elif self.path.startswith("/page"):
            self._send(b"<html><head><title>Minha Pagina</title><style>x{}</style></head><body><h1>Ol&aacute;</h1>"
                       b"<p>Texto <b>importante</b>.</p><script>var a=1;</script></body></html>", "text/html; charset=utf-8")
        else:
            self._send(b"texto puro", "text/plain")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(n) or b"null")
        self._send(json.dumps({"echo": data}).encode(), "application/json", 201)


@pytest.fixture
def local_http():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", find_free_port(19100)), _LocalHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def test_http_tools_against_local_server(tmp_path, local_http):
    ctx = ToolContext(workspace=tmp_path, timeout_s=10, output_chars=4000)
    tools = builtin_tools()
    r = run_tool(tools["http_request"], {"url": f"{local_http}/api/x"}, ctx)
    assert r.ok and "HTTP 200" in r.output and '"ok": true' in r.output
    r = run_tool(tools["http_request"], {"url": f"{local_http}/api", "method": "POST", "json": {"a": 1}}, ctx)
    assert r.ok and "HTTP 201" in r.output and '"a": 1' in r.output
    r = run_tool(tools["fetch_page"], {"url": f"{local_http}/page"}, ctx)
    assert r.ok and "# Minha Pagina" in r.output and "Olá" in r.output and "Texto importante" in r.output and "var a=1" not in r.output
    r = run_tool(tools["fetch_page"], {"url": f"{local_http}/texto"}, ctx)
    assert r.ok and "texto puro" in r.output
    r = run_tool(tools["http_request"], {"url": f"{local_http}/api"}, ToolContext(workspace=tmp_path, http_allowed_hosts=("example.com",)))
    assert not r.ok and "fora da lista" in r.output
    assert not run_tool(tools["http_request"], {"url": "ftp://x"}, ctx).ok
    r = run_tool(tools["http_request"], {"url": "http://127.0.0.1:9/nada", "timeout_s": 2}, ctx)
    assert not r.ok and "falha na requisição" in r.output


def test_ddg_parser_and_html_to_text():
    doc = ('<div><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexemplo.com%2Fpag&amp;rut=1">T&iacute;tulo <b>1</b></a>'
           '<a class="result__snippet" href="x">Resumo <i>um</i></a></div>'
           '<div><a class="result__a" href="https://outro.org/">Outro</a><div class="result__snippet">Resumo dois</div></div>')
    res = parse_ddg_html(doc)
    assert res == [{"url": "https://exemplo.com/pag", "title": "Título 1", "snippet": "Resumo um"},
                   {"url": "https://outro.org/", "title": "Outro", "snippet": "Resumo dois"}]
    lite = '<a rel="nofollow" href="https://a.com/" class="result-link">A</a><td class="result-snippet">s</td>'
    assert parse_ddg_html(lite) == [{"url": "https://a.com/", "title": "A", "snippet": "s"}]
    txt = html_to_text("<html><head><title>T</title></head><body><p>a</p><p>b &amp; c</p><script>x</script></body></html>")
    assert txt == "# T\n\na\n\nb & c"          # parágrafos separados por linha em branco


# ------------------------------------------------------------------ API HTTP
@pytest.fixture
def api(tmp_path):
    started = []

    def _start(llm, **over):
        s = make_settings(tmp_path, **over)
        svc = ApiService(s, llm, WID, max_active=2)
        port = find_free_port(19200 + 7 * len(started))
        server = serve(svc, "127.0.0.1", port)
        client = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"Authorization": "Bearer segredo"}, timeout=30)
        started.append((server, client))
        return svc, client, s

    yield _start
    for server, client in started:
        client.close()
        server.shutdown()
        server.server_close()


def sse(client: httpx.Client, path: str, body: dict) -> list[tuple[str, dict]]:
    events = []
    with client.stream("POST", path, json={**body, "stream": True}) as r:
        assert r.status_code == 200, r.read()
        kind = None
        for line in r.iter_lines():
            if line.startswith("event:"):
                kind = line[6:].strip()
            elif line.startswith("data:"):
                events.append((kind, json.loads(line[5:])))
    return events


def test_agent_http_client_tool_pause_and_continue(api):
    llm = ScriptedLLM(call("abrir_app", nome="bloco de notas"), "Abri o bloco de notas no seu PC.", "OK")
    svc, c, s = api(llm)
    info = c.get("/v1/agent/tools").json()
    assert info["enabled"] and "shell" in [t["name"] for t in info["tools"]] and info["max_steps"] == s.agent_max_steps
    assert c.get("/v1/health").json()["agent"]["enabled"] is True
    tools = [{"name": "abrir_app", "description": "abre um programa no PC do cliente",
              "parameters": {"type": "object", "properties": {"nome": {"type": "string"}}, "required": ["nome"]}}]
    r = c.post("/v1/agent", json={"codigo_chat": 7, "task": "abra o bloco de notas", "tools": tools, "request_id": "a1"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "needs_tool" and d["pending_tool_call"]["name"] == "abrir_app"
    assert d["pending_tool_call"]["arguments"] == {"nome": "bloco de notas"} and d["request_id"] == "a1"
    run_id = d["run_id"]
    assert d["pending_tool_call"]["continue_url"] == f"/v1/agent/{run_id}/continue"
    assert c.get(f"/v1/agent/{run_id}").json()["status"] == "needs_tool"
    assert "abrir_app" in llm.calls[0][0]["content"] and "PC do cliente" in llm.calls[0][0]["content"]

    r = c.post(f"/v1/agent/{run_id}/continue", json={"ok": True, "output": "notepad aberto, pid 123"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "completed" and d["resposta"].startswith("Abri") and d["steps"][0]["client"] is True
    assert d["steps"][0]["output"] == "notepad aberto, pid 123" and d["tools_used"] == []
    assert '<tool_result name="abrir_app" ok="true"' in llm.calls[1][-1]["content"]
    assert c.post(f"/v1/agent/{run_id}/continue", json={"output": "x"}).status_code == 409
    assert c.post("/v1/agent/deadbeefdeadbeef/continue", json={"output": "x"}).status_code == 404
    assert c.get("/v1/agent/deadbeefdeadbeef").status_code == 404
    mem = c.get("/v1/memory/7").json()
    assert mem["turns"][0]["doc_id"] == "a1" and mem["turns"][0]["resposta"].startswith("Abri")


def test_agent_http_stream_sync_and_validation(api):
    llm = ScriptedLLM("Vou listar.\n" + call("list_dir"), "Lista pronta.", "OK")
    svc, c, s = api(llm)
    ev = sse(c, "/v1/agent", {"codigo_chat": 8, "task": "liste a pasta"})
    kinds = [k for k, _ in ev]
    assert kinds[0] == "start" and kinds[1] == "step" and kinds[-1] == "done"
    assert kinds.index("text") < kinds.index("tool_call") < kinds.index("tool_result") < kinds.index("verify")
    assert ev[0][1]["tools"] == sorted(svc.agent_runner.tools) and ev[-1][1]["resposta"] == "Lista pronta."
    assert "".join(p["content"] for k, p in ev if k == "text" and p["step"] == 1).strip() == "Vou listar."

    llm.replies = [call("shell", command="echo oi"), "Saída: oi", "OK"]
    r = c.post("/v1/agent", json={"codigo_chat": 9, "task": "diga oi pelo shell", "max_steps": 3})
    assert r.status_code == 200 and r.json()["status"] == "completed" and r.json()["steps"][0]["tool"] == "shell"
    assert "oi" in r.json()["steps"][0]["output"] and r.json()["steps"][0]["ok"] is True

    assert c.post("/v1/agent", json={"codigo_chat": 1}).status_code == 400
    assert c.post("/v1/agent", json={"codigo_chat": 1, "task": "x", "max_steps": 0}).status_code == 400
    assert c.post("/v1/agent", json={"codigo_chat": 1, "task": "x", "tools": [{"name": "shell"}]}).status_code == 400
    assert c.post("/v1/agent", json={"codigo_chat": 1, "task": "x", "tools": [{"name": "nome inválido!"}]}).status_code == 400
    assert c.post("/v1/agent", json={"codigo_chat": 1, "task": "x", "allowed_tools": "shell"}).status_code == 400
    assert c.post("/v1/agent/zzz/continue", json={"output": "x"}).status_code == 404

    llm.replies = [call("shell", command="dir"), "Não pude usar shell."]
    r = c.post("/v1/agent", json={"codigo_chat": 10, "task": "x", "allowed_tools": ["read_file"], "verify": False}).json()
    assert r["steps"][0]["ok"] is False and "não permitida" in r["steps"][0]["output"]


def test_agent_disabled_and_llm_error(api):
    svc, c, s = api(ScriptedLLM("x"), agent_enabled=False)
    assert c.get("/v1/agent/tools").json() == {"enabled": False, "tools": []}
    assert c.post("/v1/agent", json={"codigo_chat": 1, "task": "x"}).status_code == 404
    assert c.get("/v1/health").json()["agent"]["enabled"] is False

    from worker.llm import LLMError

    class FailingLLM(ScriptedLLM):
        def chat_stream(self, messages, **kw):
            raise LLMError("motor caiu", retryable=True)
            yield  # noqa: unreachable (torna isto um gerador)

    svc2, c2, _ = api(FailingLLM())
    r = c2.post("/v1/agent", json={"codigo_chat": 2, "task": "x"})
    assert r.status_code == 502 and r.json()["status"] == "error" and r.json()["error"] == "agent_failed"
    ev = sse(c2, "/v1/agent", {"codigo_chat": 3, "task": "x"})
    assert [k for k, _ in ev][-1] == "error" and ev[-1][1]["retryable"] is True
    assert svc2.active == 0 and svc2.queued == 0


# ------------------------------------------------------------------ inteligência extra: ferramentas novas, memória, notas, dicas
def test_edit_file_search_files_and_blocked_commands(tmp_path):
    import re as _re
    ws = tmp_path / "ws"
    ws.mkdir()
    ctx = ToolContext(workspace=ws, timeout_s=30, output_chars=4000,
                      blocked_patterns=tuple(_re.compile(p, _re.I) for p in [r"\bshutdown\b", r"\bformat\s+[a-z]:"]))
    tools = builtin_tools()
    (ws / "app.py").write_text("x = 1\nprint('ola')\nx = 1\n", encoding="utf-8")
    (ws / "sub").mkdir()
    (ws / "sub" / "b.txt").write_text("nada\nOLA mundo\n", encoding="utf-8")
    r = run_tool(tools["edit_file"], {"path": "app.py", "find": "print('ola')", "replace": "print('oi')"}, ctx)
    assert r.ok and "1 ocorrência" in r.output and "print('oi')" in (ws / "app.py").read_text(encoding="utf-8")
    r = run_tool(tools["edit_file"], {"path": "app.py", "find": "x = 1", "replace": "x = 2"}, ctx)
    assert not r.ok and "2 ocorrências" in r.output
    r = run_tool(tools["edit_file"], {"path": "app.py", "find": "x = 1", "replace": "x = 2", "all": True}, ctx)
    assert r.ok and (ws / "app.py").read_text(encoding="utf-8").count("x = 2") == 2
    r = run_tool(tools["edit_file"], {"path": "app.py", "find": "inexistente", "replace": "y"}, ctx)
    assert not r.ok and "não encontrado" in r.output
    assert not run_tool(tools["edit_file"], {"path": "../fora.py", "find": "a", "replace": "b"}, ctx).ok
    r = run_tool(tools["search_files"], {"pattern": "ola"}, ctx)
    assert r.ok and "b.txt:2" in r.output and "app.py" not in r.output          # 'oi' substituiu 'ola'; OLA pega sem distinção
    r = run_tool(tools["search_files"], {"pattern": r"x = \d", "regex": True, "glob": "*.py"}, ctx)
    assert r.ok and r.output.count("app.py") == 2
    r = run_tool(tools["search_files"], {"pattern": "zzz"}, ctx)
    assert r.ok and "nenhuma" in r.output
    assert not run_tool(tools["search_files"], {"pattern": "(", "regex": True}, ctx).ok
    r = run_tool(tools["shell"], {"command": "shutdown /s /t 0"}, ctx)
    assert not r.ok and "bloqueado" in r.output
    r = run_tool(tools["shell"], {"command": "echo ok"}, ctx)
    assert r.ok


def test_default_blocked_commands_cover_catastrophic_but_not_normal():
    from worker.config import DEFAULT_BLOCKED_COMMANDS
    import re as _re
    pats = [_re.compile(p, _re.I) for p in DEFAULT_BLOCKED_COMMANDS.split(";")]
    blocked = ["format d:", "shutdown /s", "Remove-Item C:\\ -Recurse -Force", "rm -rf D:\\", "rd /s /q C:\\", "diskpart",
               "reg delete HKLM\\Software\\X /f", "Stop-Computer", "bcdedit /set x"]
    allowed = ["Remove-Item relatorios\\velho.txt", "rm -r build", "del *.tmp", "Get-Date -Format dd/MM/yyyy", "echo format",
               "python -c \"print(1)\"", "git status", "New-Item -ItemType Directory relatorios"]
    for cmd in blocked:
        assert any(p.search(cmd) for p in pats), cmd
    for cmd in allowed:
        assert not any(p.search(cmd) for p in pats), cmd


def test_remember_notes_actions_meta_and_feedback_hints(tmp_path):
    llm = ScriptedLLM(call("remember", note="Relatórios ficam na pasta relatorios/"),
                      call("write_file", path="relatorios/r.txt", content="r"),
                      call("read_file", path="nao_existe.txt"),
                      "Feito.", "OK")
    runner, s = make_runner(tmp_path, llm)
    assert "remember" in runner.tools and runner.tools["remember"].internal
    run = runner.start(21, "prepare o relatório", "r1", AgentOptions(max_steps=8))
    drain(runner, run)
    assert run.status == "completed" and run.mem.notes == ["Relatórios ficam na pasta relatorios/"]
    fb1 = llm.calls[1][-1]["content"]
    assert "anotação guardada" in fb1 and "Passos restantes: 7" in fb1 and "FALHOU" not in fb1
    fb3 = llm.calls[3][-1]["content"]                       # depois de read_file falhar
    assert 'ok="false"' in fb3 and "FALHOU" in fb3 and "Passos restantes: 5" in fb3
    assert run.actions == ["remember(Relatórios ficam na pasta relatorios/)", "write_file(relatorios/r.txt)", "read_file(nao_existe.txt)"]
    assert "no máximo 8 chamadas" in llm.calls[0][0]["content"] and "remember" in llm.calls[0][0]["content"]
    mem = json.loads((Path(s.local_data_dir) / "storage" / "rag" / "21.json").read_text(encoding="utf-8"))
    assert mem["notes"] == ["Relatórios ficam na pasta relatorios/"]
    assert mem["turns"][0]["meta"]["kind"] == "agent" and mem["turns"][0]["meta"]["actions"][1] == "write_file(relatorios/r.txt)"
    # próxima tarefa do mesmo chat: anotações e ações anteriores entram no contexto
    llm.replies = ["Lembro sim."]
    run2 = runner.start(21, "onde ficam os relatórios?", "r2", AgentOptions())
    drain(runner, run2)
    joined = "\n".join(m["content"] for m in llm.calls[-1])
    assert "Anotações guardadas" in joined and "Relatórios ficam na pasta relatorios/" in joined
    assert "[ações executadas: remember(" in joined and "write_file(relatorios/r.txt)" in joined
    # remember sem note / anotação repetida
    llm.replies = [call("remember"), call("remember", note="relatórios ficam na pasta relatorios/"), "ok"]
    run3 = runner.start(21, "x", "r3", AgentOptions(verify=False))
    drain(runner, run3)
    assert run3.trace[0]["ok"] is False and "já existia" in run3.trace[1]["output"] and len(run3.mem.notes) == 1


def test_truncated_generation_gets_specific_hint(tmp_path):
    class CutLLM(ScriptedLLM):
        last_finish_reason = None

        def chat_stream(self, messages, **kw):
            self.last_finish_reason = "length" if len(self.calls) == 0 else "stop"
            yield from super().chat_stream(messages, **kw)

    llm = CutLLM('<tool_call>{"name": "write_file", "arguments": {"path": "a.txt", "content": "come', "Desisto.")
    runner, s = make_runner(tmp_path, llm)
    run = runner.start(22, "x", "r", AgentOptions(verify=False))
    drain(runner, run)
    assert "CORTADA" in llm.calls[1][-1]["content"] and run.status == "completed" and run.final == "Desisto."
    llm2 = CutLLM("Resposta cortada no mei")
    runner2, _ = make_runner(tmp_path, llm2)
    run2 = runner2.start(23, "x", "r", AgentOptions(verify=False))
    drain(runner2, run2)
    assert run2.final == "Resposta cortada no mei" and any("cortada" in w for w in run2.warnings)


def test_bm25_retrieval_notes_and_memory_roundtrip(tmp_path):
    from worker.rag import ChatMemory, RagManager, Turn
    s = make_settings(tmp_path)
    s.retrieve_top_k = 1
    rag = RagManager(DiskStorage(Path(s.local_data_dir) / "storage"), s, ScriptedLLM())  # type: ignore[arg-type]
    mem = ChatMemory(codigo_chat=1)
    mem.turns.append(Turn("a", "como configurar o firewall do windows", "use netsh advfirewall", "t"))
    mem.turns.append(Turn("b", "firewall firewall firewall e portas abertas", "liberar porta 8790 no firewall", "t"))
    mem.turns.append(Turn("c", "receita de bolo de cenoura", "misture tudo", "t", meta={"actions": ["write_file(bolo.txt)"]}))
    for i in range(3):
        mem.turns.append(Turn(f"r{i}", f"assunto recente {i}", f"ok {i}", "t"))       # recent_turns=3
    assert [t.doc_id for t in rag.retrieve(mem.turns[:3], "como libero uma porta no firewall?", 1)] == ["b"]
    assert [t.doc_id for t in rag.retrieve(mem.turns[:3], "bolo.txt", 1)] == ["c"]   # ações do agente são pesquisáveis
    assert rag.retrieve(mem.turns[:3], "zzz qqq", 1) == []
    assert mem.add_note("Usuário prefere respostas curtas") and not mem.add_note("usuário  prefere respostas curtas")
    assert not mem.add_note("   ")
    data = ChatMemory.from_json(mem.to_json())
    assert data.notes == ["Usuário prefere respostas curtas"] and data.turns[2].meta == {"actions": ["write_file(bolo.txt)"]}
    legacy = ChatMemory.from_json(b'{"codigo_chat": 1, "turns": [{"doc_id": "x", "prompt": "p", "resposta": "r", "ts": "t"}]}')
    assert legacy.notes == [] and legacy.turns[0].meta == {} and legacy.version == 1
    msgs = rag.build_messages(mem, "oi")
    assert any("Anotações guardadas" in m["content"] and "respostas curtas" in m["content"] for m in msgs if m["role"] == "system")
    assert any("[ações executadas: write_file(bolo.txt)]" in m["content"] for m in msgs) is False   # 'c' não é recente nem relevante para "oi"
    msgs = rag.build_messages(mem, "e o bolo?")
    assert any("[ações executadas: write_file(bolo.txt)]" in m["content"] for m in msgs if m["role"] == "system")


def test_settings_agent_keys(tmp_path):
    env = tmp_path / "worker.env"
    env.write_text("AGENT_ENABLED=false\nAGENT_MAX_STEPS=7\nAGENT_TOOLS=shell, python\nAGENT_WORKSPACE=\nAGENT_ALLOW_ANY_PATH=true\n"
                   "AGENT_VERIFY=false\nAGENT_TEMPERATURE=0.5\nAGENT_EXTRA_PROMPT=linha1\\nlinha2\nAGENT_HTTP_ALLOWED_HOSTS=a.com\n",
                   encoding="utf-8")
    s = Settings.load(env)
    assert s.agent_enabled is False and s.agent_max_steps == 7 and s.agent_tools == "shell, python"
    assert Path(s.agent_workspace).name == "agent_workspace" and s.agent_allow_any_path is True and s.agent_verify is False
    assert s.agent_temperature == 0.5 and s.agent_extra_prompt == "linha1\nlinha2" and s.agent_http_allowed_hosts == "a.com"
    d = Settings()
    assert d.agent_enabled and d.agent_max_steps == 12 and "web_search" in d.agent_tools
