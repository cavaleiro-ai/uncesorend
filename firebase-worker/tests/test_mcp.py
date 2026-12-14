"""Testes do servidor MCP embutido (POST /mcp): handshake, lista de ferramentas, agente com progresso em SSE,
pergunta direta, memória, autenticação e erros."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_agent import ScriptedLLM, call, make_settings  # noqa: E402
from worker.api_server import ApiService, serve  # noqa: E402
from worker.engine_boot import find_free_port  # noqa: E402
from worker.mcp_server import DEFAULT_CHAT, SUPPORTED_VERSIONS  # noqa: E402

WID = 222222222222222222
SSE_ACCEPT = {"Accept": "application/json, text/event-stream"}


@pytest.fixture
def mcp(tmp_path):
    started = []

    def _start(llm, **over):
        s = make_settings(tmp_path, **over)
        svc = ApiService(s, llm, WID, max_active=2)
        port = find_free_port(19400 + 7 * len(started))
        server = serve(svc, "127.0.0.1", port)
        client = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"Authorization": "Bearer segredo"}, timeout=30)
        started.append((server, client))
        return svc, client, s

    yield _start
    for server, client in started:
        client.close()
        server.shutdown()
        server.server_close()


def rpc(client, method, params=None, mid=1, headers=None):
    msg = {"jsonrpc": "2.0", "id": mid, "method": method}
    if params is not None:
        msg["params"] = params
    return client.post("/mcp", json=msg, headers=headers or {})


def sse_messages(client, method, params, mid=1):
    out = []
    with client.stream("POST", "/mcp", json={"jsonrpc": "2.0", "id": mid, "method": method, "params": params},
                       headers=SSE_ACCEPT) as r:
        assert r.status_code == 200, r.read()
        assert r.headers["content-type"].startswith("text/event-stream")
        for line in r.iter_lines():
            if line.startswith("data:"):
                out.append(json.loads(line[5:]))
    return out


def test_handshake_tools_list_and_auth(mcp):
    svc, c, s = mcp(ScriptedLLM())
    r = rpc(c, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "teste"}})
    assert r.status_code == 200
    res = r.json()["result"]
    assert res["protocolVersion"] == "2025-03-26" and res["capabilities"]["tools"] is not None
    assert res["serverInfo"]["name"] == "uncesorend-agente" and "agente_executar" in res["instructions"]
    assert rpc(c, "initialize", {"protocolVersion": "1999-01-01"}).json()["result"]["protocolVersion"] == SUPPORTED_VERSIONS[0]
    n = c.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert n.status_code == 202 and n.content == b""
    names = [t["name"] for t in rpc(c, "tools/list").json()["result"]["tools"]]
    assert names == ["agente_executar", "dolphin_perguntar", "agente_memoria", "agente_esquecer", "agente_status"]
    assert rpc(c, "ping").json()["result"] == {}
    assert rpc(c, "nada/disso").json()["error"]["code"] == -32601
    assert c.get("/mcp").status_code == 405
    assert httpx.post(str(c.base_url) + "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).status_code == 401
    lote = c.post("/mcp", json=[{"jsonrpc": "2.0", "id": 5, "method": "ping"},
                                {"jsonrpc": "2.0", "method": "notifications/initialized"}]).json()
    assert lote == [{"jsonrpc": "2.0", "id": 5, "result": {}}]


def test_agente_executar_json_and_sse_progress(mcp, tmp_path):
    llm = ScriptedLLM(call("write_file", path="ola.txt", content="oi"), "Criei ola.txt com 'oi'.", "OK",
                      call("read_file", path="ola.txt"), "O arquivo diz oi.", "OK")
    svc, c, s = mcp(llm)
    r = rpc(c, "tools/call", {"name": "agente_executar", "arguments": {"tarefa": "crie ola.txt", "codigo_chat": 42}})
    res = r.json()["result"]
    text = res["content"][0]["text"]
    assert res["isError"] is False and text.startswith("Criei ola.txt")
    assert "status: completed" in text and "write_file(ola.txt)" in text and "chat 42" in text
    assert (tmp_path / "ws" / "ola.txt").read_text(encoding="utf-8") == "oi"

    msgs = sse_messages(c, "tools/call", {"name": "agente_executar", "arguments": {"tarefa": "leia ola.txt", "codigo_chat": 42},
                                          "_meta": {"progressToken": "tk1"}}, mid=9)
    prog = [m for m in msgs if m.get("method") == "notifications/progress"]
    assert prog and all(m["params"]["progressToken"] == "tk1" for m in prog)
    assert [m["params"]["progress"] for m in prog] == list(range(1, len(prog) + 1))
    assert any("read_file(ola.txt)" in m["params"]["message"] for m in prog)
    final = msgs[-1]
    assert final["id"] == 9 and final["result"]["content"][0]["text"].startswith("O arquivo diz oi.")

    mem = rpc(c, "tools/call", {"name": "agente_memoria", "arguments": {"codigo_chat": 42}}).json()["result"]["content"][0]["text"]
    assert "2 troca(s)" in mem and "write_file(ola.txt)" in mem and "> leia ola.txt" in mem


def test_perguntar_default_chat_esquecer_status_and_errors(mcp):
    llm = ScriptedLLM("Canberra.")
    svc, c, s = mcp(llm)
    res = rpc(c, "tools/call", {"name": "dolphin_perguntar", "arguments": {"pergunta": "capital da Austrália?"}}).json()["result"]
    assert res == {"content": [{"type": "text", "text": "Canberra."}], "isError": False}
    assert svc.memory(DEFAULT_CHAT)["turns"][0]["resposta"] == "Canberra."
    sem = rpc(c, "tools/call", {"name": "agente_memoria", "arguments": {"codigo_chat": 5}}).json()["result"]
    assert "ainda não tem memória" in sem["content"][0]["text"]
    out = rpc(c, "tools/call", {"name": "agente_esquecer", "arguments": {"codigo_chat": DEFAULT_CHAT}}).json()["result"]
    assert "apagada" in out["content"][0]["text"] and svc.memory(DEFAULT_CHAT) is None
    st = rpc(c, "tools/call", {"name": "agente_status", "arguments": {}}).json()["result"]["content"][0]["text"]
    assert "ferramentas do agente:" in st and "shell" in st
    bad = rpc(c, "tools/call", {"name": "agente_executar", "arguments": {}}).json()["result"]
    assert bad["isError"] is True and "tarefa" in bad["content"][0]["text"]
    bad = rpc(c, "tools/call", {"name": "dolphin_perguntar", "arguments": {"pergunta": "x", "codigo_chat": -3}}).json()["result"]
    assert bad["isError"] is True
    assert rpc(c, "tools/call", {"name": "nao_existe", "arguments": {}}).json()["error"]["code"] == -32602


def test_agent_disabled_hides_agent_tool(mcp):
    svc, c, s = mcp(ScriptedLLM(), agent_enabled=False)
    names = [t["name"] for t in rpc(c, "tools/list").json()["result"]["tools"]]
    assert "agente_executar" not in names and "dolphin_perguntar" in names
    r = rpc(c, "tools/call", {"name": "agente_executar", "arguments": {"tarefa": "x"}}).json()
    assert r["error"]["code"] == -32602
