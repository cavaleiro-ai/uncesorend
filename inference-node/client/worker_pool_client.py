"""Cliente de referência para o SERVIDOR 1: escolhe o nó de inferência menos carregado,
faz failover quando um nó responde 503 (busy) ou não responde, e verifica callbacks.

Uso básico (asyncio):

    pool = WorkerPool([
        NodeConfig("https://node1.seudominio.com", "CHAVE_DO_NO_1"),
        NodeConfig("https://node2.seudominio.com", "CHAVE_DO_NO_2"),
    ], callback_secret="SEGREDO_DOS_CALLBACKS")
    await pool.start()                       # inicia a checagem periódica de saúde
    result = await pool.submit_job({
        "job_id": "abc123", "user_id": "u42",
        "messages": [{"role": "user", "content": "Olá"}],
        "params": {"max_tokens": 512},
        "callback_url": "https://servidor1/callbacks/inference",
    })
    print(result.node.name, result.response["status"])

    # no endpoint de callback do servidor 1:
    ok = WorkerPool.verify_callback(secret, raw_body_bytes, request_headers)

Só depende de `httpx`. Copie este arquivo para o projeto do servidor 1 (ou porte para a
linguagem dele: o contrato está em docs/API.md).
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import time
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from typing import Any

import httpx

log = logging.getLogger("worker_pool")


class NoCapacityError(Exception):
    """Nenhum nó aceitou o job (todos ocupados ou fora do ar)."""


class NodeRequestError(Exception):
    """Um nó respondeu com erro definitivo (4xx) — repetir não ajuda."""

    def __init__(self, node: NodeState, status: int, body: Any):
        super().__init__(f"{node.name}: HTTP {status}: {body}")
        self.node, self.status, self.body = node, status, body


@dataclass
class NodeConfig:
    url: str
    api_key: str
    name: str | None = None
    weight: float = 1.0  # >1 prefere este nó quando as cargas empatam


@dataclass
class NodeState:
    config: NodeConfig
    healthy: bool = False
    accepting: bool = False
    load: float = 1.0
    available_slots: int = 0
    capacity: dict[str, Any] = field(default_factory=dict)
    engine_ok: bool = False
    last_check: float = 0.0
    last_error: str | None = None
    consecutive_failures: int = 0

    @property
    def name(self) -> str:
        return self.config.name or self.config.url

    @property
    def url(self) -> str:
        return self.config.url.rstrip("/")

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.config.api_key}"}

    def update_capacity(self, cap: Mapping[str, Any]) -> None:
        self.capacity = dict(cap)
        self.accepting = bool(cap.get("accepting", False))
        self.load = float(cap.get("load", 1.0))
        self.available_slots = int(cap.get("available_slots", 0))


@dataclass
class SubmitResult:
    node: NodeState
    response: dict[str, Any]
    attempts: int


class WorkerPool:
    def __init__(
        self,
        nodes: list[NodeConfig],
        *,
        callback_secret: str | None = None,
        timeout_s: float = 30.0,
        health_interval_s: float = 5.0,
        unhealthy_after_failures: int = 2,
    ):
        if not nodes:
            raise ValueError("informe ao menos um nó")
        self.nodes = [NodeState(config=n) for n in nodes]
        self.callback_secret = callback_secret
        self.health_interval_s = health_interval_s
        self.unhealthy_after_failures = unhealthy_after_failures
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(timeout_s, connect=5.0))
        self._health_task: asyncio.Task | None = None

    # ------------------------------------------------------------------ #
    # ciclo de vida
    # ------------------------------------------------------------------ #
    async def start(self) -> None:
        await self.refresh_health()
        self._health_task = asyncio.create_task(self._health_loop())

    async def stop(self) -> None:
        if self._health_task:
            self._health_task.cancel()
            try:
                await self._health_task
            except asyncio.CancelledError:
                pass
        await self.client.aclose()

    async def _health_loop(self) -> None:
        while True:
            await asyncio.sleep(self.health_interval_s)
            try:
                await self.refresh_health()
            except Exception:  # noqa: BLE001
                log.exception("falha no ciclo de saúde")

    async def refresh_health(self) -> None:
        await asyncio.gather(*(self._check_node(n) for n in self.nodes))

    async def _check_node(self, node: NodeState) -> None:
        node.last_check = time.time()
        try:
            r = await self.client.get(f"{node.url}/v1/health", headers=node.headers, timeout=8.0)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            data = r.json()
            node.update_capacity(data.get("capacity", {}))
            node.engine_ok = data.get("status") == "ok"
            node.healthy = node.engine_ok
            node.last_error = None if node.engine_ok else f"status={data.get('status')}"
            node.consecutive_failures = 0
        except Exception as exc:  # noqa: BLE001
            node.consecutive_failures += 1
            node.last_error = f"{type(exc).__name__}: {exc}"
            if node.consecutive_failures >= self.unhealthy_after_failures:
                node.healthy = False
                node.accepting = False

    # ------------------------------------------------------------------ #
    # escolha do nó
    # ------------------------------------------------------------------ #
    def ranked_nodes(self, *, include_busy: bool = False) -> list[NodeState]:
        """Nós saudáveis ordenados do menos para o mais carregado."""
        candidates = [n for n in self.nodes if n.healthy and (n.accepting or include_busy)]
        candidates.sort(key=lambda n: (n.load / max(n.config.weight, 1e-6), -n.available_slots))
        return candidates

    def status(self) -> list[dict[str, Any]]:
        return [
            {
                "name": n.name, "healthy": n.healthy, "accepting": n.accepting, "load": n.load,
                "available_slots": n.available_slots, "capacity": n.capacity, "last_error": n.last_error,
            }
            for n in self.nodes
        ]

    # ------------------------------------------------------------------ #
    # jobs
    # ------------------------------------------------------------------ #
    async def submit_job(self, job: dict[str, Any], *, max_attempts: int | None = None) -> SubmitResult:
        """Envia o job ao melhor nó; em 503/timeout/erro de rede tenta o próximo."""
        candidates = self.ranked_nodes() or self.ranked_nodes(include_busy=True) or list(self.nodes)
        attempts = 0
        errors: list[str] = []
        for node in candidates[: max_attempts or len(candidates)]:
            attempts += 1
            try:
                r = await self.client.post(f"{node.url}/v1/jobs", json=job, headers=node.headers)
            except httpx.HTTPError as exc:
                node.consecutive_failures += 1
                node.last_error = f"{type(exc).__name__}: {exc}"
                errors.append(f"{node.name}: {node.last_error}")
                continue
            if r.status_code in (200, 202):
                node.consecutive_failures = 0
                return SubmitResult(node=node, response=r.json(), attempts=attempts)
            if r.status_code == 503:
                try:
                    node.update_capacity(r.json().get("capacity") or {})
                except ValueError:
                    node.accepting = False
                errors.append(f"{node.name}: busy")
                continue
            if r.status_code in (502, 504):
                errors.append(f"{node.name}: HTTP {r.status_code}")
                continue
            try:
                body = r.json()
            except ValueError:
                body = r.text
            raise NodeRequestError(node, r.status_code, body)
        raise NoCapacityError("nenhum nó aceitou o job: " + "; ".join(errors))

    async def get_job(self, node: NodeState, job_id: str) -> dict[str, Any]:
        r = await self.client.get(f"{node.url}/v1/jobs/{job_id}", headers=node.headers)
        r.raise_for_status()
        return r.json()

    async def cancel_job(self, node: NodeState, job_id: str) -> dict[str, Any] | None:
        r = await self.client.delete(f"{node.url}/v1/jobs/{job_id}", headers=node.headers)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

    async def wait_job(self, node: NodeState, job_id: str, *, poll_s: float = 1.0, timeout_s: float = 600.0) -> dict[str, Any]:
        """Alternativa ao callback: consulta o job até terminar."""
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            data = await self.get_job(node, job_id)
            if data["status"] in ("completed", "failed", "cancelled"):
                return data
            await asyncio.sleep(poll_s)
        raise TimeoutError(f"job {job_id} não terminou em {timeout_s}s")

    def find_node(self, node_id_or_name: str) -> NodeState | None:
        for n in self.nodes:
            if n.name == node_id_or_name or n.capacity.get("node_id") == node_id_or_name:
                return n
        return None

    # ------------------------------------------------------------------ #
    # streaming (para mostrar tokens em tempo real no frontend)
    # ------------------------------------------------------------------ #
    async def stream_chat(self, messages: list[dict[str, str]], params: dict[str, Any] | None = None,
                          *, user: str | None = None) -> AsyncIterator[str]:
        """Gera texto token a token via /v1/chat/completions (SSE), com failover entre nós."""
        payload: dict[str, Any] = {"messages": messages, "stream": True, **(params or {})}
        if user:
            payload["user"] = user
        candidates = self.ranked_nodes() or self.ranked_nodes(include_busy=True)
        for node in candidates:
            try:
                async with self.client.stream("POST", f"{node.url}/v1/chat/completions", json=payload,
                                              headers=node.headers, timeout=httpx.Timeout(600.0, connect=5.0)) as r:
                    if r.status_code == 503:
                        node.accepting = False
                        continue
                    if r.status_code != 200:
                        body = (await r.aread()).decode("utf-8", "replace")
                        raise NodeRequestError(node, r.status_code, body[:300])
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            return
                        try:
                            obj = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        for choice in obj.get("choices") or []:
                            piece = (choice.get("delta") or {}).get("content")
                            if piece:
                                yield piece
                    return
            except httpx.HTTPError as exc:
                node.last_error = f"{type(exc).__name__}: {exc}"
                continue
        raise NoCapacityError("nenhum nó disponível para streaming")

    # ------------------------------------------------------------------ #
    # callbacks
    # ------------------------------------------------------------------ #
    @staticmethod
    def verify_callback(secret: str, body: bytes, headers: Mapping[str, str], max_skew_s: int = 300) -> bool:
        """Confere X-Timestamp/X-Signature de um callback (mesmo esquema do nó)."""
        lower = {k.lower(): v for k, v in headers.items()}
        ts, sig = lower.get("x-timestamp", ""), lower.get("x-signature", "")
        try:
            ts_int = int(ts)
        except ValueError:
            return False
        if abs(time.time() - ts_int) > max_skew_s:
            return False
        expected = "sha256=" + hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, sig)
