"""Área de transferência protegida (requisito 6).

Windows: ao copiar, além do texto (CF_UNICODETEXT) ou da imagem (CF_DIB), gravamos os formatos que o Windows
respeita para dados sensíveis:
  - ExcludeClipboardContentFromMonitorProcessing: fica fora do histórico (Win+V), da sincronização e dos
    programas que monitoram a área de transferência e seguem a convenção;
  - CanIncludeInClipboardHistory = 0: não entra no histórico;
  - CanUploadToCloudClipboard = 0: não sobe para a área de transferência na nuvem.
O texto vai do buffer travado direto para a memória da área de transferência (MultiByteToWideChar de ponteiro
para ponteiro), sem virar str do Python. Depois de 30 s, se a área de transferência ainda tiver o que nós
copiamos (mesmo número de sequência), ela é esvaziada. Ao apagar tudo e ao fechar, também.

Linux/macOS: o Tk não grava esses marcadores; no X11 anexamos x-kde-passwordManagerHint=secret (Klipper e
outros gerenciadores respeitam) e limpamos em 30 s. Ver limitações.
"""
from __future__ import annotations

import sys
import time

from .memoria import BufferSeguro

WINDOWS = sys.platform == "win32"
LIMPAR_APOS_MS = 30_000
FORMATOS_PROTECAO = ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory",
                     "CanUploadToCloudClipboard")
CF_UNICODETEXT, CF_DIB = 13, 8

if WINDOWS:
    import ctypes
    from ctypes import wintypes as w

    _u32 = ctypes.WinDLL("user32", use_last_error=True)
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    for _nome, _res, _args in (
        ("OpenClipboard", w.BOOL, [w.HWND]), ("CloseClipboard", w.BOOL, []), ("EmptyClipboard", w.BOOL, []),
        ("SetClipboardData", w.HANDLE, [w.UINT, w.HANDLE]), ("GetClipboardData", w.HANDLE, [w.UINT]),
        ("IsClipboardFormatAvailable", w.BOOL, [w.UINT]), ("RegisterClipboardFormatW", w.UINT, [w.LPCWSTR]),
        ("GetClipboardSequenceNumber", w.DWORD, []), ("CountClipboardFormats", ctypes.c_int, []),
        ("GetAncestor", w.HWND, [w.HWND, w.UINT]),
    ):
        _f = getattr(_u32, _nome)
        _f.restype, _f.argtypes = _res, _args
    for _nome, _res, _args in (
        ("GlobalAlloc", w.HGLOBAL, [w.UINT, ctypes.c_size_t]), ("GlobalLock", ctypes.c_void_p, [w.HGLOBAL]),
        ("GlobalUnlock", w.BOOL, [w.HGLOBAL]), ("GlobalFree", w.HGLOBAL, [w.HGLOBAL]),
        ("GlobalSize", ctypes.c_size_t, [w.HGLOBAL]),
        ("MultiByteToWideChar", ctypes.c_int, [w.UINT, w.DWORD, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]),
        ("RtlZeroMemory", None, [ctypes.c_void_p, ctypes.c_size_t]),
    ):
        _f = getattr(_k32, _nome)
        _f.restype, _f.argtypes = _res, _args
    GMEM_MOVEABLE, CP_UTF8 = 0x0002, 65001


class ErroAreaTransferencia(RuntimeError):
    pass


class AreaTransferencia:
    """`janela` é a janela Tk (dona da área de transferência e do temporizador de 30 s)."""

    def __init__(self, janela):
        self.janela = janela
        self._seq = None                      # sequência do que nós copiamos por último
        self._timer = None
        self.ultima_protecao: list[str] = []  # formatos de proteção gravados na última cópia (para a tela/testes)

    # ---- Windows
    def _hwnd(self):
        return _u32.GetAncestor(self.janela.winfo_id(), 2)            # GA_ROOT

    def _abrir(self):
        for _ in range(20):                                              # outro programa pode estar usando
            if _u32.OpenClipboard(self._hwnd()):
                return
            time.sleep(0.025)
        raise ErroAreaTransferencia("a área de transferência está ocupada por outro programa; tente de novo")

    def _global_de(self, endereco: int, n: int):
        h = _k32.GlobalAlloc(GMEM_MOVEABLE, max(1, n))
        if not h:
            raise ErroAreaTransferencia("sem memória para copiar")
        p = _k32.GlobalLock(h)
        ctypes.memmove(p, endereco, n)
        _k32.GlobalUnlock(h)
        return h

    def _entregar(self, formato: int, h) -> None:
        if not _u32.SetClipboardData(formato, h):
            p = _k32.GlobalLock(h)
            if p:
                _k32.RtlZeroMemory(p, _k32.GlobalSize(h))
                _k32.GlobalUnlock(h)
            _k32.GlobalFree(h)
            raise ErroAreaTransferencia("o Windows recusou a cópia")

    def _marcar_protecao(self) -> None:
        self.ultima_protecao = []
        zero = ctypes.c_uint32(0)
        for nome in FORMATOS_PROTECAO:
            fmt = _u32.RegisterClipboardFormatW(nome)
            if fmt:
                self._entregar(fmt, self._global_de(ctypes.addressof(zero), 4))
                self.ultima_protecao.append(nome)

    def _copiar_win(self, formato: int, preparar) -> None:
        self._abrir()
        try:
            _u32.EmptyClipboard()
            self._marcar_protecao()                                      # marcadores antes do conteúdo
            self._entregar(formato, preparar())
        finally:
            _u32.CloseClipboard()
        self._seq = _u32.GetClipboardSequenceNumber()

    def _texto_global(self, buf: BufferSeguro):
        n = buf.tamanho
        largos = _k32.MultiByteToWideChar(CP_UTF8, 0, buf.endereco, n, None, 0) if n else 0
        h = _k32.GlobalAlloc(GMEM_MOVEABLE, (largos + 1) * 2)
        if not h:
            raise ErroAreaTransferencia("sem memória para copiar")
        p = _k32.GlobalLock(h)
        if largos:
            _k32.MultiByteToWideChar(CP_UTF8, 0, buf.endereco, n, p, largos)
        ctypes.memset(p + largos * 2, 0, 2)
        _k32.GlobalUnlock(h)
        return h

    # ---- API
    def copiar_texto(self, buf: BufferSeguro) -> None:
        if WINDOWS:
            self._copiar_win(CF_UNICODETEXT, lambda: self._texto_global(buf))
        else:
            self.janela.clipboard_clear()
            self.janela.clipboard_append(buf.texto())
            try:
                self.janela.clipboard_append("secret", type="x-kde-passwordManagerHint")
            except Exception:  # noqa: BLE001
                pass
            self._seq = "tk"
        self._agendar_limpeza()

    def copiar_imagem(self, dib: BufferSeguro) -> None:
        if not WINDOWS:
            raise ErroAreaTransferencia("copiar imagem só está disponível no Windows")
        self._copiar_win(CF_DIB, lambda: self._global_de(dib.endereco, dib.tamanho))
        self._agendar_limpeza()

    def tem_imagem(self) -> bool:
        return WINDOWS and bool(_u32.IsClipboardFormatAvailable(CF_DIB))

    def tem_texto(self) -> bool:
        return WINDOWS and bool(_u32.IsClipboardFormatAvailable(CF_UNICODETEXT))

    def ler_imagem(self) -> BufferSeguro | None:
        """Copia a imagem (CF_DIB) da área de transferência direto para um buffer travado."""
        if not self.tem_imagem():
            return None
        self._abrir()
        try:
            h = _u32.GetClipboardData(CF_DIB)
            if not h:
                return None
            n = _k32.GlobalSize(h)
            p = _k32.GlobalLock(h)
            if not p:
                return None
            try:
                buf = BufferSeguro(n)
                buf.escrever((ctypes.c_ubyte * n).from_address(p))
                return buf
            finally:
                _k32.GlobalUnlock(h)
        finally:
            _u32.CloseClipboard()

    def _agendar_limpeza(self) -> None:
        if self._timer is not None:
            try:
                self.janela.after_cancel(self._timer)
            except Exception:  # noqa: BLE001
                pass
        self._timer = self.janela.after(LIMPAR_APOS_MS, self.limpar_se_nossa)

    def nossa(self) -> bool:
        if self._seq is None:
            return False
        if WINDOWS:
            return _u32.GetClipboardSequenceNumber() == self._seq
        return True

    def limpar_se_nossa(self) -> bool:
        """Esvazia a área de transferência se o conteúdo ainda for o que o cofre copiou."""
        self._timer = None
        if not self.nossa():
            self._seq = None
            return False
        if WINDOWS:
            self._abrir()
            try:
                _u32.EmptyClipboard()
            finally:
                _u32.CloseClipboard()
        else:
            self.janela.clipboard_clear()
        self._seq = None
        return True


def formatos_disponiveis() -> dict[str, bool]:
    """Quais formatos estão na área de transferência agora (só nomes; não lê o conteúdo). Para testes."""
    if not WINDOWS:
        return {}
    r = {"texto": bool(_u32.IsClipboardFormatAvailable(CF_UNICODETEXT)),
         "imagem": bool(_u32.IsClipboardFormatAvailable(CF_DIB))}
    for nome in FORMATOS_PROTECAO:
        r[nome] = bool(_u32.IsClipboardFormatAvailable(_u32.RegisterClipboardFormatW(nome)))
    return r


def area_vazia() -> bool:
    return (not WINDOWS) or _u32.CountClipboardFormats() == 0
