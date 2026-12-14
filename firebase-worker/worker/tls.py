"""HTTPS na rede de casa, na MESMA porta da API (8790).

Por que na mesma porta: o worker olha o primeiro byte de cada conexão. 0x16 é o começo de um handshake TLS; qualquer
outra coisa é HTTP comum. Assim o ngrok (que fala HTTP com 127.0.0.1), o Cline, o Continue e quem já usa
``http://IP:8790`` continuam funcionando, e quem quiser criptografia usa ``https://IP:8790`` sem regra nova de
firewall.

O certificado é próprio, gerado na primeira vez em ``<LOCAL_DATA_DIR>/tls/`` (chave EC P-256, validade de 10 anos).
Não há autoridade certificadora: os clientes do projeto (o chat e o cofre) FIXAM o certificado (pinning). Na primeira
conexão o chat guarda o certificado junto com o PC e mostra a impressão digital (SHA-256), que também aparece no painel
(aba 🌐 Acesso) para conferir. Depois disso só aceitam exatamente o mesmo certificado: outro computador no meio do
caminho não consegue se passar pelo worker.

TLS 1.2 ou 1.3 (1.3 quando o cliente aceita: o do Python aceita), sempre com troca de chaves efêmera (ECDHE): quem
gravar o tráfego hoje não consegue decifrá-lo depois, nem roubando a chave do certificado.
"""
from __future__ import annotations

import datetime
import hashlib
import ipaddress
import logging
import socket
import ssl
from pathlib import Path

log = logging.getLogger("worker.tls")

PASTA = "tls"
CERTIFICADO = "certificado.pem"
CHAVE = "chave.pem"
ESPERA_S = 15.0           # tempo máximo para o cliente mandar o 1º byte e concluir o handshake
BYTE_TLS = 0x16           # ContentType "handshake" do registro TLS
OP_LIMPAR_TEXTO = 0x2     # SSL_OP_CLEANSE_PLAINTEXT do OpenSSL 3 (o módulo ssl do Python não tem o nome)


def pasta_tls(local_data_dir: str) -> Path:
    return Path(local_data_dir) / PASTA


def impressao_digital(pem: str) -> str:
    """SHA-256 do certificado (DER) em pares hexadecimais: AB:CD:..."""
    h = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest().upper()
    return ":".join(h[i:i + 2] for i in range(0, len(h), 2))


def impressao_curta(digital: str) -> str:
    """Os 8 primeiros bytes, para mostrar e comparar a olho (16 dígitos já tornam inviável forjar outro igual)."""
    return ":".join(digital.split(":")[:8])


def ips_locais() -> list[str]:
    ips = {"127.0.0.1"}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:   # não envia nada: só descobre a interface
            s.connect(("192.168.0.1", 9))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ips)


def gerar(pasta: Path) -> tuple[Path, Path]:
    """Cria a chave e o certificado autoassinado. A chave privada só serve para este worker provar quem é; ela não
    decifra conversas antigas (a troca de chaves é efêmera)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    pasta.mkdir(parents=True, exist_ok=True)
    chave = ec.generate_private_key(ec.SECP256R1())
    pub = chave.public_key()
    host = socket.gethostname() or "worker"
    nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"uncesorend worker {host}"[:64])])
    alternativos: list[x509.GeneralName] = [x509.DNSName("localhost")]
    try:
        alternativos.append(x509.DNSName(host.encode("idna").decode("ascii")))
    except UnicodeError:
        pass
    for ip in ips_locais():
        alternativos.append(x509.IPAddress(ipaddress.ip_address(ip)))
    agora = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(nome).issuer_name(nome)
            .public_key(pub)
            .serial_number(x509.random_serial_number())
            .not_valid_before(agora - datetime.timedelta(days=1))
            .not_valid_after(agora + datetime.timedelta(days=3650))
            # autoassinado e usado como a própria âncora de confiança pelos clientes (pinning)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
                                         data_encipherment=False, key_agreement=False, key_cert_sign=True,
                                         crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectAlternativeName(alternativos), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(pub), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(pub), critical=False)
            .sign(chave, hashes.SHA256()))
    caminho_chave, caminho_cert = pasta / CHAVE, pasta / CERTIFICADO
    caminho_chave.write_bytes(chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                  serialization.NoEncryption()))
    caminho_cert.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return caminho_cert, caminho_chave


def garantir(local_data_dir: str) -> tuple[Path, Path] | None:
    """Certificado e chave deste worker (cria na primeira vez). None se não deu: o worker segue só com HTTP."""
    pasta = pasta_tls(local_data_dir)
    cert, chave = pasta / CERTIFICADO, pasta / CHAVE
    if cert.exists() and chave.exists():
        return cert, chave
    try:
        cert, chave = gerar(pasta)
    except ImportError:
        log.warning("HTTPS desligado: falta o pacote 'cryptography' (rode o instalar.bat de novo)")
        return None
    except (OSError, ValueError) as exc:
        log.warning("HTTPS desligado: não deu para criar o certificado (%s)", type(exc).__name__)
        return None
    log.info("certificado HTTPS criado em %s (impressão digital %s)", cert.parent,
             impressao_curta(impressao_digital(cert.read_text(encoding="ascii"))))
    return cert, chave


def impressao_do_arquivo(cert: Path) -> str | None:
    try:
        return impressao_digital(cert.read_text(encoding="ascii"))
    except (OSError, ValueError):
        return None


def contexto_servidor(cert: Path, chave: Path) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(cert), str(chave))
    if ssl.OPENSSL_VERSION_INFO >= (3, 0):
        ctx.options |= OP_LIMPAR_TEXTO      # o OpenSSL apaga dos buffers dele o texto já decifrado
    return ctx


def talvez_tls(sock: socket.socket, ctx: ssl.SSLContext) -> socket.socket | None:
    """Olha o 1º byte sem consumi-lo: TLS -> faz o handshake e devolve o socket cifrado; HTTP -> devolve o mesmo
    socket. None = o cliente sumiu, demorou demais ou o handshake falhou (a conexão é descartada)."""
    anterior = sock.gettimeout()
    sock.settimeout(ESPERA_S)
    try:
        primeiro = sock.recv(1, socket.MSG_PEEK)
    except OSError:
        return None
    if not primeiro:
        return None
    if primeiro[0] != BYTE_TLS:
        sock.settimeout(anterior)
        return sock
    try:
        cifrado = ctx.wrap_socket(sock, server_side=True)      # handshake aqui, na thread desta conexão
    except (ssl.SSLError, OSError, ValueError) as exc:
        log.debug("handshake TLS recusado (%s)", type(exc).__name__)
        return None
    if cifrado.version() is None:                               # o cliente caiu antes do handshake
        cifrado.close()
        return None
    cifrado.settimeout(anterior)
    return cifrado


def encerrar(cifrado: ssl.SSLSocket) -> None:
    """Fecha avisando o cliente (close_notify): respostas sem Content-Length (streaming) terminam limpas também
    no curl. Espera no máximo 1 s pela confirmação do outro lado."""
    try:
        cifrado.settimeout(1.0)
        cifrado.unwrap()
    except (OSError, ValueError):
        pass
    finally:
        cifrado.close()
