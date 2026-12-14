"""Provas do cofre (rodar na raiz: .venv\\Scripts\\python -B -X utf8 -m unittest cofre.testes.test_cofre -v).

(a) nenhum arquivo é criado ou modificado durante o uso ......... TesteSemDisco
(b) os buffers ficam zerados depois de apagar e de encerrar ..... TesteZerar, TesteEncerramento
(c) o travamento de memória está ativo .......................... TesteTravamento
e também: sem dumps de falha, área de transferência, captura de tela, rede só local, JSON nos buffers,
conversa com llama-server e com o worker (servidores falsos), https com o certificado fixado pelo chat (TesteHttps),
notas, verificações e a janela.
"""
from __future__ import annotations

import ctypes
import json
import os
import random
import re
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True

from cofre import area_transferencia, conversa, imagem, jsonbuf, memoria, protecao, rede, tela, verificacoes  # noqa: E402
from cofre.memoria import BufferSeguro, de_texto  # noqa: E402
from cofre.notas import Notas  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
WINDOWS = sys.platform == "win32"
SEGREDO = "SEGREDO-DO-TESTE-7781 o cofre azul fica atras do quadro"
memoria.proteger_processo()


# ------------------------------------------------------------------------------------------- servidores falsos
class _Falso(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200, extra=None):
        corpo = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):  # noqa: N802
        srv = self.server
        srv.pedidos.append(("GET", self.path, dict(self.headers), b""))
        if self.path == "/v1/volatil":
            if srv.tipo == "worker" and srv.volatil_resposta:
                self._json(srv.volatil_resposta[1], srv.volatil_resposta[0])
            elif srv.tipo == "worker":
                self._json({"volatil": True, "aceita": True, "motor": {"cache_ram": "desligado", "log_detalhado": False},
                            "sistema": {"avisos": []}})
            else:
                self._json({"error": "not found"}, 404)
        elif self.path == "/props" and srv.tipo == "llama":
            self._json({"total_slots": 2})
        elif self.path == "/slots" and srv.tipo == "llama":
            self._json([{"id": 0, "is_processing": False}, {"id": 1, "is_processing": False}])
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):  # noqa: N802
        srv = self.server
        n = int(self.headers.get("Content-Length") or 0)
        corpo = self.rfile.read(n)
        srv.pedidos.append(("POST", self.path, dict(self.headers), corpo))
        if self.path == "/completion":
            self._json({"content": "", "timings": {"cache_n": 0}})
            return
        if self.path != "/v1/chat/completions":
            self._json({"error": "not found"}, 404)
            return
        eventos = [{"choices": [{"delta": {"role": "assistant", "content": ""}, "finish_reason": None}]},
                   {"choices": [{"delta": {"content": "Olá, \"tudo\" bem?\n"}, "finish_reason": None}]},
                   {"choices": [{"delta": {"content": "Acentuação: ção ü 😀 \\ fim"}, "finish_reason": None}]},
                   {"choices": [{"delta": {}, "finish_reason": "stop"}]}]
        sse = b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in eventos) + b"data: [DONE]\n\n"
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        if srv.tipo == "worker" and srv.confirma_volatil:
            self.send_header("X-Volatil", "1")
        if srv.tipo == "llama":                                       # llama-server usa chunked
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            i = 0
            while i < len(sse):                                       # blocos de tamanhos variados (cortes no meio)
                k = random.randint(1, 23)
                pedaco = sse[i:i + k]
                self.wfile.write(b"%x\r\n" % len(pedaco) + pedaco + b"\r\n")
                self.wfile.flush()
                i += k
            self.wfile.write(b"0\r\n\r\n")
        else:                                                         # worker: fecha a conexão no fim
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                for i in range(0, len(sse), 7):
                    self.wfile.write(sse[i:i + 7])
                    self.wfile.flush()
            except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
                pass                                                  # o cofre desistiu da resposta (esperado)
        self.close_connection = True


def servidor_falso(tipo: str, confirma_volatil: bool = True, tls: tuple[str, str] | None = None):
    """tls = (certificado, chave): o servidor só fala https (como o worker com API_TLS)."""
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Falso)
    srv.tipo, srv.confirma_volatil, srv.pedidos, srv.volatil_resposta = tipo, confirma_volatil, [], None
    esquema = "http"
    if tls:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(*tls)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        esquema = "https"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv.desligar = lambda: (srv.shutdown(), srv.server_close())
    return srv, f"{esquema}://127.0.0.1:{srv.server_address[1]}"


RESPOSTA_FALSA = "Olá, \"tudo\" bem?\nAcentuação: ção ü 😀 \\ fim"


def rodar_filho(*args, env_extra=None, timeout=60, **kw):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", **(env_extra or {}))
    return subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "cofre.testes.roteiro", *args], cwd=RAIZ,
                          env=env, capture_output=True, text=True, encoding="utf-8", timeout=timeout, **kw)


def foto_da_arvore() -> dict:
    """Tamanho e data de todos os arquivos do projeto que o cofre poderia tocar (sem as pastas pesadas)."""
    ignorar = {".venv", "llama.cpp", "models", "node_modules", ".git", "video-tutorial", "inference-node", "logs",
               "firebase-worker"}
    r = {}
    for dirpath, dirnames, files in os.walk(RAIZ):
        dirnames[:] = [d for d in dirnames if d not in ignorar]
        for f in files:
            p = os.path.join(dirpath, f)
            try:
                st = os.stat(p)
                r[p] = (st.st_size, st.st_mtime_ns)
            except OSError:
                pass
    return r


# ------------------------------------------------------------------------------------------- (c) travamento
class TesteTravamento(unittest.TestCase):
    def test_buffer_travado_confirmado_pelo_sistema(self):
        b = BufferSeguro(256 * 1024)
        try:
            b.escrever(SEGREDO.encode())
            self.assertTrue(b.travado(), "o sistema não confirmou as páginas travadas")
            if WINDOWS:                                               # conferência independente do módulo
                class Info(ctypes.Structure):
                    _fields_ = [("va", ctypes.c_void_p), ("attr", ctypes.c_size_t)]
                n = b.capacidade // memoria.PAGINA
                info = (Info * n)(*[Info(b.endereco + i * memoria.PAGINA, 0) for i in range(n)])
                k32 = ctypes.WinDLL("kernel32")
                k32.GetCurrentProcess.restype = ctypes.c_void_p
                self.assertTrue(k32.K32QueryWorkingSetEx(ctypes.c_void_p(k32.GetCurrentProcess()), info,
                                                         ctypes.sizeof(info)))
                for e in info:
                    self.assertTrue(e.attr & 1, "página fora da RAM")
                    self.assertTrue((e.attr >> 22) & 1, "página não travada (bit Locked)")
        finally:
            b.apagar()

    def test_processo_com_minimo_duro(self):
        if not WINDOWS:
            self.skipTest("só Windows")
        mn, _mx, flags = memoria._ws_atual()
        self.assertTrue(flags & memoria.HARDWS_MIN_ENABLE)
        self.assertGreaterEqual(mn, memoria.MINIMO_PROCESSO)

    def test_teste_de_abertura(self):
        ok, detalhe = memoria.teste_de_travamento()
        self.assertTrue(ok, detalhe)

    def test_falha_de_travamento_avisa_e_nao_guarda(self):
        original = memoria._travar

        def falha(_end, _cap):
            raise memoria.TravamentoFalhou("simulado")
        memoria._travar = falha
        try:
            antes = memoria.resumo()["buffers"]
            with self.assertRaises(memoria.TravamentoFalhou):
                de_texto(SEGREDO)
            self.assertEqual(memoria.resumo()["buffers"], antes)
        finally:
            memoria._travar = original

    def test_buffers_fora_dos_dumps(self):
        if not WINDOWS:
            self.skipTest("só Windows")
        b = BufferSeguro(4096)
        self.assertTrue(b._wer, "WerRegisterExcludedMemoryBlock falhou")
        b.apagar()


# ------------------------------------------------------------------------------------------- (b) zerar
class TesteZerar(unittest.TestCase):
    def tearDown(self):
        memoria.ao_liberar = None

    def _espiao(self):
        vistos = []
        memoria.ao_liberar = lambda end, n: vistos.append((n, ctypes.string_at(end, n).count(0) == n))
        return vistos

    def test_apagar_zera_antes_de_devolver(self):
        vistos = self._espiao()
        b = de_texto(SEGREDO * 100)
        self.assertEqual(b.texto(), SEGREDO * 100)
        self.assertTrue(b.apagar())
        self.assertEqual(len(vistos), 1)
        self.assertTrue(vistos[0][1], "a memória não estava zerada no momento de devolver")
        self.assertFalse(b.vivo)
        with self.assertRaises(memoria.MemoriaApagada):
            b.texto()

    def test_zerar_mantem_buffer_zerado(self):
        b = de_texto(SEGREDO)
        b.zerar()
        self.assertEqual(ctypes.string_at(b.endereco, b.capacidade).count(0), b.capacidade)
        self.assertEqual(b.tamanho, 0)
        b.apagar()

    def test_crescer_apaga_o_antigo(self):
        vistos = self._espiao()
        b = de_texto("x" * 4000)
        b2 = memoria.com_capacidade(b, 50_000)
        self.assertFalse(b.vivo)
        self.assertEqual(b2.texto(), "x" * 4000)
        self.assertTrue(vistos and all(ok for _n, ok in vistos))
        b2.apagar()

    def test_nota_editada_zera_versao_anterior(self):
        vistos = self._espiao()
        ns = Notas()
        n = ns.criar_texto(SEGREDO)
        ns.atualizar_texto(n, "versão nova")
        self.assertEqual(len(vistos), 1)
        self.assertTrue(vistos[0][1])
        ns.apagar_todas()
        self.assertEqual(len(vistos), 2)
        self.assertTrue(all(ok for _n, ok in vistos))

    def test_zerar_bytes_temporario(self):
        tmp = (SEGREDO * 3).encode()
        memoria.zerar_bytes(tmp)
        self.assertEqual(tmp.count(0), len(tmp))
        ba = bytearray(SEGREDO.encode())
        memoria.zerar_bytes(ba)
        self.assertEqual(ba.count(0), len(ba))

    def test_zerar_todos(self):
        bs = [de_texto(SEGREDO) for _ in range(5)]
        total, ok = memoria.zerar_todos()
        self.assertGreaterEqual(total, 5)
        self.assertEqual(total, ok)
        self.assertTrue(all(not b.vivo for b in bs))
        self.assertEqual(memoria.resumo()["buffers"], 0)

    def test_zerar_todos_sem_liberar(self):
        b = de_texto(SEGREDO)
        total, ok = memoria.zerar_todos(liberar=False)
        self.assertEqual(total, ok)
        self.assertTrue(b.vivo)
        self.assertEqual(ctypes.string_at(b.endereco, b.capacidade).count(0), b.capacidade)
        b.apagar()


class TesteEncerramento(unittest.TestCase):
    """Cada forma de encerrar num processo novo: o cofre tem que zerar todos os buffers e não vazar o conteúdo."""

    def _conferir(self, modo, codigo=None):
        r = rodar_filho(modo, env_extra={"COFRE_AUDITORIA": "1"})
        m = re.search(r"AUDITORIA motivo=([^\n]*?) buffers=(\d+) zerados=(\d+)", r.stderr)
        self.assertIsNotNone(m, f"{modo}: sem linha de auditoria. stderr={r.stderr[-400:]!r}")
        total, zerados = int(m.group(2)), int(m.group(3))
        self.assertGreaterEqual(total, 3, modo)
        self.assertEqual(total, zerados, f"{modo}: nem todos os buffers foram zerados")
        self.assertNotIn("SEGREDO", r.stdout + r.stderr, f"{modo}: o conteúdo vazou na saída")
        if codigo is not None:
            self.assertEqual(r.returncode, codigo, modo)
        return m.group(1)

    def test_saida_normal(self):
        self.assertEqual(self._conferir("saida", 0), "saída normal")

    def test_sinal_int(self):
        self.assertIn("SIGINT", self._conferir("sinal-INT"))

    def test_sinal_term(self):
        self.assertIn("SIGTERM", self._conferir("sinal-TERM"))

    def test_sinal_break(self):
        if not hasattr(signal, "SIGBREAK"):
            self.skipTest("SIGBREAK só existe no Windows")
        self.assertIn("SIGBREAK", self._conferir("sinal-BREAK"))

    def test_excecao_nao_tratada(self):
        self.assertIn("ValueError", self._conferir("excecao", 70))

    def test_excecao_em_thread(self):
        self.assertIn("RuntimeError", self._conferir("excecao-thread", 70))

    def test_ctrl_break_de_fora(self):
        """CTRL+BREAK mandado por outro processo (precisa de console compartilhado)."""
        if not WINDOWS:
            self.skipTest("só Windows")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", COFRE_AUDITORIA="1", PYTHONIOENCODING="utf-8")
        p = subprocess.Popen([sys.executable, "-B", "-X", "utf8", "-m", "cofre.testes.roteiro", "espera-break"],
                             cwd=RAIZ, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             encoding="utf-8", creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:
            self.assertEqual(p.stdout.readline().strip(), "pronto")
            try:
                os.kill(p.pid, signal.CTRL_BREAK_EVENT)
            except OSError as exc:
                self.skipTest(f"sem console compartilhado para mandar CTRL+BREAK ({exc})")
            try:
                _out, err = p.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                self.skipTest("o CTRL+BREAK não chegou: o processo de teste não tem console (rode num terminal)")
        finally:
            if p.poll() is None:
                p.kill()
                p.communicate()
        if "AUDITORIA" not in err:
            self.skipTest("o CTRL+BREAK não chegou (o processo de teste não tem console)")
        m = re.search(r"buffers=(\d+) zerados=(\d+)", err)
        self.assertEqual(m.group(1), m.group(2))


class TesteDumps(unittest.TestCase):
    def test_falha_nativa_nao_grava_dump(self):
        if not WINDOWS:
            self.skipTest("só Windows")
        pasta = Path(os.environ.get("LOCALAPPDATA", "")) / "CrashDumps"
        r = rodar_filho("falha-nativa", timeout=60)
        info = json.loads(r.stdout.strip().splitlines()[0])
        self.assertTrue(info["modo"] & 0x2, "SEM_NOGPFAULTERRORBOX não ficou ligado")
        self.assertEqual(r.returncode & 0xFFFFFFFF, 0xC0000005, "o processo devia ter travado de verdade")
        time.sleep(6)                                                  # o WER grava em segundo plano
        dump = pasta / f"python.exe.{info['pid']}.dmp"
        self.assertFalse(dump.exists(), f"um dump foi gravado: {dump}")

    def test_dumps_desligados_no_processo(self):
        self.assertTrue(protecao.desligar_dumps()["ok"])
        self.assertTrue(protecao.dumps_desligados())


# ------------------------------------------------------------------------------------------- (a) sem disco
class TesteSemDisco(unittest.TestCase):
    def test_sessao_completa_sem_escrever_em_disco(self):
        if not WINDOWS:
            self.skipTest("a contagem de escritas usa GetProcessIoCounters (Windows)")
        srv, url = servidor_falso("llama")
        temp = Path(tempfile.mkdtemp(prefix="cofre-temp-"))
        dumps = Path(os.environ.get("LOCALAPPDATA", "")) / "CrashDumps"
        dumps_antes = set(os.listdir(dumps)) if dumps.exists() else set()
        antes = foto_da_arvore()
        try:
            r = rodar_filho("uso", url, env_extra={"TEMP": str(temp), "TMP": str(temp)}, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr[-800:])
            rel = json.loads(r.stdout.strip().splitlines()[-1])
            depois = foto_da_arvore()
            self.assertEqual(rel["escritas_notas"], 0, "o processo escreveu em disco durante as notas")
            self.assertEqual(rel["escritas"], 0, f"o processo fez {rel['escritas']} escritas ({rel['bytes_escritos']} bytes)")
            self.assertEqual(rel["eventos"], [], "eventos de escrita/arquivo/processo durante o uso")
            self.assertTrue(rel["conexoes"] and all(c.startswith("('127.0.0.1'") for c in rel["conexoes"]),
                            rel["conexoes"])
            self.assertEqual(list(temp.iterdir()), [], "arquivos temporários criados")
            novos = {p for p in depois if p not in antes}
            mudados = {p for p in depois if p in antes and depois[p] != antes[p]}
            self.assertEqual(novos | mudados, set(), "arquivos do projeto criados ou alterados")
            self.assertEqual(rel["resposta"], RESPOSTA_FALSA)
            self.assertEqual(rel["zerados"][0], rel["zerados"][1])
            if dumps.exists():
                self.assertEqual(set(os.listdir(dumps)) - dumps_antes, set(), "dump de falha criado")
        finally:
            srv.desligar()
            try:
                temp.rmdir()
            except OSError:
                pass


# ------------------------------------------------------------------------------------------- rede e JSON
class TesteRede(unittest.TestCase):
    def test_so_rede_local(self):
        for ip in ("127.0.0.1", "192.168.0.50", "10.0.0.5", "172.20.1.1", "100.100.5.5", "169.254.1.1", "::1",
                   "fd00::1"):
            self.assertTrue(rede.endereco_local(ip), ip)
        for ip in ("8.8.8.8", "1.1.1.1", "200.147.67.142", "2606:4700::1111", "100.128.0.1"):
            self.assertFalse(rede.endereco_local(ip), ip)
        self.assertEqual(rede.resolver("http://192.168.0.50:8790/v1").porta, 8790)
        self.assertEqual(rede.resolver("http://localhost:8080").ip in ("127.0.0.1", "::1"), True)
        for url in ("https://algo.ngrok-free.dev/v1", "http://8.8.8.8:80", "ftp://192.168.0.2"):
            with self.assertRaises(rede.DestinoProibido):
                rede.resolver(url)

    def test_json_montado_no_buffer(self):
        casos = ['texto simples', 'aspas "duplas" e \\ barra', 'controles \x00\x01\x1f\n\r\t\b\f',
                 'acentuação çãõ é ü', 'emoji 😀 e 🧪', '', "a" * 70000]
        msgs = [("user" if i % 2 == 0 else "assistant", de_texto(c) if c else BufferSeguro(1))
                for i, c in enumerate(casos)]
        corpo = jsonbuf.montar_corpo(msgs, {"model": "dolphin", "stream": True, "cache_prompt": False})
        d = json.loads(bytes(corpo.conteudo()).decode("utf-8"))
        self.assertEqual([m["content"] for m in d["messages"]], casos)
        self.assertEqual(d["cache_prompt"], False)
        corpo.apagar()
        for _p, b in msgs:
            b.apagar()

    def test_ler_conteudo_do_streaming(self):
        textos = ['Olá "x"', "linha\nnova\ttab", "barra \\ e /", "emoji 😀", "cjk 漢字", "\u0001ctrl"]
        destino = BufferSeguro(8)
        for t in textos:
            linha = json.dumps({"choices": [{"delta": {"content": t}, "finish_reason": None}]}).encode()
            destino, achou = jsonbuf.anexar_conteudo(memoryview(linha), destino)
            self.assertTrue(achou)
        self.assertEqual(destino.texto(), "".join(textos))
        linha = json.dumps({"choices": [{"delta": {"reasoning_content": "não", "content": None}}]}).encode()
        _d, achou = jsonbuf.anexar_conteudo(memoryview(linha), destino)
        self.assertFalse(achou)
        destino.apagar()

    def test_limite_utf8(self):
        b = "aé😀".encode()
        mv = memoryview(b)
        self.assertEqual(jsonbuf.limite_utf8(mv, 0, len(b)), len(b))
        self.assertEqual(jsonbuf.limite_utf8(mv, 0, len(b) - 1), 3)
        self.assertEqual(jsonbuf.limite_utf8(mv, 0, 2), 1)


class TesteConversa(unittest.TestCase):
    def test_llama_server(self):
        srv, url = servidor_falso("llama")
        try:
            d = conversa.Destino("local", "Este PC", url)
            conversa.sondar(d)
            self.assertTrue(d.pronto, d.erro)
            self.assertEqual(d.tipo, "llama")
            c = conversa.Conversa()
            c.adicionar_usuario(SEGREDO)
            trechos = []
            srv.pedidos.clear()
            r = c.responder(d, trechos.append, threading.Event())
            self.assertEqual("".join(trechos), RESPOSTA_FALSA)
            self.assertEqual(r.buf.texto(), RESPOSTA_FALSA)
            chat = [p for p in srv.pedidos if p[1] == "/v1/chat/completions"][0]
            corpo = json.loads(chat[3])
            self.assertEqual(corpo["messages"], [{"role": "user", "content": SEGREDO}])
            self.assertIs(corpo["cache_prompt"], False)
            self.assertEqual(chat[2].get("X-Volatil"), "1")
            limpezas = [json.loads(p[3]) for p in srv.pedidos if p[1] == "/completion"]
            self.assertEqual(sorted(x["id_slot"] for x in limpezas), [0, 1], "os slots não foram limpos")
            self.assertTrue(all(x["prompt"] == " " and x["cache_prompt"] is False for x in limpezas))
            c.apagar()
        finally:
            srv.desligar()

    def test_worker_confirma_volatil(self):
        srv, url = servidor_falso("worker")
        try:
            d = conversa.Destino("pc1", "PC da 3090", url, chave="chave-de-teste")
            conversa.sondar(d)
            self.assertEqual((d.tipo, d.pronto), ("worker", True))
            c = conversa.Conversa()
            c.adicionar_usuario(SEGREDO)
            srv.pedidos.clear()
            r = c.responder(d, lambda s: None, threading.Event())
            self.assertEqual(r.buf.texto(), RESPOSTA_FALSA)
            chat = [p for p in srv.pedidos if p[1] == "/v1/chat/completions"][0]
            self.assertEqual(chat[2].get("Authorization"), "Bearer chave-de-teste")
            self.assertFalse([p for p in srv.pedidos if p[1] == "/completion"], "o worker é quem limpa o motor")
            c.apagar()
        finally:
            srv.desligar()

    def test_worker_sem_confirmacao_e_recusado(self):
        srv, url = servidor_falso("worker", confirma_volatil=False)
        try:
            d = conversa.Destino("pc1", "PC", url)
            conversa.sondar(d)
            c = conversa.Conversa()
            c.adicionar_usuario(SEGREDO)
            antes = len(c.mensagens)
            with self.assertRaises(conversa.ErroDoModelo):
                c.responder(d, lambda s: None, threading.Event())
            self.assertEqual(len(c.mensagens), antes)
            c.apagar()
        finally:
            srv.desligar()

    def test_worker_que_recusa_o_modo_nao_recebe_conversa(self):
        srv, url = servidor_falso("worker")
        srv.volatil_resposta = (200, {"volatil": True, "aceita": False, "sistema": {"avisos": []},
                                      "motor": {"cache_ram": "desligado", "log_detalhado": True}})
        try:
            d = conversa.Destino("pc1", "PC", url)
            conversa.sondar(d)
            self.assertFalse(d.pronto)
            self.assertIn("log detalhado", d.erro)
            c = conversa.Conversa()
            c.adicionar_usuario(SEGREDO)
            with self.assertRaises(conversa.ErroDoModelo):
                c.responder(d, lambda s: None, threading.Event())
            self.assertFalse([p for p in srv.pedidos if p[1] == "/v1/chat/completions"])
            c.apagar()
        finally:
            srv.desligar()

    def test_worker_ocupado(self):
        srv, url = servidor_falso("worker")
        srv.volatil_resposta = (503, {"error": "busy", "detail": "fila cheia"})
        try:
            d = conversa.Destino("pc1", "PC", url)
            conversa.sondar(d)
            self.assertFalse(d.pronto)
            self.assertIn("ocupado", d.erro)
        finally:
            srv.desligar()

    def test_este_pc_com_log_detalhado_e_bloqueado(self):
        self.assertTrue(conversa.log_detalhado(["-lv", "4"]) and conversa.log_detalhado(["--verbose"]))
        self.assertFalse(conversa.log_detalhado(["-ctk", "q8_0", "-ctv", "q8_0"]) or conversa.log_detalhado(["-lv", "3"]))
        with tempfile.TemporaryDirectory() as tmp:                     # fora do projeto
            Path(tmp, "config.json").write_text(json.dumps({"server_port": 9, "extra_server_args": ["-lv", "5"]}),
                                                encoding="utf-8")
            local = conversa.carregar_destinos(Path(tmp))[0]
        conversa.sondar(local)
        self.assertFalse(local.pronto)
        self.assertIn("log detalhado", local.erro)

    def test_destino_na_internet_recusado(self):
        d = conversa.Destino("x", "ngrok", "https://exemplo.ngrok-free.dev/v1")
        conversa.sondar(d)
        self.assertFalse(d.pronto)
        self.assertIn("rede local", d.erro)


# ------------------------------------------------------------------------------------------- https
PY_WORKER = RAIZ / "firebase-worker" / ".venv" / "Scripts" / "python.exe"
GERAR_CERTIFICADOS = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from worker import tls
base = Path(sys.argv[2])
cert_a, chave_a = tls.gerar(base / "a")          # o do worker
tls.gerar(base / "b")                            # de outro computador (outra chave)
# c: a MESMA chave de a, certificado reemitido (outro número de série): passa no handshake, não na impressão digital
chave = serialization.load_pem_private_key(chave_a.read_bytes(), None)
velho = x509.load_pem_x509_certificate(cert_a.read_bytes())
novo = (x509.CertificateBuilder().subject_name(velho.subject).issuer_name(velho.issuer)
        .public_key(chave.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(velho.not_valid_before_utc).not_valid_after(velho.not_valid_after_utc))
for ext in velho.extensions:
    novo = novo.add_extension(ext.value, ext.critical)
(base / "c").mkdir()
(base / "c" / "certificado.pem").write_bytes(novo.sign(chave, hashes.SHA256()).public_bytes(serialization.Encoding.PEM))
"""


class TesteHttps(unittest.TestCase):
    """Worker com https (API_TLS): o cofre só conversa com o certificado que o chat fixou e confere antes de enviar."""

    @classmethod
    def setUpClass(cls):
        if not PY_WORKER.exists():
            raise unittest.SkipTest("sem firebase-worker/.venv para gerar os certificados de teste")
        cls.tmp = tempfile.TemporaryDirectory()                       # fora do projeto
        base = Path(cls.tmp.name)
        (base / "gerar.py").write_text(GERAR_CERTIFICADOS, encoding="utf-8")
        r = subprocess.run([str(PY_WORKER), "-B", str(base / "gerar.py"), str(RAIZ / "firebase-worker"), str(base)],
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            cls.tmp.cleanup()
            raise unittest.SkipTest("não deu para gerar os certificados de teste: " + r.stderr[-300:])
        cls.a = (str(base / "a" / "certificado.pem"), str(base / "a" / "chave.pem"))
        cls.c = (str(base / "c" / "certificado.pem"), str(base / "a" / "chave.pem"))
        cls.pem_a = Path(cls.a[0]).read_text(encoding="ascii")
        cls.pem_b = (base / "b" / "certificado.pem").read_text(encoding="ascii")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_conversa_criptografada(self):
        srv, url = servidor_falso("worker", tls=self.a)
        try:
            d = conversa.Destino("pc1", "PC da 3090", url + "/v1", chave="chave-de-teste", cert=self.pem_a)
            conversa.sondar(d)
            self.assertTrue(d.pronto, d.erro)
            self.assertTrue(d.alvo.cifrado)
            self.assertTrue(any("criptografada" in g for g in d.garantias), d.garantias)
            self.assertTrue(rede.contexto_fixado(self.pem_a)[0].options & rede.OP_LIMPAR_TEXTO)
            c = conversa.Conversa()
            c.adicionar_usuario(SEGREDO)
            r = c.responder(d, lambda s: None, threading.Event())
            self.assertEqual(r.buf.texto(), RESPOSTA_FALSA)
            chat = [p for p in srv.pedidos if p[1] == "/v1/chat/completions"][0]
            self.assertEqual(json.loads(chat[3])["messages"][0]["content"], SEGREDO)
            self.assertEqual(chat[2].get("Authorization"), "Bearer chave-de-teste")
            c.apagar()
        finally:
            srv.desligar()

    def test_outro_certificado_nao_recebe_nada(self):
        srv, url = servidor_falso("worker", tls=self.a)
        try:
            d = conversa.Destino("pc1", "PC", url, chave="chave-de-teste", cert=self.pem_b)
            conversa.sondar(d)
            self.assertFalse(d.pronto)
            self.assertIn("certificado diferente", d.erro)
            d.pronto, d.tipo = True, "worker"                         # mesmo forçando, a conversa não sai
            c = conversa.Conversa()
            c.adicionar_usuario(SEGREDO)
            with self.assertRaises(rede.CertificadoDiferente):
                c.responder(d, lambda s: None, threading.Event())
            self.assertEqual(srv.pedidos, [], "o servidor não pode ter recebido nenhum pedido")
            c.apagar()
        finally:
            srv.desligar()

    def test_certificado_reemitido_com_a_mesma_chave(self):
        """Mesma chave e mesmo nome, outro certificado: a fixação é do certificado exato, não só da chave."""
        srv, url = servidor_falso("worker", tls=self.c)
        try:
            d = conversa.Destino("pc1", "PC", url, chave="chave-de-teste", cert=self.pem_a)
            conversa.sondar(d)
            self.assertFalse(d.pronto)
            self.assertIn("certificado diferente", d.erro)
            self.assertEqual(srv.pedidos, [])
        finally:
            srv.desligar()

    def test_impressao_digital_conferida_depois_do_handshake(self):
        """Segunda camada: mesmo que o handshake passasse, a impressão digital diferente impede o envio."""
        srv, url = servidor_falso("worker", tls=self.a)
        try:
            alvo = rede.resolver(url + "/v1", self.pem_a)
            alvo.digital = bytes(32)                                  # outra impressão digital esperada
            corpo = de_texto(SEGREDO)
            with self.assertRaises(rede.CertificadoDiferente):
                rede.enviar(alvo, "POST", "/v1/chat/completions", {"Authorization": "Bearer chave-de-teste"},
                            corpo, timeout=5)
            corpo.apagar()
            time.sleep(0.3)
            self.assertEqual(srv.pedidos, [], "nada pode ter sido enviado")
        finally:
            srv.desligar()

    def test_https_sem_certificado_fixado_e_recusado(self):
        d = conversa.Destino("pc1", "PC", "https://192.168.0.50:8790/v1")
        conversa.sondar(d)
        self.assertFalse(d.pronto)
        self.assertIn("cadeado", d.erro)
        with self.assertRaises(rede.DestinoProibido):
            rede.resolver("https://127.0.0.1:9/v1", "certificado estragado")

    def test_worker_que_exige_https(self):
        srv, url = servidor_falso("worker")
        srv.volatil_resposta = (403, {"error": "tls_required", "detail": "só https"})
        try:
            d = conversa.Destino("pc1", "PC", url)
            conversa.sondar(d)
            self.assertFalse(d.pronto)
            self.assertIn("criptografada", d.erro)
        finally:
            srv.desligar()

    def test_aviso_de_http_pela_rede(self):
        d = conversa.Destino("pc1", "PC", "http://192.168.0.5:8790/v1")
        d.alvo = rede.Alvo("192.168.0.5", 8790, "192.168.0.5", "")
        conversa._conexao(d)
        self.assertTrue(any("sem criptografia" in a for a in d.avisos))
        local = conversa.Destino("local", "Este PC", "http://127.0.0.1:8080")
        local.alvo = rede.Alvo("127.0.0.1", 8080, "127.0.0.1", "")
        conversa._conexao(local)                                      # não sai deste PC: sem aviso
        self.assertEqual((local.avisos, local.garantias), ([], []))

    def test_certificado_vem_do_chat(self):
        with tempfile.TemporaryDirectory() as tmp:                     # fora do projeto
            Path(tmp, "local_data").mkdir()
            Path(tmp, "local_data", "chat_engine.json").write_text(json.dumps({"pcs": [
                {"id": "pc1", "name": "PC", "url": "https://192.168.0.5:8790/v1", "key": "k", "cert": self.pem_a}]}),
                encoding="utf-8")
            destinos = conversa.carregar_destinos(Path(tmp), "http://127.0.0.1:9")
        self.assertEqual((destinos[1].url, destinos[1].cert), ("https://192.168.0.5:8790/v1", self.pem_a))


# ------------------------------------------------------------------------------------------- notas e imagens
class TesteNotas(unittest.TestCase):
    def test_criar_editar_listar_apagar(self):
        ns = Notas()
        a = ns.criar_texto("Primeira linha\nresto")
        b = ns.criar_texto("")
        self.assertEqual([n.titulo() for n in ns.listar()], ["Nota vazia", "Primeira linha"])
        ns.atualizar_texto(b, "Agora tem texto")
        self.assertEqual(b.buf.texto(), "Agora tem texto")
        ns.apagar(a)
        self.assertEqual(len(ns), 1)
        ns.apagar_todas()
        self.assertEqual(len(ns), 0)

    def test_imagem_para_ppm(self):
        for bits in (24, 32):
            dib = imagem.dib_sintetico(301, 157, bits=bits)
            info = imagem.info_dib(dib)
            self.assertEqual((info["largura"], info["altura"]), (301, 157))
            ppm, w, h = imagem.dib_para_ppm(dib, lado_max=100)
            self.assertEqual((w, h), (len(range(0, 301, 4)), len(range(0, 157, 4))))
            dados = bytes(ppm.conteudo())
            px = dados[dados.index(b"255\n") + 4:]
            self.assertEqual(len(px), w * h * 3)
            self.assertEqual(tuple(px[:3]), (255, 255, 255))                     # borda
            meio = (h // 2 * w + w // 2) * 3
            self.assertEqual(tuple(px[meio:meio + 3]), (200, 30, 60))           # RGB na ordem certa
            ppm.apagar()
            dib.apagar()

    def test_imagem_invalida(self):
        b = de_texto("isto não é uma imagem" * 4)
        with self.assertRaises(imagem.ImagemInvalida):
            imagem.info_dib(b)
        b.apagar()


# ------------------------------------------------------------------------------------------- sistema e janela
class TesteSistema(unittest.TestCase):
    def test_verificacoes(self):
        avisos = verificacoes.verificar()
        self.assertIsInstance(avisos, list)
        for a in avisos:
            self.assertEqual(set(a), {"chave", "titulo", "detalhe", "recomendacao"})
        if WINDOWS:
            self.assertIn(verificacoes.bitlocker("C:"), {"ligado", "desligado", "suspenso", "criptografando",
                                                         "descriptografando", "desconhecido"})

    def test_bloqueio_de_captura(self):
        if not WINDOWS:
            self.skipTest("só Windows")
        import tkinter as tk
        root = tk.Tk()
        try:
            r = tela.bloquear_captura(root)
            self.assertTrue(r["ok"], r)
            self.assertIn(tela.afinidade_atual(root), (tela.WDA_EXCLUDEFROMCAPTURE, tela.WDA_MONITOR))
        finally:
            root.destroy()

    def test_area_de_transferencia(self):
        """Roda num processo com estação de janela própria: a área de transferência de lá é separada, então o
        que o usuário copiou não é lido nem apagado (conferido pelo número de sequência dele)."""
        if not WINDOWS:
            self.skipTest("só Windows")
        u32 = ctypes.WinDLL("user32")
        seq_usuario = u32.GetClipboardSequenceNumber()
        r = rodar_filho("area-isolada", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-600:])
        res = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertNotIn("erro", res, res)
        self.assertTrue(res["vazia_no_inicio"], "a estação isolada devia começar vazia")
        self.assertTrue(res["formatos"]["texto"])
        for nome in area_transferencia.FORMATOS_PROTECAO:
            self.assertTrue(res["formatos"][nome], f"faltou o formato {nome}")
        self.assertEqual(res["historico_valor"], 0, "CanIncludeInClipboardHistory devia ser 0")
        self.assertTrue(res["texto_ok"])
        self.assertTrue(res["limpa_depois_do_tempo"], "a área de transferência não foi limpa depois do tempo")
        self.assertTrue(res["imagem_presente"] and res["imagem_igual"] and res["limpou_imagem"])
        self.assertTrue(res["nao_apaga_o_dos_outros"], "apagou um conteúdo que não era do cofre")
        self.assertEqual(u32.GetClipboardSequenceNumber(), seq_usuario, "a área de transferência do usuário mudou")


class _EncTeste(protecao.Encerramento):
    def __init__(self):
        super().__init__()
        self.erros = []

    def excecao(self, tipo):                                         # no teste, não encerra o processo
        self.erros.append(tipo)

    def apagar_e_sair(self, codigo, motivo):
        self.erros.append(f"saída {motivo}")


class TesteJanela(unittest.TestCase):
    def test_janela_nota_conversa_e_apagar_tudo(self):
        from cofre.interface import JanelaCofre
        srv, url = servidor_falso("llama")
        enc = _EncTeste()
        j = JanelaCofre(RAIZ, enc, {"dumps": protecao.desligar_dumps(), "processo": {"ok": True}}, llama_url=url)
        root = j.root

        def esperar(cond, segundos=10):
            fim = time.time() + segundos
            while time.time() < fim and not cond():
                root.update()
                time.sleep(0.02)
            return cond()
        try:
            self.assertTrue(j.travamento_ok, j.travamento_detalhe)
            self.assertTrue(j.captura["ok"], j.captura)
            self.assertTrue(esperar(lambda: j.destino.pronto and str(j.bt_enviar["state"]) == "normal"), j.destino.erro)
            # nota
            j.nova_nota()
            j.tx_nota.insert("1.0", SEGREDO)
            j._salvar_nota_atual()
            self.assertEqual(j.notas.listar()[0].buf.texto(), SEGREDO)
            self.assertIn("SEGREDO", j.lb_notas.get(0))
            # conversa
            j.tx_entrada.insert("1.0", "Oi, tudo bem?")
            j.enviar()
            self.assertTrue(esperar(lambda: not (j.thread_modelo and j.thread_modelo.is_alive())
                                    and len(j.conversa.mensagens) == 2))
            esperar(lambda: False, 0.3)
            self.assertIn("Acentuação", j.tx_conversa.get("1.0", "end"))
            self.assertTrue(esperar(lambda: j.avisos_sistema is not None))
            # apagar tudo
            j.apagar_tudo("teste")
            self.assertEqual(len(j.notas), 0)
            self.assertEqual(j.conversa.mensagens, [])
            self.assertEqual(j.lb_notas.size(), 0)
            self.assertNotIn("Acentuação", j.tx_conversa.get("1.0", "end"))
            self.assertEqual(memoria.resumo()["buffers"], 0)
            self.assertEqual(enc.erros, [])
        finally:
            j.monitor.parar()
            root.destroy()
            srv.desligar()


if __name__ == "__main__":
    unittest.main(verbosity=2)
