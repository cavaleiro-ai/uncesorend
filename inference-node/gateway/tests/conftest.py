"""Fixtures: motor falso (API OpenAI em memória), receptor de callbacks e gateway em execução."""
from __future__ import annotations

import asyncio
import json
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.auth import verify_signature  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

API_KEY = "test-key-0123456789abcdef"
DEFAULT_TOKENS = ("Olá", ", ", "mundo", "!")


def make_fake_engine(*, delay_per_token: float = 0.0, tokens=DEFAULT_TOKENS, fail_status: int | None = None) -> FastAPI:
    app = FastAPI()
    app.state.requests = []

    @app.get("/v1/models")
    async def models():
        return {"object": "list", "data": [{"id": "dolphin", "object": "model"}]}

    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        payload = await request.json()
        app.state.requests.append(payload)
        if fail_status:
            return JSONResponse(status_code=fail_status, content={"error": {"message": "boom"}})
        usage = {"prompt_tokens": 10, "completion_tokens": len(tokens), "total_tokens": 10 + len(tokens)}
        if not payload.get("stream"):
            return {
                "id": "cmpl-1", "object": "chat.completion", "model": "dolphin",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "".join(tokens)}, "finish_reason": "stop"}],
                "usage": usage,
            }

        async def gen():
            for t in tokens:
                if delay_per_token:
                    await asyncio.sleep(delay_per_token)
                yield "data: " + json.dumps({"model": "dolphin", "choices": [{"index": 0, "delta": {"content": t}, "finish_reason": None}]}) + "\n\n"
            yield "data: " + json.dumps({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}) + "\n\n"
            yield "data: " + json.dumps({"choices": [], "usage": usage}) + "\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    return app


def make_callback_receiver(secret: str, *, fail_first: int = 0) -> FastAPI:
    app = FastAPI()
    app.state.received = []
    app.state.failures_left = fail_first

    @app.post("/cb")
    async def cb(request: Request):
        if app.state.failures_left > 0:
            app.state.failures_left -= 1
            return JSONResponse(status_code=500, content={"error": "indisponível"})
        body = await request.body()
        ok = verify_signature(secret, body, request.headers.get("x-timestamp", ""), request.headers.get("x-signature", ""))
        app.state.received.append({"ok": ok, "payload": json.loads(body), "headers": dict(request.headers)})
        return {"received": True}

    return app


def make_settings(**overrides) -> Settings:
    base = dict(
        worker_api_key=API_KEY, node_id="node-test", engine_url="http://engine/v1", engine_kind="vllm",
        engine_model="dolphin", max_active=2, max_queue=4, job_ttl_s=60, callback_retries=2,
        callback_timeout_s=2.0, log_level="WARNING", trust_proxy=False,
    )
    base.update(overrides)
    return Settings(**base)


@asynccontextmanager
async def running_gateway(settings: Settings, engine_app: FastAPI, callback_app: FastAPI | None = None):
    app = create_app(
        settings,
        engine_transport=httpx.ASGITransport(app=engine_app),
        callback_transport=httpx.ASGITransport(app=callback_app) if callback_app is not None else None,
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://gw",
            headers={"Authorization": f"Bearer {settings.worker_api_key}"},
        ) as client:
            yield app, client


async def wait_for(predicate, timeout: float = 5.0, interval: float = 0.02):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        result = await predicate()
        if result:
            return result
        await asyncio.sleep(interval)
    raise AssertionError("condição não satisfeita dentro do tempo limite")


async def poll_job(client: httpx.AsyncClient, job_id: str, states=("completed", "failed", "cancelled"), timeout: float = 5.0) -> dict:
    async def done():
        r = await client.get(f"/v1/jobs/{job_id}")
        assert r.status_code == 200, r.text
        data = r.json()
        return data if data["status"] in states else None

    return await wait_for(done, timeout=timeout)


@pytest.fixture
def api_key() -> str:
    return API_KEY
