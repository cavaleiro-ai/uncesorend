"""Testes das rotas compatíveis com a OpenAI: /v1/models, /v1/chat/completions com e sem streaming, chamadas de
ferramentas (ida e volta), conversão de mensagens, erros no formato OpenAI e o bloqueio do agente via proxy."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_agent import make_settings  # noqa: E402
from worker import openai_compat  # noqa: E402
from worker.agent import TOOL_CLOSE, TOOL_OPEN  # noqa: E402
from worker.api_server import ApiService, serve  # noqa: E402
from worker.engine_boot import find_free_port  # noqa: E402
from worker.llm import LLMError  # noqa: E402
from worker.openai_compat import convert_messages, extract_call  # noqa: E402

WID = 333333333333333333
TOOLS = [{"type": "function", "function": {
    "name": "read_file", "description": "Read a file from the user's project",
    "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}]


class RawLLM:
    """Imita o llama-server nas rotas cruas: corta na 1ª sequência de parada (sem incluí-la), como o motor real."""

    def __init__(self, *replies, delay: float = 0.0, error: LLMError | None = None):
        self.replies, self.payloads, self.delay, self.error = list(replies), [], delay, error

    def _text(self, payload) -> tuple[str, str]:
        self.payloads.append(payload)
        if self.error:
            raise self.error
        if self.delay:
            time.sleep(self.delay)
        text = self.replies.pop(0) if self.replies else "ok"
        for s in payload.get("stop") or []:
            if s in text:
                return text[:text.index(s)], "stop"
        return text, "stop"

    def raw_completion(self, payload):
        text, fin = self._text(payload)
        return {"choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": fin}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}}

    def raw_stream(self, payload):
        text, fin = self._text(payload)
        for i in range(0, len(text), 3):
            yield {"choices": [{"index": 0, "delta": {"content": text[i:i + 3]}, "finish_reason": None}]}
        yield {"choices": [{"index": 0, "delta": {}, "finish_reason": fin}],
               "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}}

    def health(self):
        return True

    def close(self):
        pass


@pytest.fixture
def oa(tmp_path):
    started = []

    def _start(llm, **over):
        s = make_settings(tmp_path, **over)
        svc = ApiService(s, llm, WID, max_active=2)
        port = find_free_port(19600 + 7 * len(started))
        server = serve(svc, "127.0.0.1", port)
        client = httpx.Client(base_url=f"http://127.0.0.1:{port}/v1", headers={"Authorization": "Bearer segredo"}, timeout=30)
        started.append((server, client))
        return svc, client, s

    yield _start
    for server, client in started:
        client.close()
        server.shutdown()
        server.server_close()


def stream_chunks(client, body):
    chunks, done = [], False
    with client.stream("POST", "/chat/completions", json={**body, "stream": True}) as r:
        assert r.status_code == 200, r.read()
        for line in r.iter_lines():
            if line == "data: [DONE]":
                done = True
            elif line.startswith("data:"):
                chunks.append(json.loads(line[5:]))
    assert done
    return chunks


def test_models_and_plain_completion(oa):
    llm = RawLLM("Canberra.")
    svc, c, s = oa(llm)
    m = c.get("/models").json()
    assert m["object"] == "list" and m["data"][0]["id"] == s.engine_model
    r = c.post("/chat/completions", json={"model": "dolphin", "messages": [
        {"role": "system", "content": "seja breve"}, {"role": "user", "content": [{"type": "text", "text": "capital da Austrália?"}]}],
        "temperature": 0.1, "max_tokens": 50})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["object"] == "chat.completion" and d["choices"][0]["message"] == {"role": "assistant", "content": "Canberra."}
    assert d["choices"][0]["finish_reason"] == "stop" and d["usage"]["total_tokens"] == 13 and d["model"] == "dolphin"
    p = llm.payloads[0]
    assert p["messages"] == [{"role": "system", "content": "seja breve"}, {"role": "user", "content": "capital da Austrália?"}]
    assert p["temperature"] == 0.1 and p["max_tokens"] == 50 and p["frequency_penalty"] == 0.0 and "stop" not in p
    assert svc.memory(1) is None                                   # rota OpenAI não grava memória


def test_streaming_plain_and_usage(oa):
    svc, c, s = oa(RawLLM("Olá, tudo certo por aqui."))
    chunks = stream_chunks(c, {"messages": [{"role": "user", "content": "oi"}], "stream_options": {"include_usage": True}})
    assert chunks[0]["choices"][0]["delta"]["role"] == "assistant"
    text = "".join(ch["choices"][0]["delta"].get("content") or "" for ch in chunks if ch["choices"])
    assert text == "Olá, tudo certo por aqui."
    finals = [ch for ch in chunks if ch["choices"] and ch["choices"][0]["finish_reason"]]
    assert finals[-1]["choices"][0]["finish_reason"] == "stop"
    assert chunks[-1]["choices"] == [] and chunks[-1]["usage"]["total_tokens"] == 13


def test_tool_call_roundtrip_non_stream(oa):
    reply = f'Vou ler o arquivo.\n{TOOL_OPEN}{{"name": "read_file", "arguments": {{"path": "src/app.py"}}}}{TOOL_CLOSE}'
    llm = RawLLM(reply, "O arquivo define a função main.")
    svc, c, s = oa(llm)
    msgs = [{"role": "user", "content": "o que tem em src/app.py?"}]
    d = c.post("/chat/completions", json={"messages": msgs, "tools": TOOLS}).json()
    ch = d["choices"][0]
    assert ch["finish_reason"] == "tool_calls" and ch["message"]["content"] == "Vou ler o arquivo."
    call = ch["message"]["tool_calls"][0]
    assert call["type"] == "function" and call["id"].startswith("call_")
    assert call["function"]["name"] == "read_file" and json.loads(call["function"]["arguments"]) == {"path": "src/app.py"}
    sysmsg = llm.payloads[0]["messages"][0]
    assert sysmsg["role"] == "system" and "## read_file" in sysmsg["content"] and TOOL_CLOSE in llm.payloads[0]["stop"]

    msgs += [ch["message"], {"role": "tool", "tool_call_id": call["id"], "content": "def main(): pass"}]
    d = c.post("/chat/completions", json={"messages": msgs, "tools": TOOLS}).json()
    assert d["choices"][0]["finish_reason"] == "stop" and d["choices"][0]["message"]["content"].startswith("O arquivo")
    sent = llm.payloads[1]["messages"]
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "user"]
    assert '"name": "read_file"' in sent[2]["content"] and '<tool_result name="read_file"' in sent[3]["content"]
    assert "def main(): pass" in sent[3]["content"]


def test_tool_call_streaming_hides_tag(oa):
    reply = f'Checando.{TOOL_OPEN}{{"name": "read_file", "arguments": {{"path": "a.txt"}}}}{TOOL_CLOSE}'
    svc, c, s = oa(RawLLM(reply))
    chunks = stream_chunks(c, {"messages": [{"role": "user", "content": "leia a.txt"}], "tools": TOOLS})
    text = "".join(ch["choices"][0]["delta"].get("content") or "" for ch in chunks)
    assert text == "Checando." and "<tool" not in text
    tcs = [tc for ch in chunks for tc in ch["choices"][0]["delta"].get("tool_calls") or []]
    assert tcs[0]["function"]["name"] == "read_file" and tcs[0]["id"].startswith("call_")
    assert json.loads("".join(tc["function"].get("arguments") or "" for tc in tcs)) == {"path": "a.txt"}
    assert chunks[-1]["choices"][0]["finish_reason"] == "tool_calls"


def test_unknown_tool_or_no_tools_stays_text(oa):
    reply = f'{TOOL_OPEN}{{"name": "rm_rf", "arguments": {{}}}}{TOOL_CLOSE}'
    svc, c, s = oa(RawLLM(reply, '{"name": "read_file", "arguments": {}}'))
    d = c.post("/chat/completions", json={"messages": [{"role": "user", "content": "x"}], "tools": TOOLS}).json()
    assert d["choices"][0]["finish_reason"] == "stop" and "tool_calls" not in d["choices"][0]["message"]
    d = c.post("/chat/completions", json={"messages": [{"role": "user", "content": "json"}]}).json()
    assert d["choices"][0]["message"]["content"] == '{"name": "read_file", "arguments": {}}'


def test_convert_messages_shapes():
    out = convert_messages([{"role": "assistant", "content": "oi"}, {"role": "developer", "content": "regra"},
                            {"role": "user", "content": "a"}, {"role": "user", "content": "b"},
                            {"role": "assistant", "content": "c"}], None, "auto")
    assert [m["role"] for m in out] == ["system", "user", "assistant", "user", "assistant", "user"]
    assert out[0]["content"] == "regra" and out[3]["content"] == "a\n\nb" and out[-1]["content"] == "Continue."
    forced = convert_messages([{"role": "user", "content": "x"}], TOOLS, {"type": "function", "function": {"name": "read_file"}})
    assert 'MUST call the tool "read_file"' in forced[0]["content"]
    assert extract_call("texto sem chamada", {"read_file"}) is None
    before, calls = extract_call(f'ok {TOOL_OPEN}{{"name":"read_file","arguments":{{"path":"x"}}}}', {"read_file"})
    assert before == "ok" and json.loads(calls[0]["function"]["arguments"]) == {"path": "x"}


def test_errors_auth_busy_context_and_disabled(oa, monkeypatch):
    svc, c, s = oa(RawLLM(error=LLMError("LLM respondeu HTTP 400: the request exceeds the available context size", retryable=False, status=400)))
    r = httpx.post(str(c.base_url).rstrip("/") + "/chat/completions", json={"messages": [{"role": "user", "content": "x"}]})
    assert r.status_code == 401 and r.json()["error"]["type"] == "authentication_error"
    r = c.post("/chat/completions", json={"messages": [{"role": "user", "content": "x"}]})
    assert r.status_code == 400 and r.json()["error"]["code"] == "context_length_exceeded"
    r = c.post("/chat/completions", json={"messages": []})
    assert r.status_code == 400 and "messages" in r.json()["error"]["message"]

    svc2, c2, s2 = oa(RawLLM(error=LLMError("motor caiu", retryable=True, status=503)), openai_enabled=False)
    assert c2.get("/models").status_code == 404


def test_slow_non_stream_sends_keepalive_spaces(oa, monkeypatch):
    monkeypatch.setattr(openai_compat, "FIRST_WAIT_S", 0.2)
    monkeypatch.setattr(openai_compat, "PING_S", 0.2)
    svc, c, s = oa(RawLLM("demorou", delay=0.9))
    r = c.post("/chat/completions", json={"messages": [{"role": "user", "content": "x"}]})
    assert r.status_code == 200 and r.content.startswith(b" ")
    assert r.json()["choices"][0]["message"]["content"] == "demorou"


def test_agent_and_mcp_blocked_via_proxy_unless_allowed(oa):
    svc, c, s = oa(RawLLM())
    base = str(c.base_url).rsplit("/v1", 1)[0]
    h = {"Authorization": "Bearer segredo", "Cf-Connecting-Ip": "8.8.8.8"}
    r = httpx.post(base + "/v1/agent", json={"codigo_chat": 1, "task": "x"}, headers=h)
    assert r.status_code == 403 and "API_PUBLIC_AGENT" in r.json()["detail"]
    assert httpx.post(base + "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers=h).status_code == 403
    assert httpx.get(base + "/v1/models", headers=h).status_code == 200
    svc2, c2, s2 = oa(RawLLM(), api_public_agent=True)
    base2 = str(c2.base_url).rsplit("/v1", 1)[0]
    assert httpx.post(base2 + "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers=h).status_code == 200
