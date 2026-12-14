"""Testes da API direta (BACKEND=api): autenticação, chat com memória em disco, streaming SSE, fila e trava por chat."""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from worker.api_server import ApiService, ChatRequest, ensure_api_key, serve  # noqa: E402
from worker.config import Settings  # noqa: E402
from worker.engine_boot import find_free_port  # noqa: E402
from worker.llm import LLMError  # noqa: E402

WID = 111111111111111111


class FakeLLM:
    """LLM falsa: responde ecoando a última mensagem; opcionalmente lenta ou falhando N vezes."""

    def __init__(self, delay: float = 0.0, fail_times: int = 0, retryable: bool = True):
        self.calls: list[list[dict]] = []
        self.kwargs: list[dict] = []
        self.delay, self.fail_times, self.retryable = delay, fail_times, retryable
        self.in_flight = self.max_in_flight = 0
        self._lk = threading.Lock()

    def _enter(self):
        with self._lk:
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)

    def _exit(self):
        with self._lk:
            self.in_flight -= 1

    def _answer(self, messages, **kw) -> str:
        self.calls.append(messages)
        self.kwargs.append(kw)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise LLMError("falha simulada", retryable=self.retryable)
        last = messages[-1]["content"]
        if "Resumo atualizado" in last:
            return "RESUMO: " + last[-40:].replace("\n", " ")
        return f"resposta para [{last}]"

    def chat(self, messages, max_tokens=None, temperature=None):
        self._enter()
        try:
            if self.delay:
                time.sleep(self.delay)
            return self._answer(messages, max_tokens=max_tokens, temperature=temperature)
        finally:
            self._exit()

    def chat_stream(self, messages, max_tokens=None, temperature=None):
        self._enter()
        try:
            text = self._answer(messages, max_tokens=max_tokens, temperature=temperature)
            for word in text.split(" "):
                if self.delay:
                    time.sleep(self.delay / 10)
                yield word + " "
        finally:
            self._exit()

    def health(self):
        return True

    def close(self):
        pass


@pytest.fixture
def api(tmp_path):
    """Fábrica: api(llm, max_active=1, **ajustes) -> (service, client autenticado, settings)."""
    started: list[tuple] = []

    def _start(llm, max_active: int = 1, **over):
        s = Settings()
        s.backend, s.local_data_dir, s.api_key = "api", str(tmp_path / f"data{len(started)}"), "segredo"
        s.recent_turns, s.retrieve_top_k, s.summary_trigger_turns = 3, 2, 2
        s.api_max_queue, s.api_queue_timeout_s = 1, 3.0
        for k, v in over.items():
            setattr(s, k, v)
        svc = ApiService(s, llm, WID, max_active=max_active)
        port = find_free_port(18950 + 7 * len(started))
        server = serve(svc, "127.0.0.1", port)
        client = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"Authorization": "Bearer segredo"}, timeout=15)
        started.append((server, client))
        return svc, client, s

    yield _start
    for server, client in started:
        client.close()
        server.shutdown()
        server.server_close()


def sse(client: httpx.Client, body: dict) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    with client.stream("POST", "/v1/chat", json={**body, "stream": True}) as r:
        assert r.status_code == 200, r.read()
        assert r.headers["content-type"].startswith("text/event-stream")
        kind = None
        for line in r.iter_lines():
            if line.startswith("event:"):
                kind = line[6:].strip()
            elif line.startswith("data:"):
                events.append((kind, json.loads(line[5:])))
    return events


# ------------------------------------------------------------------ autenticação / rotas
def test_auth_health_and_unknown_routes(api):
    svc, c, s = api(FakeLLM())
    assert c.get("/healthz").json() == {"status": "ok"}
    with httpx.Client(base_url=str(c.base_url), timeout=5) as bare:
        assert bare.get("/v1/health").status_code == 401
        assert bare.get("/v1/health", headers={"X-API-Key": "errada"}).status_code == 401
        assert bare.get("/v1/health", headers={"X-API-Key": "segredo"}).status_code == 200
        assert bare.post("/v1/chat", json={"codigo_chat": 1, "prompt": "x"}).status_code == 401
    h = c.get("/v1/health").json()
    assert h["status"] == "ok" and h["mode"] == "api" and h["worker_id"] == WID
    assert h["capacity"] == {"max_active": 1, "active": 0, "queued": 0, "max_queue": 1, "available_slots": 1, "accepting": True}
    assert c.get("/v1/nada").status_code == 404 and c.post("/v1/outra", json={}).status_code == 404
    assert c.delete("/v1/memory/abc").status_code == 404


def test_ip_allowlist(api):
    _, blocked, _ = api(FakeLLM(), api_allowed_ips="10.0.0.1")
    assert blocked.get("/v1/health").status_code == 403
    _, allowed, _ = api(FakeLLM(), api_allowed_ips="10.0.0.1, 127.0.0.0/8")
    assert allowed.get("/v1/health").status_code == 200


# ------------------------------------------------------------------ chat + memória
def test_chat_sync_memory_persists_and_delete(api):
    llm = FakeLLM()
    svc, c, s = api(llm)
    r = c.post("/v1/chat", json={"codigo_chat": 1001, "prompt": "Meu nome é Rafael", "request_id": "r1"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["resposta"] == "resposta para [Meu nome é Rafael]" and d["request_id"] == "r1" and d["worker_id"] == WID
    assert d["memory"]["turns"] == 1 and d["timings"]["total_ms"] >= 0
    f = Path(s.local_data_dir) / "storage" / "rag" / "1001.json"
    assert f.exists()

    r = c.post("/v1/chat", json={"codigo_chat": "1001", "prompt": "Qual é o meu nome?"})   # codigo_chat como string também vale
    assert r.status_code == 200 and r.json()["memory"]["turns"] == 2
    assert any(m["role"] == "user" and m["content"] == "Meu nome é Rafael" for m in llm.calls[-1]), "histórico não foi usado"

    m = c.get("/v1/memory/1001").json()
    assert m["codigo_chat"] == 1001 and len(m["turns"]) == 2 and m["turns"][0]["doc_id"] == "r1"
    assert c.get("/v1/memory/4242").status_code == 404

    c.post("/v1/chat", json={"codigo_chat": 2002, "prompt": "oi"})                          # outro chat não vê a memória do primeiro
    assert not any("Rafael" in m["content"] for m in llm.calls[-1])

    r = c.delete("/v1/memory/1001").json()
    assert r["ok"] and r["deleted"] is True and not f.exists()
    assert c.get("/v1/memory/1001").status_code == 404
    assert c.delete("/v1/memory/1001").json()["deleted"] is False
    assert svc.processed == 3 and svc.active == 0 and svc.queued == 0


def test_summary_kicks_in_over_many_turns(api):
    llm = FakeLLM()
    svc, c, s = api(llm)                      # recent_turns=3, summary_trigger_turns=2
    for i in range(6):
        assert c.post("/v1/chat", json={"codigo_chat": 3, "prompt": f"mensagem {i}"}).status_code == 200
    m = c.get("/v1/memory/3").json()
    assert len(m["turns"]) == 6 and m["summary"].startswith("RESUMO:") and m["summarized_upto"] >= 2


def test_system_prompt_override_and_generation_params(api):
    llm = FakeLLM()
    svc, c, s = api(llm)
    r = c.post("/v1/chat", json={"codigo_chat": 5, "prompt": "x", "system_prompt": "Você é um pirata.",
                                 "max_tokens": 77, "temperature": 0.9})
    assert r.status_code == 200
    assert llm.calls[-1][0] == {"role": "system", "content": "Você é um pirata."}
    assert llm.kwargs[-1] == {"max_tokens": 77, "temperature": 0.9}
    r = c.post("/v1/chat", json={"codigo_chat": 5, "prompt": "y"})
    assert llm.calls[-1][0]["content"] == s.system_prompt and llm.kwargs[-1] == {"max_tokens": None, "temperature": None}


def test_validation_errors(api):
    svc, c, s = api(FakeLLM())
    bad = [{"prompt": "x"}, {"codigo_chat": "abc", "prompt": "x"}, {"codigo_chat": 0, "prompt": "x"},
           {"codigo_chat": 1, "prompt": "   "}, {"codigo_chat": 1}, {"codigo_chat": 1, "prompt": "x", "max_tokens": 0},
           {"codigo_chat": 1, "prompt": "x", "temperature": "quente"}, {"codigo_chat": 1, "prompt": "x", "system_prompt": 5}, []]
    for body in bad:
        r = c.post("/v1/chat", json=body)
        assert r.status_code == 400 and r.json()["error"] == "bad_request", body
    assert c.post("/v1/chat", content=b"nao e json", headers={"Content-Type": "application/json"}).status_code == 400
    assert c.post("/v1/chat", content=b"", headers={"Content-Type": "application/json"}).status_code == 400
    assert svc.processed == 0


def test_chat_request_defaults():
    req = ChatRequest.from_body({"codigo_chat": 9, "prompt": "  olá  "})
    assert req.prompt == "olá" and req.stream is False and req.max_tokens is None and len(req.request_id) == 16


# ------------------------------------------------------------------ streaming
def test_stream_sse_delivers_deltas_then_done(api):
    llm = FakeLLM()
    svc, c, s = api(llm)
    events = sse(c, {"codigo_chat": 7, "prompt": "conte até três", "request_id": "s1"})
    kinds = [k for k, _ in events]
    assert kinds[0] == "start" and kinds[-1] == "done" and kinds.count("delta") >= 3 and "error" not in kinds
    assert events[0][1]["request_id"] == "s1" and events[0][1]["worker_id"] == WID
    text = "".join(p["content"] for k, p in events if k == "delta").strip()
    done = events[-1][1]
    assert done["resposta"] == text == "resposta para [conte até três]" and done["memory"]["turns"] == 1
    assert c.get("/v1/memory/7").json()["turns"][0]["resposta"] == text
    events = sse(c, {"codigo_chat": 7, "prompt": "e depois?"})
    assert events[-1][1]["memory"]["turns"] == 2
    assert any(m["content"] == "conte até três" for m in llm.calls[-1])


def test_stream_llm_error_becomes_error_event(api):
    svc, c, s = api(FakeLLM(fail_times=1))
    events = sse(c, {"codigo_chat": 8, "prompt": "x"})
    assert [k for k, _ in events] == ["start", "error"]
    assert events[-1][1]["retryable"] is True and events[-1][1]["partial"] == ""
    assert c.get("/v1/memory/8").status_code == 404      # nada foi gravado
    assert svc.failed == 1 and svc.active == 0 and svc.queued == 0


def test_llm_error_sync_returns_502_and_recovers(api):
    svc, c, s = api(FakeLLM(fail_times=1, retryable=False))
    r = c.post("/v1/chat", json={"codigo_chat": 9, "prompt": "x"})
    assert r.status_code == 502 and r.json()["error"] == "llm" and r.json()["retryable"] is False
    assert svc.failed == 1 and svc.active == 0 and svc.queued == 0
    assert c.post("/v1/chat", json={"codigo_chat": 9, "prompt": "x"}).status_code == 200


# ------------------------------------------------------------------ fila e paralelismo
def _fire(client: httpx.Client, bodies: list[dict], gap_s: float = 0.15) -> list[httpx.Response]:
    out: list = [None] * len(bodies)

    def go(i: int):
        out[i] = client.post("/v1/chat", json=bodies[i])

    threads = []
    for i in range(len(bodies)):
        t = threading.Thread(target=go, args=(i,))
        t.start()
        threads.append(t)
        time.sleep(gap_s)
    for t in threads:
        t.join(30)
    return out


def test_busy_when_queue_is_full(api):
    llm = FakeLLM(delay=0.8)
    svc, c, s = api(llm, max_active=1)                        # 1 slot + 1 em espera
    rs = _fire(c, [{"codigo_chat": 11, "prompt": "a"}, {"codigo_chat": 12, "prompt": "b"}, {"codigo_chat": 13, "prompt": "c"}])
    assert [r.status_code for r in rs] == [200, 200, 503]
    busy = rs[2].json()
    assert busy["error"] == "busy" and rs[2].headers["Retry-After"] == "5" and busy["capacity"]["accepting"] is False
    assert llm.max_in_flight == 1
    cap = c.get("/v1/capacity").json()
    assert cap["active"] == 0 and cap["queued"] == 0 and cap["accepting"] is True and svc.processed == 2


def test_same_chat_is_serialized_but_different_chats_run_in_parallel(api):
    llm = FakeLLM(delay=0.5)
    svc, c, s = api(llm, max_active=2, api_max_queue=4)
    rs = _fire(c, [{"codigo_chat": 21, "prompt": "primeira"}, {"codigo_chat": 21, "prompt": "segunda"}], gap_s=0.05)
    assert [r.status_code for r in rs] == [200, 200]
    assert llm.max_in_flight == 1                             # mesmo chat: uma por vez
    mem = c.get("/v1/memory/21").json()
    assert [t["prompt"] for t in mem["turns"]] == ["primeira", "segunda"]
    assert any(m["content"] == "primeira" for m in llm.calls[-1])   # a segunda viu a primeira

    llm.max_in_flight = 0
    rs = _fire(c, [{"codigo_chat": 31, "prompt": "x"}, {"codigo_chat": 32, "prompt": "y"}], gap_s=0.05)
    assert [r.status_code for r in rs] == [200, 200] and llm.max_in_flight == 2   # chats diferentes: paralelo


def test_queue_timeout_returns_503(api):
    llm = FakeLLM(delay=1.0)
    svc, c, s = api(llm, max_active=1, api_max_queue=4, api_queue_timeout_s=0.2)
    t0 = time.perf_counter()
    rs = _fire(c, [{"codigo_chat": 41, "prompt": "a"}, {"codigo_chat": 42, "prompt": "b"}], gap_s=0.1)
    assert [r.status_code for r in rs] == [200, 503] and "esgotado" in rs[1].json()["detail"]
    assert time.perf_counter() - t0 < 2.5
    assert svc.active == 0 and svc.queued == 0


def test_delete_memory_while_chat_busy_returns_503(api):
    llm = FakeLLM(delay=0.8)
    svc, c, s = api(llm, max_active=1, api_max_queue=4, api_queue_timeout_s=0.2)
    t = threading.Thread(target=lambda: c.post("/v1/chat", json={"codigo_chat": 51, "prompt": "a"}))
    t.start()
    time.sleep(0.15)
    assert c.delete("/v1/memory/51").status_code == 503
    t.join(10)
    assert c.delete("/v1/memory/51").json()["deleted"] is True


# ------------------------------------------------------------------ configuração
def test_settings_load_api_keys(tmp_path):
    env = tmp_path / "worker.env"
    env.write_text("BACKEND=api\nAPI_HOST=127.0.0.1\nAPI_PORT=9001\nAPI_KEY=abc\nAPI_ALLOWED_IPS=10.0.0.1\n"
                   "API_MAX_QUEUE=3\nAPI_QUEUE_TIMEOUT_S=7.5\n", encoding="utf-8")
    s = Settings.load(env)
    assert s.backend == "api" and s.api_host == "127.0.0.1" and s.api_port == 9001 and s.api_key == "abc"
    assert s.api_allowed_ips == "10.0.0.1" and s.api_max_queue == 3 and s.api_queue_timeout_s == 7.5
    d = Settings.load(tmp_path / "inexistente.env")
    assert d.backend == "firebase" and d.api_host == "0.0.0.0" and d.api_port == 8790 and d.api_key == ""


def test_ensure_api_key_generates_and_persists(tmp_path):
    env = tmp_path / "worker.env"
    env.write_text("# teste\nBACKEND=api\nAPI_KEY=\n", encoding="utf-8")
    s = Settings()
    key = ensure_api_key(s, env)
    assert len(key) == 64 and s.api_key == key
    text = env.read_text(encoding="utf-8")
    assert text.startswith("# teste\nBACKEND=api\n") and f"API_KEY={key}\n" in text
    assert ensure_api_key(s, env) == key                     # já definida: não troca
    assert Settings.load(env).api_key == key


def test_make_backend_refuses_api_mode():
    from worker.main import make_backend
    s = Settings()
    s.backend = "api"
    with pytest.raises(ValueError, match="POST /v1/chat"):
        make_backend(s)


def test_empty_path_keys_fall_back_to_defaults(tmp_path):
    env = tmp_path / "worker.env"
    env.write_text("LOCAL_DATA_DIR=\nLLAMACPP_DIR=\nMODELS_DIR=\nFIREBASE_CREDENTIALS=\nWORKER_ID_FILE=\n", encoding="utf-8")
    s, d = Settings.load(env), Settings()
    assert s.local_data_dir == d.local_data_dir and s.llamacpp_dir == d.llamacpp_dir and s.models_dir == d.models_dir
    assert s.firebase_credentials == d.firebase_credentials and s.worker_id_file == d.worker_id_file
    assert s.resolved_server_exe.parent.name == "llama.cpp" and s.models_dirs[0].name == "models"
    assert Path(s.local_data_dir).name == "local_data"
