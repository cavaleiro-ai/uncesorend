"""HTTPS com certificado fixado (pinning) para os PCs da rede local.

O worker de outro PC (firebase-worker) atende http:// e https:// na mesma porta, com um certificado próprio criado
por ele (worker/tls.py). Como nenhuma autoridade assina esse certificado, o chat faz o que o SSH faz com as chaves
de servidor: no primeiro contato guarda o certificado junto com o PC (local_data/chat_engine.json) e daí em diante
só aceita exatamente ele. Um computador no meio do caminho não tem a chave privada do worker e não consegue se
passar por ele. A impressão digital (SHA-256) aparece no card do PC e na aba 🌐 Acesso do painel de lá, para
conferir.

Só para PCs da rede local (IPs privados, 100.64/10 do Tailscale, nomes sem domínio, .local, .lan...). Endereços da
internet (o túnel ngrok) já usam https com certificado de autoridade e continuam conferidos do jeito normal.
"""
from __future__ import annotations

import hashlib
import ipaddress
import ssl
import threading
from urllib.parse import urlsplit

CGNAT = ipaddress.ip_network("100.64.0.0/10")
NOMES_LOCAIS = (".local", ".lan", ".home", ".internal", ".home.arpa", ".ts.net")
_CONTEXTOS: dict[str, ssl.SSLContext] = {}
_TRAVA = threading.Lock()


def impressao(pem: str) -> str:
    """SHA-256 do certificado (DER) em pares hexadecimais: AB:CD:... (igual à do painel do worker)."""
    h = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest().upper()
    return ":".join(h[i:i + 2] for i in range(0, len(h), 2))


def curta(digital: str) -> str:
    """Os 8 primeiros bytes, para comparar a olho com o painel."""
    return ":".join(digital.split(":")[:8])


def rede_local(host: str) -> bool:
    h = (host or "").strip("[]").lower().rstrip(".")
    try:
        a = ipaddress.ip_address(h.split("%", 1)[0])
    except ValueError:
        return bool(h) and ("." not in h or h.endswith(NOMES_LOCAIS))
    if a.version == 6 and a.ipv4_mapped is not None:
        a = a.ipv4_mapped
    return a.is_loopback or a.is_private or a.is_link_local or (a.version == 4 and a in CGNAT)


def loopback(host: str) -> bool:
    h = (host or "").strip("[]").lower()
    if h == "localhost":
        return True
    try:
        return ipaddress.ip_address(h.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def host_porta(root: str) -> tuple[str, int]:
    p = urlsplit(root)
    return p.hostname or "", p.port or (443 if p.scheme == "https" else 80)


def mesmo_endereco(a: str, b: str) -> bool:
    """Mesmo PC e porta, ignorando http/https (o certificado salvo continua valendo)."""
    pa, pb = urlsplit(a), urlsplit(b)
    return bool(pa.hostname) and (pa.hostname, pa.port) == (pb.hostname, pb.port)


def contexto(pem: str) -> ssl.SSLContext:
    """Só aceita este certificado. Não confere o nome: o IP do PC pode mudar (DHCP) e quem garante a identidade é
    o próprio certificado fixado."""
    with _TRAVA:
        ctx = _CONTEXTOS.get(pem)
        if ctx is None:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_REQUIRED
            try:
                ctx.load_verify_locations(cadata=pem)
            except (ssl.SSLError, ValueError):
                pass                       # certificado salvo estragado: sem âncora nenhuma, todo PC é recusado
            _CONTEXTOS[pem] = ctx
        return ctx


def buscar_certificado(host: str, porta: int, timeout: float = 4.0) -> str | None:
    """Certificado que o PC apresenta agora, sem conferir nada (é o primeiro contato). None = não fala https
    (worker antigo, API_TLS=false ou outro chat com --server-only)."""
    try:
        return ssl.get_server_certificate((host, porta), timeout=timeout)
    except (OSError, ssl.SSLError, ValueError):
        return None


def erro_tls(exc: BaseException) -> str | None:
    """'cert' = certificado recusado; 'http' = o endereço não fala https; None = outro problema."""
    texto = str(exc)
    if "CERTIFICATE_VERIFY_FAILED" in texto:
        return "cert"
    if "WRONG_VERSION_NUMBER" in texto or "wrong version number" in texto or "record layer failure" in texto:
        return "http"
    return None
