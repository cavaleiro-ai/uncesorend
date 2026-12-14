"""Proteções do processo do cofre.

Requisito 4 — sem dumps de falha:
  Windows: SetErrorMode(SEM_NOGPFAULTERRORBOX) faz o Windows Error Reporting não ser chamado quando o processo
  trava, então nenhum dump (.dmp) é gravado, nem pelo LocalDumps. Testado neste PC: sem a proteção a falha
  gravou python.exe.<pid>.dmp em %LOCALAPPDATA%\\CrashDumps; com ela, nada. Também pedimos ao WER para não
  incluir o heap (WerSetFlags NOHEAP) e os buffers do cofre são marcados como excluídos (memoria.py).
  Linux: RLIMIT_CORE=0 e PR_SET_DUMPABLE=0 (sem core dump e sem ptrace por outros processos do usuário).
  macOS: RLIMIT_CORE=0. Em todos: faulthandler desligado (ele escreveria pilhas no stderr).

Requisito 5 — zerar a memória em todo encerramento:
  saída normal (atexit e botão fechar), SIGINT/SIGTERM/SIGBREAK, exceções não tratadas (sys.excepthook,
  threading.excepthook e as do Tk), fechar o console / logoff / desligar (SetConsoleCtrlHandler e
  WM_QUERYENDSESSION/WM_ENDSESSION) e, opcionalmente, suspensão e hibernação (WM_POWERBROADCAST).
  Mensagens de erro nunca levam o texto da exceção nem o traceback (podem conter trechos das notas): só o tipo.
"""
from __future__ import annotations

import atexit
import faulthandler
import os
import signal
import sys
import threading
from typing import Callable

from . import memoria

WINDOWS = sys.platform == "win32"
AUDITORIA = os.environ.get("COFRE_AUDITORIA") == "1"     # testes: escreve no stderr quantos buffers foram zerados

if WINDOWS:
    import ctypes
    from ctypes import wintypes as w

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _u32 = ctypes.WinDLL("user32", use_last_error=True)
    SEM_FAILCRITICALERRORS, SEM_NOGPFAULTERRORBOX, SEM_NOOPENFILEERRORBOX = 0x0001, 0x0002, 0x8000
    WER_FAULT_REPORTING_FLAG_NOHEAP = 1


def desligar_dumps() -> dict:
    """Desliga os dumps de falha deste processo (e dos filhos que ele criar). Devolve {ok, detalhe}."""
    try:
        faulthandler.disable()
    except Exception:  # noqa: BLE001
        pass
    if WINDOWS:
        modo = SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX
        _k32.SetErrorMode(_k32.GetErrorMode() | modo)
        try:
            _k32.WerSetFlags(WER_FAULT_REPORTING_FLAG_NOHEAP)
        except AttributeError:
            pass
        ok = bool(_k32.GetErrorMode() & SEM_NOGPFAULTERRORBOX)
        return {"ok": ok, "detalhe": "Relatório de Erros do Windows desligado para este processo (sem dumps)"
                if ok else "não foi possível desligar o Relatório de Erros do Windows"}
    import resource
    try:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        detalhe = "RLIMIT_CORE=0"
    except (ValueError, OSError) as exc:
        return {"ok": False, "detalhe": f"RLIMIT_CORE: {exc}"}
    if sys.platform.startswith("linux"):
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(4, 0, 0, 0, 0) != 0:                    # PR_SET_DUMPABLE = 4
            return {"ok": False, "detalhe": detalhe + "; PR_SET_DUMPABLE falhou"}
        detalhe += " e PR_SET_DUMPABLE=0"
    return {"ok": True, "detalhe": f"core dumps desligados ({detalhe})"}


def dumps_desligados() -> bool:
    if WINDOWS:
        return bool(_k32.GetErrorMode() & SEM_NOGPFAULTERRORBOX)
    import resource
    return resource.getrlimit(resource.RLIMIT_CORE)[0] == 0


# ------------------------------------------------------------------------------------------- encerramento
class Encerramento:
    """Garante que a memória do cofre seja zerada em qualquer forma de encerramento que o processo enxerga.

    `antes` são funções chamadas antes de zerar (ex.: a janela limpa a área de transferência e os campos).
    Só a thread principal libera a memória; outras threads só zeram (ver memoria.zerar_todos)."""

    def __init__(self):
        self.antes: list[Callable[[], None]] = []
        self.pode_liberar: Callable[[], bool] = lambda: True   # a janela diz False se a conversa ainda usa memória
        self._principal = threading.main_thread()
        self._saindo = threading.Event()
        self._handler_console = None

    # ---- apagar
    def apagar(self, motivo: str) -> tuple[int, int]:
        na_principal = threading.current_thread() is self._principal
        for fn in list(self.antes) if na_principal else []:
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass
        try:
            liberar = na_principal and self.pode_liberar()
        except Exception:  # noqa: BLE001
            liberar = False
        total, zerados = memoria.zerar_todos(liberar=liberar)
        if AUDITORIA and sys.stderr is not None:
            try:
                sys.stderr.write(f"AUDITORIA motivo={motivo} buffers={total} zerados={zerados}\n")
                sys.stderr.flush()
            except Exception:  # noqa: BLE001
                pass
        return total, zerados

    def apagar_e_sair(self, codigo: int, motivo: str) -> None:
        if self._saindo.is_set():
            os._exit(codigo)
        self._saindo.set()
        try:
            self.apagar(motivo)
        finally:
            os._exit(codigo)

    # ---- instalação
    def instalar(self) -> None:
        atexit.register(lambda: self.apagar("saída normal"))
        for nome in ("SIGINT", "SIGTERM", "SIGBREAK"):
            sig = getattr(signal, nome, None)
            if sig is not None:
                try:
                    signal.signal(sig, lambda s, _f, n=nome: self.apagar_e_sair(128 + int(s), f"sinal {n}"))
                except (ValueError, OSError):
                    pass
        sys.excepthook = lambda t, _v, _tb: self.excecao(t)
        threading.excepthook = lambda a: self.excecao(a.exc_type)
        if WINDOWS:
            self._instalar_console()

    def excecao(self, tipo) -> None:
        """Exceção não tratada: zera tudo e encerra. Nunca mostra a mensagem nem o traceback (podem ter conteúdo)."""
        nome = getattr(tipo, "__name__", "erro")
        if threading.current_thread() is not self._principal:
            memoria.zerar_todos(liberar=False)               # zera já; a principal encerra o processo
        self.apagar_e_sair(70, f"exceção não tratada ({nome})")

    def _instalar_console(self) -> None:
        """Fechar a janela do console, logoff e desligamento chegam numa thread criada pelo Windows."""
        rotina = ctypes.WINFUNCTYPE(w.BOOL, w.DWORD)

        def tratar(tipo: int) -> bool:
            if tipo in (2, 5, 6):                             # CTRL_CLOSE, CTRL_LOGOFF, CTRL_SHUTDOWN
                self.apagar(f"console {tipo}")              # nesta thread: só zera
            return False                                      # segue para o próximo tratador (encerra)

        self._handler_console = rotina(tratar)
        _k32.SetConsoleCtrlHandler(self._handler_console, True)


# ------------------------------------------------------------------------------------------- energia (Windows)
class MonitorDeEnergia:
    """Janela oculta numa thread própria que recebe os avisos do Windows de suspensão/hibernação
    (WM_POWERBROADCAST/PBT_APMSUSPEND) e de fim de sessão (WM_ENDSESSION). Na suspensão a RAM continua com o
    conteúdo (e na hibernação ou suspensão híbrida ela é copiada para o hiberfil.sys): por isso o padrão é
    apagar tudo quando o PC vai suspender."""

    WM_QUERYENDSESSION, WM_ENDSESSION, WM_POWERBROADCAST, WM_CLOSE, WM_DESTROY = 0x11, 0x16, 0x218, 0x10, 0x2
    PBT_APMSUSPEND = 4

    def __init__(self, ao_suspender: Callable[[], None], ao_encerrar_sessao: Callable[[], None]):
        self.ao_suspender, self.ao_encerrar_sessao = ao_suspender, ao_encerrar_sessao
        self.hwnd = None
        self.pronto = threading.Event()
        self._thread = None

    def iniciar(self) -> None:
        if not WINDOWS:
            return
        self._thread = threading.Thread(target=self._rodar, name="cofre-energia", daemon=True)
        self._thread.start()
        self.pronto.wait(3)

    def _rodar(self) -> None:
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", w.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", w.HINSTANCE), ("hIcon", w.HICON),
                        ("hCursor", w.HANDLE), ("hbrBackground", w.HBRUSH), ("lpszMenuName", w.LPCWSTR),
                        ("lpszClassName", w.LPCWSTR)]

        _u32.DefWindowProcW.restype = LRESULT
        _u32.DefWindowProcW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        _u32.CreateWindowExW.restype = w.HWND
        _u32.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
                                         ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
        _k32.GetModuleHandleW.restype = w.HMODULE

        def proc(hwnd, msg, wparam, lparam):
            try:
                if msg == self.WM_POWERBROADCAST and wparam == self.PBT_APMSUSPEND:
                    self.ao_suspender()
                    return 1
                if msg == self.WM_ENDSESSION and wparam:
                    self.ao_encerrar_sessao()
                    return 0
                if msg == self.WM_QUERYENDSESSION:
                    return 1
                if msg == self.WM_DESTROY:
                    _u32.PostQuitMessage(0)
                    return 0
            except Exception:  # noqa: BLE001
                pass
            return _u32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._proc = WNDPROC(proc)                            # mantém a referência viva
        hinst = _k32.GetModuleHandleW(None)
        wc = WNDCLASSW(lpfnWndProc=self._proc, hInstance=hinst, lpszClassName="uncesorend-cofre-energia")
        _u32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = _u32.CreateWindowExW(0, "uncesorend-cofre-energia", "uncesorend-cofre-energia", 0,
                                         0, 0, 0, 0, None, None, hinst, None)
        if self.hwnd:
            try:                                              # garante o aviso também no "modern standby"
                _u32.RegisterSuspendResumeNotification.restype = w.HANDLE
                _u32.RegisterSuspendResumeNotification(w.HANDLE(self.hwnd), 0)
            except AttributeError:
                pass
        self.pronto.set()
        msg = w.MSG()
        while _u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            _u32.TranslateMessage(ctypes.byref(msg))
            _u32.DispatchMessageW(ctypes.byref(msg))

    def parar(self) -> None:
        if WINDOWS and self.hwnd:
            _u32.PostMessageW(self.hwnd, self.WM_CLOSE, 0, 0)


# ------------------------------------------------------------------------------------------- instância única
_MUTEX = None


def instancia_unica(nome: str, titulo_janela: str) -> bool:
    """True se esta é a única instância. Se já houver outra, traz a janela dela para a frente e devolve False."""
    global _MUTEX
    if not WINDOWS:
        return True
    _k32.CreateMutexW.restype = w.HANDLE
    ctypes.set_last_error(0)
    _MUTEX = _k32.CreateMutexW(None, False, f"Local\\{nome}")
    if ctypes.get_last_error() != 183:                        # ERROR_ALREADY_EXISTS
        return True
    _u32.FindWindowW.restype = w.HWND
    hwnd = _u32.FindWindowW(None, titulo_janela)
    if hwnd:
        _u32.ShowWindow(hwnd, 9)                              # SW_RESTORE
        _u32.SetForegroundWindow(hwnd)
    return False
