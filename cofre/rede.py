"""Rede do cofre: usada SÓ pela conversa, e só com PCs da rede local (requisito 9).

As notas nunca importam este arquivo. A conversa precisa falar com o modelo, então:
- só endereços de loopback, rede privada (10/8, 172.16/12, 192.168/16, fc00::/7), link-local ou 100.64/10
  (Tailscale). ngrok e qualquer endereço da internet são recusados: o conteúdo não sai da rede;
- https:// (worker com API_TLS) só com o certificado que o chat fixou para aquele PC (local_data/chat_engine.json).
  O handshake só aceita esse certificado e, antes do primeiro byte do pedido, o cofre ainda confere a impressão
  digital SHA-256 dele: certificado diferente = nada é enviado. https sem certificado fixado é recusado;
- http:// continua aceito na rede local (worker antigo, outro chat com --server-only), com aviso na tela;
- o nome é resolvido uma vez e a conexão vai para o IP conferido (sem reresolver: evita DNS rebinding);
- HTTP mínimo sobre socket: o corpo sai direto do buffer travado (sendall da memoryview) e a resposta entra
  direto em buffer travado (recv_into), sem passar pelos buffers internos do http.client. Com TLS o OpenSSL
  cifra e decifra no lugar e, com SSL_OP_CLEANSE_PLAINTEXT (OpenSSL 3), apaga dos buffers dele o texto decifrado
  logo depois de entregá-lo;
- nada é gravado e não há proxy, cache nem cookies.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import socket
import ssl
from dataclasses import dataclass
from urllib.parse import urlsplit

from .memoria import BufferSeguro, com_capacidade, zerar_bytes

CGNAT = ipaddress.ip_network("100.64.0.0/10")
LEITURA = 64 * 1024
OP_LIMPAR_TEXTO = 0x2       # SSL_OP_CLEANSE_PLAINTEXT do OpenSSL 3 (o módulo ssl do Python não tem o nome)


class DestinoProibido(ValueError):
    """Endereço fora da rede local (ngrok, internet) ou https sem certificado fixado: o modo volátil não aceita."""


class ErroDeRede(RuntimeError):
    pass


class ErroDeConexaoSegura(ErroDeRede):
    """O https com esse PC não deu certo: nada da conversa foi enviado."""


class CertificadoDiferente(ErroDeConexaoSegura):
    """O PC apresentou um certificado que não é o fixado no chat."""


CERT_DIFERENTE = ("esse PC apresentou um certificado diferente do que o chat fixou: nada foi enviado. Se o worker "
                  "de lá foi reinstalado, clique no cadeado do card dele no chat e confira a impressão digital com o "
                  "painel de lá; se nada mudou, outro computador pode estar se passando por ele")


def endereco_local(ip: str) -> bool:
    a = ipaddress.ip_address(ip.split("%", 1)[0])
    if a.version == 6 and a.ipv4_mapped is not None:
        a = a.ipv4_mapped
    return a.is_loopback or a.is_private or a.is_link_local or (a.version == 4 and a in CGNAT)


def loopback(ip: str) -> bool:
    a = ipaddress.ip_address(ip.split("%", 1)[0])
    if a.version == 6 and a.ipv4_mapped is not None:
        a = a.ipv4_mapped
    return a.is_loopback


def contexto_fixado(pem: str) -> tuple[ssl.SSLContext, bytes]:
    """Contexto TLS que só aceita este certificado e o SHA-256 dele (DER), conferido de novo antes de enviar.
    Não confere o nome: o IP do PC pode mudar; quem garante a identidade é o certificado fixado."""
    try:
        der = ssl.PEM_cert_to_DER_cert(pem)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.load_verify_locations(cadata=pem)
    except (ValueError, ssl.SSLError):
        raise DestinoProibido("o certificado salvo para esse PC está estragado: clique no cadeado do card dele no "
                              "chat e abra o cofre de novo") from None
    if ssl.OPENSSL_VERSION_INFO >= (3, 0):
        ctx.options |= OP_LIMPAR_TEXTO
    return ctx, hashlib.sha256(der).digest()


@dataclass
class Alvo:
    host: str           # como o usuário escreveu (vai no cabeçalho Host)
    porta: int
    ip: str             # IP conferido, usado na conexão
    prefixo: str        # caminho antes de /v1 (normalmente vazio)
    tls: ssl.SSLContext | None = None      # https: só aceita o certificado fixado
    digital: bytes | None = None           # SHA-256 (DER) do certificado fixado

    @property
    def nome(self) -> str:
        return f"{self.host}:{self.porta}"

    @property
    def cifrado(self) -> bool:
        return self.tls is not None


def resolver(url: str, cert: str | None = None) -> Alvo:
    """`cert` = certificado (PEM) que o chat fixou para esse PC; obrigatório com https://."""
    p = urlsplit(url.strip())
    if p.scheme not in ("http", "https"):
        raise DestinoProibido("o modo volátil só fala com PCs da rede local (http:// ou https://)")
    if p.scheme == "https" and not cert:
        raise DestinoProibido("https só com o certificado que o chat fixou para um PC da rede local: no chat, clique "
                              "no cadeado do card desse PC e abra o cofre de novo (endereços da internet, como o "
                              "do ngrok, nunca são aceitos)")
    if not p.hostname:
        raise DestinoProibido("endereço sem nome de PC")
    porta = p.port or (443 if p.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(p.hostname, porta, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ErroDeRede(f"não achei o PC {p.hostname} na rede ({exc.strerror})") from None
    ips = [i[4][0] for i in infos]
    if not ips or not all(endereco_local(ip) for ip in ips):
        raise DestinoProibido(f"{p.hostname} não é um endereço da rede local: o modo volátil não envia nada "
                              "para a internet")
    caminho = p.path.rstrip("/")
    if caminho.endswith("/v1"):
        caminho = caminho[:-3]
    alvo = Alvo(p.hostname, porta, ips[0], caminho)
    if p.scheme == "https":
        alvo.tls, alvo.digital = contexto_fixado(cert or "")
    return alvo


# ------------------------------------------------------------------------------------------- conexão
class Resposta:
    """Resposta HTTP lida direto do socket para um buffer travado."""

    def __init__(self, sock: socket.socket, parar=None):
        self.sock = sock
        self.parar = parar                     # threading.Event: quando ligado, a leitura desiste
        self.buf = BufferSeguro(LEITURA)
        self.ini = 0
        self.fim = 0
        self.status = 0
        self.cabecalhos: dict[str, str] = {}
        self._restante_bloco = 0               # chunked: bytes que faltam do bloco atual
        self._chunked = False
        self._comprimento: int | None = None
        self._lidos = 0
        self._acabou = False

    # ---- leitura crua
    def _encher(self) -> bool:
        mv = self.buf._mv()
        if self.ini == self.fim:
            self.ini = self.fim = 0
        if self.fim == self.buf.capacidade:
            if self.ini == 0:
                raise ErroDeRede("linha de cabeçalho grande demais")
            n = self.fim - self.ini
            mv[0:n] = mv[self.ini:self.fim]                      # memmove dentro do buffer travado
            mv[n:self.fim] = bytes(self.fim - n)               # zera a sobra
            self.ini, self.fim = 0, n
        while True:
            if self.parar is not None and self.parar.is_set():
                raise ErroDeRede("interrompido")
            try:
                n = self.sock.recv_into(mv[self.fim:])
                break
            except socket.timeout:
                if self.parar is None:                           # pedidos curtos: desiste
                    raise ErroDeRede("o PC não respondeu a tempo") from None
                continue                                         # conversa: espera até o usuário parar
        if n == 0:
            return False
        self.fim += n
        return True

    def _linha(self) -> memoryview:
        """Próxima linha (sem CRLF) como fatia do buffer — válida até a próxima leitura. Só para cabeçalhos e
        tamanhos de bloco (texto curto, sem conteúdo do usuário)."""
        while True:
            k = self.buf.buscar_byte(0x0A, self.ini, self.fim) if self.fim > self.ini else -1
            if k >= 0:
                fim = k - 1 if k > self.ini and self.buf._mv()[k - 1] == 0x0D else k
                linha = self.buf._mv()[self.ini:fim]
                self.ini = k + 1
                return linha
            if not self._encher():
                raise ErroDeRede("conexão fechada no meio da resposta")

    def ler_cabecalho(self) -> None:
        self.buf.definir_tamanho(self.buf.capacidade)          # buscar_byte usa o tamanho como limite máximo
        status = str(self._linha(), "latin-1")
        partes = status.split(" ", 2)
        if len(partes) < 2 or not partes[0].startswith("HTTP/"):
            raise ErroDeRede("resposta que não é HTTP")
        self.status = int(partes[1])
        while True:
            linha = self._linha()
            if not len(linha):
                break
            texto = str(linha, "latin-1")
            if ":" in texto:
                k, v = texto.split(":", 1)
                self.cabecalhos[k.strip().lower()] = v.strip()
        self._chunked = "chunked" in self.cabecalhos.get("transfer-encoding", "").lower()
        cl = self.cabecalhos.get("content-length")
        self._comprimento = int(cl) if cl and cl.isdigit() and not self._chunked else None

    def pedacos(self):
        """Gera fatias (memoryview do buffer travado) do corpo, já sem a moldura do chunked. Cada fatia vale até
        o próximo passo do gerador."""
        while not self._acabou:
            if self._comprimento is not None and self._lidos >= self._comprimento:
                self._acabou = True
                return
            if self._chunked and self._restante_bloco == 0:
                tam = str(self._linha(), "latin-1").split(";", 1)[0].strip()
                if not tam:
                    continue
                n = int(tam, 16)
                if n == 0:
                    while len(self._linha()):                   # trailers até a linha vazia
                        pass
                    self._acabou = True
                    return
                self._restante_bloco = n
            if self.ini == self.fim and not self._encher():
                self._acabou = True
                return
            disponivel = self.fim - self.ini
            if self._chunked:
                n = min(disponivel, self._restante_bloco)
            elif self._comprimento is not None:
                n = min(disponivel, self._comprimento - self._lidos)
            else:
                n = disponivel
            fatia = self.buf._mv()[self.ini:self.ini + n]
            self.ini += n
            self._lidos += n
            if self._chunked:
                self._restante_bloco -= n
                if self._restante_bloco == 0:
                    self._linha()                               # CRLF depois do bloco
            yield fatia
            if self._comprimento is not None and self._lidos >= self._comprimento:
                self._acabou = True

    def corpo_curto(self, limite: int = 4 * 1024 * 1024) -> bytes:
        """Corpo inteiro como bytes. SÓ para respostas sem conteúdo do usuário (estado, slots, erros)."""
        partes = bytearray()
        for f in self.pedacos():
            partes += f
            if len(partes) > limite:
                break
        return bytes(partes)

    def fechar(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass
        self.buf.apagar()


def enviar(alvo: Alvo, metodo: str, caminho: str, cabecalhos: dict[str, str], corpo: BufferSeguro | bytes | None,
           timeout: float = 30.0, parar=None) -> Resposta:
    """Abre a conexão, manda o pedido e lê o cabeçalho da resposta. O corpo pode ser um BufferSeguro (conteúdo
    do usuário: vai direto da memória travada para o socket) ou bytes (pedidos sem conteúdo)."""
    sock = socket.create_connection((alvo.ip, alvo.porta), timeout=min(timeout, 10.0))
    try:
        if alvo.tls is not None:
            sock = _cifrar(sock, alvo)                           # antes de qualquer byte do pedido
        sock.settimeout(timeout)
        dados = corpo.conteudo() if isinstance(corpo, BufferSeguro) else (corpo or b"")
        linhas = [f"{metodo} {alvo.prefixo}{caminho} HTTP/1.1", f"Host: {alvo.host}:{alvo.porta}",
                  "Connection: close", "Accept-Encoding: identity", f"Content-Length: {len(dados)}"]
        linhas += [f"{k}: {v}" for k, v in cabecalhos.items()]
        cab = ("\r\n".join(linhas) + "\r\n\r\n").encode("latin-1")
        try:
            sock.sendall(cab)
            if len(dados):
                sock.sendall(dados)
        finally:
            zerar_bytes(cab)                                     # tem a chave da API
        sock.settimeout(0.5 if parar is not None else timeout)  # conversa: acorda a cada 0,5 s para ver o Parar
        resp = Resposta(sock, parar)
        resp.ler_cabecalho()
        return resp
    except BaseException:
        sock.close()
        raise


def _cifrar(sock: socket.socket, alvo: Alvo) -> ssl.SSLSocket:
    """Handshake TLS que só passa com o certificado fixado; depois confere a impressão digital exata dele."""
    try:
        cifrado = alvo.tls.wrap_socket(sock)                      # type: ignore[union-attr]
    except ssl.SSLCertVerificationError:
        raise CertificadoDiferente(CERT_DIFERENTE) from None
    except ssl.SSLError:
        raise ErroDeConexaoSegura("esse PC não aceitou a conexão criptografada (https): confira se o worker de lá "
                                  "está atualizado e com API_TLS=true") from None
    visto = cifrado.getpeercert(binary_form=True) or b""
    if not hmac.compare_digest(hashlib.sha256(visto).digest(), alvo.digital or b""):
        cifrado.close()
        raise CertificadoDiferente(CERT_DIFERENTE)
    return cifrado


def pedir_json(alvo: Alvo, metodo: str, caminho: str, chave: str | None = None, corpo: dict | None = None,
               timeout: float = 15.0) -> tuple[int, dict | list | None]:
    """Pedido curto SEM conteúdo do usuário (estado do servidor, slots, limpeza). Devolve (status, json|None)."""
    cab = {"Accept": "application/json"}
    if chave:
        cab["Authorization"] = f"Bearer {chave}"
    dados = None
    if corpo is not None:
        cab["Content-Type"] = "application/json"
        dados = json.dumps(corpo).encode("utf-8")
    resp = enviar(alvo, metodo, caminho, cab, dados, timeout=timeout)
    try:
        texto = resp.corpo_curto()
        try:
            return resp.status, json.loads(texto.decode("utf-8", "replace")) if texto.strip() else None
        except ValueError:
            return resp.status, None
    finally:
        resp.fechar()


# ------------------------------------------------------------------------------------------- llama-server
def limpar_slots(alvo: Alvo, chave: str | None = None) -> int:
    """Substitui o conteúdo de cada slot ocioso do llama-server por um espaço (id_slot explícito, sem reaproveitar
    cache). Sem isso a última conversa fica no KV do slot até ele ser reusado. Devolve quantos foram limpos."""
    status, slots = pedir_json(alvo, "GET", "/slots", chave)
    if status == 200 and isinstance(slots, list):
        ids = [s.get("id") for s in slots if isinstance(s, dict) and not s.get("is_processing")]
    else:
        _st, props = pedir_json(alvo, "GET", "/props", chave)
        ids = list(range(int((props or {}).get("total_slots") or 1))) if isinstance(props, dict) else [0]
    feitos = 0
    for i in ids:
        if not isinstance(i, int):
            continue
        try:
            st, _ = pedir_json(alvo, "POST", "/completion", chave,
                               {"prompt": " ", "n_predict": 0, "id_slot": i, "cache_prompt": False}, timeout=20)
            feitos += st == 200
        except (OSError, ErroDeRede):
            pass
    return feitos


def testar_cache_do_motor(alvo: Alvo, chave: str | None = None) -> str:
    """Teste real (sem conteúdo do usuário): manda um texto aleatório, limpa os slots, manda outro e repete o
    primeiro. Se o motor ainda tiver o primeiro guardado (cache de prompts na RAM, --cache-ram), ele volta do
    cache — então uma conversa volátil também ficaria lá. Devolve "desligado", "ligado" ou "desconhecido"."""
    import secrets
    p = " ".join(secrets.token_hex(3) for _ in range(48))
    q = " ".join(secrets.token_hex(3) for _ in range(48))
    try:
        pedir_json(alvo, "POST", "/completion", chave, {"prompt": p, "n_predict": 0, "cache_prompt": True})
        limpar_slots(alvo, chave)
        pedir_json(alvo, "POST", "/completion", chave, {"prompt": q, "n_predict": 0, "cache_prompt": True})
        st, r = pedir_json(alvo, "POST", "/completion", chave, {"prompt": p, "n_predict": 0, "cache_prompt": True})
        limpar_slots(alvo, chave)
    except (OSError, ErroDeRede):
        return "desconhecido"
    if st != 200 or not isinstance(r, dict):
        return "desconhecido"
    cache = (r.get("timings") or {}).get("cache_n", r.get("tokens_cached"))
    if not isinstance(cache, int):
        return "desconhecido"
    return "ligado" if cache >= 16 else "desligado"
