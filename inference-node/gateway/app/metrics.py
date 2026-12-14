"""Métricas Prometheus do nó (expostas em GET /metrics)."""
from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.jobs_total = Counter("node_jobs_total", "Jobs finalizados por status", ["status"], registry=self.registry)
        self.jobs_active = Gauge("node_generations_active", "Gerações em andamento (jobs + passthrough)", registry=self.registry)
        self.jobs_queued = Gauge("node_jobs_queued", "Jobs aguardando na fila", registry=self.registry)
        self.queue_wait = Histogram(
            "node_job_queue_wait_seconds", "Tempo de espera na fila",
            buckets=(0.05, 0.1, 0.5, 1, 2, 5, 10, 30, 60, 120, 300), registry=self.registry,
        )
        self.generation_time = Histogram(
            "node_job_generation_seconds", "Tempo de geração no motor",
            buckets=(0.5, 1, 2, 5, 10, 20, 30, 60, 120, 300, 600), registry=self.registry,
        )
        self.prompt_tokens = Counter("node_prompt_tokens_total", "Tokens de prompt processados", registry=self.registry)
        self.completion_tokens = Counter("node_completion_tokens_total", "Tokens gerados", registry=self.registry)
        self.callbacks_total = Counter("node_callbacks_total", "Callbacks por resultado", ["result"], registry=self.registry)
        self.passthrough_total = Counter("node_passthrough_requests_total", "Chamadas a /v1/chat/completions", ["result"], registry=self.registry)
        for status in ("completed", "failed", "cancelled"):
            self.jobs_total.labels(status=status)
        for result in ("delivered", "failed"):
            self.callbacks_total.labels(result=result)

    def render(self) -> bytes:
        return generate_latest(self.registry)
