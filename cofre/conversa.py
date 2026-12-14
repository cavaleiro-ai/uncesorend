"""Conversa só na RAM com o modelo deste PC ou de outro PC da rede local.

O que fica onde:
- cada mensagem mora num BufferSeguro (travado, zerado ao apagar);
- o corpo do pedido é montado direto num buffer travado (jsonbuf) e sai dele para o socket;
- a resposta entra por recv_into num buffer travado e o texto vai direto para o buffer da mensagem;
- só os pedaços exibidos viram str (cópia do Tk/Python, limitação documentada).

No servidor:
- worker do uncesorend (outro PC ou este): cabeçalho X-Volatil: 1. O worker não reaproveita cache, limpa o
  slot do motor logo depois da resposta, não registra o conteúdo em log e confirma com X-Volatil: 1 na resposta;
  GET /v1/volatil diz o que ele garante (e se o motor guarda cópias na RAM dele);
- llama-server direto (o modelo deste PC aberto pelo chat, ou outro chat em --server-only): cache_prompt=false
  e o próprio cofre limpa os slots ociosos depois de cada resposta. Na conexão o cofre testa se o motor guarda
  cópias das conversas na RAM (cache de prompts) e avisa se guardar.

Pela rede: PC salvo no chat com https:// e certificado fixado = conversa criptografada (rede.py confere o
certificado antes de enviar); http:// para outro PC funciona, mas com aviso de que vai sem criptografia.
"""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path

from . import jsonbuf, rede
from .memoria import BufferSeguro, com_capacidade, de_texto

MODELO = "dolphin"
MAX_TOKENS = 2048
TEMPERATURA = 0.7


@dataclass(eq=False)
class Mensagem:
    papel: str                                  # "user" | "assistant"
    buf: BufferSeguro


@dataclass(eq=False)
class Destino:
    id: str
    nome: str
    url: str
    chave: str | None = None
    cert: str | None = None                     # certificado (PEM) que o chat fixou para esse PC (https)
    tipo: str | None = None                     # "worker" | "llama"
    alvo: rede.Alvo | None = None
    pronto: bool = False
    erro: str | None = None
    avisos: list[str] = field(default_factory=list)
    garantias: list[str] = field(default_factory=list)
    bloqueio: str | None = None                 # motivo para nunca mandar conversa a esse destino


def log_detalhado(args: list) -> bool:
    """O llama-server grava o corpo dos pedidos (o texto das conversas) no log dele com -v/--verbose ou com
    -lv/--verbosity 4 (trace) ou mais. Mesma regra do worker (firebase-worker/worker/volatil.py)."""
    args = [str(a) for a in args or []]
    for i, a in enumerate(args):
        nome, _, valor = a.partition("=")
        if nome in ("-v", "--verbose", "--log-verbose"):
            return True
        if nome in ("-lv", "--verbosity", "--log-verbosity"):
            try:
                if int(valor or (args[i + 1] if i + 1 < len(args) else "")) >= 4:
                    return True
            except ValueError:
                pass
    return False


def _ler_json(caminho: Path) -> dict:
    """Só leitura (o cofre nunca grava arquivos)."""
    try:
        with caminho.open("r", encoding="utf-8-sig") as fh:
            dado = json.load(fh)
        return dado if isinstance(dado, dict) else {}
    except (OSError, ValueError):
        return {}


def carregar_destinos(raiz: Path, llama_url: str | None = None) -> list[Destino]:
    """"Este PC" (o llama-server aberto pelo chat) e os PCs salvos no chat (local_data/chat_engine.json)."""
    cfg = _ler_json(raiz / "config.json")
    if not llama_url:
        llama_url = f"http://{cfg.get('server_host', '127.0.0.1')}:{cfg.get('server_port', 8080)}"
    local = Destino("local", "Este PC", llama_url)
    if log_detalhado(cfg.get("extra_server_args") or []):
        local.bloqueio = ("o modelo deste PC está com log detalhado (-v ou -lv 4 ou mais em extra_server_args do "
                          "config.json) e gravaria a conversa no llama-server.log. Tire essa opção e reinicie o chat")
    destinos = [local]
    motor = _ler_json(raiz / "local_data" / "chat_engine.json")
    for pc in motor.get("pcs") or []:
        if isinstance(pc, dict) and pc.get("id") and pc.get("url"):
            destinos.append(Destino(str(pc["id"]), str(pc.get("name") or pc["url"]), str(pc["url"]),
                                    str(pc.get("key") or "") or None, str(pc.get("cert") or "") or None))
    return destinos


def sondar(d: Destino) -> None:
    """Descobre que servidor é, se ele aceita o modo volátil e o que ele garante. Sem conteúdo do usuário."""
    d.pronto, d.erro, d.avisos, d.garantias, d.tipo = False, None, [], [], None
    if d.bloqueio:
        d.erro = d.bloqueio
        return
    try:
        d.alvo = rede.resolver(d.url, d.cert)
    except (rede.DestinoProibido, rede.ErroDeRede) as exc:
        d.erro = str(exc)
        return
    try:
        st, info = rede.pedir_json(d.alvo, "GET", "/v1/volatil", d.chave)
    except rede.ErroDeConexaoSegura as exc:              # certificado diferente do fixado ou https recusado
        d.erro = str(exc)
        return
    except (OSError, rede.ErroDeRede):
        d.erro = "o PC não respondeu (desligado, fora da rede ou o modelo está parado)"
        return
    if st == 401:
        d.erro = "chave recusada por esse PC (confira a chave no chat)"
        return
    if st == 403 and isinstance(info, dict) and info.get("error") == "tls_required":
        d.erro = ("esse PC só aceita conversa criptografada (https): no chat, clique no cadeado do card dele e abra "
                  "o cofre de novo")
        return
    if st == 503 and isinstance(info, dict) and info.get("error") == "busy":
        d.erro = "esse PC está ocupado agora (todas as vagas do modelo em uso); tente de novo em instantes"
        return
    if st == 200 and isinstance(info, dict) and info.get("volatil"):
        d.tipo = "worker"
        motor = info.get("motor") or {}
        if info.get("aceita") is False or motor.get("log_detalhado"):
            d.erro = ("esse PC recusou o modo volátil: o motor dele está com log detalhado (-v ou -lv 4 ou mais em "
                      "LLAMACPP_EXTRA_ARGS) e gravaria a conversa no disco. Tire essa opção e reinicie o worker de lá")
            return
        d.garantias.append("o servidor confirma o modo volátil: não grava, não registra em log e limpa o motor")
        if motor.get("cache_ram") == "ligado":
            d.avisos.append("o motor desse PC guarda cópias das conversas na RAM dele (cache de prompts): "
                            "reinicie o worker desse PC com a versão nova (que liga --cache-ram 0)")
        elif motor.get("cache_ram") != "desligado":
            d.avisos.append("não deu para confirmar se o motor desse PC guarda cópias na RAM dele")
        for aviso in (info.get("sistema") or {}).get("avisos") or []:
            if isinstance(aviso, dict) and aviso.get("titulo"):
                d.avisos.append(f"{d.nome}: {aviso['titulo']}")      # o nome já costuma ser "PC da …"
        _conexao(d)
        d.pronto = True
        return
    st, props = rede.pedir_json(d.alvo, "GET", "/props", d.chave)
    if st == 200 and isinstance(props, dict) and "total_slots" in props:
        d.tipo = "llama"
        d.garantias.append("modelo aberto pelo chat: o cofre não reaproveita cache e limpa os slots depois de cada resposta")
        cache = rede.testar_cache_do_motor(d.alvo, d.chave)
        if cache == "ligado":
            d.avisos.append("o motor guarda cópias das conversas na RAM dele (cache de prompts). Pare e ligue o "
                            "modelo pelo chat (a versão nova liga --cache-ram 0) para o modo volátil ficar completo")
        elif cache == "desconhecido":
            d.avisos.append("não deu para testar se o motor guarda cópias das conversas na RAM")
        else:
            d.garantias.append("testado agora: o motor não guarda cópia das conversas depois da limpeza")
        _conexao(d)
        d.pronto = True
        return
    if st == 404:
        d.erro = "esse PC não oferece o modo volátil (atualize o worker dele)"
    elif st == 503:
        d.erro = "o modelo desse PC ainda está carregando"
    else:
        d.erro = f"esse PC respondeu de um jeito inesperado (HTTP {st})"


def _conexao(d: Destino) -> None:
    """Diz na tela se a conversa com esse PC atravessa a rede cifrada ou aberta."""
    if d.alvo is None:
        return
    if d.alvo.cifrado:
        d.garantias.append("conexão criptografada (https) com o certificado fixado no chat, conferido antes de enviar")
    elif not rede.loopback(d.alvo.ip):
        d.avisos.append("a conversa vai sem criptografia pela rede (http): atualize o worker desse PC e, no chat, "
                        "clique no cadeado do card dele")


class ErroDoModelo(RuntimeError):
    pass


class Conversa:
    def __init__(self):
        self.mensagens: list[Mensagem] = []
        self._trava = threading.Lock()

    def adicionar_usuario(self, texto: str) -> Mensagem:
        m = Mensagem("user", de_texto(texto))
        self.mensagens.append(m)
        return m

    def apagar(self) -> None:
        for m in self.mensagens:
            m.buf.apagar()
        self.mensagens.clear()

    def responder(self, d: Destino, ao_trecho, parar: threading.Event) -> Mensagem | None:
        """Manda a conversa e vai chamando ao_trecho(str) com cada pedaço da resposta. Roda numa thread."""
        if not d.pronto or d.alvo is None:
            raise ErroDoModelo(d.erro or "escolha um PC disponível")
        with self._trava:
            corpo = jsonbuf.montar_corpo([(m.papel, m.buf) for m in self.mensagens],
                                         {"model": MODELO, "stream": True, "max_tokens": MAX_TOKENS,
                                          "temperature": TEMPERATURA, "cache_prompt": False})
            cab = {"Content-Type": "application/json", "Accept": "text/event-stream", "X-Volatil": "1"}
            if d.chave:
                cab["Authorization"] = f"Bearer {d.chave}"
            resp = None
            resposta = Mensagem("assistant", BufferSeguro(16 * 1024))
            linha = BufferSeguro(8 * 1024)
            try:
                try:
                    resp = rede.enviar(d.alvo, "POST", "/v1/chat/completions", cab, corpo, timeout=60, parar=parar)
                finally:
                    corpo.apagar()                                       # o pedido já saiu: zera
                if resp.status != 200:
                    raise ErroDoModelo(_mensagem_de_erro(resp))
                if d.tipo == "worker" and resp.cabecalhos.get("x-volatil") != "1":
                    raise ErroDoModelo("o servidor não confirmou o modo volátil: resposta descartada")
                mostrado, terminou = 0, False
                try:
                    for pedaco in resp.pedacos():
                        i = 0
                        while i < len(pedaco) and not terminou:
                            k = _achar_nl(pedaco, i)
                            fim = len(pedaco) if k < 0 else k
                            if fim > i:
                                linha = com_capacidade(linha, linha.tamanho + fim - i)
                                linha.anexar(pedaco[i:fim])
                            if k < 0:
                                break
                            i = k + 1
                            terminou, erro = self._evento(linha, resposta)
                            linha.zerar()
                            if erro:
                                raise ErroDoModelo(erro)
                            mv = resposta.buf._mv()
                            ate = jsonbuf.limite_utf8(mv, mostrado, resposta.buf.tamanho)
                            if ate > mostrado:
                                ao_trecho(str(mv[mostrado:ate], "utf-8", "replace"))
                                mostrado = ate
                            del mv
                        if terminou or parar.is_set():
                            break
                except rede.ErroDeRede:
                    if not parar.is_set():                               # "Parar": fica o que já chegou
                        raise
                if mostrado == 0:
                    resposta.buf.apagar()
                    if parar.is_set():
                        return None
                    raise ErroDoModelo("o modelo não respondeu nada")
                self.mensagens.append(resposta)
                return resposta
            except BaseException:
                if resposta.buf.vivo and resposta not in self.mensagens:
                    resposta.buf.apagar()
                raise
            finally:
                linha.apagar()
                if resp is not None:
                    resp.fechar()
                if d.tipo == "llama":
                    try:
                        rede.limpar_slots(d.alvo, d.chave)               # o worker faz isso do lado dele
                    except (OSError, rede.ErroDeRede):
                        pass

    @staticmethod
    def _evento(linha: BufferSeguro, resposta: Mensagem) -> tuple[bool, str | None]:
        """Uma linha do streaming (SSE). Devolve (acabou, erro)."""
        mv = linha.conteudo()
        if len(mv) < 5 or mv[:5] != b"data:":
            return False, None
        dados = mv[5:]
        while len(dados) and dados[0] in (0x20, 0x09):
            dados = dados[1:]
        if dados[:6] == b"[DONE]":
            return True, None
        if dados[:8] == b'{"error"':
            msg = jsonbuf.valor_texto(dados, b"message")
            return True, f"o servidor devolveu um erro: {msg or 'sem detalhes'}"
        novo, _achou = jsonbuf.anexar_conteudo(dados, resposta.buf)
        resposta.buf = novo
        fim = jsonbuf.valor_texto(dados, b"finish_reason")
        return fim is not None and fim != "", None


def _achar_nl(mv: memoryview, ini: int) -> int:
    for i in range(ini, len(mv)):
        if mv[i] == 0x0A:
            return i
    return -1


def _mensagem_de_erro(resp: rede.Resposta) -> str:
    try:
        corpo = json.loads(resp.corpo_curto(64 * 1024).decode("utf-8", "replace") or "{}")
    except ValueError:
        corpo = {}
    err = corpo.get("error") if isinstance(corpo, dict) else None
    msg = (err.get("message") if isinstance(err, dict) else None) or (corpo.get("detail") if isinstance(corpo, dict) else None)
    if resp.status == 401:
        return "chave recusada por esse PC"
    if resp.status == 403 and isinstance(err, dict) and err.get("code") == "tls_required":
        return "esse PC só aceita conversa criptografada (https): no chat, clique no cadeado do card dele"
    if resp.status in (429, 503):
        return "o servidor está ocupado; tente de novo em alguns segundos"
    return f"o servidor respondeu HTTP {resp.status}" + (f": {str(msg)[:200]}" if msg else "")
