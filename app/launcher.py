"""Sobe o llama-server (backend CUDA) e o chat web (app/frontend.py); derruba os dois ao sair.

Uso:  start_chat.bat       (ou)  .venv\\Scripts\\python -X utf8 app\\launcher.py
Opções:
  --no-browser     não abre o navegador automaticamente
  --server-only    sobe apenas o llama-server (útil para usar a API/Web UI nativa ou para outro PC usar)
  --remoto URL     abre o chat usando o modelo de OUTRO PC (ex.: http://192.168.0.50:8790/v1); fica salvo
  --local          volta a usar o modelo deste PC
"""
from __future__ import annotations

import argparse
import ctypes
import os
import socket
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ROOT, host_of, load_config, load_engine, model_path, save_engine, server_exe,  # noqa: E402
                    server_url, split_base)

GB = 1024 ** 3
LOG_FILE = ROOT / "logs" / "llama-server.log"
_JOB_HANDLE = None  # mantém o handle vivo enquanto o launcher existir


# --------------------------------------------------------------------------- #
# Windows: garante que o llama-server morra junto com o launcher
# --------------------------------------------------------------------------- #
def _kill_on_close_job():
    """Cria um Job Object com KILL_ON_JOB_CLOSE (filho morre se o pai morrer)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes.wintypes as wt

        k32 = ctypes.windll.kernel32

        class BASIC(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wt.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wt.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wt.DWORD),
                ("SchedulingClass", wt.DWORD),
            ]

        class IOC(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class EXT(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BASIC),
                ("IoInfo", IOC),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        job = k32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = EXT()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
            return None
        return job
    except Exception:  # noqa: BLE001
        return None


def _assign_to_job(job, proc: subprocess.Popen) -> bool:
    """Vincula o processo ao Job Object; devolve False se o Windows recusar (ex.: terminal que já usa jobs)."""
    if job is None or sys.platform != "win32":
        return False
    try:
        ok = ctypes.windll.kernel32.AssignProcessToJobObject(job, int(proc._handle))  # noqa: SLF001
        return bool(ok)
    except Exception:  # noqa: BLE001
        return False


# --------------------------------------------------------------------------- #
# GPU
# --------------------------------------------------------------------------- #
def gpu_memory() -> tuple[int, int] | None:
    """Retorna (usado_MiB, total_MiB) da GPU 0 via nvidia-smi, ou None."""
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout.strip().splitlines()[0]
        used, total = (int(x.strip()) for x in out.split(","))
        return used, total
    except Exception:  # noqa: BLE001
        return None


def warn_about_vram(model_file: Path, ctx_size: int) -> None:
    mem = gpu_memory()
    if not mem:
        print("[gpu] nvidia-smi indisponível; seguindo sem checar VRAM.")
        return
    used, total = mem
    free = total - used
    model_gb = model_file.stat().st_size / GB
    # KV cache f16 do Mistral Small 24B: ~160 KiB por token (40 camadas, 8 heads KV, dim 128)
    kv_gb = ctx_size * 160 * 1024 / GB
    need_gb = model_gb + kv_gb + 1.0  # + buffers de computação
    print(f"[gpu] VRAM: {free / 1024:.1f} GB livres de {total / 1024:.1f} GB "
          f"(modelo {model_gb:.1f} GB + KV {kv_gb:.1f} GB + buffers ≈ {need_gb:.1f} GB)")
    if free / 1024 < need_gb:
        print("")
        print("  ⚠️  VRAM livre abaixo do necessário para o modelo inteiro na GPU.")
        print(f"     Outro processo está usando ~{used / 1024:.1f} GB (ex.: ComfyUI/Stable Diffusion).")
        print("     O llama-server ainda sobe: o Windows costuma paginar a VRAM ociosa do")
        print("     outro programa, mas os dois podem disputar memória e a geração pode")
        print("     ficar lenta (ou parte das camadas ir para a CPU via --fit).")
        print("     Para garantir velocidade total: libere a VRAM (no ComfyUI use")
        print("     'Unload models' ou feche-o) e rode start.bat de novo.")
        print("")


# --------------------------------------------------------------------------- #
# Porta e disco
# --------------------------------------------------------------------------- #
def port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host if host != "0.0.0.0" else "127.0.0.1", port)) == 0


def port_owner(port: int) -> str:
    """Nome e PID do processo que escuta na porta (Windows), ou '' se não souber."""
    try:
        # saída dos utilitários do Windows vem na página de código OEM (cp850 em pt-BR), não em UTF-8
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True,
                             encoding="oem", errors="replace", timeout=10).stdout
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[3].upper() == "LISTENING" and parts[1].endswith(f":{port}"):
                pid = parts[4]
                name = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True,
                                      text=True, encoding="oem", errors="replace", timeout=10).stdout.strip().split(",")[0].strip('"')
                return f"{name} (PID {pid})"
    except Exception:  # noqa: BLE001
        pass
    return ""


def find_free_port(host: str, start: int, tries: int = 30) -> int:
    for p in range(start, start + tries):
        if not port_in_use(host, p):
            return p
    raise RuntimeError(f"nenhuma porta livre entre {start} e {start + tries}")


def disk_read_speed(path: Path, sample_mb: int = 256) -> float:
    """Lê um trecho do arquivo e devolve MB/s (estimativa da velocidade do disco onde está o modelo)."""
    size = min(sample_mb * 1024 * 1024, path.stat().st_size)
    t0 = time.perf_counter()
    with open(path, "rb") as fh:
        fh.seek(path.stat().st_size // 2)  # trecho do meio, menos provável de já estar em cache
        remaining = size
        while remaining > 0:
            chunk = fh.read(min(8 * 1024 * 1024, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
    elapsed = max(time.perf_counter() - t0, 1e-3)
    return size / 1024 / 1024 / elapsed


def warn_about_disk(model: Path) -> None:
    try:
        speed = disk_read_speed(model)
    except OSError:
        return
    est_s = model.stat().st_size / 1024 / 1024 / max(speed, 1)
    if speed < 400:
        print(f"[disco] leitura a {speed:.0f} MB/s: a carga dos {model.stat().st_size / GB:.1f} GB deve levar "
              f"~{est_s / 60:.1f} min. O modelo está em disco lento (HD/USB?). Para carregar em segundos, "
              f"mova a pasta models para um SSD.")
    else:
        print(f"[disco] leitura a {speed:.0f} MB/s: carga estimada em ~{est_s:.0f} s")


def _tail(path: Path, lines: int = 3) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
    except OSError:
        return []


# --------------------------------------------------------------------------- #
# Backend
# --------------------------------------------------------------------------- #
_AJUDA: dict[str, str] = {}


def ajuda_do_servidor(exe: Path) -> str:
    """Texto de ``llama-server --help`` (guardado por executável): diz que opções esta build aceita."""
    chave = str(exe)
    if chave not in _AJUDA:
        try:
            r = subprocess.run([chave, "--help"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            _AJUDA[chave] = (r.stdout or "") + (r.stderr or "")
        except (OSError, subprocess.SubprocessError):
            _AJUDA[chave] = ""
    return _AJUDA[chave]


def sem_dumps_de_falha() -> None:
    """Sem caixa de falha nem relatório/dump do Windows para este processo e os filhos: se o llama-server travar,
    a memória dele (com as conversas, inclusive as do cofre) não vai para um arquivo .dmp."""
    if os.name == "nt":
        k32 = ctypes.WinDLL("kernel32")
        k32.SetErrorMode(k32.GetErrorMode() | 0x0001 | 0x0002 | 0x8000)


def build_server_args(cfg: dict, exe: Path, model: Path) -> list[str]:
    args = [
        str(exe),
        "-m", str(model),
        "--host", str(cfg["server_host"]),
        "--port", str(cfg["server_port"]),
        "-c", str(cfg["ctx_size"]),
        "-t", str(cfg["threads"]),
        "-fa", str(cfg.get("flash_attn", "auto")),
        "--alias", "dolphin",
        "--jinja",
    ]
    ngl = str(cfg.get("n_gpu_layers", "auto"))
    if ngl != "auto":
        args += ["-ngl", ngl]
    extra = [str(a) for a in cfg.get("extra_server_args", [])]
    if not any(a.split("=", 1)[0] in ("--cache-ram", "-cram") for a in extra) and "--cache-ram" in ajuda_do_servidor(exe):
        # Sem cache de prompts na RAM do servidor (por padrão ele guarda até 8 GB de cópias das conversas). Sem isso
        # uma conversa do cofre (só na RAM) que foi limpa do slot ainda ficaria guardada lá. Cada slot continua
        # reaproveitando a própria conversa. Para religar: "--cache-ram", "8192" em extra_server_args.
        args += ["--cache-ram", "0"]
    return args + extra


def wait_until_ready(url: str, proc: subprocess.Popen, timeout_s: int = 900) -> None:
    print(f"[server] aguardando {url}/health (carregando o modelo; o tempo depende do disco) ...")
    t0 = time.time()
    last_report = 0.0
    listening_since: float | None = None
    with httpx.Client(timeout=2.0) as client:
        while True:
            if proc.poll() is not None:
                tail = "\n".join("    | " + l for l in _tail(LOG_FILE, 6))
                raise RuntimeError(
                    f"llama-server encerrou com código {proc.returncode} antes de ficar pronto. "
                    f"Fim de {LOG_FILE}:\n{tail}\n"
                    "Causa mais comum: falta de VRAM (feche/descarregue o ComfyUI ou reduza ctx_size)."
                )
            try:
                r = client.get(f"{url}/health")
                if r.status_code == 200 and "ok" in r.text.lower():
                    print(f"[server] pronto em {time.time() - t0:.0f}s")
                    return
            except httpx.HTTPError:
                pass
            elapsed = time.time() - t0
            if listening_since is None and any("listening on" in l for l in _tail(LOG_FILE, 20)):
                listening_since = time.time()
            if listening_since is not None and time.time() - listening_since > 15:
                raise RuntimeError(
                    f"o llama-server diz que está escutando, mas {url}/health não responde como esperado. "
                    f"Outro programa está na mesma porta ({port_owner(int(url.rsplit(':', 1)[1])) or 'desconhecido'})? "
                    "Mude server_port no config.json."
                )
            if elapsed - last_report >= 10:
                last_report = elapsed
                tail = _tail(LOG_FILE, 1)
                stage = tail[0][-70:] if tail else ""
                print(f"[server] {elapsed:>4.0f}s ... {stage}", flush=True)
            if elapsed > timeout_s:
                raise TimeoutError("llama-server não ficou pronto a tempo.")
            time.sleep(2)


def _friendly_error(raw: str) -> str:
    """Traduz a falha do llama-server para uma frase simples (os detalhes ficam no log)."""
    low = raw.lower()
    tail = " ".join(_tail(LOG_FILE, 15)).lower()
    if "out of memory" in tail or "cudamalloc" in tail or "failed to allocate" in tail:
        why = "Faltou memória na placa de vídeo para esse modelo. Escolha um arquivo menor ou feche outros programas que usam a GPU."
    elif "unknown model architecture" in tail or "unknown architecture" in tail:
        why = "Esse tipo de modelo é novo demais para a versão do llama.cpp instalada. Atualize o llama.cpp (apague a pasta llama.cpp e rode o instalar.bat) ou escolha outro modelo."
    elif "gguf" in tail and ("invalid" in tail or "failed to" in tail or "magic" in tail):
        why = "O arquivo não abriu: pode estar incompleto (download interrompido), corrompido ou não ser um modelo .gguf válido."
    elif "tempo" in low or "timeout" in low:
        why = "O modelo demorou demais para carregar."
    else:
        why = "O llama-server não conseguiu abrir esse modelo."
    return f"{why} Detalhes técnicos em logs/llama-server.log."


class ServerManager:
    """Dono do processo llama-server. Permite trocar o modelo sem fechar o chat."""

    def __init__(self, cfg: dict, exe: Path, job) -> None:
        self.cfg, self.exe, self.job = cfg, exe, job
        self.proc: subprocess.Popen | None = None
        self.log_fh = None
        self.model: Path | None = None
        self._lock = threading.Lock()
        self.status = {"state": "idle", "model": "", "msg": "", "since": 0.0}

    @property
    def url(self) -> str:
        return server_url(self.cfg)

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, model: Path) -> None:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        args = build_server_args(self.cfg, self.exe, model)
        print("[server] " + " ".join(args[1:]))
        print(f"[server] log: {LOG_FILE}")
        # O servidor roda PRESO A ESTA JANELA (sem console próprio): fechar a janela do start.bat
        # encerra os dois, garantido pelo Windows. O stderr dele (logs e erros de CUDA) vai para o log.
        self.log_fh = open(LOG_FILE, "w", encoding="utf-8", errors="replace")  # noqa: SIM115
        sem_dumps_de_falha()                          # herdado pelo llama-server
        self.proc = subprocess.Popen(args, cwd=str(self.exe.parent), stdout=subprocess.DEVNULL, stderr=self.log_fh)
        self.model = model
        if not _assign_to_job(self.job, self.proc):
            print("[server] aviso: Job Object indisponível neste terminal; o servidor ainda encerra com a janela.")
        wait_until_ready(self.url, self.proc)

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            print("[server] encerrando llama-server ...")
            self.proc.terminate()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)
        if self.log_fh:
            self.log_fh.close()
            self.log_fh = None

    @staticmethod
    def _wait_vram_release(before: tuple[int, int] | None, timeout: float = 15.0) -> int | None:
        """Depois de fechar o servidor, espera o driver devolver a VRAM. Retorna quantos MiB foram liberados."""
        if not before:
            return None
        t_end, last = time.time() + timeout, before[0]
        while time.time() < t_end:
            now = gpu_memory()
            if not now:
                return None
            if before[0] - now[0] > 256 and abs(now[0] - last) < 64:   # caiu e estabilizou
                return before[0] - now[0]
            last = now[0]
            time.sleep(0.5)
        now = gpu_memory()
        return max(0, before[0] - now[0]) if now else None

    def unload(self) -> None:
        """Botão "Parar o modelo": fecha o llama-server e espera a VRAM e a RAM voltarem; guarda quanto liberou."""
        if not self._lock.acquire(blocking=False):
            return
        try:
            import sysmon  # noqa: WPS433  (mesma pasta; leitura de RAM sem dependências novas)
            name = self.model.name if self.model else ""
            t0 = time.time()
            self.status = {"state": "stopping", "model": name, "msg": "", "since": t0}
            print(f"[modelo] parando {name} (limpando VRAM e RAM)")
            before_v, before_r = gpu_memory(), (sysmon._ram() or {}).get("used")
            self.stop()
            freed_v = self._wait_vram_release(before_v)
            time.sleep(0.5)
            after_r = (sysmon._ram() or {}).get("used")
            freed_r = round(before_r - after_r) if before_r and after_r and before_r > after_r else 0
            self.status = {"state": "stopped", "model": name, "msg": "", "since": t0, "freed_mib": freed_v,
                           "freed_ram_mib": freed_r, "stop_s": round(time.time() - t0, 1)}
            print(f"[modelo] parado: VRAM liberada {freed_v or 0} MiB, RAM {freed_r} MiB")
        except Exception as exc:  # noqa: BLE001
            self.status = {"state": "error", "model": "", "msg": f"Não deu para parar o modelo: {exc}", "since": time.time()}
        finally:
            self._lock.release()

    def switch(self, model: Path) -> bool:
        """Para o modelo atual e sobe outro (bloqueia até ficar pronto). Se falhar, volta ao anterior."""
        if not self._lock.acquire(blocking=False):
            return False
        old = self.model
        try:
            t0 = time.time()
            self.status = {"state": "loading", "phase": "free", "model": model.name, "msg": "", "since": t0}
            print(f"[modelo] trocando para {model.name}")
            before = gpu_memory()
            self.stop()
            freed = self._wait_vram_release(before)
            self.status = {"state": "loading", "phase": "load", "model": model.name, "msg": "",
                           "since": t0, "freed_mib": freed}
            try:
                self.start(model)
                self.status = {"state": "ok", "model": model.name, "msg": "", "since": t0, "freed_mib": freed,
                               "load_s": round(time.time() - t0)}
                return True
            except Exception as exc:  # noqa: BLE001
                self.stop()
                print(f"[modelo] falhou: {exc}")
                msg = _friendly_error(str(exc))
                if old and old != model:
                    self.status = {"state": "loading", "model": old.name,
                                   "msg": f"Não deu para carregar {model.name}. Voltando para {old.name}…", "since": time.time()}
                    try:
                        self.start(old)
                        msg += f" O modelo anterior ({old.name}) voltou a funcionar."
                    except Exception as exc2:  # noqa: BLE001
                        self.stop()
                        print(f"[modelo] o anterior também falhou: {exc2}")
                        msg += " E o modelo anterior também não voltou: feche e abra o start_chat.bat."
                self.status = {"state": "error", "model": model.name, "msg": msg, "since": time.time()}
                return False
        finally:
            self._lock.release()


def _run_chat_only(cfg: dict, exe: Path, opts, engine: dict | None) -> int:
    """Abre só o chat, sem carregar modelo neste PC: usa o do outro PC (ou espera ser configurado).
    O ServerManager fica pronto (parado) para o botão "Este PC" do chat, se o modelo existir aqui."""
    if port_in_use(str(cfg["frontend_host"]), int(cfg["frontend_port"])):
        new_fp = find_free_port(str(cfg["frontend_host"]), int(cfg["frontend_port"]) + 1)
        print(f"[porta] {cfg['frontend_port']} (chat) está em uso: usando {new_fp} nesta execução")
        cfg["frontend_port"] = new_fp
    if port_in_use(str(cfg["server_host"]), int(cfg["server_port"])):   # para o caso de voltar para "Este PC"
        cfg["server_port"] = find_free_port(str(cfg["server_host"]), int(cfg["server_port"]) + 1)
    if engine:
        print("=" * 70)
        print(f' Dolphin chat — usando o modelo do PC "{engine["name"]}" (nada é carregado na placa deste PC)')
        print(f" servidor: {split_base(engine['url'])[1]}")
        n = len(load_engine()["pcs"])
        if n > 1:
            print(f" {n} PCs salvos: cada conversa escolhe o seu (botão do modo → aba Modelo).")
        print(" Para voltar a usar este PC: Configurações → LLM → Este PC (ou start_chat.bat --local)")
        print("=" * 70)

    global _JOB_HANDLE
    _JOB_HANDLE = _kill_on_close_job()
    mgr = ServerManager(cfg, exe, _JOB_HANDLE) if exe.exists() else None
    try:
        if opts.no_browser:
            cfg["open_browser"] = False
        os.environ["LLAMA_SERVER_URL"] = server_url(cfg)
        import frontend  # noqa: WPS433
        frontend.MANAGER = mgr
        if engine:
            info = frontend.PC_INFO.get(engine["id"], {})
            if info.get("ok"):
                print(f"[motor] conectado: {info.get('model')} ({info.get('ms')} ms)")
            else:
                print(f'[motor] o PC "{engine["name"]}" não respondeu agora; o chat abre e tenta de novo a cada 10 s.')
        frontend.launch(cfg)
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        if mgr is not None:
            mgr.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="Dolphin Mistral 24B local")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--server-only", action="store_true")
    parser.add_argument("--remoto", metavar="URL", help="usar o modelo de outro PC (ex.: http://192.168.0.50:8790/v1)")
    parser.add_argument("--local", action="store_true", help="voltar a usar o modelo deste PC")
    opts = parser.parse_args()
    try:
        sys.stdout.reconfigure(line_buffering=True)   # mensagens aparecem na hora mesmo com saída redirecionada
    except Exception:  # noqa: BLE001
        pass

    cfg = load_config()
    exe = server_exe(cfg)
    model = model_path(cfg)
    url = server_url(cfg)
    engine = load_engine()
    if opts.remoto:                                   # start_chat.bat --remoto http://IP:8790/v1
        root = split_base(opts.remoto)[0]
        pc = next((p for p in engine["pcs"] if split_base(p["url"])[0] == root), None)
        if pc is None:                                # PC novo: nome = IP; a chave se coloca pela tela
            pc = {"id": "pc" + uuid.uuid4().hex[:8], "name": host_of(opts.remoto), "url": opts.remoto, "key": ""}
            engine["pcs"].append(pc)
        engine["default"] = pc["id"]
        save_engine(engine)
    if opts.local:                                    # start_chat.bat --local
        engine["default"] = "local"
        save_engine(engine)
    default_pc = next((p for p in engine["pcs"] if p["id"] == engine["default"]), None)
    remote = default_pc is not None and not opts.server_only
    has_local = exe.exists() and model.exists()

    if not has_local and not remote:
        if opts.server_only:
            print(f"[erro] {exe if not exe.exists() else model} não encontrado. Execute o instalar.bat.")
            return 1
        print("=" * 70)
        print(" Este PC não tem o modelo instalado (llama.cpp ou o arquivo .gguf não foram encontrados).")
        print(" O chat vai abrir mesmo assim: em Configurações → LLM → Adicionar PC, conecte no PC que roda")
        print(" o modelo (ex.: http://192.168.0.50:8790/v1 e a chave da aba Acesso do painel de lá).")
        print(" Para rodar o modelo AQUI, execute o instalar.bat (sem --so-chat).")
        print("=" * 70)

    if remote or not has_local:
        return _run_chat_only(cfg, exe, opts, default_pc if remote else None)

    # porta do servidor ocupada por outro programa (ex.: servidor de desenvolvimento web)? usa a próxima livre
    host = str(cfg["server_host"])
    if port_in_use(host, int(cfg["server_port"])):
        owner = port_owner(int(cfg["server_port"])) or "outro programa"
        new_port = find_free_port(host, int(cfg["server_port"]) + 1)
        print(f"[porta] {cfg['server_port']} está em uso por {owner}: usando {new_port} nesta execução "
              f"(para fixar, mude server_port no config.json)")
        cfg["server_port"] = new_port
        url = server_url(cfg)
    if port_in_use(str(cfg["frontend_host"]), int(cfg["frontend_port"])):
        owner = port_owner(int(cfg["frontend_port"])) or "outro programa"
        new_fp = find_free_port(str(cfg["frontend_host"]), int(cfg["frontend_port"]) + 1)
        print(f"[porta] {cfg['frontend_port']} (chat) está em uso por {owner}: usando {new_fp} nesta execução")
        cfg["frontend_port"] = new_fp

    print("=" * 70)
    print(" Dolphin Mistral 24B Venice Edition — CHAT LOCAL (navegador)")
    print(f" modelo : {model.name}")
    print(f" backend: {exe.name} @ {url}  (ctx={cfg['ctx_size']})")
    if (ROOT / "firebase-worker" / "start_worker.bat").exists():
        print(" nota   : este programa é só o chat. Para a API (outros programas, internet) use")
        print("          firebase-worker\\start_worker.bat (ou aponte o worker para este servidor com")
        print(f"          START_ENGINE=false e ENGINE_URL={url}/v1 no worker.env).")
    print("=" * 70)
    warn_about_vram(model, int(cfg["ctx_size"]))
    warn_about_disk(model)

    global _JOB_HANDLE
    _JOB_HANDLE = _kill_on_close_job()

    mgr = ServerManager(cfg, exe, _JOB_HANDLE)
    try:
        mgr.start(model)
        if opts.server_only:
            print(f"[server] rodando. API OpenAI-compatível: {url}/v1  ·  Web UI nativa: {url}")
            print("[server] Ctrl+C para encerrar.")
            while mgr.proc is not None and mgr.proc.poll() is None:
                time.sleep(1)
            return mgr.proc.returncode or 0

        if opts.no_browser:
            cfg["open_browser"] = False
        os.environ["LLAMA_SERVER_URL"] = url   # o frontend usa a porta efetiva (pode ter mudado)
        import frontend  # noqa: WPS433  (importa só depois do servidor estar pronto)
        frontend.MANAGER = mgr                 # permite trocar o modelo pelo painel de configurações

        print(f"[ui] abrindo frontend em http://{cfg['frontend_host']}:{cfg['frontend_port']}")
        frontend.launch(cfg)
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"[erro] {exc}")
        return 1
    finally:
        mgr.stop()


if __name__ == "__main__":
    sys.exit(main())
