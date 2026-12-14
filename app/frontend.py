"""Frontend web do chat local (Dolphin Mistral 24B Venice Edition).

Página própria em HTML/CSS/JS (pasta app/web) servida por FastAPI + uvicorn:
barra lateral com as conversas, conversa no centro, caixa de mensagem em pílula
e painel de configurações à direita com todos os parâmetros do llama-server.

As conversas ficam salvas no navegador (localStorage); as configurações ficam em
local_data/chat_settings.json. O navegador nunca fala direto com o llama-server:
este processo faz a ponte (/api/chat), então a porta efetiva do servidor pode mudar.

Pode ser executado sozinho, se o llama-server já estiver de pé:
    .venv\\Scripts\\python app\\frontend.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
import time
import uuid
import webbrowser
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (CONFIG_PATH, ROOT, host_of, load_config, load_engine, model_path,  # noqa: E402
                    save_engine, server_url, split_base)
import so_ram  # noqa: E402
import sysmon  # noqa: E402
import tls_pc  # noqa: E402

CFG = load_config()
BASE = os.environ.get("LLAMA_SERVER_URL", server_url(CFG))   # llama-server DESTE PC
ENGINE = load_engine()      # PCs salvos: {"default": "local"|id, "pcs": [{id, name, url, key, cert}]}
PC_INFO: dict[str, dict] = {}   # o que se sabe de cada PC: kind ("llama" | "openai"), model, ctx
REMOTE_DEFAULT_CTX = 32768  # contexto por pedido do worker (quando ele não informa)
MODEL_ALIAS = "dolphin"
MANAGER = None          # o launcher coloca aqui o dono do llama-server (para trocar o modelo)
MODELS_DIR = ROOT / CFG["models_dir"]
WEB_DIR = Path(__file__).resolve().parent / "web"
SETTINGS_FILE = ROOT / "local_data" / "chat_settings.json"

DEFAULT_SYSTEM_PROMPT = (
    "Você é o Dolphin Mistral 24B Venice Edition, um assistente de IA executado "
    "localmente. Responda de forma útil, direta e completa, sempre no idioma "
    "usado pelo usuário."
)
ALL_SAMPLERS = [
    "penalties", "dry", "top_n_sigma", "top_k", "typ_p",
    "top_p", "min_p", "xtc", "temperature",
]
DEFAULT_BREAKERS = json.dumps(["\n", ":", "\"", "*"])


# --------------------------------------------------------------------------- #
# Onde o modelo roda: este PC (llama-server local) ou um dos PCs salvos (rede/internet).
# Cada conversa manda o id do PC dela; conversas em PCs diferentes rodam ao mesmo tempo.
# --------------------------------------------------------------------------- #
def _headers(key: str = "") -> dict:
    h = {"ngrok-skip-browser-warning": "1"}      # sem isso o ngrok pode devolver uma página HTML
    if key:
        h["Authorization"] = f"Bearer {key}"
    return h


def get_pc(pc_id: str | None) -> dict | None:
    return next((p for p in ENGINE["pcs"] if p["id"] == pc_id), None)


def default_id() -> str:
    d = ENGINE.get("default") or "local"
    return d if d == "local" or get_pc(d) else "local"


def pick(pc_id: str | None = None) -> dict:
    """Destino de um pedido: 'local', o id de um PC salvo, ou vazio = o padrão. PC apagado = o padrão."""
    pc = get_pc(pc_id) if pc_id and pc_id != "local" else None
    if pc is None and pc_id != "local":
        pc = get_pc(default_id())
    if pc is None:
        return {"id": "local", "name": "Este PC", "remote": False, "root": BASE, "v1": f"{BASE}/v1",
                "headers": {}, "url": BASE, "key": "", "cert": "", "verify": True}
    root, v1 = split_base(pc["url"])
    cert = pc.get("cert", "") if root.startswith("https://") else ""
    # verify: no https da rede, só o certificado fixado do PC; no túnel (ngrok), as autoridades do sistema
    return {"id": pc["id"], "name": pc["name"], "remote": True, "root": root, "v1": v1,
            "headers": _headers(pc.get("key", "")), "url": pc["url"], "key": pc.get("key", ""),
            "cert": cert, "verify": tls_pc.contexto(cert) if cert else True}


def openai_only(t: dict) -> bool:
    """O destino é o worker (API OpenAI): só aceita parte dos ajustes, sem /props nem /completion."""
    return t["remote"] and PC_INFO.get(t["id"], {}).get("kind") != "llama"


def where(t: dict) -> str:
    return f'o PC "{t["name"]}"' if t["remote"] else "o llama-server deste PC"


def _probe_result(root: str, props: dict | None, models: dict | None, ms: int) -> dict:
    if props is not None:
        g = props.get("default_generation_settings") or {}
        return {"ok": True, "kind": "llama", "root": root, "ms": ms,
                "model": Path(str(props.get("model_path") or "?")).name, "ctx": int(g.get("n_ctx") or 0) or None}
    data = (models or {}).get("data") or []
    return {"ok": True, "kind": "openai", "root": root, "ms": ms,
            "model": str(data[0].get("id")) if data else "?", "ctx": None}


CERT_MUDOU = ("O certificado desse PC não é o que foi salvo. Se o worker de lá foi reinstalado ou o certificado "
              "dele foi recriado, clique no cadeado do card do PC e confira a impressão digital na aba 🌐 Acesso do "
              "painel de lá. Se nada mudou lá, não use: outro computador pode estar se passando por ele.")


def probe(url: str, key: str, timeout: float = 8.0, cert: str = "") -> dict:
    """Descobre o que há no endereço: llama-server (tem /props) ou API OpenAI (worker, com chave).
    https de um PC da rede: com `cert`, só aceita esse certificado; sem ele, fixa o que o PC apresentar (primeiro
    contato) e devolve em info["cert"] (com a impressão digital em info["fingerprint"])."""
    root, v1 = split_base(url)
    if not root:
        return {"ok": False, "error": "Escreva o endereço do outro PC, por exemplo http://192.168.0.50:8790/v1"}
    https = root.startswith("https://")
    cert = cert if https else ""
    info = _probe(root, v1, key, timeout, tls_pc.contexto(cert) if cert else True)
    if https and not cert and info.get("tls_error") == "cert":
        host, porta = tls_pc.host_porta(root)
        if tls_pc.rede_local(host):
            pem = tls_pc.buscar_certificado(host, porta, min(timeout, 5.0))
            if pem:
                info = _probe(root, v1, key, timeout, tls_pc.contexto(pem))
                cert = pem if info.get("ok") else ""
    if info.get("ok") and cert:
        info.update(cert=cert, fingerprint=tls_pc.impressao(cert))
    return info


def tentar_tls(url: str, key: str, timeout: float = 8.0, esperado: str = "") -> dict | None:
    """PC da rede salvo com http://: se ele oferece https na mesma porta (worker novo), testa por https com o
    certificado dele fixado e devolve o info com "url" (https) e "cert". None = segue em http (o PC não fala https,
    é este próprio PC ou não é da rede local). `esperado` = certificado já salvo: outro diferente é recusado."""
    root, v1 = split_base(url)
    if not root.startswith("http://"):
        return None
    host, porta = tls_pc.host_porta(root)
    if not tls_pc.rede_local(host) or tls_pc.loopback(host):
        return None
    pem = tls_pc.buscar_certificado(host, porta, min(timeout, 4.0))
    if not pem:
        return None
    if esperado and pem != esperado:
        return {"ok": False, "tls_error": "cert", "error": CERT_MUDOU}
    novo = "https://" + v1[len("http://"):]
    info = probe(novo, key, timeout, pem)
    if info.get("ok"):
        info["url"] = novo
    return info


def _probe(root: str, v1: str, key: str, timeout: float, verify) -> dict:
    h = _headers(key)
    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=httpx.Timeout(timeout, connect=min(timeout, 5.0)), follow_redirects=True,
                          verify=verify) as c:
            r = c.get(f"{root}/props", headers=h)
            if r.status_code == 200:
                try:
                    props = r.json()
                    if "default_generation_settings" in props:
                        return _probe_result(root, props, None, int((time.perf_counter() - t0) * 1000))
                except ValueError:
                    pass
            r = c.get(f"{v1}/models", headers=h)
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        tipo = tls_pc.erro_tls(exc)
        if tipo == "cert":
            return {"ok": False, "tls_error": "cert", "error": CERT_MUDOU if verify is not True else
                    f"O certificado de {root} não é assinado por nenhuma autoridade conhecida."}
        if tipo == "http":
            return {"ok": False, "tls_error": "http",
                    "error": f"{root} não fala https. Use http:// (ou atualize o worker de lá e reinicie)."}
        return {"ok": False, "error": f"Não encontrei nada em {root}. Confira o IP e a porta, se o outro PC está "
                                      "ligado com o servidor aberto e se o firewall dele libera a porta "
                                      "(firewall_api.bat como administrador, no outro PC)."}
    except httpx.TimeoutException:
        return {"ok": False, "error": f"O outro PC ({root}) não respondeu a tempo. Ele pode estar carregando o modelo: "
                                      "espere um pouco e teste de novo."}
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"Endereço inválido ou inacessível ({type(exc).__name__})."}
    ms = int((time.perf_counter() - t0) * 1000)
    if r.status_code == 401:
        return {"ok": False, "error": "Chave errada ou faltando. Copie a chave na aba 🌐 Acesso do painel do outro PC."}
    if r.status_code == 403:
        return {"ok": False, "error": "O outro PC recusou este PC (API_ALLOWED_IPS). Libere o IP deste PC no painel de lá."}
    if r.status_code == 200:
        try:
            return _probe_result(root, None, r.json(), ms)
        except ValueError:
            pass
    if r.status_code == 503:
        return {"ok": False, "error": "O outro PC respondeu, mas o modelo dele ainda está carregando. Tente em alguns segundos."}
    return {"ok": False, "error": f"O endereço respondeu, mas não parece um servidor de modelo (HTTP {r.status_code}). "
                                  "Use o endereço da aba 🌐 Acesso do outro PC, terminando em /v1."}


def _server_ctx() -> int:
    """Tamanho de contexto real do servidor padrão (para limitar os controles de tokens)."""
    t = pick()
    if t["remote"]:
        info = probe(t["url"], t["key"], timeout=4.0, cert=t["cert"])
        if info.get("ok"):
            PC_INFO[t["id"]] = info
        return int(info.get("ctx") or REMOTE_DEFAULT_CTX)
    try:
        props = httpx.get(f"{BASE}/props", timeout=2.0).json()
        return int(props["default_generation_settings"]["n_ctx"])
    except Exception:  # noqa: BLE001
        return int(CFG.get("ctx_size", 16384))


N_CTX = _server_ctx()


def S(key, section, kind, label, default, info="", **kw) -> dict:  # noqa: N802
    return dict(key=key, section=section, kind=kind, label=label, default=default, info=info, **kw)


# Chaves que começam com "_" são da interface e não vão para o servidor.
SPEC: list[dict] = [
    # ---- Modelo ----
    S("system_prompt", "Modelo", "text", "System prompt", DEFAULT_SYSTEM_PROMPT,
      "Personalidade, regras e tom. Vale para a conversa inteira.", rows=5),
    S("temperature", "Modelo", "slider", "Temperature", 0.15,
      "Aleatoriedade. O autor do modelo recomenda 0.15. Mais alto = mais criativo.", min=0, max=2, step=0.01),
    S("max_tokens", "Modelo", "slider", "Máx. de tokens na resposta", 2048,
      f"Limite de tamanho da resposta. Contexto do servidor: {N_CTX} tokens.", min=64, max=N_CTX, step=64),
    S("seed", "Modelo", "number", "Seed", -1,
      "-1 = aleatória. Número fixo + temperatura 0 repete sempre a mesma resposta."),
    S("_history", "Modelo", "slider", "Memória da conversa (mensagens)", 0,
      "Quantas mensagens anteriores enviar. 0 = a conversa inteira.", min=0, max=200, step=2),

    # ---- Amostragem ----
    S("top_k", "Amostragem", "slider", "Top-K", 40,
      "Considera só os K tokens mais prováveis. 0 = desligado.", min=0, max=200, step=1),
    S("top_p", "Amostragem", "slider", "Top-P (nucleus)", 0.95,
      "Considera os tokens que somam P de probabilidade. 1 = desligado.", min=0, max=1, step=0.01),
    S("min_p", "Amostragem", "slider", "Min-P", 0.05,
      "Descarta tokens com probabilidade < min_p × a do melhor. 0 = desligado.", min=0, max=1, step=0.01),
    S("typical_p", "Amostragem", "slider", "Typical-P", 1.0,
      "Amostragem típica. 1 = desligado.", min=0, max=1, step=0.01),
    S("top_n_sigma", "Amostragem", "slider", "Top-nσ", -1.0,
      "Mantém tokens a até n desvios-padrão do melhor. -1 = desligado.", min=-1, max=5, step=0.1),
    S("min_keep", "Amostragem", "slider", "Min keep", 0,
      "Mínimo de tokens que cada filtro deve manter.", min=0, max=100, step=1),
    S("dynatemp_range", "Amostragem", "slider", "Temperatura dinâmica: faixa", 0.0,
      "Varia a temperatura em ±faixa conforme a incerteza. 0 = desligado.", min=0, max=2, step=0.01),
    S("dynatemp_exponent", "Amostragem", "slider", "Temperatura dinâmica: expoente", 1.0,
      "Curva da temperatura dinâmica.", min=0, max=5, step=0.05),
    S("xtc_probability", "Amostragem", "slider", "XTC: probabilidade", 0.0,
      "Exclude Top Choices: às vezes descarta as opções mais óbvias. 0 = desligado.", min=0, max=1, step=0.01),
    S("xtc_threshold", "Amostragem", "slider", "XTC: limiar", 0.1,
      "Só tokens acima deste limiar podem ser descartados.", min=0, max=0.5, step=0.01),
    S("mirostat", "Amostragem", "select", "Mirostat", 0,
      "Controla a 'surpresa' do texto. Ligado, ignora Top-K/P/Min-P.",
      choices=[["Desligado", 0], ["Mirostat 1", 1], ["Mirostat 2.0", 2]]),
    S("mirostat_tau", "Amostragem", "slider", "Mirostat: tau (alvo)", 5.0,
      "Entropia alvo. Menor = mais focado.", min=0, max=10, step=0.1),
    S("mirostat_eta", "Amostragem", "slider", "Mirostat: eta (aprendizado)", 0.1,
      "Velocidade de ajuste.", min=0, max=1, step=0.01),
    S("samplers", "Amostragem", "order", "Ordem dos samplers", ALL_SAMPLERS,
      "Quais filtros rodam e em que ordem. Marque/desmarque e use as setas.", choices=ALL_SAMPLERS),

    # ---- Penalidades ----
    S("repeat_penalty", "Penalidades", "slider", "Repeat penalty", 1.05,
      "Penaliza repetir tokens recentes. 1 = desligado.", min=1, max=2, step=0.01),
    S("repeat_last_n", "Penalidades", "slider", "Repeat: janela (tokens)", 64,
      "Quantos tokens olhar para trás. 0 = desligado.", min=0, max=N_CTX, step=1),
    S("presence_penalty", "Penalidades", "slider", "Presence penalty", 0.0,
      "Incentiva falar de assuntos novos.", min=-2, max=2, step=0.05),
    S("frequency_penalty", "Penalidades", "slider", "Frequency penalty", 0.0,
      "Penaliza palavras proporcionalmente a quanto já apareceram.", min=-2, max=2, step=0.05),
    S("dry_multiplier", "Penalidades", "slider", "DRY: força", 0.0,
      "Anti-repetição de frases inteiras. 0 = desligado; 0.8 é um bom começo.", min=0, max=5, step=0.05),
    S("dry_base", "Penalidades", "slider", "DRY: base", 1.75,
      "Quão rápido a penalidade cresce com o tamanho da repetição.", min=1, max=4, step=0.05),
    S("dry_allowed_length", "Penalidades", "slider", "DRY: tamanho permitido", 2,
      "Repetições até esse tamanho não são penalizadas.", min=0, max=20, step=1),
    S("dry_penalty_last_n", "Penalidades", "slider", "DRY: janela (tokens)", 64,
      "Quantos tokens olhar para trás. 0 = desligado.", min=0, max=N_CTX, step=1),
    S("dry_sequence_breakers", "Penalidades", "text", "DRY: quebras de sequência (JSON)", DEFAULT_BREAKERS,
      "Lista JSON de textos que reiniciam a detecção de repetição.", rows=1, mono=True),

    # ---- Formato ----
    S("stop", "Formato", "text", "Sequências de parada", "",
      "Uma por linha (use \\n para quebra de linha). A geração para ao produzir qualquer uma.", rows=3, mono=True),
    S("_format", "Formato", "select", "Formato da resposta", "text", "Força a saída a ser JSON válido.",
      choices=[["Texto livre", "text"], ["JSON (qualquer objeto)", "json"], ["JSON seguindo o schema", "schema"]]),
    S("_json_schema", "Formato", "text", "JSON Schema", "", "Usado quando o formato é 'JSON seguindo o schema'.",
      rows=5, mono=True),
    S("grammar", "Formato", "text", "Gramática GBNF", "", "Tem prioridade sobre o formato JSON.", rows=5, mono=True),
    S("_logit_bias", "Formato", "text", "Logit bias (JSON)", "",
      'Ex.: [["palavra", -100]] proíbe; [["sim", 5]] favorece.', rows=2, mono=True),
    S("ignore_eos", "Formato", "check", "Ignorar fim de texto (EOS)", False,
      "Continua gerando até o limite de tokens, mesmo quando o modelo quer parar."),

    # ---- Sistema ----
    S("cache_prompt", "Sistema", "check", "Reaproveitar cache do prompt", True,
      "Não reprocessa o histórico a cada mensagem. Deixe ligado."),
    S("n_keep", "Sistema", "number", "Tokens fixos ao estourar o contexto (n_keep)", 0,
      "Quantos tokens do início manter quando o contexto enche. -1 = todos."),
    S("t_max_predict_ms", "Sistema", "number", "Tempo máximo de geração (ms)", 0,
      "Para a resposta depois desse tempo. 0 = sem limite."),
    S("_timeout", "Sistema", "slider", "Timeout da conexão (s)", 900,
      "Quanto esperar o servidor antes de desistir.", min=30, max=3600, step=30),
    S("_font", "Sistema", "select", "Tamanho do texto", "md", "",
      choices=[["Pequeno", "sm"], ["Médio", "md"], ["Grande", "lg"]]),
    S("_width", "Sistema", "select", "Largura da conversa", "normal", "",
      choices=[["Estreita", "narrow"], ["Normal", "normal"], ["Larga", "wide"], ["Tela inteira", "full"]]),
    S("_enter", "Sistema", "select", "Enviar mensagem com", "enter", "",
      choices=[["Enter (Shift+Enter quebra linha)", "enter"], ["Ctrl+Enter (Enter quebra linha)", "ctrl"]]),
    S("_stats", "Sistema", "check", "Mostrar velocidade (tok/s) em cada resposta", True, ""),
    S("_sysbar", "Sistema", "check", "Mostrar uso do PC no topo (GPU, VRAM, CPU, RAM)", True,
      "Temperatura da CPU aparece se o LibreHardwareMonitor estiver aberto com o servidor web ligado."),
    S("_sysrate", "Sistema", "select", "Atualizar o uso do PC a cada", "2", "",
      choices=[["1 segundo", "1"], ["2 segundos", "2"], ["5 segundos", "5"]]),
]
# Explicação do ícone "?" de cada campo: linguagem simples, para quem nunca mexeu nisso.
HELP: dict[str, str] = {
    "system_prompt": "São as instruções fixas que o assistente segue em toda a conversa: quem ele é, como fala e o que deve ou não fazer.\nExemplo: \"Responda sempre curto e em tópicos.\"",
    "temperature": "Controla o quanto o assistente arrisca nas palavras.\nBaixo (0 a 0,3): respostas mais certinhas e previsíveis, bom para código e fatos.\nAlto (0,8 ou mais): mais criativo e variado, mas pode inventar coisas.",
    "max_tokens": "O tamanho máximo da resposta. Um token é mais ou menos um pedaço de palavra (100 tokens dão umas 70 palavras).\nSe a resposta está sendo cortada no meio, aumente.",
    "seed": "O ponto de partida do sorteio das palavras.\n-1 sorteia um novo a cada vez. Com um número fixo e temperatura 0, a mesma pergunta dá sempre a mesma resposta.",
    "_history": "Quantas mensagens antigas da conversa o assistente relê antes de responder.\n0 = relê a conversa toda. Diminua se a conversa ficou muito longa e lenta.",
    "top_k": "Antes de escolher cada palavra, o assistente olha só as K opções mais prováveis.\nMenor = mais focado e repetitivo. Maior = mais variado. 0 desliga.",
    "top_p": "Mantém só as opções mais prováveis até somar essa porcentagem (0,95 = 95%).\nMenor = mais seguro. 1 desliga. Normalmente não precisa mexer.",
    "min_p": "Joga fora as palavras muito improváveis comparadas com a melhor opção.\n0,05 é um bom valor. Aumente se o texto sai estranho ou sem sentido.",
    "typical_p": "Filtro que prefere palavras \"normais\" para o contexto, nem óbvias nem estranhas demais.\n1 desliga. Ajuste avançado: pode deixar como está.",
    "top_n_sigma": "Filtro estatístico que mantém só as palavras bem próximas da melhor opção.\n-1 desliga. Ajuste avançado: pode deixar como está.",
    "min_keep": "Garante que os filtros nunca deixem menos que esse número de opções de palavra.\n0 = sem mínimo. Normalmente não precisa mexer.",
    "dynatemp_range": "Faz a temperatura subir e descer sozinha: mais criativa quando há muitas boas opções, mais firme quando a resposta é óbvia.\n0 desliga. Experimente 0,3 a 0,5 para textos criativos.",
    "dynatemp_exponent": "Ajusta a curva da temperatura dinâmica (o item de cima).\nSó tem efeito se a faixa for maior que 0. Pode deixar em 1.",
    "xtc_probability": "De vez em quando descarta as palavras mais óbvias para o texto ficar menos clichê.\n0 desliga. Bom para histórias (0,3 a 0,5). Ruim para código e fatos.",
    "xtc_threshold": "Define o que conta como \"palavra óbvia\" para o XTC descartar.\nSó tem efeito se o XTC estiver ligado. 0,1 é o padrão.",
    "mirostat": "Um modo automático que mantém o texto sempre no mesmo nível de criatividade, do começo ao fim.\nLigado, ele substitui Top-K, Top-P e Min-P. Deixe desligado se não tiver certeza.",
    "mirostat_tau": "O nível de criatividade que o Mirostat tenta manter.\nMenor = mais focado. Maior = mais variado. 5 é o padrão.",
    "mirostat_eta": "A rapidez com que o Mirostat se corrige.\n0,1 é o padrão. Só tem efeito com o Mirostat ligado.",
    "samplers": "A ordem dos filtros que escolhem cada palavra. Desmarcar um filtro desliga ele.\nSe não souber, deixe como está ou clique em Restaurar padrões.",
    "repeat_penalty": "Evita que o assistente repita as mesmas palavras.\n1 desliga. 1,05 a 1,15 é suave. Valor muito alto deixa o texto esquisito.",
    "repeat_last_n": "Até quantas palavras para trás o \"Repeat penalty\" procura repetições.\n64 é o padrão. 0 desliga.",
    "presence_penalty": "Incentiva o assistente a puxar assuntos novos em vez de voltar aos mesmos.\n0 desliga. Valores positivos = mais variedade de temas.",
    "frequency_penalty": "Quanto mais uma palavra já apareceu, menos o assistente quer usar ela de novo.\n0 desliga. Use valores pequenos (0,1 a 0,5).",
    "dry_multiplier": "Antirrepetição forte: impede que frases ou trechos inteiros se repitam.\n0 desliga. 0,8 é um bom começo se o assistente entra em loop.",
    "dry_base": "O quanto a punição cresce quando o trecho repetido é mais longo.\nPode deixar em 1,75. Só tem efeito com o DRY ligado.",
    "dry_allowed_length": "Repetições curtas até esse tamanho são permitidas (por exemplo, nomes e expressões comuns).\nO padrão 2 funciona bem.",
    "dry_penalty_last_n": "Até quantas palavras para trás o DRY procura repetições.\n64 é o padrão. 0 desliga.",
    "dry_sequence_breakers": "Sinais (como quebra de linha e dois-pontos) que \"zeram\" a contagem de repetição do DRY.\nAjuste avançado: pode deixar como está.",
    "stop": "Palavras ou sinais que fazem o assistente parar de escrever na hora em que aparecem.\nUma por linha. Deixe vazio para ele parar sozinho.",
    "_format": "Escolhe se a resposta sai em texto normal ou em JSON (formato de dados usado por programas).\nPara conversar, deixe em \"Texto livre\".",
    "_json_schema": "O modelo exato do JSON que a resposta deve seguir (quais campos e tipos).\nSó é usado quando o formato é \"JSON seguindo o schema\".",
    "grammar": "Regras rígidas que obrigam a resposta a seguir um padrão (GBNF).\nAjuste para programadores. Deixe vazio se não usa.",
    "_logit_bias": "Proíbe ou favorece palavras específicas.\nNúmero negativo = evita, -100 = proíbe. Positivo = prefere. Exemplo: [[\"talvez\", -100]].",
    "ignore_eos": "Força o assistente a continuar escrevendo até o limite de tamanho, mesmo quando ele já terminou.\nDeixe desligado: senão ele começa a enrolar.",
    "cache_prompt": "Guarda a conversa já lida na memória, para não reler tudo a cada mensagem.\nDeixe ligado: as respostas começam bem mais rápido.",
    "n_keep": "Quando a conversa fica grande demais para a memória do modelo, o começo é apagado. Aqui você escolhe quanto do começo nunca apagar.\n0 = nada fixo. -1 = guarda todo o começo.",
    "t_max_predict_ms": "Tempo máximo, em milissegundos, que o assistente pode passar escrevendo uma resposta (1000 = 1 segundo).\n0 = sem limite.",
    "_timeout": "Quanto tempo o chat espera o modelo responder antes de desistir e mostrar erro.\nAumente se o PC é lento ou as respostas são muito longas.",
    "_font": "O tamanho das letras da conversa.",
    "_width": "A largura da área da conversa na tela.\n\"Tela inteira\" aproveita monitores grandes.",
    "_enter": "Qual tecla envia a mensagem.\nCom Ctrl+Enter, o Enter sozinho só pula linha, bom para escrever textos longos.",
    "_stats": "Mostra embaixo de cada resposta a velocidade (palavras por segundo), o tamanho e quanto tempo levou.",
    "_sysbar": "Mostra no topo da tela quanto a placa de vídeo, a memória e o processador estão sendo usados, com as temperaturas.\nA temperatura do processador só aparece com o programa LibreHardwareMonitor aberto.",
    "_sysrate": "De quanto em quanto tempo os números do topo são atualizados.\nIntervalos maiores usam um pouco menos o PC.",
}
for _f in SPEC:
    _f["help"] = HELP.get(_f["key"], "")
KEYS = [s["key"] for s in SPEC]
DEFAULTS = {s["key"]: s["default"] for s in SPEC}

PRESETS: dict[str, dict] = {
    "Preciso": dict(
        temperature=0.15, top_k=40, top_p=0.95, min_p=0.05, repeat_penalty=1.05,
        dry_multiplier=0.0, xtc_probability=0.0, mirostat=0, dynatemp_range=0.0),
    "Equilibrado": dict(
        temperature=0.5, top_k=40, top_p=0.95, min_p=0.05, repeat_penalty=1.05,
        dry_multiplier=0.0, xtc_probability=0.0, mirostat=0, dynatemp_range=0.0),
    "Código": dict(
        temperature=0.1, top_k=20, top_p=0.9, min_p=0.05, repeat_penalty=1.0,
        dry_multiplier=0.0, xtc_probability=0.0, mirostat=0, dynatemp_range=0.0),
    "Criativo": dict(
        temperature=0.9, top_k=0, top_p=1.0, min_p=0.05, repeat_penalty=1.0,
        dry_multiplier=0.8, xtc_probability=0.0, mirostat=0, dynatemp_range=0.0),
    "Histórias": dict(
        temperature=1.0, top_k=0, top_p=1.0, min_p=0.03, repeat_penalty=1.0,
        dry_multiplier=0.8, xtc_probability=0.5, xtc_threshold=0.1, mirostat=0, dynatemp_range=0.0),
    "Mirostat": dict(
        temperature=0.8, mirostat=2, mirostat_tau=5.0, mirostat_eta=0.1,
        dry_multiplier=0.0, xtc_probability=0.0, dynatemp_range=0.0),
}
PRESET_INFO = {
    "Preciso": "Respostas diretas e fiéis (padrão do modelo)",
    "Equilibrado": "Um pouco mais solto, bom para conversa",
    "Código": "Determinístico, para programação",
    "Criativo": "Mais variado, com anti-repetição DRY",
    "Histórias": "Narrativa e roleplay (DRY + XTC)",
    "Mirostat": "Controle automático de surpresa",
}


def load_saved() -> dict:
    vals = dict(DEFAULTS)
    try:
        saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        vals.update({k: v for k, v in saved.items() if k in DEFAULTS})
    except FileNotFoundError:
        pass
    except Exception as exc:  # noqa: BLE001
        print(f"[ui] ignorando {SETTINGS_FILE.name} inválido: {exc}")
    return vals


# --------------------------------------------------------------------------- #
# Montagem do pedido ao llama-server
# --------------------------------------------------------------------------- #
class SettingsError(ValueError):
    pass


def build_messages(history: list[dict], system_prompt: str, keep_last: int = 0) -> list[dict]:
    """history = mensagens da conversa; a última é a pergunta atual do usuário."""
    past = [
        {"role": m["role"], "content": str(m.get("content") or "")}
        for m in history or []
        if m.get("role") in ("user", "assistant") and str(m.get("content") or "").strip()
    ]
    if keep_last and keep_last > 0 and len(past) > keep_last + 1:
        past = past[-(int(keep_last) + 1):]
        while past and past[0]["role"] != "user":   # o template exige começar pelo usuário
            past.pop(0)
    msgs: list[dict] = []
    if system_prompt and system_prompt.strip():
        msgs.append({"role": "system", "content": system_prompt.strip()})
    return msgs + past


def build_payload(history: list[dict], settings: dict) -> dict:
    s = dict(DEFAULTS)
    s.update({k: v for k, v in (settings or {}).items() if k in DEFAULTS})
    p: dict = {
        "model": MODEL_ALIAS,
        "messages": build_messages(history, s["system_prompt"], int(float(s["_history"] or 0))),
        "stream": True,
    }
    try:
        for k in ("temperature", "top_p", "min_p", "typical_p", "top_n_sigma", "dynatemp_range",
                  "dynatemp_exponent", "repeat_penalty", "presence_penalty", "frequency_penalty",
                  "dry_multiplier", "dry_base", "xtc_probability", "xtc_threshold",
                  "mirostat_tau", "mirostat_eta"):
            p[k] = float(s[k])
        for k in ("max_tokens", "top_k", "min_keep", "repeat_last_n", "dry_allowed_length",
                  "dry_penalty_last_n", "mirostat", "n_keep", "t_max_predict_ms"):
            p[k] = int(float(s[k] or 0))
        p["seed"] = int(float(s["seed"])) if s["seed"] not in (None, "") else -1
    except (TypeError, ValueError) as exc:
        raise SettingsError(f"valor numérico inválido ({exc})") from exc
    p["repeat_last_n"] = max(0, p["repeat_last_n"])
    p["dry_penalty_last_n"] = max(0, p["dry_penalty_last_n"])
    p["cache_prompt"] = bool(s["cache_prompt"])
    p["ignore_eos"] = bool(s["ignore_eos"])
    samplers = [x for x in (s["samplers"] or []) if x in ALL_SAMPLERS]
    if samplers:
        p["samplers"] = samplers

    try:
        breakers = json.loads(s["dry_sequence_breakers"] or "[]")
        if not isinstance(breakers, list):
            raise ValueError
        p["dry_sequence_breakers"] = [str(b) for b in breakers]
    except ValueError as exc:
        raise SettingsError('DRY: quebras de sequência precisa ser uma lista JSON, ex.: ["\\n", ":"]') from exc

    stops = [ln for ln in str(s["stop"] or "").splitlines() if ln.strip()]
    if stops:
        p["stop"] = [ln.encode().decode("unicode_escape") if "\\" in ln else ln for ln in stops][:8]

    if str(s["_logit_bias"] or "").strip():
        try:
            p["logit_bias"] = json.loads(s["_logit_bias"])
        except ValueError as exc:
            raise SettingsError('Logit bias precisa ser JSON, ex.: [["palavra", -100]]') from exc

    if str(s["grammar"] or "").strip():
        p["grammar"] = s["grammar"]
    elif s["_format"] == "json":
        p["response_format"] = {"type": "json_object"}
    elif s["_format"] == "schema":
        try:
            schema = json.loads(s["_json_schema"] or "")
        except ValueError as exc:
            raise SettingsError("O JSON Schema não é um JSON válido.") from exc
        p["response_format"] = {"type": "json_schema", "json_schema": {"name": "resposta", "schema": schema}}
    return p


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #
app = FastAPI(title="Dolphin chat local", docs_url=None, redoc_url=None, openapi_url=None)


class _Estaticos(StaticFiles):
    """Arquivos da página com no-cache: o navegador confere a cada carga (304 quando nada mudou), então uma versão
    nova do chat vale no próximo recarregar, sem Ctrl+F5."""

    def file_response(self, *args, **kwargs):
        resp = super().file_response(*args, **kwargs)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


app.mount("/static", _Estaticos(directory=WEB_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/api/config")
def api_config():
    return {
        "spec": SPEC, "defaults": DEFAULTS, "settings": load_saved(),
        "presets": PRESETS, "preset_info": PRESET_INFO,
        "model": _current_model().name, "n_ctx": N_CTX, "engine": _engine_view(),
    }


@app.post("/api/settings")
async def api_save_settings(request: Request):
    data = await request.json()
    clean = {k: v for k, v in (data or {}).items() if k in DEFAULTS}
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True}


@app.get("/api/status")
async def api_status(pc: str = ""):
    t = pick(pc)
    root, v1, h = t["root"], t["v1"], t["headers"]
    try:
        async with httpx.AsyncClient(timeout=4.0 if t["remote"] else 3.0, verify=t["verify"]) as client:
            if openai_only(t):
                r = await client.get(f"{v1}/models", headers=h)
                state = "on" if r.status_code == 200 else ("auth" if r.status_code in (401, 403) else "off")
            else:
                r = await client.get(f"{root}/health", headers=h)
                state = {200: "on", 503: "load"}.get(r.status_code, "off")
    except httpx.ConnectError as exc:
        state = "cert" if tls_pc.erro_tls(exc) == "cert" else "off"     # certificado diferente do fixado
    except Exception:  # noqa: BLE001
        state = "off"
    if t["remote"] and state == "on" and not PC_INFO.get(t["id"], {}).get("ok"):
        # o PC estava fora do ar quando o chat abriu: agora descobre o tipo (llama-server ou worker)
        info = await asyncio.to_thread(probe, t["url"], t["key"], 5.0, t["cert"])
        if info.get("ok"):
            PC_INFO[t["id"]] = info
    return {"state": state, "base": root, "remote": t["remote"], "pc": t["id"], "name": t["name"],
            "model": PC_INFO.get(t["id"], {}).get("model") if t["remote"] else None}


# ---------------------------------------------------------------- onde o modelo roda
def _pc_view(p: dict) -> dict:
    key, info = p.get("key", ""), PC_INFO.get(p["id"], {})
    root = split_base(p["url"])[0]
    host = tls_pc.host_porta(root)[0]
    cert = p.get("cert", "") if root.startswith("https://") else ""
    try:
        digital = tls_pc.impressao(cert) if cert else ""
    except ValueError:
        digital = ""
    return {"id": p["id"], "name": p["name"], "url": p["url"], "host": host_of(p["url"]),
            "has_key": bool(key), "key_hint": ("…" + key[-4:]) if len(key) >= 8 else ("salva" if key else ""),
            "kind": info.get("kind"), "model": info.get("model"),
            # https: a conversa com esse PC vai criptografada; pinned: com o certificado dele fixado
            "tls": root.startswith("https://"), "pinned": bool(digital), "fingerprint": tls_pc.curta(digital),
            "fingerprint_full": digital, "lan": tls_pc.rede_local(host) and not tls_pc.loopback(host)}


def _engine_view() -> dict:
    local_ok = MANAGER is not None and getattr(MANAGER, "exe", None) is not None and Path(MANAGER.exe).exists()
    return {
        "default": default_id(), "pcs": [_pc_view(p) for p in ENGINE["pcs"]],
        "local_available": local_ok, "local_running": bool(MANAGER is not None and getattr(MANAGER, "running", False)),
        "local_model": _current_model().name if local_ok else "",
    }


@app.get("/api/engine")
def api_engine():
    return _engine_view()


def _key_for(url: str, key: str, pc_id: str = "") -> str:
    """Chave em branco = reaproveita a salva do mesmo PC/endereço (o navegador nunca recebe a chave)."""
    if key:
        return key
    root = split_base(url)[0]
    pc = get_pc(pc_id)
    if pc and pc.get("key") and tls_pc.mesmo_endereco(split_base(pc["url"])[0], root):
        return pc["key"]
    same = next((p for p in ENGINE["pcs"] if p.get("key") and tls_pc.mesmo_endereco(split_base(p["url"])[0], root)), None)
    return same["key"] if same else ""


def _cert_salvo(pc: dict | None, url: str) -> str:
    """Certificado já fixado para esse PC, se o endereço continua o mesmo (com http ou https)."""
    if pc and pc.get("cert") and tls_pc.mesmo_endereco(split_base(pc["url"])[0], split_base(url)[0]):
        return pc["cert"]
    return ""


def _testar_endereco(url: str, key: str, cert: str = "") -> dict:
    """Testa o endereço; um PC da rede que já oferece https (worker novo) passa para https com o certificado fixado.
    Certificado diferente do salvo = erro (nunca volta para http sozinho)."""
    up = tentar_tls(url, key, 8.0, cert)
    if up is not None and (up.get("ok") or up.get("tls_error") == "cert"):
        return up
    return probe(url, key, 8.0, cert)


def _sem_cert(info: dict) -> dict:
    return {k: v for k, v in info.items() if k != "cert"}


@app.post("/api/engine/test")
async def api_engine_test(request: Request):
    data = await request.json()
    url = str(data.get("url") or "").strip()
    pc_id = str(data.get("id") or "")
    key = _key_for(url, str(data.get("key") or "").strip(), pc_id)
    return _sem_cert(await asyncio.to_thread(_testar_endereco, url, key, _cert_salvo(get_pc(pc_id), url)))


@app.post("/api/engine/pc")
async def api_engine_pc(request: Request):
    """Salva um PC: {id?, name, url, key, free_local}. Testa antes; sem id = PC novo."""
    data = await request.json()
    url = str(data.get("url") or "").strip()
    pc_id = str(data.get("id") or "")
    key = _key_for(url, str(data.get("key") or "").strip(), pc_id)
    pc = get_pc(pc_id)
    info = await asyncio.to_thread(_testar_endereco, url, key, _cert_salvo(pc, url))
    if not info.get("ok"):
        return JSONResponse({"error": info["error"]}, status_code=400)
    name = " ".join(str(data.get("name") or "").split())[:40] or host_of(url)
    url = info.get("url") or url                      # o PC oferece https: passa a usar
    if pc is None:
        pc = {"id": "pc" + uuid.uuid4().hex[:8]}
        ENGINE["pcs"].append(pc)
    pc.update(name=name, url=url, key=key, cert=info.get("cert", ""))
    PC_INFO[pc["id"]] = info
    save_engine(ENGINE)
    freeing = False
    if data.get("free_local") and MANAGER is not None and getattr(MANAGER, "running", False):
        freeing = True
        threading.Thread(target=MANAGER.unload, daemon=True).start()   # libera a placa deste PC
    cifra = f' · https, certificado {tls_pc.curta(info["fingerprint"])}' if info.get("cert") else ""
    print(f'[motor] PC "{name}" salvo: {info["root"]} ({info["kind"]}, {info["model"]}){cifra}')
    return {"ok": True, "engine": _engine_view(), "pc": _pc_view(pc), "info": _sem_cert(info), "freeing_local": freeing}


@app.post("/api/engine/pc/tls")
async def api_engine_pc_tls(request: Request):
    """Cadeado do card: passa o PC para https com o certificado dele fixado. Se já havia outro certificado salvo,
    devolve 409 com a impressão digital nova; o usuário confere no painel de lá e manda de novo com {confiar}."""
    data = await request.json()
    pc = get_pc(str(data.get("id") or ""))
    if pc is None:
        return JSONResponse({"error": "PC não encontrado"}, status_code=404)
    root, v1 = split_base(pc["url"])
    host, porta = tls_pc.host_porta(root)
    if not tls_pc.rede_local(host) or tls_pc.loopback(host):
        return JSONResponse({"error": "O certificado próprio vale para PCs da rede local. Pela internet o endereço "
                                      "do túnel já é https."}, status_code=400)
    pem = await asyncio.to_thread(tls_pc.buscar_certificado, host, porta, 5.0)
    if not pem:
        return JSONResponse({"error": f'O PC "{pc["name"]}" não oferece https. Atualize a pasta firebase-worker de '
                                      "lá e reinicie o worker (API_TLS=true no worker.env)."}, status_code=400)
    novo = tls_pc.impressao(pem)
    antigo = pc.get("cert") or ""
    if antigo and antigo != pem and str(data.get("confiar") or "") != novo:
        try:
            antes = tls_pc.curta(tls_pc.impressao(antigo))
        except ValueError:
            antes = "?"
        return JSONResponse({"error": "certificado diferente do salvo", "confirmar": True, "antes": antes,
                             "fingerprint": tls_pc.curta(novo), "fingerprint_full": novo}, status_code=409)
    url = "https://" + v1.split("://", 1)[1]
    info = await asyncio.to_thread(probe, url, pc.get("key", ""), 8.0, pem)
    if not info.get("ok"):
        return JSONResponse({"error": info["error"]}, status_code=400)
    pc.update(url=url, cert=pem)
    PC_INFO[pc["id"]] = info
    save_engine(ENGINE)
    print(f'[motor] PC "{pc["name"]}": https com o certificado {tls_pc.curta(novo)} fixado')
    return {"ok": True, "engine": _engine_view(), "pc": _pc_view(pc), "fingerprint": tls_pc.curta(novo)}


def _subir_para_https() -> None:
    """Ao abrir o chat: os PCs da rede salvos com http:// passam para https:// se o worker de lá já oferece
    (o certificado é fixado nesse primeiro contato). Os que não oferecem continuam como estão."""
    mudou = False
    for pc in list(ENGINE["pcs"]):
        info = tentar_tls(pc["url"], pc.get("key", ""), 6.0, pc.get("cert", ""))
        if info and info.get("ok"):
            pc.update(url=info["url"], cert=info["cert"])
            PC_INFO[pc["id"]] = info
            mudou = True
            print(f'[motor] PC "{pc["name"]}": conversa criptografada (https, certificado {tls_pc.curta(info["fingerprint"])})')
    if mudou:
        save_engine(ENGINE)


@app.post("/api/engine/pc/delete")
async def api_engine_pc_delete(request: Request):
    pc_id = str((await request.json()).get("id") or "")
    ENGINE["pcs"] = [p for p in ENGINE["pcs"] if p["id"] != pc_id]
    PC_INFO.pop(pc_id, None)
    if ENGINE.get("default") == pc_id:
        ENGINE["default"] = "local"
    save_engine(ENGINE)
    return {"ok": True, "engine": _engine_view()}


@app.post("/api/engine/default")
async def api_engine_default(request: Request):
    """Onde as conversas novas começam (e o que o start_chat.bat abre): 'local' ou o id de um PC."""
    pc_id = str((await request.json()).get("pc") or "local")
    ENGINE["default"] = pc_id if pc_id == "local" or get_pc(pc_id) else "local"
    save_engine(ENGINE)
    return {"ok": True, "engine": _engine_view()}


@app.post("/api/engine/local/stop")
def api_engine_local_stop():
    """Desliga o modelo deste PC (libera VRAM e RAM). As conversas nos outros PCs continuam."""
    if MANAGER is None or not getattr(MANAGER, "running", False):
        return {"ok": True, "engine": _engine_view(), "stopping": False}
    if MANAGER.status.get("state") in ("loading", "stopping"):
        return JSONResponse({"error": "O modelo deste PC está carregando ou parando. Espere terminar."}, status_code=409)
    MANAGER.status = {"state": "stopping", "model": MANAGER.model.name if MANAGER.model else "", "msg": "",
                      "since": time.time()}
    threading.Thread(target=MANAGER.unload, daemon=True).start()   # fecha o llama-server e mede o que liberou
    return {"ok": True, "engine": _engine_view(), "stopping": True}


@app.post("/api/engine")
async def api_engine_set(request: Request):
    """{mode: "local", path?}: liga o modelo deste PC (o padrão ou `path`) para as conversas em "Este PC"."""
    data = await request.json()
    mode = data.get("mode")
    if mode == "local":
        if MANAGER is None or not _engine_view()["local_available"]:
            return JSONResponse({"error": "Este PC não tem o modelo instalado (rode o instalar.bat, sem --so-chat). "
                                          "O chat continua apontando para cá, mas fica offline."}, status_code=400)
        if getattr(MANAGER, "running", False) and not data.get("path"):
            return {"ok": True, "engine": _engine_view(), "loading": False}
        try:
            model = _resolve_model(data["path"]) if data.get("path") else _current_model()
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        if MANAGER.status.get("state") in ("loading", "stopping"):
            return JSONResponse({"error": "Já existe um modelo carregando. Espere terminar."}, status_code=409)
        MANAGER.status = {"state": "loading", "phase": "load", "model": model.name, "msg": "", "since": time.time()}
        threading.Thread(target=MANAGER.switch, args=(model,), daemon=True).start()
        return {"ok": True, "engine": _engine_view(), "loading": True}
    return JSONResponse({"error": "modo inválido"}, status_code=400)


# ---------------------------------------------------------------- trocar o modelo
def _current_model() -> Path:
    return Path(MANAGER.model) if MANAGER is not None and MANAGER.model else model_path(CFG)


def _resolve_model(raw: str) -> Path:
    p = Path(str(raw).strip().strip('"'))
    if not p.is_absolute():
        p = MODELS_DIR / p
    if p.suffix.lower() != ".gguf":
        raise ValueError("O arquivo precisa terminar em .gguf")
    if not p.is_file():
        raise ValueError(f"Arquivo não encontrado: {p}")
    if "mmproj" in p.name.lower():
        raise ValueError("Esse arquivo é só o módulo de visão (mmproj), não um modelo de conversa.")
    return p.resolve()


def _save_default(model: Path) -> None:
    """Grava o modelo em config.json (model_file) mexendo só nessa linha."""
    import re
    try:
        value = model.name if model.parent.resolve() == MODELS_DIR.resolve() else str(model)
    except OSError:
        value = str(model)
    text = CONFIG_PATH.read_text(encoding="utf-8-sig")
    new = re.sub(r'("model_file"\s*:\s*)"(?:[^"\\]|\\.)*"', lambda m: m.group(1) + json.dumps(value), text, count=1)
    json.loads(new)  # garante que continua um JSON válido
    CONFIG_PATH.write_text(new, encoding="utf-8")
    CFG["model_file"] = value


@app.get("/api/models")
def api_models():
    cur = _current_model()
    files = sorted((p for p in MODELS_DIR.glob("*.gguf") if "mmproj" not in p.name.lower()), key=lambda p: p.name.lower())
    if cur.exists() and all(p.resolve() != cur.resolve() for p in files):
        files.insert(0, cur)
    try:
        default = model_path(load_config()).resolve()
    except Exception:  # noqa: BLE001
        default = None
    gpus = sysmon.snapshot(max_age=5).get("gpus") or []
    return {
        "managed": MANAGER is not None,
        "engine": _engine_view(),
        "dir": str(MODELS_DIR),
        "current": cur.name,
        "vram_mib": gpus[0]["mem_total"] if gpus else None,
        "status": MANAGER.status if MANAGER is not None else None,
        "models": [{
            "name": p.name, "path": str(p), "gb": round(p.stat().st_size / 1024 ** 3, 2),
            "active": p.resolve() == cur.resolve(), "default": default is not None and p.resolve() == default,
            "external": p.parent.resolve() != MODELS_DIR.resolve(),
        } for p in files],
    }


@app.post("/api/model")
async def api_switch_model(request: Request):
    if MANAGER is None:
        return JSONResponse({"error": "Troca de modelo só funciona com o chat aberto pelo start_chat.bat."}, status_code=400)
    data = await request.json()
    try:
        model = _resolve_model(data.get("path", ""))
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    if MANAGER.status.get("state") in ("loading", "stopping"):
        return JSONResponse({"error": "Já existe um modelo carregando. Espere terminar."}, status_code=409)
    save = bool(data.get("save", True))

    def work():
        if MANAGER.switch(model) and save:
            try:
                _save_default(model)
            except Exception as exc:  # noqa: BLE001
                print(f"[modelo] não deu para salvar no config.json: {exc}")

    MANAGER.status = {"state": "loading", "model": model.name, "msg": "", "since": time.time()}
    threading.Thread(target=work, daemon=True).start()
    return {"ok": True}


@app.post("/api/warmup")
async def api_warmup(request: Request):
    """Faz o modelo recém-carregado ler a conversa aberta (preenche o cache), sem gerar resposta.
    A próxima mensagem começa a responder rápido, como se ele já estivesse na conversa."""
    data = await request.json()
    s = {**DEFAULTS, **load_saved(), **(data.get("settings") or {})}
    msgs = build_messages(data.get("messages") or [], s.get("system_prompt", ""), int(float(s.get("_history") or 0)))
    if not any(m["role"] != "system" for m in msgs):
        return {"ok": True, "tokens": 0, "seconds": 0}
    t = pick(str(data.get("pc") or ""))
    if openai_only(t):
        # o worker não tem /completion: a conversa vai inteira na próxima mensagem (o cache dele reaproveita depois)
        return {"ok": True, "tokens": 0, "seconds": 0, "skipped": True,
                "messages": len([m for m in msgs if m["role"] != "system"])}
    root, h = t["root"], t["headers"]
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(float(s.get("_timeout") or 900), connect=10),
                                     verify=t["verify"]) as client:
            r = await client.post(f"{root}/apply-template", json={"messages": msgs}, headers=h)
            r.raise_for_status()
            prompt = r.json()["prompt"]
            r = await client.post(f"{root}/completion", json={"prompt": prompt, "n_predict": 0, "cache_prompt": True},
                                  headers=h)
            if r.status_code >= 400:
                msg = r.text[:300]
                if "context" in msg.lower() or "exceed" in msg.lower():
                    return JSONResponse({"error": "A conversa é maior que a memória (contexto) deste modelo. "
                                         "Ele vai usar só as mensagens mais recentes."}, status_code=400)
                return JSONResponse({"error": f"O modelo não conseguiu ler a conversa ({r.status_code})."}, status_code=502)
            t = r.json().get("timings") or {}
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"error": f"Falha ao carregar a conversa: {type(exc).__name__}"}, status_code=502)
    return {"ok": True, "tokens": int(t.get("prompt_n") or 0), "seconds": round(time.perf_counter() - t0, 1),
            "messages": len([m for m in msgs if m["role"] != "system"])}


@app.get("/api/model/status")
def api_model_status():
    st = dict(MANAGER.status) if MANAGER is not None else {"state": "idle"}
    if st.get("since"):
        st["elapsed"] = round(time.time() - st["since"])
    st["current"] = _current_model().name
    return st


@app.post("/api/models/open-folder")
def api_open_models_folder():
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(MODELS_DIR)  # noqa: S606
    return {"ok": True}


# ---------------------------------------------------------------- conversa só na RAM (neste mesmo chat)
@app.get("/api/ram/estado")
async def api_ram_estado(pc: str = ""):
    """O que a conversa só na RAM garante com o PC escolhido: garantias, avisos e os limites do navegador.
    Sem conteúdo de ninguém (o teste do motor usa texto aleatório). Ver app/so_ram.py."""
    t = pick(pc)
    d = await asyncio.to_thread(so_ram.estado, t, CFG.get("extra_server_args") or [],
                                PC_INFO.get(t["id"], {}).get("kind"))
    return JSONResponse(d, headers={"Cache-Control": "no-store"})


@app.get("/api/system")
async def api_system(pc: str = ""):
    """Uso de GPU/VRAM, CPU e RAM (com temperaturas) para a barra do topo: deste PC ou do PC da conversa."""
    t = pick(pc) if pc else pick("local")
    base = {"pc": t["id"], "name": t["name"]}
    if not t["remote"]:
        return {**base, **(await asyncio.to_thread(sysmon.snapshot))}
    if PC_INFO.get(t["id"], {}).get("kind") == "llama":
        return {**base, "unavailable": "outro chat (--server-only) não informa o uso do PC"}
    try:
        async with httpx.AsyncClient(timeout=4.0, verify=t["verify"]) as client:
            r = await client.get(f"{t['v1']}/system", headers=t["headers"])
    except httpx.ConnectError as exc:
        return {**base, "unavailable": "certificado diferente do salvo" if tls_pc.erro_tls(exc) == "cert" else "PC fora do ar"}
    except Exception:  # noqa: BLE001
        return {**base, "unavailable": "PC fora do ar"}
    if r.status_code in (401, 403):
        return {**base, "unavailable": "chave recusada"}
    if r.status_code == 404:
        return {**base, "unavailable": "o servidor de lá é de uma versão antiga: atualize a pasta firebase-worker"}
    try:
        data = r.json()
        if r.status_code != 200 or not isinstance(data, dict):
            raise ValueError
    except ValueError:
        return {**base, "unavailable": f"resposta inesperada (HTTP {r.status_code})"}
    return {**base, **{k: data.get(k) for k in ("gpus", "cpu", "ram")}}


@app.get("/api/server")
async def api_server(pc: str = ""):
    t = pick(pc)
    root, v1, h = t["root"], t["v1"], t["headers"]
    if openai_only(t):
        info = await asyncio.to_thread(probe, t["url"], t["key"], 5.0, t["cert"])
        if not info.get("ok"):
            return JSONResponse({"error": info["error"]}, status_code=503)
        PC_INFO[t["id"]] = info
        return {
            "Onde roda": f'{t["name"]} (API compatível com a OpenAI)',
            "Endereço": v1,
            "Conexão": (f'criptografada (https) · certificado {tls_pc.curta(tls_pc.impressao(t["cert"]))}' if t["cert"]
                        else "criptografada (https)" if v1.startswith("https://") else "sem criptografia (http)"),
            "Modelo": info.get("model", "?"),
            "Resposta do servidor": f"{info.get('ms', '?')} ms",
            "Ajustes que valem lá": "temperatura, top-k, top-p, min-p, penalidades, seed, paradas, JSON e máx. de tokens",
        }
    try:
        async with httpx.AsyncClient(timeout=3.0, verify=t["verify"]) as client:
            props = (await client.get(f"{root}/props", headers=h)).json()
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"error": f"Servidor indisponível em {root} ({type(exc).__name__})"}, status_code=503)
    g = props.get("default_generation_settings", {})
    return {
        "Onde roda": f'{t["name"]} (llama-server)' if t["remote"] else "este PC",
        "Endereço": root,
        "Arquivo do modelo": Path(str(props.get("model_path", "?"))).name,
        "Contexto (n_ctx)": f"{g.get('n_ctx', '?')} tokens",
        "Vagas simultâneas": props.get("total_slots", "?"),
        "llama.cpp": props.get("build_info", "?"),
        "Template de chat": g.get("params", {}).get("chat_format", "?"),
    }


OPENAI_FIELDS = ("model", "messages", "stream", "max_tokens", "temperature", "top_p", "top_k", "min_p", "seed",
                 "presence_penalty", "frequency_penalty", "repeat_penalty", "stop", "response_format", "logit_bias")


def _ev(obj: dict) -> bytes:
    return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")


SEM_CACHE = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}


def erro_no_meio(t: dict, err) -> str:
    """Erro que o servidor manda depois de já ter aberto a resposta (linha data: {"error": ...}). O worker faz isso
    quando o pedido passa mais de 20 s na fila: sem ler esse erro, a conversa terminava vazia e sem dizer por quê."""
    e = err if isinstance(err, dict) else {"message": str(err)}
    w = where(t)
    w = w[0].upper() + w[1:]
    if e.get("code") == "server_busy" or e.get("type") == "rate_limit_error":
        return (f"{w} está ocupado: as vagas do modelo de lá ficaram em uso por outros pedidos o tempo todo e este "
                "desistiu de esperar na fila. Tente de novo em instantes.")
    return f"{w} interrompeu a resposta: {str(e.get('message') or e.get('code') or 'erro sem descrição')[:1500]}"


@app.post("/api/chat")
async def api_chat(request: Request):
    """Recebe {messages, settings, pc, ram}; devolve NDJSON com eventos delta / done / error.
    ram=true: conversa só na RAM (app/so_ram.py): nunca pela internet; llama-server sem cache num slot reservado e
    apagado depois; worker com X-Volatil: 1 e resposta descartada se ele não confirmar."""
    body = await request.json()
    ram = body.get("ram") is True
    try:
        payload = build_payload(body.get("messages") or [], body.get("settings") or {})
    except SettingsError as exc:
        return StreamingResponse(iter([_ev({"t": "error", "msg": f"Configuração inválida: {exc}"})]),
                                 media_type="application/x-ndjson", headers=SEM_CACHE)
    try:
        timeout = float((body.get("settings") or {}).get("_timeout") or 900)
    except (TypeError, ValueError):
        timeout = 900.0

    t = pick(str(body.get("pc") or ""))
    root, v1, headers = t["root"], t["v1"], t["headers"]
    worker = so_ram.eh_worker(t, PC_INFO) if ram else openai_only(t)
    if ram:
        motivo = so_ram.bloqueio(t, CFG.get("extra_server_args") or [])
        if motivo:
            return StreamingResponse(iter([_ev({"t": "error", "msg": motivo})]), media_type="application/x-ndjson",
                                     headers=SEM_CACHE)
    if worker:
        # o worker repassa só estes campos ao motor dele; o resto seria ignorado
        payload = {k: v for k, v in payload.items() if k in OPENAI_FIELDS}
        payload["stream_options"] = {"include_usage": True}
        if ram:
            headers = {**headers, so_ram.CABECALHO: "1"}     # o worker não grava, não loga e limpa o slot dele
    elif ram:
        payload["cache_prompt"] = False                      # o motor não reaproveita nem guarda para reaproveitar

    async def gen():
        t0, timings, usage, t_first = time.perf_counter(), None, None, None
        slot = None
        try:
            if ram and not worker:
                slot = await asyncio.to_thread(so_ram.reservar_slot, t)
                if slot is not None:
                    payload["id_slot"] = slot                # só este slot recebe a conversa: é ele que se apaga
            async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10.0), verify=t["verify"]) as client:
                async with client.stream("POST", f"{v1}/chat/completions", json=payload, headers=headers) as resp:
                    if resp.status_code != 200:
                        text = (await resp.aread()).decode("utf-8", "replace")
                        try:
                            text = json.loads(text)["error"]["message"]
                        except Exception:  # noqa: BLE001
                            pass
                        if resp.status_code == 401:
                            text = "chave errada. Confira a chave desse PC em Configurações → LLM (botão Editar)."
                        elif resp.status_code in (429, 503):
                            text = "esse PC está ocupado com outros pedidos. Tente de novo em alguns segundos."
                        w = where(t)
                        yield _ev({"t": "error", "msg": f"{w[0].upper() + w[1:]} respondeu HTTP {resp.status_code}: {text[:1500]}"})
                        return
                    if ram and worker and resp.headers.get(so_ram.CABECALHO) != "1":
                        yield _ev({"t": "error", "msg": so_ram.NAO_CONFIRMOU.format(nome=t["name"])})
                        return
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
                        if not isinstance(obj, dict):
                            continue
                        if obj.get("error"):                 # erro depois de aberta a resposta (fila, motor caiu)
                            yield _ev({"t": "error", "msg": erro_no_meio(t, obj["error"])})
                            return
                        timings = obj.get("timings") or timings
                        usage = obj.get("usage") or usage
                        choices = obj.get("choices") or []
                        piece = (choices[0].get("delta") or {}).get("content") if choices else None
                        if piece:
                            if t_first is None:
                                t_first = time.perf_counter()
                            yield _ev({"t": "delta", "c": piece})
        except httpx.ConnectError as exc:
            msg = (f'PC "{t["name"]}": {CERT_MUDOU}' if t["remote"] and tls_pc.erro_tls(exc) == "cert" else
                   f'Não consegui conectar ao PC "{t["name"]}" em {root}. Ele está ligado, com o servidor aberto?'
                   if t["remote"] else
                   "O modelo deste PC está desligado. Escolha um modelo em Configurações → LLM (ou no botão do "
                   "modo, aba Modelo), ou mude esta conversa para outro PC.")
            yield _ev({"t": "error", "msg": msg})
            return
        except httpx.ReadTimeout:
            yield _ev({"t": "error", "msg": "Tempo esgotado esperando o servidor."})
            return
        except httpx.HTTPError as exc:
            yield _ev({"t": "error", "msg": f"A conexão com {where(t)} caiu ({type(exc).__name__})."})
            return
        finally:
            if ram and not worker:
                so_ram.limpar_depois(t, slot)    # numa thread: vale também quando a aba fecha ou o Parar cancela
        t_end = time.perf_counter()
        if not timings and usage and usage.get("completion_tokens"):
            n = int(usage["completion_tokens"])
            gen_s = max(1e-3, t_end - (t_first or t0))
            timings = {"predicted_n": n, "predicted_per_second": n / gen_s, "prompt_n": usage.get("prompt_tokens")}
        yield _ev({"t": "done", "timings": timings or {}, "elapsed": round(t_end - t0, 2)})

    return StreamingResponse(gen(), media_type="application/x-ndjson", headers=SEM_CACHE)


# --------------------------------------------------------------------------- #
def launch(cfg: dict | None = None) -> None:
    cfg = cfg or CFG
    host = cfg.get("frontend_host", "127.0.0.1")
    port = int(cfg.get("frontend_port", 7860))
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{port}"
    if cfg.get("open_browser", True):
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    if any(split_base(pc["url"])[0].startswith("http://") for pc in ENGINE["pcs"]):
        threading.Thread(target=_subir_para_https, daemon=True, name="https-pcs").start()
    print(f"[ui] chat em {url}  (Ctrl+C para encerrar)")
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    launch()
