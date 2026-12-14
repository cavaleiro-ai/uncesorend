"""Sobe o llama-server local junto com o worker (opcional, START_ENGINE=true), preso à mesma janela."""
from __future__ import annotations

import ctypes
import logging
import shlex
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

from .config import WORKER_DIR, Settings

log = logging.getLogger("worker.engine")
GB = 1024 ** 3


def port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def find_free_port(start: int, tries: int = 30) -> int:
    for p in range(start, start + tries):
        if not port_in_use(p):
            return p
    raise RuntimeError(f"nenhuma porta livre entre {start} e {start + tries}")


def disk_read_speed(path: Path, sample_mb: int = 256) -> float:
    size = min(sample_mb * 1024 * 1024, path.stat().st_size)
    t0 = time.perf_counter()
    with open(path, "rb") as fh:
        fh.seek(path.stat().st_size // 2)
        remaining = size
        while remaining > 0:
            chunk = fh.read(min(8 * 1024 * 1024, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
    return size / 1024 / 1024 / max(time.perf_counter() - t0, 1e-3)


_AJUDA: dict[str, str] = {}


def ajuda_do_motor(exe: Path) -> str:
    """Texto de ``llama-server --help`` (guardado por executável), para saber que opções esta build aceita.
    Vazio se o executável não existe ou não respondeu."""
    chave = str(exe)
    if chave not in _AJUDA:
        try:
            r = subprocess.run([chave, "--help"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            _AJUDA[chave] = (r.stdout or "") + (r.stderr or "")
        except (OSError, subprocess.SubprocessError):
            _AJUDA[chave] = ""
    return _AJUDA[chave]


def tem_opcao(args: list[str], *nomes: str) -> bool:
    """A opção já está na lista (``--x valor``, ``--x=valor`` ou o apelido curto)?"""
    return any(a in nomes or a.split("=", 1)[0] in nomes for a in args)


def _kill_on_close_job():
    if sys.platform != "win32":
        return None
    try:
        import ctypes.wintypes as wt

        k32 = ctypes.windll.kernel32

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wt.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wt.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wt.DWORD), ("SchedulingClass", wt.DWORD)]

        class IOC(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                                      "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class EXT(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IOC), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        job = k32.CreateJobObjectW(None, None)
        info = EXT()
        info.BasicLimitInformation.LimitFlags = 0x2000
        k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        return job
    except Exception:  # noqa: BLE001
        return None


class EngineProcess:
    def __init__(self, settings: Settings):
        self.s = settings
        self.proc: subprocess.Popen | None = None
        self._job = None
        self.exe = settings.resolved_server_exe
        self.model = settings.resolved_model_path
        self.log_file = WORKER_DIR / "logs" / "llama-server.log"

    def build_args(self) -> list[str]:
        """Linha de comando do llama-server. Sem -ngl explícito o llama.cpp escolhe quantas camadas cabem na
        VRAM (--fit) e deixa o resto na CPU/RAM; com GPU_OVERFLOW=ram força todas na GPU (-ngl 999)."""
        s = self.s
        args = [str(self.exe), "-m", str(self.model), "--host", "127.0.0.1", "--port", str(s.engine_port),
                "-c", str(s.llamacpp_ctx_total), "-np", str(s.llamacpp_parallel), "-fa", "on",
                "-ctk", s.llamacpp_kv_type, "-ctv", s.llamacpp_kv_type, "-t", str(s.llamacpp_threads),
                "--jinja", "--alias", s.engine_model, "--no-webui"]
        if s.gpu_overflow == "ram":
            args += ["-ngl", "999"]
        extra = shlex.split(s.llamacpp_extra_args)
        if not tem_opcao(extra, "--cache-ram", "-cram") and "--cache-ram" in ajuda_do_motor(self.exe):
            # Sem cache de prompts na RAM do motor. Por padrão o llama-server guarda até 8 GB de cópias das conversas
            # (e salva ali o slot ocioso a cada pedido novo): uma conversa do modo volátil limpa do slot voltaria
            # desse cache. Cada slot continua reaproveitando a própria conversa; só perde quem alterna mais conversas
            # do que slots. Para religar, ponha --cache-ram 8192 em LLAMACPP_EXTRA_ARGS (o cofre passa a avisar).
            args += ["--cache-ram", "0"]
        return args + extra

    def build_env(self) -> dict[str, str]:
        import os
        env = dict(os.environ)
        if self.s.gpu_overflow == "ram":
            # memória unificada (Linux): permite alocar além da VRAM em vez de falhar. No Windows o
            # excedente é paginado pelo driver (WDDM sysmem fallback); a variável é inofensiva.
            env["GGML_CUDA_ENABLE_UNIFIED_MEMORY"] = "1"
        return env

    def start(self, timeout_s: float = 900) -> None:
        if not self.exe.exists():
            raise FileNotFoundError(f"llama-server não encontrado em {self.exe} (rode o instalar.bat da pasta principal)")
        if not self.model.exists():
            raise FileNotFoundError(f"modelo não encontrado: {self.model} (rode o instalar.bat da pasta principal ou ajuste GGUF_FILE/MODEL_PATH)")
        self.log_file.parent.mkdir(exist_ok=True)
        if self.log_file.exists():
            self.log_file.unlink()
        s = self.s
        if port_in_use(s.engine_port):
            new_port = find_free_port(s.engine_port + 1)
            log.warning("porta %d em uso por outro programa: o motor vai usar %d nesta execução", s.engine_port, new_port)
            s.engine_port = new_port
            s.engine_url = f"http://127.0.0.1:{new_port}/v1"
        try:
            speed = disk_read_speed(self.model)
            est = self.model.stat().st_size / 1024 / 1024 / max(speed, 1)
            if speed < 400:
                log.warning("disco lento (%.0f MB/s): a carga de %.1f GB deve levar ~%.1f min; mova models\\ para um SSD",
                            speed, self.model.stat().st_size / GB, est / 60)
            else:
                log.info("disco a %.0f MB/s: carga estimada em ~%.0f s", speed, est)
        except OSError:
            pass
        args = self.build_args()
        env = self.build_env()
        if s.gpu_overflow == "ram":
            log.warning("GPU_OVERFLOW=ram: todas as camadas vão para a GPU e o que não couber na VRAM é paginado para a RAM "
                        "pelo driver (via PCIe). Medido: mais LENTO que deixar as camadas excedentes na CPU. "
                        "Requer 'CUDA - Sysmem Fallback Policy' = 'Prefer Sysmem Fallback' no Painel de Controle NVIDIA.")
        self._job = _kill_on_close_job()
        # sem console próprio: fechar a janela do worker encerra o motor também.
        # stderr (logs + erros de CUDA, ex.: falta de VRAM) vai inteiro para o arquivo de log.
        self._log_fh = open(self.log_file, "w", encoding="utf-8", errors="replace")  # noqa: SIM115
        self.proc = subprocess.Popen(args, cwd=str(self.exe.parent), stdout=subprocess.DEVNULL, stderr=self._log_fh, env=env)
        if self._job is not None:
            try:
                ok = ctypes.windll.kernel32.AssignProcessToJobObject(self._job, int(self.proc._handle))  # noqa: SLF001
                if not ok:
                    log.warning("Job Object indisponível neste terminal; o motor ainda encerra com a janela")
            except Exception:  # noqa: BLE001
                pass
        log.info("llama-server iniciado (pid %s): %s, %d slots, ctx %d; log em %s",
                 self.proc.pid, self.model.name, s.llamacpp_parallel, s.llamacpp_ctx_total, self.log_file)
        t0 = time.time()
        last_report = 0.0
        try:
            with httpx.Client(timeout=2.0) as client:
                while True:
                    if self.proc.poll() is not None:
                        raise RuntimeError(f"llama-server encerrou com código {self.proc.returncode}; "
                                           f"veja o fim de {self.log_file} (falta de VRAM é a causa mais comum: "
                                           f"feche/descarregue o ComfyUI ou reduza LLAMACPP_CTX_TOTAL)\n{self._log_tail()}")
                    try:
                        r = client.get(f"http://127.0.0.1:{s.engine_port}/health")
                        if r.status_code == 200 and "ok" in r.text.lower():
                            break
                    except httpx.HTTPError:
                        pass
                    elapsed = time.time() - t0
                    if elapsed - last_report >= 10:
                        last_report = elapsed
                        tail = self._log_tail(1).strip().lstrip("| ")
                        log.info("carregando ... %.0fs %s", elapsed, tail[-70:])
                    if elapsed > timeout_s:
                        raise TimeoutError("llama-server não ficou pronto a tempo")
                    time.sleep(2)
        except Exception:
            self.stop()
            raise
        log.info("llama-server pronto em %.0fs", time.time() - t0)

    def _log_tail(self, lines: int = 6) -> str:
        try:
            self._log_fh.flush()
            text = self.log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            return "\n".join("    | " + l for l in text[-lines:])
        except Exception:  # noqa: BLE001
            return ""

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            log.info("llama-server encerrado")
        fh = getattr(self, "_log_fh", None)
        if fh:
            try:
                fh.close()
            except Exception:  # noqa: BLE001
                pass
