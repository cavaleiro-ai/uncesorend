"""Gateway do nó de inferência: API que o servidor 1 chama.

Execução: uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8080
"""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse, StreamingResponse

from .auth import make_auth_dependency
from .callbacks import CallbackDeliverer
from .config import VERSION, Settings
from .engine import Engine, EngineError
from .jobs import BusyError, JobManager
from .metrics import Metrics
from .models import (
    Capacity,
    ChatCompletionRequest,
    ErrorResponse,
    GenerationParams,
    Health,
    JobAccepted,
    JobRequest,
    JobState,
    JobStatus,
)

log = logging.getLogger("gateway")


def create_app(
    settings: Settings | None = None,
    *,
    engine_transport: httpx.AsyncBaseTransport | None = None,
    callback_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    settings = settings or Settings()
    logging.basicConfig(level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    metrics = Metrics()
    engine = Engine(settings, transport=engine_transport)
    deliverer = CallbackDeliverer(settings, metrics, transport=callback_transport)
    manager = JobManager(settings, engine, deliverer, metrics)
    started_at = time.time()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await manager.start()
        log.info("nó %s pronto: motor=%s modelo=%s max_active=%d max_queue=%d",
                 settings.node_id, settings.engine_url, settings.engine_model, settings.max_active, settings.max_queue)
        try:
            yield
        finally:
            await manager.stop()
            await engine.aclose()
            await deliverer.aclose()

    app = FastAPI(
        title="Inference Node Gateway",
        version=VERSION,
        description="API do nó de inferência (Dolphin Mistral 24B via vLLM) chamada pelo servidor 1.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.manager = manager
    app.state.engine = engine
    auth = make_auth_dependency(settings)

    def busy_response(detail: str) -> JSONResponse:
        body = ErrorResponse(error="busy", detail=detail, node_id=settings.node_id, capacity=manager.capacity())
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=body.model_dump(mode="json"),
                            headers={"Retry-After": "5"})

    @app.exception_handler(BusyError)
    async def _busy_handler(_: Request, exc: BusyError):
        return busy_response(str(exc))

    @app.exception_handler(EngineError)
    async def _engine_handler(_: Request, exc: EngineError):
        code = status.HTTP_502_BAD_GATEWAY if exc.retryable else status.HTTP_500_INTERNAL_SERVER_ERROR
        body = ErrorResponse(error=exc.code, detail=str(exc), node_id=settings.node_id)
        return JSONResponse(status_code=code, content=body.model_dump(mode="json"))

    # ------------------------------------------------------------------ #
    # Saúde e capacidade
    # ------------------------------------------------------------------ #
    @app.get("/healthz", include_in_schema=False)
    async def healthz():
        return {"status": "ok", "node_id": settings.node_id}

    @app.get("/v1/health", response_model=Health, dependencies=[Depends(auth)], tags=["node"])
    async def health():
        eng = await engine.health()
        if not eng.reachable:
            state = "degraded"
        elif not eng.model_loaded:
            state = "starting"
        else:
            state = "ok"
        return Health(status=state, node_id=settings.node_id, model=settings.engine_model, version=VERSION,
                      uptime_s=int(time.time() - started_at), engine=eng, capacity=manager.capacity())

    @app.get("/v1/capacity", response_model=Capacity, dependencies=[Depends(auth)], tags=["node"])
    async def capacity():
        return manager.capacity()

    @app.get("/metrics", dependencies=[Depends(auth)], include_in_schema=False)
    async def prometheus_metrics():
        return Response(content=metrics.render(), media_type="text/plain; version=0.0.4; charset=utf-8")

    # ------------------------------------------------------------------ #
    # Jobs assíncronos (fluxo principal: servidor 1 -> nó -> callback)
    # ------------------------------------------------------------------ #
    @app.post("/v1/jobs", response_model=JobAccepted, dependencies=[Depends(auth)], tags=["jobs"],
              status_code=status.HTTP_202_ACCEPTED,
              responses={200: {"model": JobAccepted, "description": "job_id já existia (idempotente)"},
                         503: {"model": ErrorResponse, "description": "nó ocupado: tente outro nó"}})
    async def submit_job(req: JobRequest, response: Response):
        try:
            job, created = manager.submit(req)
        except ValueError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        if not created:
            response.status_code = status.HTTP_200_OK
        pos = manager.position(job)
        return JobAccepted(job_id=job.request.job_id, status=job.status, position=pos if pos is not None else 0,
                           node_id=settings.node_id, created=created)

    @app.get("/v1/jobs", response_model=list[JobStatus], dependencies=[Depends(auth)], tags=["jobs"])
    async def list_jobs(status_filter: JobState | None = Query(default=None, alias="status"),
                        limit: int = Query(default=100, ge=1, le=1000)):
        return [j.to_status(manager.position(j)) for j in manager.list(status_filter, limit)]

    @app.get("/v1/jobs/{job_id}", response_model=JobStatus, dependencies=[Depends(auth)], tags=["jobs"])
    async def get_job(job_id: str):
        job = manager.get(job_id)
        if job is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="job não encontrado (inexistente ou expirado)")
        return job.to_status(manager.position(job))

    @app.delete("/v1/jobs/{job_id}", response_model=JobStatus, dependencies=[Depends(auth)], tags=["jobs"])
    async def cancel_job(job_id: str):
        job = manager.get(job_id)
        if job is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="job não encontrado")
        if job.finished:
            raise HTTPException(status.HTTP_409_CONFLICT, detail=f"job já finalizado com status {job.status}")
        await manager.cancel(job_id)
        return job.to_status(manager.position(job))

    # ------------------------------------------------------------------ #
    # Passthrough síncrono/streaming compatível com OpenAI
    # ------------------------------------------------------------------ #
    @app.post("/v1/chat/completions", dependencies=[Depends(auth)], tags=["openai-compat"],
              responses={503: {"model": ErrorResponse}})
    async def chat_completions(req: ChatCompletionRequest, request: Request):
        params = GenerationParams(
            temperature=req.temperature, top_p=req.top_p, max_tokens=req.max_tokens,
            repetition_penalty=req.repetition_penalty, presence_penalty=req.presence_penalty,
            frequency_penalty=req.frequency_penalty, stop=req.stop, seed=req.seed,
        )
        payload = engine.build_payload(req.messages, params, stream=req.stream)
        if not req.stream:
            async with manager.passthrough_slot():
                code, body = await engine.proxy_json(payload)
            metrics.passthrough_total.labels(result="ok" if code == 200 else "error").inc()
            return JSONResponse(status_code=code, content=body)

        slot = manager.passthrough_slot()
        await slot.__aenter__()
        try:
            gen = engine.stream_lines(payload)
            try:
                first = await gen.__anext__()
            except StopAsyncIteration:
                first = b""
        except BaseException:
            await slot.__aexit__(None, None, None)
            raise

        async def body_iter():
            try:
                yield first
                async for chunk in gen:
                    yield chunk
                metrics.passthrough_total.labels(result="ok").inc()
            finally:
                await slot.__aexit__(None, None, None)

        return StreamingResponse(body_iter(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/v1/models", dependencies=[Depends(auth)], tags=["openai-compat"])
    async def models():
        return {"object": "list", "data": [{"id": settings.engine_model, "object": "model", "owned_by": settings.node_id}]}

    return app
