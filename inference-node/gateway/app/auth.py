"""Autenticação por chave de API, allowlist de IP e assinatura HMAC dos callbacks."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import time

from fastapi import HTTPException, Request, status

from .config import Settings


def _client_ip(request: Request, trust_proxy: bool) -> str | None:
    if trust_proxy:
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else None


def _ip_allowed(ip: str | None, allowed: list[str]) -> bool:
    if not allowed:
        return True
    if not ip:
        return False
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for entry in allowed:
        try:
            if "/" in entry:
                if addr in ipaddress.ip_network(entry, strict=False):
                    return True
            elif addr == ipaddress.ip_address(entry):
                return True
        except ValueError:
            continue
    return False


def make_auth_dependency(settings: Settings):
    """Cria a dependência FastAPI que valida `Authorization: Bearer <chave>` (ou `X-API-Key`)."""

    expected = settings.worker_api_key.encode()

    async def require_api_key(request: Request) -> None:
        if not _ip_allowed(_client_ip(request, settings.trust_proxy), settings.allowed_ip_list):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="IP não autorizado")
        header = request.headers.get("authorization", "")
        token = header[7:].strip() if header.lower().startswith("bearer ") else request.headers.get("x-api-key", "")
        if not token or not hmac.compare_digest(token.encode(), expected):
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                detail="chave de API inválida",
                headers={"WWW-Authenticate": "Bearer"},
            )

    return require_api_key


# --------------------------------------------------------------------------- #
# Assinatura dos callbacks (o servidor 1 verifica com verify_signature)
# --------------------------------------------------------------------------- #
def sign_payload(secret: str, body: bytes, timestamp: int | None = None) -> tuple[str, str]:
    """Retorna (timestamp, assinatura). Assinatura = sha256=HMAC(secret, f"{timestamp}." + body)."""
    ts = str(timestamp if timestamp is not None else int(time.time()))
    mac = hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    return ts, f"sha256={mac}"


def verify_signature(secret: str, body: bytes, timestamp: str, signature: str, max_skew_s: int = 300) -> bool:
    """Verificação a ser usada pelo servidor 1 ao receber o callback."""
    try:
        ts = int(timestamp)
    except (TypeError, ValueError):
        return False
    if abs(time.time() - ts) > max_skew_s:
        return False
    _, expected = sign_payload(secret, body, ts)
    return hmac.compare_digest(expected, signature or "")
