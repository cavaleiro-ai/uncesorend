"""Exemplo mínimo do SERVIDOR 1 usando o WorkerPool.

Mostra o fluxo completo: frontend -> servidor 1 -> nó (job) -> callback assinado -> servidor 1
identifica o usuário, debita créditos e disponibiliza a resposta para o frontend.

Rodar (a partir da pasta inference-node, com o venv):
    set NODE_URLS=http://127.0.0.1:8090
    set NODE_API_KEYS=chave-do-no
    set CALLBACK_SECRET=chave-do-no
    set PUBLIC_URL=http://127.0.0.1:9000
    .venv\Scripts\python -m uvicorn client.example_server1:app --port 9000

Endpoints de demonstração:
    POST /ask            {"user_id": "alice", "message": "..."}  -> enfileira no melhor nó
    POST /callbacks/inference                                    -> recebe o resultado do nó
    GET  /result/{job_id}                                        -> o que o frontend buscaria
    GET  /users/{user_id}                                        -> créditos
    GET  /nodes                                                  -> estado dos nós
    POST /stream         {"user_id": "alice", "message": "..."}  -> tokens em tempo real (SSE)
"""
from __future__ import annotations

import logging
import math
import os
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .worker_pool_client import NoCapacityError, NodeConfig, WorkerPool

log = logging.getLogger("server1")

NODE_URLS = [u.strip() for u in os.environ.get("NODE_URLS", "http://127.0.0.1:8090").split(",") if u.strip()]
NODE_KEYS = [k.strip() for k in os.environ.get("NODE_API_KEYS", "").split(",")]
CALLBACK_SECRET = os.environ.get("CALLBACK_SECRET", NODE_KEYS[0] if NODE_KEYS else "")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "http://127.0.0.1:9000").rstrip("/")
CREDITS_PER_1K_TOKENS = float(os.environ.get("CREDITS_PER_1K_TOKENS", "1"))

# "banco de dados" de demonstração
USERS: dict[str, dict[str, Any]] = {"alice": {"credits": 100.0}, "bob": {"credits": 5.0}}
PENDING: dict[str, dict[str, Any]] = {}   # job_id -> {user_id, node}
RESULTS: dict[str, dict[str, Any]] = {}   # job_id -> resposta pronta para o frontend

pool = WorkerPool(
    [NodeConfig(url, NODE_KEYS[i] if i < len(NODE_KEYS) else NODE_KEYS[-1], name=f"node{i + 1}") for i, url in enumerate(NODE_URLS)],
    callback_secret=CALLBACK_SECRET,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await pool.start()
    yield
    await pool.stop()


app = FastAPI(title="Exemplo servidor 1", lifespan=lifespan)


class Ask(BaseModel):
    user_id: str
    message: str
    system_prompt: str | None = None
    max_tokens: int = 512


@app.post("/ask")
async def ask(body: Ask):
    user = USERS.get(body.user_id)
    if user is None:
        raise HTTPException(404, "usuário desconhecido")
    if user["credits"] <= 0:
        raise HTTPException(402, "sem créditos")
    job_id = uuid.uuid4().hex
    messages = ([{"role": "system", "content": body.system_prompt}] if body.system_prompt else []) + [
        {"role": "user", "content": body.message}
    ]
    try:
        res = await pool.submit_job({
            "job_id": job_id,
            "user_id": body.user_id,
            "messages": messages,
            "params": {"max_tokens": body.max_tokens},
            "callback_url": f"{PUBLIC_URL}/callbacks/inference",
            "metadata": {"origem": "exemplo"},
        })
    except NoCapacityError as exc:
        raise HTTPException(503, f"todos os nós ocupados: {exc}") from exc
    PENDING[job_id] = {"user_id": body.user_id, "node": res.node.name}
    return {"job_id": job_id, "node": res.node.name, "position": res.response.get("position"), "attempts": res.attempts}


@app.post("/callbacks/inference")
async def inference_callback(request: Request):
    raw = await request.body()
    if not WorkerPool.verify_callback(CALLBACK_SECRET, raw, request.headers):
        raise HTTPException(401, "assinatura inválida")
    payload = await request.json()
    job = payload["job"]
    job_id = job["job_id"]
    pending = PENDING.pop(job_id, None)
    if pending is None:
        log.warning("callback para job desconhecido/duplicado %s", job_id)
        return {"ok": True, "ignored": True}   # 200 evita retentativas do nó
    user_id = pending["user_id"]
    if payload["event"] == "job.completed":
        usage = job["result"]["usage"]
        cost = math.ceil(usage["total_tokens"] / 1000 * CREDITS_PER_1K_TOKENS * 100) / 100
        USERS[user_id]["credits"] = round(USERS[user_id]["credits"] - cost, 2)
        RESULTS[job_id] = {"user_id": user_id, "status": "ok", "answer": job["result"]["content"],
                           "tokens": usage, "cost": cost, "node": payload["node_id"],
                           "tokens_per_second": job["result"]["timings"]["tokens_per_second"]}
        log.info("job %s do usuário %s: -%s créditos (%s tokens)", job_id, user_id, cost, usage["total_tokens"])
    else:
        RESULTS[job_id] = {"user_id": user_id, "status": payload["event"], "error": job.get("error")}
        log.warning("job %s do usuário %s terminou com %s: %s", job_id, user_id, payload["event"], job.get("error"))
    # aqui o servidor 1 real enviaria a resposta ao frontend (websocket, push, etc.)
    return {"ok": True}


@app.get("/result/{job_id}")
async def result(job_id: str):
    if job_id in RESULTS:
        return RESULTS[job_id]
    if job_id in PENDING:
        return {"status": "pending", **PENDING[job_id]}
    raise HTTPException(404, "job desconhecido")


@app.get("/users/{user_id}")
async def user(user_id: str):
    if user_id not in USERS:
        raise HTTPException(404)
    return {"user_id": user_id, **USERS[user_id]}


@app.get("/nodes")
async def nodes():
    return pool.status()


@app.post("/stream")
async def stream(body: Ask):
    if body.user_id not in USERS:
        raise HTTPException(404, "usuário desconhecido")
    messages = [{"role": "user", "content": body.message}]

    async def gen():
        try:
            async for piece in pool.stream_chat(messages, {"max_tokens": body.max_tokens}, user=body.user_id):
                yield f"data: {piece}\n\n"
        except NoCapacityError as exc:
            yield f"event: error\ndata: {exc}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
