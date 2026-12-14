"""Cliente do motor de inferência (vLLM ou qualquer servidor compatível com a API OpenAI)."""
from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

import httpx

from .config import Settings
from .models import EngineHealth, GenerationParams, Message, Usage


class EngineError(Exception):
    def __init__(self, message: str, *, status: int | None = None, retryable: bool = False, code: str = "engine_error"):
        super().__init__(message)
        self.status = status
        self.retryable = retryable
        self.code = code


@dataclass
class ChatOutput:
    content: str
    finish_reason: str | None
    usage: Usage
    model: str


class Engine:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.kind = settings.engine_kind
        self.model = settings.engine_model
        headers = {"Authorization": f"Bearer {settings.engine_api_key}"} if settings.engine_api_key else {}
        self.client = httpx.AsyncClient(
            base_url=settings.engine_url.rstrip("/"),
            timeout=httpx.Timeout(settings.engine_timeout_s, connect=10.0),
            headers=headers,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self.client.aclose()

    # ------------------------------------------------------------------ #
    async def health(self) -> EngineHealth:
        t0 = time.perf_counter()
        try:
            r = await self.client.get("/models", timeout=5.0)
        except httpx.HTTPError as exc:
            return EngineHealth(reachable=False, model_loaded=False, detail=type(exc).__name__)
        latency = int((time.perf_counter() - t0) * 1000)
        if r.status_code != 200:
            return EngineHealth(reachable=True, model_loaded=False, latency_ms=latency, detail=f"HTTP {r.status_code}")
        try:
            data = r.json().get("data") or []
        except ValueError:
            data = []
        return EngineHealth(reachable=True, model_loaded=bool(data), latency_ms=latency)

    # ------------------------------------------------------------------ #
    def build_payload(self, messages: list[Message], params: GenerationParams, *, stream: bool) -> dict:
        s = self.settings
        msgs = [m.model_dump() for m in messages]
        if s.default_system_prompt and not any(m["role"] == "system" for m in msgs):
            msgs.insert(0, {"role": "system", "content": s.default_system_prompt})
        max_tokens = min(params.max_tokens or s.default_max_tokens, s.max_tokens_limit)
        payload: dict = {
            "model": self.model,
            "messages": msgs,
            "stream": stream,
            "temperature": s.default_temperature if params.temperature is None else params.temperature,
            "top_p": s.default_top_p if params.top_p is None else params.top_p,
            "max_tokens": max_tokens,
        }
        if params.repetition_penalty is not None:
            key = "repeat_penalty" if self.kind == "llamacpp" else "repetition_penalty"
            payload[key] = params.repetition_penalty
        for key in ("presence_penalty", "frequency_penalty", "stop", "seed"):
            value = getattr(params, key)
            if value is not None:
                payload[key] = value
        if stream:
            payload["stream_options"] = {"include_usage": True}
        return payload

    # ------------------------------------------------------------------ #
    async def chat(
        self,
        messages: list[Message],
        params: GenerationParams,
        on_delta: Callable[[str], Awaitable[None]] | None = None,
    ) -> ChatOutput:
        """Gera a resposta completa consumindo o stream do motor (permite cancelamento imediato)."""
        payload = self.build_payload(messages, params, stream=True)
        parts: list[str] = []
        finish_reason: str | None = None
        usage_raw: dict | None = None
        timings: dict | None = None
        model = self.model
        try:
            async with self.client.stream("POST", "/chat/completions", json=payload) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode("utf-8", "replace")
                    raise EngineError(
                        f"motor respondeu HTTP {resp.status_code}: {body[:500]}",
                        status=resp.status_code,
                        retryable=resp.status_code in (408, 425, 429, 500, 502, 503, 504),
                        code="engine_http_error",
                    )
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if obj.get("usage"):
                        usage_raw = obj["usage"]
                    if obj.get("timings"):
                        timings = obj["timings"]
                    if obj.get("model"):
                        model = obj["model"]
                    for choice in obj.get("choices") or []:
                        piece = (choice.get("delta") or {}).get("content")
                        if piece:
                            parts.append(piece)
                            if on_delta is not None:
                                await on_delta(piece)
                        if choice.get("finish_reason"):
                            finish_reason = choice["finish_reason"]
        except httpx.HTTPError as exc:
            raise EngineError(f"falha de comunicação com o motor: {exc!r}", retryable=True, code="engine_unreachable") from exc

        content = "".join(parts)
        if usage_raw:
            usage = Usage(
                prompt_tokens=int(usage_raw.get("prompt_tokens") or 0),
                completion_tokens=int(usage_raw.get("completion_tokens") or 0),
                total_tokens=int(usage_raw.get("total_tokens") or 0),
            )
        elif timings and ("predicted_n" in timings or "prompt_n" in timings):
            p, c = int(timings.get("prompt_n") or 0), int(timings.get("predicted_n") or 0)
            usage = Usage(prompt_tokens=p, completion_tokens=c, total_tokens=p + c)
        else:
            p = sum(len(m.content) for m in messages) // 4
            usage = Usage(prompt_tokens=p, completion_tokens=len(parts), total_tokens=p + len(parts), estimated=True)
        return ChatOutput(content=content, finish_reason=finish_reason, usage=usage, model=model)

    # ------------------------------------------------------------------ #
    async def proxy_json(self, payload: dict) -> tuple[int, dict]:
        """Repasse síncrono (sem streaming) de /chat/completions."""
        try:
            r = await self.client.post("/chat/completions", json=payload)
        except httpx.HTTPError as exc:
            raise EngineError(f"falha de comunicação com o motor: {exc!r}", retryable=True, code="engine_unreachable") from exc
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, {"error": r.text[:500]}

    async def stream_lines(self, payload: dict) -> AsyncIterator[bytes]:
        """Repasse do stream SSE do motor. Lança EngineError antes do primeiro item se o motor recusar."""
        try:
            async with self.client.stream("POST", "/chat/completions", json=payload) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode("utf-8", "replace")
                    raise EngineError(
                        f"motor respondeu HTTP {resp.status_code}: {body[:500]}",
                        status=resp.status_code,
                        retryable=resp.status_code >= 500,
                        code="engine_http_error",
                    )
                async for chunk in resp.aiter_bytes():
                    yield chunk
        except httpx.HTTPError as exc:
            raise EngineError(f"falha de comunicação com o motor: {exc!r}", retryable=True, code="engine_unreachable") from exc
