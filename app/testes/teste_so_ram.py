r"""Teste da conversa só na RAM do chat (botão "Conversa só na RAM"): app/so_ram.py, /api/chat com ram=true e
/api/ram/estado. Tudo em 127.0.0.1, com um llama-server falso e um worker falso. O chat_engine.json e o
chat_settings.json são trocados por arquivos temporários ANTES de importar o frontend (os seus não são tocados).

Na pasta principal:  .venv\Scripts\python -B -X utf8 app\testes\teste_so_ram.py
(o -B evita gravar __pycache__). Termina com "RESULTADO: tudo certo" e código 0, ou lista as falhas e sai com 1."""
import json
import os
import socket
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
RAIZ = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.mkdtemp(prefix="ram_chat_"))
falhas = []


def confere(cond, texto):
    print(("ok   " if cond else "FALHA ") + texto)
    if not cond:
        falhas.append(texto)


def porta_livre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


# ------------------------------------------------------------------ llama-server falso
LLAMA = {"pedidos": [], "cache_ram": False, "vistos": set(), "lento": False}


class Llama(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/health":
            return self._json({"status": "ok"})
        if self.path == "/props":
            return self._json({"model_path": "models/teste.gguf", "total_slots": 2,
                               "default_generation_settings": {"n_ctx": 4096}})
        if self.path == "/slots":
            return self._json([{"id": 0, "is_processing": False}, {"id": 1, "is_processing": False}])
        if self.path == "/v1/models":
            return self._json({"data": [{"id": "teste"}]})
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        LLAMA["pedidos"].append((self.path, dict(self.headers), body))
        if self.path == "/completion":
            p = body.get("prompt")
            cache = 96 if LLAMA["cache_ram"] and p in LLAMA["vistos"] else 0
            if p != " ":
                LLAMA["vistos"].add(p)
            return self._json({"content": "", "timings": {"cache_n": cache}})
        if self.path == "/v1/chat/completions":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            partes = ["Olá ", "da ", "RAM."] if not LLAMA["lento"] else [f"p{i} " for i in range(40)]
            try:
                for w in partes:
                    ch = {"choices": [{"delta": {"content": w}}]}
                    self.wfile.write(f"data: {json.dumps(ch)}\n\n".encode())
                    self.wfile.flush()
                    time.sleep(0.15 if LLAMA["lento"] else 0.01)
                fim = {"choices": [{"delta": {}, "finish_reason": "stop"}], "timings": {"predicted_n": 3}}
                self.wfile.write(f"data: {json.dumps(fim)}\n\ndata: [DONE]\n\n".encode())
            except OSError:
                pass
            return
        self._json({"error": "not found"}, 404)


# ------------------------------------------------------------------ worker falso (API OpenAI do uncesorend)
WORKER = {"pedidos": [], "confirma": True, "erro": None}   # erro: objeto mandado depois de aberta a resposta
KEY = "chave-teste"


class Worker(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200, extra=None):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _auth(self):
        return self.headers.get("Authorization") == f"Bearer {KEY}"

    def do_GET(self):
        if not self._auth():
            return self._json({"error": "unauthorized"}, 401)
        if self.path == "/v1/volatil":
            return self._json({"volatil": True, "aceita": True,
                               "motor": {"cache_ram": "desligado", "log_detalhado": False},
                               "sistema": {"avisos": [{"titulo": "aviso de teste do PC de lá"}]}})
        if self.path == "/v1/models":
            return self._json({"data": [{"id": "dolphin"}]})
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        WORKER["pedidos"].append((self.path, dict(self.headers), body))
        if not self._auth():
            return self._json({"error": "unauthorized"}, 401)
        if self.path != "/v1/chat/completions":
            return self._json({"error": "not found"}, 404)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        if WORKER["confirma"] and self.headers.get("X-Volatil") == "1":
            self.send_header("X-Volatil", "1")
        self.end_headers()
        try:                                   # o chat pode cortar a conexão (resposta descartada)
            if WORKER["erro"]:                 # como o worker de verdade: fila passou de 20 s, abre e depois avisa
                self.wfile.write(b": ping\n\n")
                self.wfile.write(f"data: {json.dumps({'error': WORKER['erro']})}\n\ndata: [DONE]\n\n".encode())
                self.wfile.flush()
                return
            for w in ["Resposta ", "do ", "worker."]:
                self.wfile.write(f"data: {json.dumps({'choices': [{'delta': {'content': w}}]})}\n\n".encode())
                self.wfile.flush()
            self.wfile.write(b"data: [DONE]\n\n")
        except OSError:
            pass


def servir(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


llama_srv, llama_porta = servir(Llama)
worker_srv, worker_porta = servir(Worker)
os.environ["LLAMA_SERVER_URL"] = f"http://127.0.0.1:{llama_porta}"

sys.path.insert(0, str(RAIZ / "app"))
import common  # noqa: E402

common.ENGINE_FILE = TMP / "chat_engine.json"          # nunca o arquivo do usuário
import frontend  # noqa: E402

frontend.SETTINGS_FILE = TMP / "chat_settings.json"   # idem
import so_ram  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

confere(frontend.ENGINE == {"default": "local", "pcs": []}, "chat começou com a lista de PCs vazia (arquivo temporário)")
confere(frontend.BASE == f"http://127.0.0.1:{llama_porta}", "o modelo 'deste PC' é o llama-server falso")
frontend.CFG["extra_server_args"] = []
cli = TestClient(frontend.app, client=("127.0.0.1", 50000))
MSG = [{"role": "user", "content": "segredo da conversa"}]


def chat(pc="local", ram=True, settings=None):
    r = cli.post("/api/chat", json={"messages": MSG, "settings": settings or {}, "pc": pc, "ram": ram})
    ev = [json.loads(x) for x in r.text.splitlines() if x.strip()]
    return r, ev, "".join(e.get("c", "") for e in ev if e["t"] == "delta")


def espera(cond, s=5.0):
    fim = time.time() + s
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


def apagamentos():
    return [b for p, _h, b in LLAMA["pedidos"] if p == "/completion" and b.get("prompt") == " "]


# 1. estado com o modelo deste PC (llama-server), cache de prompts desligado
d = cli.get("/api/ram/estado?pc=local").json()
confere(d["ok"] and d["tipo"] == "llama" and d["erro"] is None, f"estado deste PC: ok, tipo llama ({d.get('erro')})")
confere(any("não guarda cópia" in g for g in d["garantias"]), "estado: teste do cache feito agora (desligado)")
confere(any("navegador não trava a memória" in x for x in d["limites"]), "estado: limites do navegador listados")
testes = [b for p, _h, b in LLAMA["pedidos"] if p == "/completion" and b.get("prompt") != " "]
confere(testes and all("segredo" not in b["prompt"] for b in testes), "teste do cache usa texto aleatório, nunca conversa")

# 2. conversa só na RAM com o modelo deste PC
LLAMA["pedidos"].clear()
r, ev, texto = chat()
confere(texto == "Olá da RAM." and ev[-1]["t"] == "done", f"conversa só na RAM respondeu: {texto!r}")
confere(r.headers.get("cache-control") == "no-store", "resposta do chat com Cache-Control: no-store")
envio = [b for p, _h, b in LLAMA["pedidos"] if p == "/v1/chat/completions"][0]
confere(envio.get("cache_prompt") is False, "llama-server recebeu cache_prompt=false")
confere(envio.get("id_slot") in (0, 1), f"llama-server recebeu a vaga reservada (id_slot={envio.get('id_slot')})")
confere(espera(lambda: any(b.get("id_slot") == envio.get("id_slot") for b in apagamentos())),
        "a vaga usada foi apagada logo depois (prompt ' ', n_predict 0)")
ap = apagamentos()[0] if apagamentos() else {}
confere(ap.get("n_predict") == 0 and ap.get("cache_prompt") is False, "o apagamento não gera texto nem usa cache")
confere(espera(lambda: not so_ram._RESERVADOS.get(frontend.BASE)), "a reserva da vaga foi solta")

# 3. conversa normal: nada muda (sem vaga fixa, sem apagamento)
LLAMA["pedidos"].clear()
r, ev, texto = chat(ram=False, settings={"cache_prompt": True})
envio = [b for p, _h, b in LLAMA["pedidos"] if p == "/v1/chat/completions"][0]
time.sleep(0.5)
confere(texto == "Olá da RAM." and "id_slot" not in envio and envio.get("cache_prompt") is not False,
        "conversa normal: sem id_slot e com o cache de sempre")
confere(not apagamentos(), "conversa normal: nenhuma vaga apagada")

# 4. log detalhado no modelo deste PC: bloqueia antes de enviar
LLAMA["pedidos"].clear()
frontend.CFG["extra_server_args"] = ["-lv", "4"]
d = cli.get("/api/ram/estado?pc=local").json()
confere(not d["ok"] and d["permanente"] and "log detalhado" in d["erro"], "estado: -lv 4 bloqueia (permanente)")
r, ev, texto = chat()
confere(ev[0]["t"] == "error" and "log detalhado" in ev[0]["msg"] and not texto, "chat: -lv 4 recusa a conversa só na RAM")
confere(not [1 for p, _h, _b in LLAMA["pedidos"] if p == "/v1/chat/completions"], "com -lv 4 nada foi enviado ao modelo")
frontend.CFG["extra_server_args"] = ["--verbose"]
confere(chat()[1][0]["t"] == "error", "chat: --verbose também recusa")
frontend.CFG["extra_server_args"] = []

# 5. cache de prompts ligado no motor: vira aviso
so_ram._TESTES.clear()
LLAMA["cache_ram"] = True
d = cli.get("/api/ram/estado?pc=local").json()
confere(d["ok"] and any("guarda cópias" in a for a in d["avisos"]), "estado: cache de prompts ligado aparece como aviso")
LLAMA["cache_ram"] = False
so_ram._TESTES.clear()

# 6. PC da internet: nunca
frontend.ENGINE["pcs"].append({"id": "net1", "name": "PC pela internet", "url": "https://exemplo-teste.ngrok-free.dev/v1",
                               "key": KEY, "cert": ""})
d = cli.get("/api/ram/estado?pc=net1").json()
confere(not d["ok"] and d["permanente"] and "internet" in d["erro"], "estado: PC da internet bloqueado (permanente)")
r, ev, texto = chat(pc="net1")
confere(ev[0]["t"] == "error" and "internet" in ev[0]["msg"] and not texto, "chat: PC da internet recusa a conversa só na RAM")

# 7. worker de outro PC da rede: X-Volatil e confirmação
frontend.ENGINE["pcs"].append({"id": "w1", "name": "PC da rede", "url": f"http://127.0.0.1:{worker_porta}/v1",
                               "key": KEY, "cert": ""})
frontend.PC_INFO["w1"] = {"ok": True, "kind": "openai", "model": "dolphin"}
d = cli.get("/api/ram/estado?pc=w1").json()
confere(d["ok"] and d["tipo"] == "worker", f"estado do worker: ok ({d.get('erro')})")
confere(any('confirma o modo' in g for g in d["garantias"]), "estado: o worker confirma o modo")
confere(any("PC da rede: aviso de teste" in a for a in d["avisos"]), "estado: avisos do sistema de lá aparecem com o nome do PC")
WORKER["pedidos"].clear()
r, ev, texto = chat(pc="w1")
h = [hh for p, hh, _b in WORKER["pedidos"] if p == "/v1/chat/completions"][0]
confere(h.get("X-Volatil") == "1", "worker recebeu X-Volatil: 1")
confere(texto == "Resposta do worker." and ev[-1]["t"] == "done", f"worker confirmou e a resposta veio: {texto!r}")

# 8. worker antigo (não confirma): a resposta é descartada
WORKER["confirma"] = False
r, ev, texto = chat(pc="w1")
confere(not texto and ev[0]["t"] == "error" and "não confirmou" in ev[0]["msg"], "worker sem confirmação: resposta descartada")
WORKER["confirma"] = True

# 9. conversa normal com o worker: sem o cabeçalho
WORKER["pedidos"].clear()
r, ev, texto = chat(pc="w1", ram=False)
h = [hh for p, hh, _b in WORKER["pedidos"] if p == "/v1/chat/completions"][0]
confere("X-Volatil" not in h and texto == "Resposta do worker.", "conversa normal com o worker: sem X-Volatil")

# 9b. erro que chega depois de aberta a resposta (worker ocupado: desistiu da fila em 120 s) vira mensagem, não
#     resposta vazia
WORKER["erro"] = {"message": "servidor ocupado: tempo de espera esgotado", "type": "rate_limit_error",
                  "code": "server_busy"}
r, ev, texto = chat(pc="w1")
confere(not texto and ev[-1]["t"] == "error" and "está ocupado" in ev[-1]["msg"] and "PC da rede" in ev[-1]["msg"],
        f"worker ocupado no meio da resposta: o chat avisa ({ev[-1].get('msg', '')[:60]!r})")
WORKER["erro"] = {"message": "o modelo falhou (detalhes omitidos no modo volátil)", "type": "api_error",
                  "code": "engine_error"}
r, ev, texto = chat(pc="w1", ram=False)
confere(ev[-1]["t"] == "error" and "interrompeu a resposta: o modelo falhou" in ev[-1]["msg"],
        "outro erro no meio da resposta: o chat mostra a mensagem do servidor")
WORKER["erro"] = None

# 10. o servidor do chat não guarda nada: nenhum arquivo novo com o texto na pasta temporária nem no local_data
achou = [f for f in list(TMP.rglob("*")) + list((RAIZ / "local_data").rglob("*.json"))
         if f.is_file() and f.stat().st_size < 5_000_000 and "segredo da conversa" in f.read_text("utf-8", "ignore")]
confere(not achou, f"nenhum arquivo com o texto da conversa ({achou})")

# 11. arquivos da página com no-cache (versão nova vale no próximo recarregar)
r = cli.get("/static/app.js")
confere(r.status_code == 200 and r.headers.get("cache-control") == "no-cache", "app.js servido com no-cache")
confere("/api/cofre/abrir" not in r.text and "newRamChat" in r.text, "app.js novo: o botão não abre mais o cofre")
idx = cli.get("/").text
confere('id="new-ram"' in idx and 'id="ram-box"' in idx and "app.js?v=" in idx, "index.html novo")
confere(cli.post("/api/cofre/abrir", json={}).status_code in (404, 405), "a rota antiga do cofre saiu")

# 12. aba fechada no meio da resposta: a vaga é apagada mesmo assim (servidor de verdade, conexão cortada)
import httpx  # noqa: E402
import uvicorn  # noqa: E402

porta = porta_livre()
servidor = uvicorn.Server(uvicorn.Config(frontend.app, host="127.0.0.1", port=porta, log_level="warning"))
threading.Thread(target=servidor.run, daemon=True).start()
espera(lambda: servidor.started, 10)
LLAMA["pedidos"].clear()
LLAMA["lento"] = True
with httpx.Client(timeout=10) as c:
    with c.stream("POST", f"http://127.0.0.1:{porta}/api/chat",
                  json={"messages": MSG, "settings": {}, "pc": "local", "ram": True}) as resp:
        for linha in resp.iter_lines():
            if '"delta"' in linha:
                break                      # primeira parte chegou: "fecha a aba"
envio = [b for p, _h, b in LLAMA["pedidos"] if p == "/v1/chat/completions"]
slot = envio[0].get("id_slot") if envio else None
confere(slot in (0, 1), f"resposta lenta começou na vaga {slot}")
confere(espera(lambda: any(b.get("id_slot") == slot for b in apagamentos()), 8),
        "aba fechada no meio: a vaga foi apagada mesmo assim")
LLAMA["lento"] = False
servidor.should_exit = True
time.sleep(0.5)

print()
print("RESULTADO:", "tudo certo" if not falhas else f"{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
