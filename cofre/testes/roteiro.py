"""Processos filhos dos testes (cada modo roda num processo novo, como o cofre de verdade).

    uso <url>      sessão completa (notas de texto e imagem, janela Tk, conversa com um servidor falso) medindo
                   as escritas do processo (GetProcessIoCounters) e registrando eventos de auditoria do Python
    saida | sinal-INT | sinal-TERM | sinal-BREAK | excecao | excecao-thread | espera-break
                   cria buffers com um segredo e encerra do jeito pedido; com COFRE_AUDITORIA=1 o cofre escreve no
                   stderr quantos buffers zerou
    falha-nativa   desliga os dumps e trava de verdade (thread nativa no endereço 1)
    area-isolada   testa a área de transferência numa estação de janela própria (CreateWindowStation): ela tem
                   área de transferência separada, então o que o usuário copiou não é tocado
"""
import sys

sys.dont_write_bytecode = True

import ctypes  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

SEGREDO = "SEGREDO-DO-TESTE-7781 o cofre azul fica atras do quadro"
EVENTOS_DE_ESCRITA = {"os.mkdir", "os.rename", "os.replace", "os.remove", "os.rmdir", "os.truncate", "os.link",
                      "os.symlink", "os.chmod", "os.utime", "os.chown", "shutil.copyfile", "shutil.copymode",
                      "shutil.copystat", "shutil.copytree", "shutil.move", "shutil.rmtree", "shutil.make_archive",
                      "tempfile.mkstemp", "tempfile.mkdtemp", "sqlite3.connect", "os.startfile", "os.system",
                      "subprocess.Popen", "os.posix_spawn", "os.spawn", "os.exec", "os.fork",
                      "winreg.CreateKey", "winreg.SetValue", "winreg.DeleteKey", "winreg.DeleteValue",
                      "winreg.SaveKey", "winreg.LoadKey", "urllib.Request", "http.client.connect",
                      "ftplib.connect", "smtplib.connect", "webbrowser.open"}


class _IO(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in ("ler_ops", "escr_ops", "outras_ops", "ler_bytes", "escr_bytes",
                                                  "outros_bytes")]


def contadores():
    io = _IO()
    k = ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.GetProcessIoCounters(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(io))
    return io.escr_ops, io.escr_bytes


def _escrita(evento, args):
    if evento == "open":
        _caminho, modo, flags = (list(args) + [None, None, 0])[:3]
        modo = modo or ""
        if isinstance(modo, str) and any(c in modo for c in "wax+"):
            return True
        return bool(isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC))
    return evento in EVENTOS_DE_ESCRITA or evento.startswith(("os.exec", "os.spawn"))


def uso(url: str) -> None:
    eventos, conexoes = [], []

    def gancho(evento, args):
        if evento == "socket.connect":
            conexoes.append(str(args[1]))
        elif _escrita(evento, args):
            eventos.append(f"{evento} {str(args)[:120]}")

    sys.addaudithook(gancho)
    escr0 = contadores()

    from cofre import conversa, imagem, memoria, protecao, tela
    from cofre.notas import Notas
    protecao.desligar_dumps()
    memoria.proteger_processo()
    # notas
    ns = Notas()
    a = ns.criar_texto(SEGREDO)
    b = ns.criar_texto("segunda nota\ncom duas linhas")
    ns.atualizar_texto(a, SEGREDO + " (editado)")
    ns.apagar(b)
    dib = imagem.dib_sintetico(320, 200)
    inf = imagem.info_dib(dib)
    img = ns.criar_imagem(dib, inf["largura"], inf["altura"])
    # janela Tk com a nota e a imagem
    import tkinter as tk
    root = tk.Tk()
    root.title("teste do cofre")
    tela.bloquear_captura(root)
    t = tk.Text(root, undo=False)
    t.pack()
    t.insert("1.0", a.buf.texto())
    ppm, w, h = imagem.dib_para_ppm(img.buf, 200)
    foto = imagem.foto_tk(root, ppm, w, h)
    ppm.apagar()
    tk.Label(root, image=foto).pack()
    root.update()
    t.delete("1.0", "end")
    foto.blank()
    root.destroy()
    escr_notas = contadores()
    # conversa com o servidor falso (rede local)
    d = conversa.Destino("t", "teste", url)
    conversa.sondar(d)
    c = conversa.Conversa()
    c.adicionar_usuario(SEGREDO)
    resp = c.responder(d, lambda s: None, threading.Event())
    texto_resposta = resp.buf.texto() if resp else ""
    ns.apagar_todas()
    c.apagar()
    total, zerados = memoria.zerar_todos()
    escr1 = contadores()
    print(json.dumps({"escritas_notas": escr_notas[0] - escr0[0], "escritas": escr1[0] - escr0[0],
                      "bytes_escritos": escr1[1] - escr0[1], "eventos": eventos, "conexoes": conexoes,
                      "zerados": [total, zerados], "resposta": texto_resposta, "destino": d.tipo}))


GUARDADOS = []          # como a janela: as notas continuam referenciadas até o encerramento


def encerrar(modo: str) -> None:
    from cofre import memoria, protecao
    from cofre.memoria import de_texto
    protecao.desligar_dumps()
    memoria.proteger_processo()
    enc = protecao.Encerramento()
    enc.instalar()
    GUARDADOS.extend([de_texto(SEGREDO), de_texto(SEGREDO * 3), de_texto("outra nota")])   # vivos até o fim
    if modo == "saida":
        sys.exit(0)
    if modo.startswith("sinal-"):
        import signal
        signal.raise_signal(getattr(signal, "SIG" + modo.split("-", 1)[1]))
        time.sleep(5)
    if modo == "excecao":
        raise ValueError(SEGREDO)                                   # a mensagem não pode aparecer em lugar nenhum
    if modo == "excecao-thread":
        threading.Thread(target=lambda: (_ for _ in ()).throw(RuntimeError(SEGREDO))).start()
        time.sleep(5)
    if modo == "espera-break":
        print("pronto", flush=True)
        time.sleep(30)


def falha_nativa() -> None:
    k = ctypes.WinDLL("kernel32")
    k.SetErrorMode(0)                                               # começa como um processo "limpo"
    from cofre import protecao
    protecao.desligar_dumps()
    print(json.dumps({"pid": os.getpid(), "modo": k.GetErrorMode()}), flush=True)
    k.CreateThread.restype = ctypes.c_void_p
    k.CreateThread.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
                               ctypes.c_void_p]
    k.CreateThread(None, 0, ctypes.c_void_p(1), None, 0, None)
    time.sleep(10)


def area_isolada() -> None:
    from ctypes import wintypes as w
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.CreateWindowStationW.restype = w.HANDLE
    u.CreateWindowStationW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p]
    u.CreateDesktopW.restype = w.HANDLE
    u.CreateDesktopW.argtypes = [w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p]
    # sem nome: o Windows usa uma estação da sessão de logon (não é a WinSta0 da área de trabalho do usuário)
    estacao = u.CreateWindowStationW(None, 0, 0x37F, None)                 # WINSTA_ALL_ACCESS
    if not (estacao and u.SetProcessWindowStation(estacao)):
        print(json.dumps({"erro": "sem estação de janela própria"}))
        return
    mesa = u.CreateDesktopW("cofre-teste", None, None, 0, 0x10000000, None)
    u.SetThreadDesktop(mesa)
    import tkinter as tk
    from cofre import area_transferencia as at, imagem
    from cofre.memoria import de_texto
    at.LIMPAR_APOS_MS = 400
    root = tk.Tk()
    area = at.AreaTransferencia(root)
    if not at.area_vazia():                                                # sobra de um teste anterior
        u.OpenClipboard(None)
        u.EmptyClipboard()
        u.CloseClipboard()
    r = {"vazia_no_inicio": at.area_vazia()}
    buf = de_texto(SEGREDO + " ção 😀")
    area.copiar_texto(buf)
    r["formatos"] = at.formatos_disponiveis()
    u.GetClipboardData.restype = ctypes.c_void_p
    u.OpenClipboard(None)
    fmt = u.RegisterClipboardFormatW("CanIncludeInClipboardHistory")
    h = u.GetClipboardData(fmt)
    k = ctypes.WinDLL("kernel32")
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    p = k.GlobalLock(h)
    r["historico_valor"] = ctypes.c_uint32.from_address(p).value if p else None
    k.GlobalUnlock(h)
    u.CloseClipboard()
    r["texto_ok"] = root.clipboard_get() == SEGREDO + " ção 😀"
    fim = time.time() + 3
    while time.time() < fim and not at.area_vazia():
        root.update()
        time.sleep(0.05)
    r["limpa_depois_do_tempo"] = at.area_vazia()
    dib = imagem.dib_sintetico(40, 30)
    area.copiar_imagem(dib)
    r["imagem_presente"] = area.tem_imagem()
    lida = area.ler_imagem()
    r["imagem_igual"] = bytes(lida.conteudo()[:dib.tamanho]) == bytes(dib.conteudo())
    r["limpou_imagem"] = area.limpar_se_nossa() and at.area_vazia()
    area.copiar_texto(buf)
    u.OpenClipboard(None)
    u.EmptyClipboard()
    u.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    u.CloseClipboard()                                                     # outro programa trocou o conteúdo
    r["nao_apaga_o_dos_outros"] = not area.limpar_se_nossa()
    for b in (buf, dib, lida):
        b.apagar()
    root.destroy()
    print(json.dumps(r))


if __name__ == "__main__":
    modo = sys.argv[1]
    if modo == "uso":
        uso(sys.argv[2])
    elif modo == "falha-nativa":
        falha_nativa()
    elif modo == "area-isolada":
        area_isolada()
    else:
        encerrar(modo)
