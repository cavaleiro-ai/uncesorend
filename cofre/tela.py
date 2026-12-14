"""Bloqueio de captura de tela (requisito 7).

Windows 10 2004+: SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE) tira a janela de capturas de tela, gravações,
compartilhamento de tela (Teams, Discord, OBS), Ferramenta de Captura e PrintScreen: a janela some da imagem.
Windows mais antigo: WDA_MONITOR, a janela aparece preta. Conferimos com GetWindowDisplayAffinity.
Só vale para janelas do próprio processo (por isso o cofre é uma janela própria e não uma aba do navegador).
Linux/macOS: não há API equivalente acessível sem dependências (ver limitações).
"""
from __future__ import annotations

import sys

WDA_MONITOR, WDA_EXCLUDEFROMCAPTURE = 0x01, 0x11


def bloquear_captura(janela_tk) -> dict:
    """Aplica na janela de nível superior do Tk. Devolve {ok, modo, detalhe}."""
    if sys.platform != "win32":
        return {"ok": False, "modo": None, "detalhe": "bloqueio de captura não existe neste sistema"}
    import ctypes
    from ctypes import wintypes as w
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    u32.GetAncestor.restype, u32.GetAncestor.argtypes = w.HWND, [w.HWND, w.UINT]
    u32.SetWindowDisplayAffinity.argtypes = [w.HWND, w.DWORD]
    u32.GetWindowDisplayAffinity.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    janela_tk.update_idletasks()
    hwnd = u32.GetAncestor(janela_tk.winfo_id(), 2)                      # GA_ROOT
    for modo, detalhe in ((WDA_EXCLUDEFROMCAPTURE, "a janela some de capturas e gravações de tela"),
                          (WDA_MONITOR, "a janela aparece preta em capturas de tela")):
        if u32.SetWindowDisplayAffinity(hwnd, modo):
            atual = w.DWORD()
            if u32.GetWindowDisplayAffinity(hwnd, ctypes.byref(atual)) and atual.value == modo:
                return {"ok": True, "modo": modo, "detalhe": detalhe}
    return {"ok": False, "modo": None, "detalhe": f"o Windows recusou o bloqueio (erro {ctypes.get_last_error()})"}


def afinidade_atual(janela_tk) -> int | None:
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes as w
    u32 = ctypes.WinDLL("user32")
    u32.GetAncestor.restype, u32.GetAncestor.argtypes = w.HWND, [w.HWND, w.UINT]
    u32.GetWindowDisplayAffinity.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    atual = w.DWORD()
    if u32.GetWindowDisplayAffinity(u32.GetAncestor(janela_tk.winfo_id(), 2), ctypes.byref(atual)):
        return atual.value
    return None
