"""Esquemas (Pydantic) da API do nó de inferência."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

Role = Literal["system", "user", "assistant"]
JobState = Literal["queued", "running", "completed", "failed", "cancelled"]


class Message(BaseModel):
    role: Role
    content: str = Field(max_length=200_000)


class GenerationParams(BaseModel):
    """Parâmetros de amostragem. Campos ausentes usam os padrões do nó."""

    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, gt=0.0, le=1.0)
    max_tokens: int | None = Field(default=None, ge=1)
    repetition_penalty: float | None = Field(default=None, ge=0.5, le=2.0)
    presence_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    frequency_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    stop: list[str] | None = Field(default=None, max_length=8)
    seed: int | None = None


class JobRequest(BaseModel):
    """Job enviado pelo servidor 1. `job_id` é escolhido pelo servidor 1 (idempotente)."""

    job_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_\-:.]+$")
    user_id: str = Field(min_length=1, max_length=128)
    messages: list[Message] = Field(min_length=1)
    params: GenerationParams = Field(default_factory=GenerationParams)
    callback_url: HttpUrl | None = Field(default=None, description="Se informado, o nó faz POST aqui ao terminar")
    priority: int = Field(default=0, ge=-10, le=10, description="Maior = atendido antes")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Devolvido sem alteração no resultado/callback")


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated: bool = Field(default=False, description="True se o motor não informou usage e o nó estimou")


class Timings(BaseModel):
    queued_ms: int = 0
    generation_ms: int = 0
    tokens_per_second: float = 0.0


class JobResult(BaseModel):
    content: str
    finish_reason: str | None = None
    usage: Usage
    timings: Timings
    model: str


class JobError(BaseModel):
    code: str
    message: str
    retryable: bool = False


class CallbackState(BaseModel):
    requested: bool = False
    delivered: bool = False
    attempts: int = 0
    last_error: str | None = None
    delivered_at: datetime | None = None


class JobStatus(BaseModel):
    job_id: str
    user_id: str
    status: JobState
    node_id: str
    position: int | None = Field(default=None, description="Posição na fila (só quando queued; 0 = próximo)")
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    result: JobResult | None = None
    error: JobError | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    callback: CallbackState = Field(default_factory=CallbackState)


class JobAccepted(BaseModel):
    job_id: str
    status: JobState
    position: int
    node_id: str
    created: bool = Field(description="False se o job_id já existia (resposta idempotente)")


class Capacity(BaseModel):
    max_active: int
    active: int
    queued: int
    max_queue: int
    available_slots: int
    accepting: bool = Field(description="False quando a fila está cheia: envie para outro nó")
    load: float = Field(description="(active + queued) / (max_active + max_queue), 0..1")


class EngineHealth(BaseModel):
    reachable: bool
    model_loaded: bool
    latency_ms: int | None = None
    detail: str | None = None


class Health(BaseModel):
    status: Literal["ok", "degraded", "starting"]
    node_id: str
    model: str
    version: str
    uptime_s: int
    engine: EngineHealth
    capacity: Capacity


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None
    node_id: str | None = None
    capacity: Capacity | None = None


class ChatCompletionRequest(BaseModel):
    """Subconjunto da API OpenAI /v1/chat/completions, repassado ao motor (síncrono/streaming)."""

    model_config = ConfigDict(extra="ignore")

    model: str | None = None
    messages: list[Message] = Field(min_length=1)
    stream: bool = False
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, gt=0.0, le=1.0)
    max_tokens: int | None = Field(default=None, ge=1)
    repetition_penalty: float | None = Field(default=None, ge=0.5, le=2.0)
    presence_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    frequency_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    stop: list[str] | None = Field(default=None, max_length=8)
    seed: int | None = None
    user: str | None = Field(default=None, max_length=128)


class CallbackPayload(BaseModel):
    event: Literal["job.completed", "job.failed", "job.cancelled"]
    node_id: str
    sent_at: datetime
    job: JobStatus
