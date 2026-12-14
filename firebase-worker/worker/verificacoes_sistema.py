"""Cópia de cofre/verificacoes.py (o worker roda sozinho em outros PCs, sem a pasta cofre/). Mantenha as duas iguais.

Verificações do sistema na abertura (avisam, não bloqueiam).

- Arquivo de paginação/swap ativo e sem criptografia: páginas do processo que NÃO estão travadas (Python, Tk,
  área de transferência do sistema) podem ser gravadas nele.
- Hibernação ativada: hibernar (e a suspensão híbrida) copia a RAM inteira para o disco, inclusive o que está
  travado.
- Máquina virtual: o hospedeiro pode tirar instantâneos (snapshots) com a memória da VM e gravá-los em disco.

Só lê o sistema (registro, APIs de energia, propriedades do volume); não grava nada.
Este arquivo usa só a biblioteca padrão e é copiado para o worker (firebase-worker/worker/verificacoes_sistema.py).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

MARCAS_VM = ("vmware", "virtualbox", "vbox", "qemu", "kvm", "xen", "parallels", "bochs", "innotek",
             "virtual machine", "hyper-v", "bhyve", "cloud hypervisor", "amazon ec2", "google compute engine")


def _aviso(chave: str, titulo: str, detalhe: str, recomendacao: str) -> dict:
    return {"chave": chave, "titulo": titulo, "detalhe": detalhe, "recomendacao": recomendacao}


# ------------------------------------------------------------------------------------------- Windows
def _reg(caminho: str, nome: str, raiz=None):
    import winreg
    try:
        with winreg.OpenKey(raiz or winreg.HKEY_LOCAL_MACHINE, caminho) as k:
            return winreg.QueryValueEx(k, nome)[0]
    except OSError:
        return None


def _reg_existe(caminho: str) -> bool:
    import winreg
    try:
        winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, caminho).Close()
        return True
    except OSError:
        return False


def bitlocker(unidade: str) -> str:
    """Estado do BitLocker da unidade ("C:") pela mesma propriedade que o Explorer mostra
    (System.Volume.BitLockerProtection). Devolve "ligado", "desligado", "suspenso", "criptografando",
    "descriptografando" ou "desconhecido". Não precisa de administrador."""
    import ctypes
    from ctypes import wintypes as w

    class GUID(ctypes.Structure):
        _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    class PROPERTYKEY(ctypes.Structure):
        _fields_ = [("fmtid", GUID), ("pid", w.DWORD)]

    class PROPVARIANT(ctypes.Structure):
        _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                    ("valor", ctypes.c_uint64), ("valor2", ctypes.c_uint64)]

    try:
        ole32 = ctypes.OleDLL("ole32")
        try:
            ole32.CoInitializeEx(None, 2)                                       # COINIT_APARTMENTTHREADED
        except OSError:
            pass                                                                # já iniciado nesta thread
        chave = PROPERTYKEY()
        ctypes.OleDLL("propsys").PSGetPropertyKeyFromName("System.Volume.BitLockerProtection", ctypes.byref(chave))
        iid = GUID(0x886D8EEB, 0x8CF2, 0x4446, (ctypes.c_ubyte * 8)(0x8D, 0x02, 0xCD, 0xBA, 0x1D, 0xBD, 0xCF, 0x99))
        loja = ctypes.c_void_p()
        sh = ctypes.OleDLL("shell32").SHGetPropertyStoreFromParsingName
        sh.argtypes = [w.LPCWSTR, ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
        sh(unidade.rstrip("\\") + "\\", None, 0, ctypes.byref(iid), ctypes.byref(loja))
        vtbl = ctypes.cast(ctypes.cast(loja, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        get_value = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(PROPERTYKEY),
                                       ctypes.POINTER(PROPVARIANT))(vtbl[5])
        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
        pv = PROPVARIANT()
        hr = get_value(loja, ctypes.byref(chave), ctypes.byref(pv))
        release(loja)
        if hr != 0 or pv.vt not in (3, 19):                                     # VT_I4 / VT_UI4
            return "desconhecido"
        return {1: "ligado", 2: "desligado", 3: "criptografando", 4: "descriptografando", 5: "suspenso",
                6: "ligado"}.get(pv.valor & 0xFFFFFFFF, "desconhecido")
    except (OSError, AttributeError, ValueError):
        return "desconhecido"


def _windows() -> list[dict]:
    import ctypes
    avisos = []
    mm = r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management"
    existentes = _reg(mm, "ExistingPageFiles") or []
    unidades = sorted({m.group(1).upper() + ":" for p in existentes for m in [re.search(r"([A-Za-z]):\\", p)] if m})
    if unidades:
        efs = _reg(r"SYSTEM\CurrentControlSet\Control\FileSystem", "NtfsEncryptPagingFile") == 1
        sem_bl = [u for u in unidades if bitlocker(u) != "ligado"]
        if not efs and sem_bl:
            avisos.append(_aviso(
                "pagefile", "Arquivo de paginação ativo e sem criptografia",
                f"O pagefile em {', '.join(unidades)} não está criptografado (BitLocker desligado em "
                f"{', '.join(sem_bl)} e a criptografia do pagefile está desligada). O conteúdo do cofre fica "
                "travado na RAM, mas cópias feitas pelo Python, pelo Tk e pela área de transferência do sistema "
                "podem ir para o disco.",
                "Ligue o BitLocker na unidade do pagefile ou rode como administrador: "
                "fsutil behavior set EncryptPagingFile 1 (e reinicie)."))
    caps = (ctypes.c_ubyte * 128)()
    if ctypes.WinDLL("powrprof").GetPwrCapabilities(caps) and caps[6] and caps[8]:        # SystemS4, HiberFilePresent
        avisos.append(_aviso(
            "hibernacao", "Hibernação ativada",
            "Ao hibernar (ou na suspensão híbrida) o Windows copia a RAM inteira para o hiberfil.sys, inclusive "
            "a memória travada do cofre. O cofre apaga tudo quando recebe o aviso de suspensão, mas isso depende "
            "de o aviso chegar a tempo.",
            "Rode como administrador: powercfg /hibernate off (desliga também a inicialização rápida)."))
    bios = r"HARDWARE\DESCRIPTION\System\BIOS"
    ident = f"{_reg(bios, 'SystemManufacturer') or ''} {_reg(bios, 'SystemProductName') or ''}".strip()
    if any(m in ident.lower() for m in MARCAS_VM):
        avisos.append(_aviso(
            "vm", "Rodando dentro de uma máquina virtual",
            f"O sistema se identifica como '{ident}'. O programa que roda a VM pode salvar a memória dela em "
            "disco (instantâneos, pausa, migração) sem que o cofre fique sabendo.",
            "Use o cofre direto no computador físico ou desligue instantâneos/pausa com memória na VM."))
    if _reg_existe(r"SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps"):
        avisos.append(_aviso(
            "dumps", "O Windows grava dumps de falha dos programas",
            "Este PC está configurado (LocalDumps) para gravar a memória de programas que travam em "
            "%LOCALAPPDATA%\\CrashDumps. O cofre desliga isso para o próprio processo; os outros programas "
            "continuam.",
            "Se não usa esses dumps, apague a chave HKLM\\SOFTWARE\\Microsoft\\Windows\\Windows Error Reporting\\LocalDumps."))
    return avisos


# ------------------------------------------------------------------------------------------- Linux / macOS
def _ler(caminho: str) -> str:
    try:
        return Path(caminho).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _linux() -> list[dict]:
    avisos = []
    linhas = [l.split() for l in _ler("/proc/swaps").splitlines()[1:] if l.strip()]
    sem_cripto = []
    for partes in linhas:
        disp = partes[0]
        if "zram" in disp:
            continue                                                           # swap na própria RAM
        nome = Path(disp).resolve().name if disp.startswith("/dev/") else ""
        uuid = _ler(f"/sys/block/{nome}/dm/uuid") if nome.startswith("dm-") else ""
        if not uuid.startswith("CRYPT-"):
            sem_cripto.append(disp)
    if sem_cripto:
        avisos.append(_aviso("pagefile", "Swap ativo e sem criptografia",
                             f"Swap sem criptografia em {', '.join(sem_cripto)}.",
                             "Use swap criptografado (dm-crypt) ou zram, ou desligue: swapoff -a."))
    if "disk" in _ler("/sys/power/state") and linhas:
        avisos.append(_aviso("hibernacao", "Hibernação disponível",
                             "Hibernar grava a RAM no swap.", "Desative a hibernação (systemd: mascarar hibernate.target)."))
    ident = (_ler("/sys/class/dmi/id/sys_vendor") + " " + _ler("/sys/class/dmi/id/product_name")).strip()
    if any(m in ident.lower() for m in MARCAS_VM) or " hypervisor" in _ler("/proc/cpuinfo"):
        avisos.append(_aviso("vm", "Rodando dentro de uma máquina virtual", f"Identificação: '{ident}'.",
                             "Use o cofre direto no computador físico."))
    return avisos


def _mac() -> list[dict]:
    import subprocess
    avisos = []

    def sysctl(nome):
        try:
            return subprocess.run(["sysctl", "-n", nome], capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""

    uso = sysctl("vm.swapusage")
    if uso and "encrypted" not in uso:
        avisos.append(_aviso("pagefile", "Swap sem criptografia", uso, "Ative o FileVault."))
    try:
        pm = subprocess.run(["pmset", "-g"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r"hibernatemode\s+(\d+)", pm)
        if m and m.group(1) != "0":
            avisos.append(_aviso("hibernacao", "Hibernação ativada", f"hibernatemode {m.group(1)}",
                                 "sudo pmset -a hibernatemode 0"))
    except (OSError, subprocess.SubprocessError):
        pass
    if sysctl("kern.hv_vmm_present") == "1":
        avisos.append(_aviso("vm", "Rodando dentro de uma máquina virtual", "kern.hv_vmm_present=1",
                             "Use o cofre direto no computador físico."))
    return avisos


def verificar() -> list[dict]:
    """Lista de avisos ({chave, titulo, detalhe, recomendacao}). Nunca levanta exceção."""
    try:
        if sys.platform == "win32":
            return _windows()
        if sys.platform.startswith("linux"):
            return _linux()
        if sys.platform == "darwin":
            return _mac()
    except Exception as exc:  # noqa: BLE001
        return [_aviso("erro", "Não deu para verificar o sistema", type(exc).__name__, "")]
    return []
