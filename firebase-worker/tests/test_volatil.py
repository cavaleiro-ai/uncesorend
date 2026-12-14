"""Testes do modo volátil do worker (cabeçalho X-Volatil: 1 em /v1/chat/completions e a rota GET /v1/volatil):
o motor recebe cache_prompt=false e um slot fixo, o slot é limpo no fim (também quando o cliente cai no meio),
erros e logs não levam o texto, pedidos são recusados se o log do motor guardaria as conversas, o motor sobe com
--cache-ram 0 e os dumps de falha ficam desligados (e são herdados pelo llama-server)."""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from test_agent import make_settings  # noqa: E402
from test_openai import RawLLM  # noqa: E402
from worker import engine_boot, verificacoes_sistema  # noqa: E402
from worker.api_server import ApiService, serve  # noqa: E402
from worker.config import Settings  # noqa: E402
from worker.engine_boot import find_free_port  # noqa: E402
from worker.llm import LLMError  # noqa: E402
from worker.volatil import log_detalhado, pedido_volatil  # noqa: E402

WID = 444444444444444444
VOL = {"X-Volatil": "1"}
LIMPEZA = {"prompt": " ", "n_predict": 0, "cache_prompt": False}


def corpo(**extra) -> dict:
    return {"model": "dolphin", "messages": [{"role": "user", "content": "uma pergunta qualquer"}], "max_tokens": 20,
            **extra}


class MotorFalso:
    """Imita as rotas do llama-server que o modo volátil usa: /slots, /props e /completion.
    Com cache_ram=True responde como o motor com cache de prompts na RAM (um prompt já visto volta do cache)."""

    def __init__(self, cache_ram: bool = False, slots: int = 2, com_slots: bool = True):
        self.cache_ram, self.n, self.com_slots, self.carregando = cache_ram, slots, com_slots, False
        self.pedidos: list[dict] = []          # corpos recebidos em /completion
        self.limpezas: list = []               # id_slot de cada limpeza (prompt " ", n_predict 0)
        self._vistos: set[str] = set()
        self._trava = threading.Lock()
        motor = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, obj, code: int = 200) -> None:
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):  # noqa: N802
                if self.path == "/slots" and motor.com_slots:
                    self._json([{"id": i, "is_processing": False} for i in range(motor.n)])
                elif self.path == "/slots":
                    self._json({"error": {"code": 501, "message": "This server does not support slots endpoint."}}, 501)
                elif self.path == "/props":
                    self._json({"total_slots": motor.n})
                else:
                    self._json({"error": "not found"}, 404)

            def do_POST(self):  # noqa: N802
                n = int(self.headers.get("Content-Length") or 0)
                c = json.loads(self.rfile.read(n) or b"{}")
                if motor.carregando:
                    self._json({"error": {"code": 503, "message": "Loading model"}}, 503)
                    return
                with motor._trava:
                    motor.pedidos.append(c)
                    if c.get("prompt") == " " and c.get("n_predict") == 0:
                        motor.limpezas.append(c.get("id_slot"))
                    p = str(c.get("prompt"))
                    cache = 100 if motor.cache_ram and c.get("cache_prompt") and p in motor._vistos else 0
                    motor._vistos.add(p)
                self._json({"content": "", "timings": {"cache_n": cache}})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/v1"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def fechar(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()


@pytest.fixture
def motores():
    abertos: list[MotorFalso] = []

    def _novo(**kw) -> MotorFalso:
        m = MotorFalso(**kw)
        abertos.append(m)
        return m

    yield _novo
    for m in abertos:
        m.fechar()


@pytest.fixture
def motor(motores):
    return motores()


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(verificacoes_sistema, "verificar", lambda: [
        {"chave": "pagefile", "titulo": "Arquivo de paginação sem criptografia", "detalhe": "d", "recomendacao": "r"}])
    abertos = []

    def _abrir(llm, motor: MotorFalso, **over):
        s = make_settings(tmp_path, engine_url=motor.url, **over)
        svc = ApiService(s, llm, WID, max_active=2)
        port = find_free_port(19760 + 7 * len(abertos))
        server = serve(svc, "127.0.0.1", port)
        cli = httpx.Client(base_url=f"http://127.0.0.1:{port}/v1", headers={"Authorization": "Bearer segredo"},
                           timeout=30)
        abertos.append((server, cli))
        return svc, cli

    yield _abrir
    for server, cli in abertos:
        cli.close()
        server.shutdown()
        server.server_close()


def esperar(cond, segundos: float = 5.0) -> bool:
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def texto_do_stream(r) -> str:
    partes = []
    for linha in r.iter_lines():
        if linha.startswith("data:") and linha != "data: [DONE]":
            d = json.loads(linha[5:])
            if d.get("choices"):
                partes.append(d["choices"][0]["delta"].get("content") or "")
    return "".join(partes)


# ------------------------------------------------------------------ pedido volátil
def test_stream_volatil_usa_slot_sem_cache_e_limpa_no_fim(api, motor):
    llm = RawLLM("resposta do modelo")
    svc, cli = api(llm, motor)
    with cli.stream("POST", "/chat/completions", json=corpo(stream=True), headers=VOL) as r:
        assert r.status_code == 200 and r.headers.get("x-volatil") == "1"
        assert texto_do_stream(r) == "resposta do modelo"
    p = llm.payloads[0]
    assert p["cache_prompt"] is False and p["id_slot"] == 0          # o motor não casa com cache e usa o slot 0
    assert motor.limpezas == [0] and motor.pedidos == [dict(LIMPEZA, id_slot=0)]   # limpo antes do [DONE]
    assert svc.volatil._reservados == set()


def test_sem_streaming_volatil_tambem_limpa(api, motor):
    llm = RawLLM("Canberra.")
    svc, cli = api(llm, motor)
    r = cli.post("/chat/completions", json=corpo(), headers=VOL)
    assert r.status_code == 200 and r.headers.get("x-volatil") == "1"
    assert r.json()["choices"][0]["message"]["content"] == "Canberra."
    assert llm.payloads[0]["cache_prompt"] is False and llm.payloads[0]["id_slot"] == 0
    assert motor.limpezas == [0]


def test_pedido_normal_nao_muda(api, motor):
    llm = RawLLM("oi", "oi")
    _svc, cli = api(llm, motor)
    r = cli.post("/chat/completions", json=corpo())
    assert r.status_code == 200 and "x-volatil" not in r.headers
    with cli.stream("POST", "/chat/completions", json=corpo(stream=True)) as rs:
        assert rs.status_code == 200 and "x-volatil" not in rs.headers
        texto_do_stream(rs)
    assert all("cache_prompt" not in p and "id_slot" not in p for p in llm.payloads)
    assert motor.pedidos == []                                       # nenhuma limpeza nem consulta de slots


class LLMLento(RawLLM):
    """Gera devagar (400 trechos) e avisa quando o worker fecha o gerador (= aborta a geração no motor)."""

    def __init__(self):
        super().__init__()
        self.fechado = threading.Event()
        self.produzidos = 0

    def raw_stream(self, payload):
        self.payloads.append(payload)
        try:
            for i in range(400):
                time.sleep(0.02)
                self.produzidos += 1
                yield {"choices": [{"index": 0, "delta": {"content": f"trecho {i} "}, "finish_reason": None}]}
        finally:
            self.fechado.set()


def test_cliente_cai_no_meio_e_o_slot_e_limpo(api, motor):
    llm = LLMLento()
    svc, cli = api(llm, motor)
    with cli.stream("POST", "/chat/completions", json=corpo(stream=True), headers=VOL) as r:
        assert r.status_code == 200
        linhas = r.iter_lines()
        assert next(l for l in linhas if "trecho" in l)              # recebeu o começo e desconecta
    assert llm.fechado.wait(10), "a geração no motor não foi abortada"
    assert llm.produzidos < 400                                      # parou antes do fim
    assert esperar(lambda: motor.limpezas == [0]), motor.limpezas
    assert esperar(lambda: svc.volatil._reservados == set())


def test_pedidos_volateis_simultaneos_usam_slots_diferentes(api, motor):
    llm = RawLLM("a", "b", delay=0.5)
    svc, cli = api(llm, motor)
    with ThreadPoolExecutor(2) as ex:
        rs = list(ex.map(lambda _: cli.post("/chat/completions", json=corpo(), headers=VOL), range(2)))
    assert [r.status_code for r in rs] == [200, 200]
    assert sorted(p["id_slot"] for p in llm.payloads) == [0, 1]
    assert sorted(motor.limpezas) == [0, 1]
    assert svc.volatil._reservados == set()


def test_motor_sem_rota_slots_limpa_todos_os_slots(api, motores):
    motor = motores(com_slots=False)                                # llama-server com --no-slots
    llm = RawLLM("ok")
    _svc, cli = api(llm, motor)
    assert cli.post("/chat/completions", json=corpo(), headers=VOL).status_code == 200
    assert "id_slot" not in llm.payloads[0] and llm.payloads[0]["cache_prompt"] is False
    assert sorted(motor.limpezas) == [0, 1]                         # sem saber qual: limpa todos (total_slots)


def test_erros_no_modo_volatil_nao_levam_texto(api, motor, caplog):
    segredo = "TEXTO-DA-CONVERSA-9931"
    llm = RawLLM(error=LLMError(f"o motor respondeu 500: {segredo}", status=500))
    _svc, cli = api(llm, motor)
    caplog.set_level(logging.DEBUG)
    r = cli.post("/chat/completions", json=corpo(), headers=VOL)
    assert r.status_code == 502 and r.headers.get("x-volatil") == "1"
    assert segredo not in r.text and r.json()["error"]["code"] == "engine_error"
    with cli.stream("POST", "/chat/completions", json=corpo(stream=True), headers=VOL) as rs:
        texto = rs.read().decode("utf-8")                            # o erro chega depois de aberta a resposta
    assert "engine_error" in texto and segredo not in texto
    assert segredo not in caplog.text
    assert motor.limpezas == [0, 0]                                  # o slot é limpo mesmo quando dá erro
    r = cli.post("/chat/completions", json=corpo())                  # sem o cabeçalho o detalhe continua vindo
    assert r.status_code == 502 and segredo in r.text


def test_recusa_quando_o_log_do_motor_guardaria_a_conversa(api, motor):
    llm = RawLLM("normal")
    _svc, cli = api(llm, motor, start_engine=True, llamacpp_extra_args="-c 4096 -lv 4")
    r = cli.post("/chat/completions", json=corpo(), headers=VOL)
    assert r.status_code == 409 and r.json()["error"]["code"] == "volatile_unavailable"
    assert llm.payloads == [] and motor.pedidos == []                # nada chegou ao motor
    assert cli.post("/chat/completions", json=corpo()).status_code == 200   # pedidos normais seguem
    d = cli.get("/volatil").json()
    assert d["aceita"] is False and d["motor"]["log_detalhado"] is True


def test_log_detalhado_variantes():
    assert log_detalhado("-v", {}) and log_detalhado("--verbose", {}) and log_detalhado("--log-verbose", {})
    assert log_detalhado("-lv 4", {}) and log_detalhado("--verbosity 5", {}) and log_detalhado("--log-verbosity=4", {})
    assert not log_detalhado("-lv 3", {}) and not log_detalhado("", {}) and not log_detalhado("-c 4096 -fa on", {})
    assert log_detalhado("", {"LLAMA_ARG_LOG_VERBOSITY": "5"}) and not log_detalhado("", {"LLAMA_ARG_LOG_VERBOSITY": "3"})


def test_cabecalho_volatil():
    assert pedido_volatil({"X-Volatil": "1"}) and pedido_volatil({"X-Volatil": " true "})
    assert not pedido_volatil({"X-Volatil": "0"}) and not pedido_volatil({})


# ------------------------------------------------------------------ GET /v1/volatil
def test_rota_volatil_testa_o_motor_e_informa_o_sistema(api, motor):
    _svc, cli = api(RawLLM(), motor)
    r = cli.get("/volatil")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["volatil"] is True and d["aceita"] is True and d["cabecalho"] == "X-Volatil"
    assert d["motor"]["cache_ram"] == "desligado" and d["motor"]["log_detalhado"] is False
    assert d["sistema"]["avisos"][0]["chave"] == "pagefile" and d["garantias"] and d["limites"]
    textos = [p["prompt"] for p in motor.pedidos if p["prompt"] != " "]
    assert len(textos) == 3 and len(set(textos)) == 2                # texto aleatório P, Q, P (nada de conversa)
    assert len(motor.limpezas) >= 2                                  # e limpou os slots depois
    n = len(motor.pedidos)
    assert cli.get("/volatil").json()["motor"]["cache_ram"] == "desligado"
    assert len(motor.pedidos) == n                                   # resultado guardado: não testa de novo


def test_rota_volatil_acusa_motor_com_cache_de_prompts(api, motores):
    motor = motores(cache_ram=True)
    _svc, cli = api(RawLLM(), motor)
    assert cli.get("/volatil").json()["motor"]["cache_ram"] == "ligado"


def test_motor_carregando_nao_fica_guardado_como_desconhecido(api, motor):
    motor.carregando = True
    _svc, cli = api(RawLLM(), motor)
    assert cli.get("/volatil").json()["motor"]["cache_ram"] == "desconhecido"
    motor.carregando = False
    assert cli.get("/volatil").json()["motor"]["cache_ram"] == "desligado"    # testou de novo


def test_verificacoes_do_sistema_rodam_de_verdade():
    avisos = verificacoes_sistema.verificar()
    assert isinstance(avisos, list)
    for a in avisos:
        assert {"chave", "titulo", "detalhe", "recomendacao"} <= set(a)


# ------------------------------------------------------------------ motor e processo
def _settings_motor(tmp_path) -> Settings:
    s = Settings()
    s.models_dir, s.gguf_file = str(tmp_path), "m.gguf"
    (tmp_path / "m.gguf").write_bytes(b"x")
    return s


def test_motor_sobe_sem_cache_de_prompts(tmp_path, monkeypatch):
    s = _settings_motor(tmp_path)
    monkeypatch.setattr(engine_boot, "ajuda_do_motor", lambda exe: "-cram, --cache-ram N   set the maximum cache size")
    args = engine_boot.EngineProcess(s).build_args()
    assert args[args.index("--cache-ram") + 1] == "0"
    s.llamacpp_extra_args = "--cache-ram 4096"                       # o usuário escolheu outro valor: respeita
    args = engine_boot.EngineProcess(s).build_args()
    assert args.count("--cache-ram") == 1 and args[args.index("--cache-ram") + 1] == "4096"
    s.llamacpp_extra_args = "-cram 2048"
    assert "--cache-ram" not in engine_boot.EngineProcess(s).build_args()
    s.llamacpp_extra_args = ""
    monkeypatch.setattr(engine_boot, "ajuda_do_motor", lambda exe: "")   # build antiga, sem a opção
    assert "--cache-ram" not in engine_boot.EngineProcess(s).build_args()


def test_build_instalada_aceita_cache_ram():
    exe = Settings().resolved_server_exe
    if not Path(exe).exists():
        pytest.skip("llama-server não instalado nesta pasta")
    assert "--cache-ram" in engine_boot.ajuda_do_motor(Path(exe))


@pytest.mark.skipif(sys.platform != "win32", reason="modo de erro do Windows")
def test_dumps_desligados_e_herdados_pelo_motor():
    codigo = ("import ctypes, subprocess, sys\n"
              "from worker.volatil import sem_dumps_de_falha\n"
              "ok = sem_dumps_de_falha()\n"
              "filho = subprocess.run([sys.executable, '-c', 'import ctypes; print(ctypes.WinDLL(\"kernel32\").GetErrorMode())'],"
              " capture_output=True, text=True).stdout.strip()\n"
              "print(ok, ctypes.WinDLL('kernel32').GetErrorMode(), filho)\n")
    r = subprocess.run([sys.executable, "-B", "-c", codigo], cwd=RAIZ, capture_output=True, text=True, timeout=120,
                       creationflags=subprocess.CREATE_DEFAULT_ERROR_MODE)   # começa sem nada herdado (modo 0)
    ok, proprio, filho = r.stdout.split()
    assert ok == "True", r.stderr
    assert int(proprio) & 0x8003 == 0x8003                           # sem caixa de falha nem relatório/dump do WER
    assert int(filho) & 0x8003 == 0x8003                             # o llama-server (filho) herda o mesmo modo
