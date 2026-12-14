"""Roda o nó de inferência no Windows, sem Docker: llama-server (CUDA) + gateway.

Uso: start_node.bat   (ou)  ..\\.venv\\Scripts\\python -X utf8 windows\\run_node.py
Lê windows\\node.env. Reaproveita llama.cpp\\ e models\\ do chat local (pasta pai).
"""
from __future__ import annotations

import ctypes
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent          # inference-node/windows
NODE_ROOT = HERE.parent                          # inference-node
LOCAL_ROOT = NODE_ROOT.parent                    # uncesorend (llama.cpp/, models/)
GATEWAY_DIR = NODE_ROOT / "gateway"
LOG_DIR = NODE_ROOT / "logs"
GB = 1024 ** 3
_JOB = None


# --------------------------------------------------------------------------- #
def load_env(path: Path) -> dict[str, str]:
    cfg: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        cfg[key.strip()] = value
    return cfg


def kill_on_close_job():
    """Job Object com KILL_ON_JOB_CLOSE: o llama-server morre junto com este processo."""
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


def gpu_memory() -> tuple[int, int] | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10, check=True).stdout.strip().splitlines()[0]
        used, total = (int(x) for x in out.split(","))
        return used, total
    except Exception:  # noqa: BLE001
        return None


def lan_ips() -> list[str]:
    ips: list[str] = []
    try:
        # saída do ipconfig vem na página de código OEM (cp850 em pt-BR), não em UTF-8
        out = subprocess.run(["ipconfig"], capture_output=True, text=True, encoding="oem", errors="replace", timeout=10).stdout
        for line in out.splitlines():
            if "IPv4" in line and ":" in line:
                ip = line.split(":")[-1].strip()
                if ip and not ip.startswith("127."):
                    ips.append(ip)
    except Exception:  # noqa: BLE001
        pass
    return ips


# --------------------------------------------------------------------------- #
def main() -> int:
    env_file = HERE / "node.env"
    if not env_file.exists():
        print("[erro] windows\\node.env não existe. Rode setup_node.bat (ou copie node.env.example).")
        return 1
    cfg = load_env(env_file)

    exe = Path(cfg.get("LLAMA_SERVER_EXE") or LOCAL_ROOT / "llama.cpp" / "llama-server.exe")
    model = Path(cfg.get("MODEL_PATH") or LOCAL_ROOT / "models" / cfg.get("GGUF_FILE", ""))
    if not exe.exists():
        print(f"[erro] llama-server não encontrado em {exe}. Rode o instalar.bat da pasta uncesorend.")
        return 1
    if not model.exists():
        print(f"[erro] modelo não encontrado: {model}")
        return 1
    api_key = cfg.get("WORKER_API_KEY", "")
    if len(api_key) < 16 or api_key.startswith("troque"):
        print("[erro] defina WORKER_API_KEY em windows\\node.env (setup_node.bat gera uma).")
        return 1

    engine_port = int(cfg.get("ENGINE_PORT", "8182"))
    gw_host = cfg.get("GATEWAY_HOST", "0.0.0.0")
    gw_port = int(cfg.get("GATEWAY_PORT", "8181"))
    slots = int(cfg.get("LLAMACPP_PARALLEL", "4"))
    ctx_total = int(cfg.get("LLAMACPP_CTX_TOTAL", "32768"))
    kv_type = cfg.get("LLAMACPP_KV_TYPE", "q8_0")
    threads = cfg.get("LLAMACPP_THREADS", "8")

    print("=" * 72)
    print(f" Nó de inferência (Windows)  id={cfg.get('NODE_ID', 'pc')}")
    print(f" modelo : {model.name}")
    print(f" slots  : {slots} x {ctx_total // slots} tokens (KV {kv_type})")
    print(f" API    : http://{gw_host}:{gw_port}   (motor interno em 127.0.0.1:{engine_port})")
    print("=" * 72)

    mem = gpu_memory()
    if mem:
        used, total = mem
        kv_bytes_per_token = 80 * 1024 if kv_type.startswith("q8") else 160 * 1024
        need = model.stat().st_size / GB + ctx_total * kv_bytes_per_token / GB + 1.0
        print(f"[gpu] VRAM livre {(total - used) / 1024:.1f} GB de {total / 1024:.1f} GB; necessário ≈ {need:.1f} GB")
        if (total - used) / 1024 < need:
            print("      ⚠️  pode faltar VRAM: parte das camadas irá para a CPU (lento). Libere a GPU (ComfyUI etc.)")
            print("          ou reduza LLAMACPP_CTX_TOTAL / troque para Q4_K_M no node.env.")

    LOG_DIR.mkdir(exist_ok=True)
    engine_log = LOG_DIR / "node-llama-server.log"
    args = [
        str(exe), "-m", str(model), "--host", "127.0.0.1", "--port", str(engine_port),
        "-c", str(ctx_total), "-np", str(slots), "-fa", "on", "-ctk", kv_type, "-ctv", kv_type,
        "-t", str(threads), "--jinja", "--alias", "dolphin", "--metrics", "--no-webui",
    ] + shlex.split(cfg.get("LLAMACPP_EXTRA_ARGS", ""))

    global _JOB
    _JOB = kill_on_close_job()
    # Servidor preso a ESTA janela (sem console próprio): fechar a janela encerra os dois.
    # O stderr dele (logs e erros de CUDA) vai para engine_log.
    log_fh = open(engine_log, "w", encoding="utf-8", errors="replace")  # noqa: SIM115
    proc = subprocess.Popen(args, cwd=str(exe.parent), stdout=subprocess.DEVNULL, stderr=log_fh)
    linked = False
    if _JOB:
        try:
            linked = bool(ctypes.windll.kernel32.AssignProcessToJobObject(_JOB, int(proc._handle)))  # noqa: SLF001
        except Exception:  # noqa: BLE001
            linked = False
    if not linked:
        print("[motor] aviso: Job Object indisponível neste terminal; o motor ainda encerra com a janela.")

    try:
        import httpx

        print(f"[motor] aguardando http://127.0.0.1:{engine_port}/health ", end="", flush=True)
        t0 = time.time()
        with httpx.Client(timeout=2.0) as client:
            while True:
                if proc.poll() is not None:
                    print(f"\n[erro] llama-server encerrou com código {proc.returncode}; veja {engine_log}")
                    return 1
                try:
                    if client.get(f"http://127.0.0.1:{engine_port}/health").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if time.time() - t0 > 900:
                    print("\n[erro] motor não ficou pronto em 15 min")
                    return 1
                print(".", end="", flush=True)
                time.sleep(2)
        print(f" pronto em {time.time() - t0:.0f}s")

        # variáveis do gateway: tudo do node.env (sem sobrescrever o ambiente) + valores derivados
        for key, value in cfg.items():
            os.environ.setdefault(key, value)
        os.environ["ENGINE_KIND"] = "llamacpp"
        os.environ["ENGINE_URL"] = f"http://127.0.0.1:{engine_port}/v1"
        os.environ["ENGINE_MODEL"] = "dolphin"
        os.environ.setdefault("MAX_ACTIVE", str(slots))

        sys.path.insert(0, str(GATEWAY_DIR))
        import uvicorn

        print("[gateway] subindo. Endereços para cadastrar no servidor 1:")
        for ip in lan_ips():
            print(f"          http://{ip}:{gw_port}   (rede local / Tailscale, conforme a interface)")
        print(f"          chave: {api_key}")
        print("[gateway] Ctrl+C ou fechar esta janela encerra o nó e o motor.")
        uvicorn.run("app.main:create_app", factory=True, host=gw_host, port=gw_port,
                    log_level=cfg.get("LOG_LEVEL", "info").lower(), proxy_headers=cfg.get("TRUST_PROXY", "false").lower() == "true")
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        if proc.poll() is None:
            print("[motor] encerrando llama-server ...")
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    sys.exit(main())
