"""Cliente da LLM (qualquer servidor com API compatível com OpenAI, ex.: llama-server ou vLLM)."""
from __future__ import annotations

import json
from typing import Iterator

import httpx


class LLMError(Exception):
    def __init__(self, message: str, *, retryable: bool = True, status: int | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.status = status          # HTTP do motor, quando houve resposta


class LLMClient:
    def __init__(self, url: str, model: str = "dolphin", api_key: str = "", timeout_s: float = 600.0,
                 temperature: float = 0.3, top_p: float = 0.95, max_tokens: int = 1024,
                 repeat_penalty: float = 1.2, frequency_penalty: float = 0.5, presence_penalty: float = 0.3):
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.model, self.temperature, self.top_p, self.max_tokens = model, temperature, top_p, max_tokens
        self.repeat_penalty, self.frequency_penalty, self.presence_penalty = repeat_penalty, frequency_penalty, presence_penalty
        self.client = httpx.Client(base_url=url.rstrip("/"), timeout=httpx.Timeout(timeout_s, connect=10.0), headers=headers)
        self.last_finish_reason: str | None = None   # "stop" | "length" (cortado por max_tokens) da última geração

    def health(self) -> bool:
        try:
            return self.client.get("/models", timeout=5.0).status_code == 200
        except httpx.HTTPError:
            return False

    def _payload(self, messages: list[dict], max_tokens: int | None, temperature: float | None, stream: bool,
                 stop: list[str] | None = None) -> dict:
        payload = {
            "model": self.model, "messages": messages, "stream": stream,
            "temperature": self.temperature if temperature is None else temperature,
            "top_p": self.top_p, "max_tokens": max_tokens or self.max_tokens,
            # anti-repetição (impede o loop de degeneração) — padrão OpenAI/vLLM:
            "frequency_penalty": self.frequency_penalty,
            "presence_penalty": self.presence_penalty,
        }
        # extensão do llama.cpp; omitida se REPEAT_PENALTY=0 (gateway OpenAI estrito a rejeita)
        if self.repeat_penalty and self.repeat_penalty > 0:
            payload["repeat_penalty"] = self.repeat_penalty
        if stop:
            payload["stop"] = list(stop)
        return payload

    @staticmethod
    def _http_error(status: int, text: str) -> LLMError:
        return LLMError(f"LLM respondeu HTTP {status}: {text[:300]}",
                        retryable=status in (408, 425, 429, 500, 502, 503, 504), status=status)

    def chat(self, messages: list[dict], *, max_tokens: int | None = None, temperature: float | None = None,
             stop: list[str] | None = None) -> str:
        """Resposta completa (sem streaming). `stop`: sequências em que a geração para (não são incluídas)."""
        try:
            r = self.client.post("/chat/completions", json=self._payload(messages, max_tokens, temperature, False, stop))
        except httpx.HTTPError as exc:
            raise LLMError(f"falha de comunicação com a LLM: {exc!r}") from exc
        if r.status_code != 200:
            raise self._http_error(r.status_code, r.text)
        try:
            choice = r.json()["choices"][0]
            self.last_finish_reason = choice.get("finish_reason")
            return (choice["message"]["content"] or "").strip()
        except (KeyError, IndexError, ValueError) as exc:
            raise LLMError(f"resposta da LLM em formato inesperado: {r.text[:300]}", retryable=False) from exc

    def chat_stream(self, messages: list[dict], *, max_tokens: int | None = None,
                    temperature: float | None = None, stop: list[str] | None = None) -> Iterator[str]:
        """Gera a resposta trecho a trecho (SSE da API OpenAI). ``"".join(...)`` dá o texto completo.
        Fechar o gerador no meio encerra a conexão e o motor aborta a geração."""
        payload = self._payload(messages, max_tokens, temperature, True, stop)
        self.last_finish_reason = None
        try:
            with self.client.stream("POST", "/chat/completions", json=payload) as r:
                if r.status_code != 200:
                    r.read()
                    raise self._http_error(r.status_code, r.text)
                for line in r.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                    except ValueError:
                        continue
                    choices = obj.get("choices") or []
                    if not choices:
                        continue
                    if choices[0].get("finish_reason"):
                        self.last_finish_reason = choices[0]["finish_reason"]
                    delta = (choices[0].get("delta") or {}).get("content")
                    if delta:
                        yield delta
        except httpx.HTTPError as exc:
            raise LLMError(f"falha de comunicação com a LLM: {exc!r}") from exc

    # ---- pedidos crus (rotas compatíveis com a OpenAI): o payload vai como está e a resposta volta como está
    def raw_completion(self, payload: dict) -> dict:
        try:
            r = self.client.post("/chat/completions", json={**payload, "stream": False})
        except httpx.HTTPError as exc:
            raise LLMError(f"falha de comunicação com a LLM: {exc!r}") from exc
        if r.status_code != 200:
            raise self._http_error(r.status_code, r.text)
        try:
            return r.json()
        except ValueError as exc:
            raise LLMError(f"resposta da LLM em formato inesperado: {r.text[:300]}", retryable=False) from exc

    def raw_stream(self, payload: dict) -> Iterator[dict]:
        """Cada chunk SSE do motor como dict. Fechar o gerador aborta a geração."""
        try:
            with self.client.stream("POST", "/chat/completions", json={**payload, "stream": True}) as r:
                if r.status_code != 200:
                    r.read()
                    raise self._http_error(r.status_code, r.text)
                for line in r.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        yield json.loads(data)
                    except ValueError:
                        continue
        except httpx.HTTPError as exc:
            raise LLMError(f"falha de comunicação com a LLM: {exc!r}") from exc

    def close(self) -> None:
        self.client.close()
