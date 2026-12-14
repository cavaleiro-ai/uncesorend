"""Testes do HTTPS na rede local (worker/tls.py + api_server): certificado próprio criado uma vez, http e https na
MESMA porta, certificado fixado (outro certificado é recusado), cliente parado ou handshake pela metade não trava
ninguém, modo volátil por https, fim de conexão limpo (close_notify) e a regra API_LAN_REQUIRE_TLS."""
from __future__ import annotations

import datetime
import ipaddress
import os
import socket
import ssl
import sys
import time
from pathlib import Path

import httpx
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from test_agent import make_settings  # noqa: E402
from test_openai import RawLLM  # noqa: E402
from test_volatil import VOL, MotorFalso, corpo, esperar, texto_do_stream  # noqa: E402
from worker import api_server, tls, verificacoes_sistema, volatil  # noqa: E402
from worker.api_server import ApiService, serve  # noqa: E402
from worker.engine_boot import find_free_port  # noqa: E402

WID = 555555555555555555
H = {"Authorization": "Bearer segredo"}


def fixado(pem: str) -> ssl.SSLContext:
    """Como o chat e o cofre conectam: só aceitam exatamente este certificado (o IP não importa)."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_verify_locations(cadata=pem)
    return ctx


def fechada_pelo_worker(s: socket.socket) -> bool:
    s.settimeout(5)
    try:
        return s.recv(1) == b""
    except (ConnectionResetError, ConnectionAbortedError):
        return True


@pytest.fixture
def servidor(tmp_path, monkeypatch):
    monkeypatch.setattr(verificacoes_sistema, "verificar", lambda: [])
    abertos = []

    def _abrir(llm=None, motor: MotorFalso | None = None, **over):
        if motor is not None:
            over["engine_url"] = motor.url
        s = make_settings(tmp_path, **over)
        svc = ApiService(s, llm or RawLLM("ok"), WID, max_active=2)
        port = find_free_port(20160 + 7 * len(abertos))
        server = serve(svc, "127.0.0.1", port)
        abertos.append(server)
        cert = Path(s.local_data_dir) / "tls" / "certificado.pem"
        return svc, server, port, (cert.read_text(encoding="ascii") if cert.exists() else "")

    yield _abrir
    for server in abertos:
        server.shutdown()
        server.server_close()


# ------------------------------------------------------------------ certificado
def test_certificado_criado_uma_vez(tmp_path):
    from cryptography import x509
    from cryptography.x509.oid import ExtendedKeyUsageOID

    par = tls.garantir(str(tmp_path))
    assert par is not None
    cert, chave = par
    pem = cert.read_text(encoding="ascii")
    digital = tls.impressao_digital(pem)
    assert len(digital.split(":")) == 32 and tls.impressao_curta(digital) == digital[:23]
    assert tls.garantir(str(tmp_path)) == par and tls.impressao_do_arquivo(cert) == digital   # reaproveita
    c = x509.load_pem_x509_certificate(pem.encode())
    san = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert "localhost" in san.get_values_for_type(x509.DNSName)
    assert ipaddress.ip_address("127.0.0.1") in san.get_values_for_type(x509.IPAddress)
    assert c.not_valid_after_utc - c.not_valid_before_utc > datetime.timedelta(days=3600)
    assert ExtendedKeyUsageOID.SERVER_AUTH in c.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert b"PRIVATE KEY" in chave.read_bytes() and b"PRIVATE" not in cert.read_bytes()


def test_mesma_porta_http_e_https(servidor):
    svc, server, port, pem = servidor()
    r1 = httpx.get(f"http://127.0.0.1:{port}/v1/health", headers=H, timeout=10)
    r2 = httpx.get(f"https://127.0.0.1:{port}/v1/health", headers=H, timeout=10, verify=fixado(pem))
    assert r1.status_code == r2.status_code == 200
    assert r2.json()["tls"] == {"enabled": True, "fingerprint": tls.impressao_digital(pem), "lan_require_tls": False}
    # o worker apresenta exatamente o certificado do arquivo (o que o chat fixa e o painel mostra)
    visto = ssl.get_server_certificate(("127.0.0.1", port), timeout=5)
    assert tls.impressao_digital(visto) == tls.impressao_digital(pem)
    with socket.create_connection(("127.0.0.1", port), timeout=5) as raw:
        with fixado(pem).wrap_socket(raw) as s:
            assert s.version() == "TLSv1.3"


def test_outro_certificado_e_recusado(servidor, tmp_path):
    svc, server, port, pem = servidor()
    outro = tls.gerar(tmp_path / "outro")[0].read_text(encoding="ascii")
    with pytest.raises(httpx.ConnectError, match="CERTIFICATE_VERIFY_FAILED"):
        httpx.get(f"https://127.0.0.1:{port}/healthz", timeout=10, verify=fixado(outro))
    with pytest.raises(httpx.ConnectError):        # e quem confia só nas autoridades do sistema também não aceita
        httpx.get(f"https://127.0.0.1:{port}/healthz", timeout=10)
    assert httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=10).status_code == 200   # o worker segue no ar


# ------------------------------------------------------------------ robustez
def test_cliente_parado_nao_trava_os_outros(servidor, monkeypatch):
    monkeypatch.setattr(tls, "ESPERA_S", 1.0)
    svc, server, port, pem = servidor()
    parados = [socket.create_connection(("127.0.0.1", port)) for _ in range(3)]   # conectam e não mandam nada
    meio = socket.create_connection(("127.0.0.1", port))
    meio.sendall(b"\x16\x03\x01\x02\x00")                                          # handshake TLS pela metade
    try:
        t0 = time.monotonic()
        assert httpx.get(f"https://127.0.0.1:{port}/healthz", verify=fixado(pem), timeout=10).status_code == 200
        assert httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=10).status_code == 200
        assert time.monotonic() - t0 < 1.0
        assert all(fechada_pelo_worker(s) for s in parados + [meio])             # largadas depois de ESPERA_S
    finally:
        for s in parados + [meio]:
            s.close()


def test_lixo_com_cara_de_tls_nao_derruba(servidor):
    svc, server, port, pem = servidor()
    for _ in range(3):
        with socket.create_connection(("127.0.0.1", port)) as s:
            s.sendall(b"\x16" + os.urandom(300))
            assert fechada_pelo_worker(s)
    assert httpx.get(f"https://127.0.0.1:{port}/healthz", verify=fixado(pem), timeout=10).status_code == 200


def test_fim_da_conexao_avisa_o_cliente(servidor):
    """O worker manda close_notify ao terminar: respostas sem Content-Length (streaming) acabam sem 'EOF inesperado'."""
    svc, server, port, pem = servidor()
    with socket.create_connection(("127.0.0.1", port), timeout=5) as raw:
        with fixado(pem).wrap_socket(raw, suppress_ragged_eofs=False) as s:
            s.sendall(b"GET /healthz HTTP/1.1\r\nHost: worker\r\n\r\n")
            dados = b""
            while parte := s.recv(4096):          # sem close_notify isto levantaria ssl.SSLEOFError
                dados += parte
    assert dados.startswith(b"HTTP/1.0 200") and dados.endswith(b'{"status": "ok"}')


# ------------------------------------------------------------------ modo volátil por https
def test_volatil_por_https(servidor):
    motor = MotorFalso()
    try:
        svc, server, port, pem = servidor(RawLLM("resposta cifrada", "outra cifrada"), motor)
        ctx = fixado(pem)
        d = httpx.get(f"https://127.0.0.1:{port}/v1/volatil", headers=H, verify=ctx, timeout=30).json()
        assert d["tls"] == {"disponivel": True, "nesta_conexao": True}
        assert volatil.CIFRADA in d["garantias"] and not any("sem criptografia" in x for x in d["limites"])
        d2 = httpx.get(f"http://127.0.0.1:{port}/v1/volatil", headers=H, timeout=30).json()
        assert d2["tls"] == {"disponivel": True, "nesta_conexao": False}
        assert volatil.CIFRADA not in d2["garantias"] and any("use https://" in x for x in d2["limites"])
        antes = len(motor.limpezas)
        with httpx.Client(base_url=f"https://127.0.0.1:{port}/v1", headers=H, verify=ctx, timeout=30) as cli:
            with cli.stream("POST", "/chat/completions", json=corpo(stream=True), headers=VOL) as r:
                assert r.status_code == 200 and r.headers.get("x-volatil") == "1"
                assert texto_do_stream(r) == "resposta cifrada"
            r = cli.post("/chat/completions", json=corpo(), headers=VOL)
            assert r.status_code == 200 and r.json()["choices"][0]["message"]["content"] == "outra cifrada"
        assert esperar(lambda: motor.limpezas[antes:] == [0, 0])          # o slot foi limpo depois de cada uma
    finally:
        motor.fechar()


# ------------------------------------------------------------------ exigir https da rede
def test_eh_local():
    assert api_server._eh_local("127.0.0.1") and api_server._eh_local("::1")
    assert api_server._eh_local("192.168.0.20", "192.168.0.20")      # o PC chamando o próprio IP de rede
    assert not api_server._eh_local("192.168.0.31", "192.168.0.20")
    assert not api_server._eh_local("lixo")


def test_exigir_https_da_rede(servidor, monkeypatch):
    svc, server, port, pem = servidor(api_lan_require_tls=True)
    assert httpx.get(f"http://127.0.0.1:{port}/v1/health", headers=H, timeout=10).status_code == 200  # este PC
    monkeypatch.setattr(api_server, "_eh_local", lambda ip, proprio=None: False)   # finge um pedido de outro PC
    r = httpx.get(f"http://127.0.0.1:{port}/v1/models", headers=H, timeout=10)
    assert r.status_code == 403 and r.json()["error"]["code"] == "tls_required"
    r = httpx.get(f"http://127.0.0.1:{port}/v1/health", headers=H, timeout=10)
    assert r.status_code == 403 and r.json()["error"] == "tls_required"
    r = httpx.get(f"https://127.0.0.1:{port}/v1/health", headers=H, verify=fixado(pem), timeout=10)
    assert r.status_code == 200 and r.json()["tls"]["lan_require_tls"] is True


# ------------------------------------------------------------------ quando não dá para ligar
def test_api_tls_false_nao_cria_nada(servidor, tmp_path):
    svc, server, port, pem = servidor(api_tls=False)
    assert server.tls_ctx is None and pem == "" and not (tmp_path / "data" / "tls").exists()
    assert httpx.get(f"http://127.0.0.1:{port}/v1/health", headers=H, timeout=10).json()["tls"]["enabled"] is False


def test_sem_cryptography_segue_so_http(servidor, monkeypatch):
    def sem_pacote(pasta):
        raise ImportError("cryptography")

    monkeypatch.setattr(tls, "gerar", sem_pacote)
    svc, server, port, pem = servidor()
    assert server.tls_ctx is None and svc.tls_impressao is None
    assert httpx.get(f"http://127.0.0.1:{port}/v1/health", headers=H, timeout=10).json()["tls"]["enabled"] is False


def test_certificado_estragado_segue_so_http(servidor, tmp_path):
    pasta = tmp_path / "data" / "tls"
    pasta.mkdir(parents=True)
    (pasta / "certificado.pem").write_text("lixo", encoding="ascii")
    (pasta / "chave.pem").write_text("lixo", encoding="ascii")
    svc, server, port, pem = servidor()
    assert server.tls_ctx is None and svc.tls_impressao is None
    assert httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=10).status_code == 200
