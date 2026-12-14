"""Configuração do gateway, lida de variáveis de ambiente (ver .env.example)."""
from __future__ import annotations

import socket

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

VERSION = "1.0.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    # Identidade do nó (aparece em respostas e callbacks; use um nome por VPS)
    node_id: str = Field(default_factory=socket.gethostname)

    # Segurança
    worker_api_key: str = Field(min_length=16, description="Chave que o servidor 1 usa para chamar este nó")
    callback_secret: str | None = Field(default=None, description="Segredo HMAC dos callbacks (padrão: WORKER_API_KEY)")
    allowed_ips: str = Field(default="", description="Lista CSV de IPs/CIDRs permitidos (vazio = qualquer IP com a chave)")
    trust_proxy: bool = Field(default=True, description="Usar X-Forwarded-For (quando atrás do Caddy/nginx)")

    # Motor de inferência (vLLM ou qualquer servidor compatível com a API OpenAI)
    engine_url: str = "http://vllm:8000/v1"
    engine_kind: str = Field(default="vllm", pattern="^(vllm|llamacpp|openai)$")
    engine_model: str = "dolphin"
    engine_api_key: str | None = None
    engine_timeout_s: float = 600.0

    # Controle de admissão
    max_active: int = Field(default=8, ge=1, description="Gerações simultâneas enviadas ao motor")
    max_queue: int = Field(default=32, ge=0, description="Jobs aguardando; acima disso responde 503 busy")
    job_ttl_s: int = Field(default=3600, ge=60, description="Por quanto tempo o resultado fica disponível via GET")

    # Limites e padrões de geração
    max_tokens_limit: int = Field(default=4096, ge=1)
    default_max_tokens: int = Field(default=1024, ge=1)
    default_temperature: float = Field(default=0.15, ge=0.0, le=2.0)
    default_top_p: float = Field(default=0.95, gt=0.0, le=1.0)
    default_system_prompt: str | None = None
    max_prompt_chars: int = Field(default=200_000, ge=1000)

    # Callbacks para o servidor 1
    callback_retries: int = Field(default=5, ge=0)
    callback_timeout_s: float = Field(default=15.0, gt=0)

    log_level: str = "INFO"

    @property
    def effective_callback_secret(self) -> str:
        return self.callback_secret or self.worker_api_key

    @property
    def allowed_ip_list(self) -> list[str]:
        return [x.strip() for x in self.allowed_ips.split(",") if x.strip()]
