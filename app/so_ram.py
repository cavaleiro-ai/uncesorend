"""Conversa só na RAM dentro do próprio chat do navegador (botão "Conversa só na RAM").

O que fica onde:
- navegador: a conversa mora só na memória da aba. Nunca vai para o localStorage, para os backups nem para o título
  da aba; fechar ou recarregar a aba apaga. Nela o chat desliga o corretor do navegador (que pode mandar o texto
  para a nuvem) e a tradução automática.
- este processo (frontend.py): o texto só passa. Nada é gravado nem registrado (o uvicorn roda sem log de acesso).
- llama-server (o modelo deste PC ou outro chat em --server-only): cache_prompt=false num slot reservado, que é
  trocado por um espaço logo depois da resposta, também se a aba fechar no meio (reservar_slot / limpar_depois).
- worker de outro PC: cabeçalho X-Volatil: 1. Ele faz o mesmo do lado dele e confirma com X-Volatil: 1 na
  resposta; sem a confirmação a resposta é descartada antes de aparecer.
- nunca pela internet (o túnel passa pelos servidores de outra empresa): só este PC ou um PC da rede de casa.

Limites que o navegador impõe (para eles existe o cofre, start_cofre.bat, numa janela própria): a memória da aba não
é travada (o Windows pode copiá-la para o arquivo de paginação), a janela aparece em prints e copiar usa a área de
transferência do Windows.
"""
from __future__ import annotations

import importlib.util
import secrets
import sys
import threading
import time
from pathlib import Path

import httpx

import tls_pc

CABECALHO = "X-Volatil"
TTL = 600.0                                     # o teste do motor e as verificações do sistema valem 10 min
VERIFICACOES = Path(__file__).resolve().parent.parent / "cofre" / "verificacoes.py"

_TRAVA = threading.Lock()
_RESERVADOS: dict[str, set[int]] = {}           # motor (endereço) -> slots presos a conversas só na RAM em andamento
_TESTES: dict[str, tuple[float, str]] = {}      # motor -> (quando, "ligado" | "desligado")
_SISTEMA: list = []                             # [(quando, avisos deste PC)]
TIPOS: dict[str, str] = {}                      # id do PC -> "llama" | "openai", descoberto por estado()

GARANTIAS = ["nada desta conversa é gravado: nem no navegador, nem pelo chat, nem em log",
             "fechar ou recarregar esta aba apaga a conversa para sempre (ela também fica fora dos backups)"]
LIMITES = ["o navegador não trava a memória: o Windows pode copiar partes dela para o arquivo de paginação",
           "a janela aparece em prints e gravações de tela",
           "copiar uma resposta manda o texto para a área de transferência do Windows",
           "extensões instaladas no navegador conseguem ler a página",
           "a economia de memória do navegador pode recarregar uma aba parada há muito tempo, e aí a conversa some",
           "memória travada e janela fora de prints só existem no cofre (start_cofre.bat, numa janela própria)"]
INTERNET = ("A conversa só na RAM não vai pela internet: o túnel passa pelos servidores de outra empresa. Use este PC "
            "ou um PC da rede de casa (botão do modo → aba Modelo).")
LOG_LOCAL = ("O modelo deste PC está com log detalhado (-v ou -lv 4 ou mais em extra_server_args do config.json) e "
             "gravaria a conversa no llama-server.log. Tire essa opção e reabra o start_chat.bat.")
NAO_CONFIRMOU = ('O PC "{nome}" não confirmou o modo só na RAM (o worker de lá é antigo?): a resposta foi descartada. '
                 "Atualize a pasta firebase-worker daquele PC e reinicie o worker.")


def log_detalhado(args) -> bool:
    """O llama-server grava o corpo dos pedidos (o texto das conversas) no log dele com -v/--verbose ou com
    -lv/--verbosity 4 (trace) ou mais. Mesma regra do cofre e do worker."""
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


def bloqueio(t: dict, extra_args=None) -> str | None:
    """Por que a conversa só na RAM não pode ir para esse destino (None = pode). Não acessa a rede."""
    if t["remote"]:
        host, _porta = tls_pc.host_porta(t["root"])
        return None if tls_pc.rede_local(host) else INTERNET
    return LOG_LOCAL if log_detalhado(extra_args) else None


def eh_worker(t: dict, pc_info: dict) -> bool:
    """O destino é um worker (API OpenAI, modo volátil do lado dele) e não um llama-server."""
    if not t["remote"]:
        return False
    return ((pc_info.get(t["id"]) or {}).get("kind") or TIPOS.get(t["id"])) != "llama"


# ------------------------------------------------------------------ slots do llama-server
def _cliente(t: dict, timeout: float = 20.0) -> httpx.Client:
    return httpx.Client(base_url=t["root"], headers=t["headers"], verify=t["verify"],
                        timeout=httpx.Timeout(timeout, connect=5.0))


def _slots(c: httpx.Client) -> list | None:
    try:
        r = c.get("/slots", timeout=5.0)
        dados = r.json() if r.status_code == 200 else None
        return dados if isinstance(dados, list) else None
    except (httpx.HTTPError, ValueError):
        return None


def reservar_slot(t: dict) -> int | None:
    """Um slot ocioso, e não reservado por outra conversa só na RAM, para este pedido: assim dá para limpar
    exatamente ele depois. None = não deu (o motor escolhe; no fim são limpos os slots ociosos)."""
    try:
        with _cliente(t) as c:
            slots = _slots(c) or []
    except httpx.HTTPError:
        return None
    with _TRAVA:
        presos = _RESERVADOS.setdefault(t["root"], set())
        for s in slots:
            i = s.get("id") if isinstance(s, dict) else None
            if isinstance(i, int) and not s.get("is_processing") and i not in presos:
                presos.add(i)
                return i
    return None


def _apagar(c: httpx.Client, ids) -> int:
    feitos = 0
    for i in ids:
        if not isinstance(i, int):
            continue
        try:   # com id_slot o motor espera o slot ficar livre (a geração interrompida termina antes)
            r = c.post("/completion", json={"prompt": " ", "n_predict": 0, "id_slot": i, "cache_prompt": False})
            feitos += r.status_code == 200
        except httpx.HTTPError:
            pass
    return feitos


def _ociosos(c: httpx.Client) -> list:
    slots = _slots(c)
    if slots is not None:
        return [s.get("id") for s in slots if isinstance(s, dict) and not s.get("is_processing")]
    try:
        total = int((c.get("/props", timeout=5.0).json() or {}).get("total_slots") or 1)
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        total = 1
    return list(range(total))


def limpar(t: dict, slot: int | None) -> int:
    """Troca o conteúdo do slot (ou dos ociosos, se não souber qual) por um espaço. Nunca levanta."""
    try:
        with _cliente(t, 120.0) as c:
            return _apagar(c, [slot] if slot is not None else _ociosos(c))
    except Exception:  # noqa: BLE001
        return 0
    finally:
        if slot is not None:
            with _TRAVA:
                _RESERVADOS.get(t["root"], set()).discard(slot)


def limpar_depois(t: dict, slot: int | None) -> None:
    """Numa thread própria: roda até quando o pedido foi cancelado (aba fechada, botão Parar)."""
    threading.Thread(target=limpar, args=(t, slot), daemon=True, name="so-ram-limpa").start()


def testar_cache(t: dict) -> str:
    """Teste real, com texto aleatório (nunca com conversa de ninguém): o motor guarda cópias das conversas num
    cache de prompts na RAM dele (--cache-ram)? Se guardar, uma conversa limpa do slot voltaria de lá.
    Devolve "desligado", "ligado" ou "desconhecido"."""
    agora = time.time()
    with _TRAVA:
        feito = _TESTES.get(t["root"])
        if feito and agora - feito[0] < TTL:
            return feito[1]
    p = " ".join(secrets.token_hex(3) for _ in range(48))
    q = " ".join(secrets.token_hex(3) for _ in range(48))
    try:
        with _cliente(t, 60.0) as c:
            def completar(texto: str) -> dict:
                r = c.post("/completion", json={"prompt": texto, "n_predict": 0, "cache_prompt": True})
                r.raise_for_status()
                return r.json()
            completar(p)
            _apagar(c, _ociosos(c))
            completar(q)
            r = completar(p)
            _apagar(c, _ociosos(c))
        cache = (r.get("timings") or {}).get("cache_n", r.get("tokens_cached"))
    except (httpx.HTTPError, ValueError, AttributeError):
        return "desconhecido"
    if not isinstance(cache, int):
        return "desconhecido"
    estado_ = "ligado" if cache >= 16 else "desligado"
    with _TRAVA:
        _TESTES[t["root"]] = (agora, estado_)
    return estado_


def avisos_deste_pc() -> list[dict]:
    """Paginação sem criptografia, hibernação, dumps de falha e máquina virtual: o mesmo teste do cofre (só lê o
    sistema). Carregado direto do arquivo, sem importar o pacote do cofre e sem gravar __pycache__."""
    agora = time.time()
    with _TRAVA:
        if _SISTEMA and agora - _SISTEMA[0][0] < TTL:
            return _SISTEMA[0][1]
    anterior = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("cofre_verificacoes", VERIFICACOES)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        avisos = [a for a in mod.verificar() if isinstance(a, dict) and a.get("titulo")]
    except Exception:  # noqa: BLE001
        avisos = []
    finally:
        sys.dont_write_bytecode = anterior
    with _TRAVA:
        _SISTEMA[:] = [(agora, avisos)]
    return avisos


# ------------------------------------------------------------------ o que vale com cada destino
def estado(t: dict, extra_args=None, kind: str | None = None) -> dict:
    """O que a conversa só na RAM garante com esse destino: {ok, erro, permanente, tipo, garantias, avisos, limites}.
    `erro` impede a conversa; `permanente` = não adianta tentar de novo sem mudar algo (PC da internet, log)."""
    r = {"ok": False, "erro": None, "permanente": False, "tipo": None, "pc": t["name"],
         "garantias": list(GARANTIAS), "avisos": [], "limites": list(LIMITES)}
    motivo = bloqueio(t, extra_args)
    if motivo:
        r.update(erro=motivo, permanente=True)
        return r
    if t["remote"] and kind != "llama":
        _worker(t, r)
    if r["tipo"] is None and r["erro"] is None:
        _llama(t, r)
    if r["tipo"]:
        TIPOS[t["id"]] = "llama" if r["tipo"] == "llama" else "openai"
    if t["remote"] and r["erro"] is None:
        if t["root"].startswith("https://") and t.get("cert"):
            r["garantias"].append("conexão criptografada (https) com o certificado fixado desse PC")
        elif not tls_pc.loopback(tls_pc.host_porta(t["root"])[0]):
            r["avisos"].append("a conversa vai sem criptografia pela rede (http): clique no cadeado do cartão desse "
                               "PC em Configurações → LLM")
    r["avisos"] += [f'Este PC: {a["titulo"]}' for a in avisos_deste_pc()]
    r["ok"] = r["erro"] is None
    return r


def _worker(t: dict, r: dict) -> None:
    """Worker do uncesorend: GET /v1/volatil diz o que ele garante. Não sendo worker, deixa r["tipo"] vazio."""
    nome = t["name"]
    try:
        with _cliente(t, 40.0) as c:
            resp = c.get("/v1/volatil")
    except httpx.ConnectError as exc:
        r["erro"] = (f'O certificado do PC "{nome}" não é o que foi salvo: confira no cadeado do cartão dele '
                     "(Configurações → LLM)." if tls_pc.erro_tls(exc) == "cert" else
                     f'O PC "{nome}" não respondeu: ele está ligado, com o servidor aberto?')
        return
    except httpx.HTTPError:
        r["erro"] = f'O PC "{nome}" não respondeu a tempo.'
        return
    try:
        info = resp.json()
    except ValueError:
        info = None
    if resp.status_code == 401:
        r["erro"] = f'O PC "{nome}" recusou a chave: confira em Configurações → LLM (lápis no cartão dele).'
    elif resp.status_code == 403 and isinstance(info, dict) and info.get("error") == "tls_required":
        r["erro"] = (f'O PC "{nome}" só aceita conversa criptografada: clique no cadeado do cartão dele em '
                     "Configurações → LLM.")
    elif resp.status_code == 503 and isinstance(info, dict) and info.get("error") == "busy":
        r["erro"] = f'O PC "{nome}" está ocupado agora (todas as vagas do modelo em uso). Tente de novo em instantes.'
    elif resp.status_code == 200 and isinstance(info, dict) and info.get("volatil"):
        r["tipo"] = "worker"
        motor = info.get("motor") or {}
        if info.get("aceita") is False or motor.get("log_detalhado"):
            r.update(erro=(f'O PC "{nome}" recusou: o motor de lá está com log detalhado (-v ou -lv 4 ou mais em '
                           "LLAMACPP_EXTRA_ARGS) e gravaria a conversa. Tire essa opção e reinicie o worker de lá."),
                     permanente=True)
            return
        r["garantias"].append(f'o PC "{nome}" confirma o modo: não grava, não registra em log e apaga a vaga do '
                              "modelo logo depois de cada resposta")
        if motor.get("cache_ram") == "ligado":
            r["avisos"].append(f'o modelo do PC "{nome}" guarda cópias das conversas na RAM dele (cache de '
                               "prompts): reinicie o worker de lá com a versão nova (que liga --cache-ram 0)")
        elif motor.get("cache_ram") != "desligado":
            r["avisos"].append(f'não deu para confirmar se o modelo do PC "{nome}" guarda cópias na RAM dele')
        for aviso in (info.get("sistema") or {}).get("avisos") or []:
            if isinstance(aviso, dict) and aviso.get("titulo"):
                r["avisos"].append(f'{nome}: {aviso["titulo"]}')
    elif resp.status_code not in (404, 405):
        r["erro"] = f'O PC "{nome}" respondeu de um jeito inesperado (HTTP {resp.status_code}).'


def _llama(t: dict, r: dict) -> None:
    """llama-server: o modelo deste PC ou outro chat em --server-only."""
    nome = "o modelo deste PC" if not t["remote"] else f'o PC "{t["name"]}"'
    try:
        with _cliente(t, 10.0) as c:
            resp = c.get("/props")
            props = resp.json() if resp.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        props = None
    if not isinstance(props, dict) or "total_slots" not in props:
        if t["remote"]:
            r["erro"] = (f'{nome[0].upper() + nome[1:]} não oferece a conversa só na RAM (worker antigo ou fora do '
                         "ar): atualize a pasta firebase-worker de lá e reinicie o worker.")
        else:
            r["erro"] = ("O modelo deste PC está desligado ou carregando. Escolha um modelo (botão do modo → aba "
                         "Modelo) ou use um PC da rede de casa.")
        return
    r["tipo"] = "llama"
    r["garantias"].append("o modelo não reaproveita cache e a vaga dele é apagada logo depois de cada resposta")
    cache = testar_cache(t)
    if cache == "desligado":
        r["garantias"].append("testado agora: o modelo não guarda cópia das conversas depois da limpeza")
    elif cache == "ligado":
        r["avisos"].append(f"{nome} guarda cópias das conversas na RAM dele (cache de prompts): "
                           + ("reabra o start_chat.bat (a versão nova liga --cache-ram 0)" if not t["remote"] else
                              "atualize e reabra o chat de lá (a versão nova liga --cache-ram 0)"))
    else:
        r["avisos"].append(f"não deu para testar se {nome} guarda cópias das conversas na RAM")
    if t["remote"]:
        r["avisos"].append(f"não dá para conferir daqui se {nome} grava log detalhado")
