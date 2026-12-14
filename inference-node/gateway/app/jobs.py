"""Fila de jobs com prioridade, controle de admissão e execução no motor."""
from __future__ import annotations

import asyncio
import heapq
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .callbacks import CallbackDeliverer
from .config import Settings
from .engine import Engine, EngineError
from .metrics import Metrics
from .models import (
    CallbackState,
    Capacity,
    JobError,
    JobRequest,
    JobResult,
    JobState,
    JobStatus,
    Timings,
)

log = logging.getLogger("gateway.jobs")


def _now() -> datetime:
    return datetime.now(timezone.utc)


class BusyError(Exception):
    """Fila cheia: o servidor 1 deve tentar outro nó."""


@dataclass
class Job:
    request: JobRequest
    node_id: str
    seq: int
    status: JobState = "queued"
    created_at: datetime = field(default_factory=_now)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    result: JobResult | None = None
    error: JobError | None = None
    callback: CallbackState = field(default_factory=CallbackState)
    task: asyncio.Task | None = None
    _t_created: float = field(default_factory=time.perf_counter)

    @property
    def finished(self) -> bool:
        return self.status in ("completed", "failed", "cancelled")

    def to_status(self, position: int | None = None) -> JobStatus:
        return JobStatus(
            job_id=self.request.job_id,
            user_id=self.request.user_id,
            status=self.status,
            node_id=self.node_id,
            position=position,
            created_at=self.created_at,
            started_at=self.started_at,
            finished_at=self.finished_at,
            result=self.result,
            error=self.error,
            metadata=self.request.metadata,
            callback=self.callback,
        )


class JobManager:
    def __init__(self, settings: Settings, engine: Engine, deliverer: CallbackDeliverer, metrics: Metrics):
        self.settings = settings
        self.engine = engine
        self.deliverer = deliverer
        self.metrics = metrics
        self._jobs: dict[str, Job] = {}
        self._heap: list[tuple[int, int, str]] = []  # (-prioridade, seq, job_id)
        self._available = asyncio.Semaphore(0)  # um "ticket" por job enfileirado
        self._slots = asyncio.Semaphore(settings.max_active)  # gerações simultâneas (jobs + passthrough)
        self._active = 0
        self._seq = 0
        self._tasks: list[asyncio.Task] = []
        self._background: set[asyncio.Task] = set()

    # ------------------------------------------------------------------ #
    async def start(self) -> None:
        for i in range(self.settings.max_active):
            self._tasks.append(asyncio.create_task(self._worker_loop(i), name=f"worker-{i}"))
        self._tasks.append(asyncio.create_task(self._janitor(), name="janitor"))

    async def stop(self) -> None:
        for job in self._jobs.values():
            if job.task is not None and not job.task.done():
                job.task.cancel()
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, *self._background, return_exceptions=True)
        self._tasks.clear()

    # ------------------------------------------------------------------ #
    def queued_count(self) -> int:
        return sum(1 for j in self._jobs.values() if j.status == "queued")

    def capacity(self) -> Capacity:
        queued = self.queued_count()
        max_active, max_queue = self.settings.max_active, self.settings.max_queue
        return Capacity(
            max_active=max_active,
            active=self._active,
            queued=queued,
            max_queue=max_queue,
            available_slots=max(0, max_active - self._active),
            accepting=self._accepting(queued),
            load=round((self._active + queued) / (max_active + max_queue), 3),
        )

    def _accepting(self, queued: int | None = None) -> bool:
        """Aceita enquanto (gerações ativas + jobs na fila) < (MAX_ACTIVE + MAX_QUEUE)."""
        queued = self.queued_count() if queued is None else queued
        return (self._active + queued) < (self.settings.max_active + self.settings.max_queue)

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def list(self, status: JobState | None = None, limit: int = 100) -> list[Job]:
        jobs = [j for j in self._jobs.values() if status is None or j.status == status]
        jobs.sort(key=lambda j: j.seq, reverse=True)
        return jobs[:limit]

    def position(self, job: Job) -> int | None:
        if job.status != "queued":
            return None
        ordered = [jid for _, _, jid in sorted(self._heap) if self._jobs.get(jid) and self._jobs[jid].status == "queued"]
        try:
            return ordered.index(job.request.job_id)
        except ValueError:
            return None

    # ------------------------------------------------------------------ #
    def submit(self, req: JobRequest) -> tuple[Job, bool]:
        existing = self._jobs.get(req.job_id)
        if existing is not None:
            return existing, False
        if not self._accepting():
            raise BusyError("nó sem capacidade: gerações ativas e fila no limite")
        total_chars = sum(len(m.content) for m in req.messages)
        if total_chars > self.settings.max_prompt_chars:
            raise ValueError(f"prompt com {total_chars} caracteres excede o limite de {self.settings.max_prompt_chars}")
        self._seq += 1
        job = Job(request=req, node_id=self.settings.node_id, seq=self._seq)
        self._jobs[req.job_id] = job
        heapq.heappush(self._heap, (-req.priority, job.seq, req.job_id))
        self._available.release()
        self.metrics.jobs_queued.set(self.queued_count())
        log.info("job %s aceito (user=%s, prio=%d, fila=%d)", req.job_id, req.user_id, req.priority, self.queued_count())
        return job, True

    async def cancel(self, job_id: str) -> Job | None:
        job = self._jobs.get(job_id)
        if job is None or job.finished:
            return job
        if job.status == "queued":
            job.status = "cancelled"
            job.finished_at = _now()
            job.error = JobError(code="cancelled", message="cancelado pelo cliente antes de iniciar")
            self.metrics.jobs_total.labels(status="cancelled").inc()
            self.metrics.jobs_queued.set(self.queued_count())
            self._schedule_callback(job, "job.cancelled")
        elif job.task is not None:
            job.task.cancel()  # _run trata o CancelledError e marca como cancelled
        return job

    # ------------------------------------------------------------------ #
    @asynccontextmanager
    async def passthrough_slot(self):
        """Reserva um slot de geração para /v1/chat/completions; 503 se não houver slot livre."""
        if self._slots.locked():
            raise BusyError("sem slots livres")
        await self._slots.acquire()
        self._active += 1
        self.metrics.jobs_active.set(self._active)
        try:
            yield
        finally:
            self._active -= 1
            self.metrics.jobs_active.set(self._active)
            self._slots.release()

    # ------------------------------------------------------------------ #
    async def _worker_loop(self, index: int) -> None:
        while True:
            await self._available.acquire()
            if not self._heap:
                continue
            _, _, job_id = heapq.heappop(self._heap)
            job = self._jobs.get(job_id)
            if job is None or job.status != "queued":
                continue  # cancelado enquanto esperava
            await self._slots.acquire()
            self._active += 1
            self.metrics.jobs_active.set(self._active)
            job.task = asyncio.create_task(self._run(job), name=f"job-{job_id}")
            try:
                await asyncio.wait({job.task})
            finally:
                job.task = None
                self._active -= 1
                self.metrics.jobs_active.set(self._active)
                self._slots.release()

    async def _run(self, job: Job) -> None:
        req = job.request
        job.status = "running"
        job.started_at = _now()
        t_start = time.perf_counter()
        queued_ms = int((t_start - job._t_created) * 1000)
        self.metrics.jobs_queued.set(self.queued_count())
        self.metrics.queue_wait.observe(queued_ms / 1000)
        event = "job.failed"
        try:
            out = await self.engine.chat(req.messages, req.params)
            gen_ms = int((time.perf_counter() - t_start) * 1000)
            tps = out.usage.completion_tokens / (gen_ms / 1000) if gen_ms > 0 else 0.0
            job.result = JobResult(
                content=out.content,
                finish_reason=out.finish_reason,
                usage=out.usage,
                timings=Timings(queued_ms=queued_ms, generation_ms=gen_ms, tokens_per_second=round(tps, 2)),
                model=out.model,
            )
            job.status = "completed"
            event = "job.completed"
            self.metrics.generation_time.observe(gen_ms / 1000)
            self.metrics.prompt_tokens.inc(out.usage.prompt_tokens)
            self.metrics.completion_tokens.inc(out.usage.completion_tokens)
            log.info("job %s concluído: %d tokens em %d ms (%.1f tok/s)", req.job_id, out.usage.completion_tokens, gen_ms, tps)
        except asyncio.CancelledError:
            job.status = "cancelled"
            job.error = JobError(code="cancelled", message="cancelado pelo cliente durante a geração")
            event = "job.cancelled"
            log.info("job %s cancelado durante a geração", req.job_id)
        except EngineError as exc:
            job.status = "failed"
            job.error = JobError(code=exc.code, message=str(exc), retryable=exc.retryable)
            log.warning("job %s falhou no motor: %s", req.job_id, exc)
        except Exception as exc:  # noqa: BLE001
            job.status = "failed"
            job.error = JobError(code="internal_error", message=f"{type(exc).__name__}: {exc}", retryable=True)
            log.exception("job %s: erro interno", req.job_id)
        finally:
            job.finished_at = _now()
            self.metrics.jobs_total.labels(status=job.status).inc()
        self._schedule_callback(job, event)

    def _schedule_callback(self, job: Job, event: str) -> None:
        if job.request.callback_url is None:
            return
        task = asyncio.create_task(self.deliverer.deliver(job, event), name=f"callback-{job.request.job_id}")
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _janitor(self) -> None:
        while True:
            await asyncio.sleep(30)
            cutoff = time.time() - self.settings.job_ttl_s
            expired = [
                jid for jid, j in self._jobs.items()
                if j.finished and j.finished_at is not None and j.finished_at.timestamp() < cutoff
            ]
            for jid in expired:
                self._jobs.pop(jid, None)
            if expired:
                log.info("janitor: %d jobs expirados removidos", len(expired))
