"""Entrega de callbacks (webhooks) assinados ao servidor 1, com retentativas."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING

import httpx

from .auth import sign_payload
from .config import VERSION, Settings
from .metrics import Metrics
from .models import CallbackPayload

if TYPE_CHECKING:  # evita import circular em tempo de execução
    from .jobs import Job

log = logging.getLogger("gateway.callbacks")


class CallbackDeliverer:
    def __init__(self, settings: Settings, metrics: Metrics, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.metrics = metrics
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.callback_timeout_s, connect=5.0),
            transport=transport,
            headers={"User-Agent": f"inference-node/{VERSION}"},
        )

    async def aclose(self) -> None:
        await self.client.aclose()

    async def deliver(self, job: Job, event: str) -> bool:
        url = str(job.request.callback_url)
        job.callback.requested = True
        payload = CallbackPayload(
            event=event,  # type: ignore[arg-type]
            node_id=self.settings.node_id,
            sent_at=datetime.now(timezone.utc),
            job=job.to_status(None),
        )
        body = payload.model_dump_json().encode("utf-8")
        secret = self.settings.effective_callback_secret
        attempts_allowed = self.settings.callback_retries + 1
        for attempt in range(attempts_allowed):
            ts, signature = sign_payload(secret, body)
            headers = {
                "Content-Type": "application/json",
                "X-Node-Id": self.settings.node_id,
                "X-Job-Id": job.request.job_id,
                "X-Event": event,
                "X-Timestamp": ts,
                "X-Signature": signature,
            }
            job.callback.attempts = attempt + 1
            try:
                r = await self.client.post(url, content=body, headers=headers)
                if 200 <= r.status_code < 300:
                    job.callback.delivered = True
                    job.callback.delivered_at = datetime.now(timezone.utc)
                    job.callback.last_error = None
                    self.metrics.callbacks_total.labels(result="delivered").inc()
                    log.info("callback %s entregue (%s) na tentativa %d", job.request.job_id, event, attempt + 1)
                    return True
                job.callback.last_error = f"HTTP {r.status_code}: {r.text[:200]}"
                if 400 <= r.status_code < 500 and r.status_code not in (408, 425, 429):
                    break  # erro do cliente: repetir não vai ajudar
            except httpx.HTTPError as exc:
                job.callback.last_error = f"{type(exc).__name__}: {exc}"
            if attempt + 1 < attempts_allowed:
                await asyncio.sleep(min(2 ** attempt, 30))
        self.metrics.callbacks_total.labels(result="failed").inc()
        log.error("callback %s NÃO entregue após %d tentativa(s): %s", job.request.job_id, job.callback.attempts, job.callback.last_error)
        return False
