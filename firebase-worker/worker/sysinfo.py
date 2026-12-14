"""Uso do PC do servidor (GPU/VRAM, CPU, RAM) para a rota GET /v1/system da API.

O chat (app/frontend.py, no outro PC) mostra esses números na barra do topo quando a conversa usa
o modelo deste PC. Mesma leitura do app/sysmon.py do chat:
  * GPU: `nvidia-smi` (uso, VRAM, temperatura, consumo);
  * CPU e RAM: chamadas nativas do Windows via ctypes (psutil, se existir, em outros sistemas);
  * temperatura da CPU: o Windows não expõe a do processador sem driver. Se o
    LibreHardwareMonitor estiver aberto com o "Remote Web Server" ligado
    (porta 8085), a temperatura é lida de lá; senão fica em branco.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time

import httpx

LHM_URL = os.environ.get("LHM_URL", "http://127.0.0.1:8085/data.json")
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

_lock = threading.Lock()
_cache: dict = {"t": 0.0, "data": None}
_cpu_prev: tuple[int, int] | None = None
_lhm_retry_at = 0.0


# ----------------------------------------------------------------- GPU
def _gpus() -> list[dict]:
    q = "name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw"
    try:
        out = subprocess.run(
            ["nvidia-smi", f"--query-gpu={q}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3, creationflags=_NO_WINDOW,
        ).stdout
    except Exception:  # noqa: BLE001
        return []

    def num(s: str):
        try:
            return float(s)
        except ValueError:
            return None

    gpus = []
    for line in out.strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) < 6:
            continue
        gpus.append({
            "name": p[0].replace("NVIDIA GeForce ", "").replace("NVIDIA ", ""),
            "util": num(p[1]), "mem_used": num(p[2]), "mem_total": num(p[3]),
            "temp": num(p[4]), "power": num(p[5]),
        })
    return gpus


# ----------------------------------------------------------------- CPU / RAM
if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    class _MEMSTAT(ctypes.Structure):
        _fields_ = [
            ("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    def _ram() -> dict:
        m = _MEMSTAT()
        m.dwLength = ctypes.sizeof(m)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return {}
        mib = 1024 * 1024
        return {"used": (m.ullTotalPhys - m.ullAvailPhys) / mib, "total": m.ullTotalPhys / mib}

    def _cpu_times() -> tuple[int, int] | None:
        idle, kern, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
            return None
        val = lambda f: (f.dwHighDateTime << 32) | f.dwLowDateTime  # noqa: E731
        return val(idle), val(kern) + val(user)  # (ocioso, total) — kernel já inclui o ocioso

    def _cpu_util() -> float | None:
        global _cpu_prev
        cur = _cpu_times()
        if cur is None:
            return None
        prev, _cpu_prev = _cpu_prev, cur
        if prev is None:
            time.sleep(0.25)
            return _cpu_util()
        d_idle, d_total = cur[0] - prev[0], cur[1] - prev[1]
        return round(100.0 * (1 - d_idle / d_total), 1) if d_total > 0 else None
else:
    def _ram() -> dict:
        try:
            import psutil  # type: ignore
            v = psutil.virtual_memory()
            return {"used": (v.total - v.available) / 1048576, "total": v.total / 1048576}
        except Exception:  # noqa: BLE001
            return {}

    def _cpu_util() -> float | None:
        try:
            import psutil  # type: ignore
            return psutil.cpu_percent(interval=0.25)
        except Exception:  # noqa: BLE001
            return None


def _cpu_name() -> str:
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                name = winreg.QueryValueEx(k, "ProcessorNameString")[0]
            return re.sub(r"\s+\d+-Core Processor|\(R\)|\(TM\)|CPU|Processor", "", name).strip()
        except Exception:  # noqa: BLE001
            pass
    return "CPU"


CPU_NAME = _cpu_name()


# ----------------------------------------------------------------- temperatura da CPU
def _cpu_temp() -> float | None:
    """Lê do servidor web do LibreHardwareMonitor, se estiver aberto."""
    global _lhm_retry_at
    if time.time() < _lhm_retry_at:
        return None
    try:
        tree = httpx.get(LHM_URL, timeout=0.6).json()
    except Exception:  # noqa: BLE001
        _lhm_retry_at = time.time() + 30  # não insiste a cada leitura
        return None

    found: list[tuple[int, float]] = []
    prefs = ("cpu package", "core (tctl/tdie)", "tctl", "tdie", "core average", "cpu")

    def walk(node: dict, in_cpu: bool) -> None:
        text = str(node.get("Text", ""))
        img = str(node.get("ImageURL", ""))
        cpu_here = in_cpu or "cpu" in img.lower()
        val = str(node.get("Value", ""))
        if cpu_here and "°C" in val:
            m = re.search(r"-?\d+(?:[.,]\d+)?", val)
            low = text.lower()
            for rank, key in enumerate(prefs):
                if key in low and m:
                    found.append((rank, float(m.group().replace(",", "."))))
                    break
        for ch in node.get("Children", []) or []:
            walk(ch, cpu_here)

    walk(tree, False)
    return min(found)[1] if found else None


# ----------------------------------------------------------------- leitura agregada
def snapshot(max_age: float = 1.0) -> dict:
    """Leitura atual (reaproveitada por até `max_age` s para várias abas abertas)."""
    with _lock:
        if _cache["data"] is not None and time.time() - _cache["t"] < max_age:
            return _cache["data"]
        data = {
            "gpus": _gpus(),
            "cpu": {"name": CPU_NAME, "util": _cpu_util(), "temp": _cpu_temp()},
            "ram": _ram(),
        }
        _cache.update(t=time.time(), data=data)
        return data


if __name__ == "__main__":
    import json
    snapshot()
    time.sleep(1.1)
    print(json.dumps(snapshot(), indent=2, ensure_ascii=False))
