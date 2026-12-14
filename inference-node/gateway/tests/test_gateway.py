"""Testes do gateway com motor falso e receptor de callbacks em memória."""
from __future__ import annotations

import asyncio
import time

import httpx
import pytest

from app.auth import sign_payload, verify_signature
from conftest import (
    API_KEY,
    make_callback_receiver,
    make_fake_engine,
    make_settings,
    poll_job,
    running_gateway,
    wait_for,
)

pytestmark = pytest.mark.asyncio

MSGS = [{"role": "user", "content": "diga olá"}]


def job(job_id: str, **extra) -> dict:
    body = {"job_id": job_id, "user_id": "u1", "messages": MSGS}
    body.update(extra)
    return body


async def test_health_requires_auth():
    async with running_gateway(make_settings(), make_fake_engine()) as (_, client):
        r = await httpx.AsyncClient(transport=client._transport, base_url="http://gw").get("/v1/health")
        assert r.status_code == 401
        r = await client.get("/v1/health")
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["status"] == "ok"
        assert data["engine"]["model_loaded"] is True
        assert data["capacity"]["max_active"] == 2
        assert data["capacity"]["accepting"] is True
        r = await client.get("/healthz")
        assert r.status_code == 200


async def test_ip_allowlist_blocks_other_hosts():
    async with running_gateway(make_settings(allowed_ips="10.0.0.5"), make_fake_engine()) as (_, client):
        r = await client.get("/v1/capacity")  # ASGITransport usa 127.0.0.1 como client
        assert r.status_code == 403


async def test_job_flow_with_signed_callback():
    receiver = make_callback_receiver(API_KEY)
    async with running_gateway(make_settings(), make_fake_engine(), receiver) as (_, client):
        r = await client.post("/v1/jobs", json=job("j1", callback_url="http://server1/cb", metadata={"conv": 7}))
        assert r.status_code == 202, r.text
        acc = r.json()
        assert acc["created"] is True and acc["node_id"] == "node-test"

        data = await poll_job(client, "j1")
        assert data["status"] == "completed"
        assert data["result"]["content"] == "Olá, mundo!"
        assert data["result"]["usage"]["completion_tokens"] == 4
        assert data["result"]["usage"]["estimated"] is False
        assert data["result"]["timings"]["generation_ms"] >= 0
        assert data["metadata"] == {"conv": 7}

        await wait_for(lambda: asyncio.sleep(0, result=bool(receiver.state.received)))
        cb = receiver.state.received[0]
        assert cb["ok"] is True, "assinatura HMAC inválida"
        assert cb["payload"]["event"] == "job.completed"
        assert cb["payload"]["job"]["result"]["content"] == "Olá, mundo!"
        assert cb["payload"]["job"]["user_id"] == "u1"
        assert cb["headers"]["x-job-id"] == "j1"

        data = (await client.get("/v1/jobs/j1")).json()
        assert data["callback"]["delivered"] is True and data["callback"]["attempts"] == 1


async def test_callback_retries_then_succeeds():
    receiver = make_callback_receiver(API_KEY, fail_first=1)
    async with running_gateway(make_settings(), make_fake_engine(), receiver) as (_, client):
        await client.post("/v1/jobs", json=job("j-retry", callback_url="http://server1/cb"))
        await wait_for(lambda: asyncio.sleep(0, result=bool(receiver.state.received)), timeout=8)
        data = (await client.get("/v1/jobs/j-retry")).json()
        assert data["callback"]["delivered"] is True
        assert data["callback"]["attempts"] == 2


async def test_idempotent_resubmit():
    async with running_gateway(make_settings(), make_fake_engine()) as (_, client):
        r1 = await client.post("/v1/jobs", json=job("dup"))
        r2 = await client.post("/v1/jobs", json=job("dup"))
        assert r1.status_code == 202 and r2.status_code == 200
        assert r2.json()["created"] is False


async def test_busy_returns_503_with_capacity():
    engine = make_fake_engine(delay_per_token=0.3)
    async with running_gateway(make_settings(max_active=1, max_queue=0), engine) as (_, client):
        r1 = await client.post("/v1/jobs", json=job("a"))
        assert r1.status_code == 202
        r2 = await client.post("/v1/jobs", json=job("b"))
        assert r2.status_code == 503, r2.text
        assert r2.headers["retry-after"] == "5"
        body = r2.json()
        assert body["error"] == "busy" and body["capacity"]["accepting"] is False
        cap = (await client.get("/v1/capacity")).json()
        assert cap["active"] + cap["queued"] == 1
        await poll_job(client, "a")
        cap = (await client.get("/v1/capacity")).json()
        assert cap["accepting"] is True and cap["active"] == 0


async def test_priority_and_queue_position():
    engine = make_fake_engine(delay_per_token=0.15)
    async with running_gateway(make_settings(max_active=1, max_queue=10), engine) as (_, client):
        await client.post("/v1/jobs", json=job("first"))
        await asyncio.sleep(0.05)  # garante que "first" já está rodando
        rb = await client.post("/v1/jobs", json=job("low", priority=0))
        rc = await client.post("/v1/jobs", json=job("high", priority=5))
        assert rb.json()["position"] == 0
        assert rc.json()["position"] == 0  # prioridade maior passa na frente
        assert (await client.get("/v1/jobs/low")).json()["position"] == 1
        high = await poll_job(client, "high", timeout=10)
        low = await poll_job(client, "low", timeout=10)
        assert high["started_at"] < low["started_at"]


async def test_cancel_queued_job_sends_callback():
    receiver = make_callback_receiver(API_KEY)
    engine = make_fake_engine(delay_per_token=0.2)
    async with running_gateway(make_settings(max_active=1, max_queue=5), engine, receiver) as (_, client):
        await client.post("/v1/jobs", json=job("run"))
        await asyncio.sleep(0.05)
        await client.post("/v1/jobs", json=job("wait", callback_url="http://server1/cb"))
        r = await client.delete("/v1/jobs/wait")
        assert r.status_code == 200 and r.json()["status"] == "cancelled"
        await wait_for(lambda: asyncio.sleep(0, result=bool(receiver.state.received)))
        assert receiver.state.received[0]["payload"]["event"] == "job.cancelled"
        r = await client.delete("/v1/jobs/wait")
        assert r.status_code == 409


async def test_cancel_running_job():
    engine = make_fake_engine(delay_per_token=0.3)
    async with running_gateway(make_settings(max_active=1), engine) as (_, client):
        await client.post("/v1/jobs", json=job("running"))
        await wait_for(lambda: asyncio.sleep(0, result=(client and True)))
        await asyncio.sleep(0.1)
        assert (await client.get("/v1/jobs/running")).json()["status"] == "running"
        t0 = time.perf_counter()
        r = await client.delete("/v1/jobs/running")
        assert r.status_code == 200
        data = await poll_job(client, "running")
        assert data["status"] == "cancelled" and data["error"]["code"] == "cancelled"
        assert time.perf_counter() - t0 < 1.0, "cancelamento deve ser imediato"
        cap = (await client.get("/v1/capacity")).json()
        assert cap["active"] == 0


async def test_engine_failure_marks_job_failed_retryable():
    receiver = make_callback_receiver(API_KEY)
    async with running_gateway(make_settings(), make_fake_engine(fail_status=503), receiver) as (_, client):
        await client.post("/v1/jobs", json=job("boom", callback_url="http://server1/cb"))
        data = await poll_job(client, "boom")
        assert data["status"] == "failed"
        assert data["error"]["code"] == "engine_http_error" and data["error"]["retryable"] is True
        await wait_for(lambda: asyncio.sleep(0, result=bool(receiver.state.received)))
        assert receiver.state.received[0]["payload"]["event"] == "job.failed"


async def test_defaults_and_limits_applied_to_engine_payload():
    engine = make_fake_engine()
    s = make_settings(default_temperature=0.2, default_max_tokens=100, max_tokens_limit=150, default_system_prompt="Seja breve.")
    async with running_gateway(s, engine) as (_, client):
        await client.post("/v1/jobs", json=job("p1", params={"max_tokens": 9999, "repetition_penalty": 1.1}))
        await poll_job(client, "p1")
        sent = engine.state.requests[-1]
        assert sent["temperature"] == 0.2 and sent["max_tokens"] == 150
        assert sent["repetition_penalty"] == 1.1 and sent["stream"] is True
        assert sent["messages"][0] == {"role": "system", "content": "Seja breve."}
        assert sent["stream_options"] == {"include_usage": True}


async def test_llamacpp_kind_maps_repeat_penalty():
    engine = make_fake_engine()
    async with running_gateway(make_settings(engine_kind="llamacpp"), engine) as (_, client):
        await client.post("/v1/jobs", json=job("p2", params={"repetition_penalty": 1.05}))
        await poll_job(client, "p2")
        assert engine.state.requests[-1]["repeat_penalty"] == 1.05


async def test_validation_errors():
    async with running_gateway(make_settings(max_prompt_chars=1000), make_fake_engine()) as (_, client):
        r = await client.post("/v1/jobs", json={"job_id": "x", "user_id": "u", "messages": []})
        assert r.status_code == 422
        r = await client.post("/v1/jobs", json={"job_id": "bad id!", "user_id": "u", "messages": MSGS})
        assert r.status_code == 422
        r = await client.post("/v1/jobs", json=job("long", messages=[{"role": "user", "content": "x" * 2000}]))
        assert r.status_code == 422
        r = await client.get("/v1/jobs/nao-existe")
        assert r.status_code == 404


async def test_passthrough_stream_and_slot_release():
    async with running_gateway(make_settings(max_active=1), make_fake_engine()) as (_, client):
        async with client.stream("POST", "/v1/chat/completions", json={"messages": MSGS, "stream": True}) as r:
            assert r.status_code == 200
            assert r.headers["content-type"].startswith("text/event-stream")
            text = (await r.aread()).decode()
        assert "data: [DONE]" in text and "mundo" in text
        cap = (await client.get("/v1/capacity")).json()
        assert cap["active"] == 0


async def test_passthrough_sync_and_busy():
    engine = make_fake_engine(delay_per_token=0.3)
    async with running_gateway(make_settings(max_active=1, max_queue=0), engine) as (_, client):
        r = await client.post("/v1/chat/completions", json={"messages": MSGS, "stream": False, "max_tokens": 5})
        assert r.status_code == 200 and r.json()["choices"][0]["message"]["content"] == "Olá, mundo!"
        await client.post("/v1/jobs", json=job("occupy"))
        await asyncio.sleep(0.05)
        r = await client.post("/v1/chat/completions", json={"messages": MSGS})
        assert r.status_code == 503 and r.json()["error"] == "busy"


async def test_metrics_endpoint():
    async with running_gateway(make_settings(), make_fake_engine()) as (_, client):
        await client.post("/v1/jobs", json=job("m1"))
        await poll_job(client, "m1")
        r = await client.get("/metrics")
        assert r.status_code == 200
        assert 'node_jobs_total{status="completed"} 1.0' in r.text
        assert "node_completion_tokens_total 4.0" in r.text


async def test_signature_roundtrip_and_tamper():
    body = b'{"a":1}'
    ts, sig = sign_payload("segredo", body)
    assert verify_signature("segredo", body, ts, sig)
    assert not verify_signature("segredo", b'{"a":2}', ts, sig)
    assert not verify_signature("outro", body, ts, sig)
    old_ts, old_sig = sign_payload("segredo", body, timestamp=int(time.time()) - 3600)
    assert not verify_signature("segredo", body, old_ts, old_sig)
