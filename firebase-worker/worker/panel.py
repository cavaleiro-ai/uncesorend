"""Painel local de configuração e controle do worker (http://127.0.0.1:8765).

    python -m worker.panel        (é o que o start_worker.bat abre)

Só biblioteca padrão: servidor HTTP com API JSON + uma página HTML. Funções:
- ver estado (GPU, motor, worker, modelo, configuração efetiva), log ao vivo
- trocar o modelo padrão / iniciar o worker com o modelo escolhido, parar o worker
- limpar VRAM/RAM (encerra worker, motor e llama-server órfãos; opcionalmente descarrega o ComfyUI)
- editar e salvar todas as configurações do worker.env
- aba Acesso: endereço público/rede local, chave, modelo e passo a passo para Cursor, Cline, Continue e SDKs;
  liga o túnel (TUNNEL_COMMAND) junto com o painel
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import socket
import ssl
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx

from .config import ENV_FILE, PROJECT_DIR, WORKER_DIR, Settings, load_env_file
from .engine_boot import _kill_on_close_job
from .envfile import PRESETS, SCHEMA, SCHEMA_KEYS, read_env, write_env
from .identity import load_or_create_worker_id
from .model_menu import gpu_free_gib, list_models, vram_needed_gib

log = logging.getLogger("worker.panel")
STATIC = Path(__file__).resolve().parent / "panel_static"
LOG_DIR = WORKER_DIR / "logs"
GB = 1024 ** 3


# --------------------------------------------------------------------------- utilidades
def gpu_info() -> dict:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True,
                             encoding="oem", errors="replace", timeout=10, check=True).stdout.strip().splitlines()[0]
        name, used, total, util = [x.strip() for x in out.split(",")]
        return {"name": name, "used_mb": int(used), "total_mb": int(total), "free_mb": int(total) - int(used), "util": int(util)}
    except Exception:  # noqa: BLE001
        return {"name": "GPU não detectada", "used_mb": 0, "total_mb": 0, "free_mb": 0, "util": 0}


def list_processes(patterns: tuple[str, ...], full: bool = False) -> list[dict]:
    """Processos cuja linha de comando contém um dos padrões (Windows/WMI). full=True inclui a linha inteira em "full"."""
    try:
        script = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -ne $null } | "
                  "Select-Object ProcessId,ParentProcessId,Name,CommandLine,WorkingSetSize | ConvertTo-Json -Compress")
        out = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=30).stdout
        data = json.loads(out) if out.strip() else []
        if isinstance(data, dict):
            data = [data]
        found = []
        for p in data:
            cmd = p.get("CommandLine") or ""
            if any(pat.lower() in cmd.lower() for pat in patterns):
                found.append({"pid": p["ProcessId"], "ppid": p.get("ParentProcessId"), "name": p["Name"], "cmd": cmd[:160],
                              "ram_mb": int((p.get("WorkingSetSize") or 0) / 1024 / 1024)})
                if full:
                    found[-1]["full"] = cmd
        return found
    except Exception:  # noqa: BLE001
        return []


def kill_pid(pid: int) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, timeout=20)


def ancestors() -> set[int]:
    """Este processo e todos os pais dele (não podem ser encerrados pela limpeza de sobras)."""
    chain = {os.getpid()}
    try:
        script = "Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId | ConvertTo-Json -Compress"
        out = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=30).stdout
        parent = {int(x["ProcessId"]): int(x["ParentProcessId"] or 0) for x in json.loads(out)}
        pid = os.getpid()
        while parent.get(pid) and parent[pid] not in chain:
            pid = parent[pid]
            chain.add(pid)
    except Exception:  # noqa: BLE001
        pass
    return chain | {os.getppid()}


def own_dirs() -> list[str]:
    """Pastas dos motores deste projeto: a pasta principal (motor do chat e do servidor) e LLAMACPP_DIR, se apontar
    para fora dela. Em minúsculas, com barra invertida no fim, para comparar com linhas de comando."""
    dirs = [PROJECT_DIR]
    extra = str(load_env_file(ENV_FILE).get("LLAMACPP_DIR") or "").strip()
    if extra:
        dirs.append(Path(extra) if Path(extra).is_absolute() else WORKER_DIR / extra)
    return [str(d).lower().replace("/", "\\").rstrip("\\") + "\\" for d in dirs]


def kill_orphans(keep: set[int] | None = None) -> list[str]:
    """Encerra painéis antigos, workers (python -m worker.main) e llama-server que não são deste painel: sobras de
    outra sessão ou do modo console, que prenderiam a porta da API e a VRAM. Só llama-server das pastas deste projeto
    (o do chat inclusive: os dois não cabem juntos na placa); o de outro programa fica."""
    keep = (keep or set()) | ancestors()   # inclui o lançador do .venv e o cmd/start.bat que abriu este painel
    own = own_dirs()
    done = []
    for p in list_processes(("-m worker.panel", "-m worker.main", "llama-server"), full=True):
        if p["pid"] in keep or not p["name"].lower().startswith(("python", "llama-server")):
            continue
        linha = str(p.get("full") or p["cmd"]).lower().replace("/", "\\")
        if p["name"].lower().startswith("llama-server") and not any(d in linha for d in own):
            continue
        kill_pid(p["pid"])
        kind = "llama-server" if "llama-server" in p["cmd"] else ("painel" if "worker.panel" in p["cmd"] else "worker")
        done.append(f"{kind} PID {p['pid']} encerrado")
    return done


def tail(path: Path, lines: int) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(text[-lines:])
    except OSError:
        return ""


def free_port(start: int, tries: int = 30) -> int:
    for p in range(start, start + tries):
        with socket.socket() as s:
            s.settimeout(0.3)
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise RuntimeError("nenhuma porta livre para o painel")


# --------------------------------------------------------------------------- controle do worker
class WorkerController:
    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.started_at: float | None = None
        self.model: str | None = None
        self._job = _kill_on_close_job()
        self._console_fh = None
        self.worker_cmd: list[str] | None = None   # sobrescrito nos testes

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, model: str | None) -> dict:
        if self.running():
            return {"ok": False, "error": "o worker já está em execução"}
        LOG_DIR.mkdir(exist_ok=True)
        self._console_fh = open(LOG_DIR / "worker-console.log", "a", encoding="utf-8", errors="replace")  # noqa: SIM115
        cmd = list(self.worker_cmd) if self.worker_cmd else [sys.executable, "-X", "utf8", "-m", "worker.main", "--no-menu"]
        if model and not self.worker_cmd:
            cmd += ["--model", model]
        self._console_fh.write(f"\n===== {datetime.now():%Y-%m-%d %H:%M:%S} iniciando: {' '.join(cmd)}\n")
        self._console_fh.flush()
        self.proc = subprocess.Popen(cmd, cwd=str(WORKER_DIR), stdout=self._console_fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        if self._job is not None:
            try:
                ctypes.windll.kernel32.AssignProcessToJobObject(self._job, int(self.proc._handle))  # noqa: SLF001
            except Exception:  # noqa: BLE001
                pass
        self.started_at = time.time()
        self.model = model
        log.info("worker iniciado (pid %s) modelo=%s", self.proc.pid, model)
        return {"ok": True, "pid": self.proc.pid}

    def stop(self) -> dict:
        if not self.running():
            self.proc = None
            return {"ok": True, "info": "worker não estava em execução"}
        pid = self.proc.pid
        # CTRL_BREAK não chega sem console próprio: encerra a árvore (worker + motor)
        kill_pid(pid)
        try:
            self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.proc = None
        if self._console_fh:
            self._console_fh.close()
            self._console_fh = None
        log.info("worker encerrado (pid %s)", pid)
        return {"ok": True, "pid": pid}

    def status(self) -> dict:
        return {"running": self.running(), "pid": self.proc.pid if self.running() else None,
                "since": self.started_at if self.running() else None, "model": self.model if self.running() else None}


# --------------------------------------------------------------------------- túnel público (ngrok, cloudflared...)
def lan_ip() -> str | None:
    """IP deste PC na rede local (não envia pacotes: só escolhe a interface de saída)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return None


def ngrok_tunnels() -> list[str]:
    """URLs públicas abertas pelo agente ngrok deste PC (API local dele na porta 4040)."""
    try:
        r = httpx.get("http://127.0.0.1:4040/api/tunnels", timeout=1.0)
        return [x.get("public_url", "") for x in r.json().get("tunnels", []) if x.get("public_url")]
    except Exception:  # noqa: BLE001
        return []


class TunnelController:
    """Inicia o TUNNEL_COMMAND junto com o painel (no mesmo job: fechar o painel fecha o túnel)."""

    def __init__(self, job=None):
        self.proc: subprocess.Popen | None = None
        self._job = job
        self._fh = None

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    @staticmethod
    def _exe(command: str) -> str:
        cmd = command.strip()
        first = cmd[1:].split('"', 1)[0] if cmd.startswith('"') else cmd.split(" ", 1)[0]
        return Path(first).name

    def start(self, command: str) -> dict:
        if not command:
            return {"ok": False, "error": "TUNNEL_COMMAND vazio: configure na aba Configuração → Painel"}
        if self.running():
            return {"ok": True, "info": "o túnel já está rodando", "pid": self.proc.pid}
        exe = self._exe(command)
        others = [x for x in list_processes((exe,)) if "powershell" not in x["name"].lower()] if exe else []
        if others:
            return {"ok": True, "info": f"{exe} já está rodando fora do painel (PID {others[0]['pid']})", "external": True}
        LOG_DIR.mkdir(exist_ok=True)
        self._fh = open(LOG_DIR / "tunnel.log", "a", encoding="utf-8", errors="replace")  # noqa: SIM115
        self._fh.write(f"\n===== {datetime.now():%Y-%m-%d %H:%M:%S} iniciando: {command}\n")
        self._fh.flush()
        self.proc = subprocess.Popen(command, cwd=str(WORKER_DIR), stdout=self._fh, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if self._job is not None:
            try:
                ctypes.windll.kernel32.AssignProcessToJobObject(self._job, int(self.proc._handle))  # noqa: SLF001
            except Exception:  # noqa: BLE001
                pass
        log.info("túnel iniciado (pid %s): %s", self.proc.pid, command)
        return {"ok": True, "pid": self.proc.pid}

    def stop(self) -> dict:
        if not self.running():
            self.proc = None
            return {"ok": True, "info": "o túnel do painel não estava rodando"}
        pid = self.proc.pid
        kill_pid(pid)
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.proc = None
        if self._fh:
            self._fh.close()
            self._fh = None
        log.info("túnel encerrado (pid %s)", pid)
        return {"ok": True, "pid": pid}


# --------------------------------------------------------------------------- API
class Panel:
    def __init__(self, env_file: Path = ENV_FILE):
        self.env_file = env_file
        self.ctl = WorkerController()
        self.tunnel = TunnelController(self.ctl._job)  # noqa: SLF001

    # ---- leitura
    def settings(self) -> Settings:
        return Settings.load(self.env_file)

    def models(self) -> dict:
        s = self.settings()
        free = gpu_free_gib()
        default = s.resolved_model_path
        items = []
        for m in list_models(s.models_dirs):
            need = vram_needed_gib(m, s)
            items.append({"name": m.name, "path": str(m), "dir": str(m.parent), "size_gib": round(m.stat().st_size / GB, 2),
                          "vram_need_gib": round(need, 1), "fits": (free is None) or need <= free, "is_default": m == default})
        return {"models": items, "gpu_free_gib": None if free is None else round(free, 1), "default": default.name}

    def engine_status(self, s: Settings) -> dict:
        url = s.engine_url
        info = {"url": url, "reachable": False, "props": None}
        try:
            with httpx.Client(timeout=2.0) as c:
                r = c.get(url.rsplit("/v1", 1)[0] + "/health")
                info["reachable"] = r.status_code == 200
                if info["reachable"]:
                    p = c.get(url.rsplit("/v1", 1)[0] + "/props")
                    if p.status_code == 200:
                        d = p.json()
                        gen = d.get("default_generation_settings") or {}
                        info["props"] = {"model": Path(str(d.get("model_path") or "")).name or None,
                                         "n_ctx_slot": gen.get("n_ctx"), "total_slots": d.get("total_slots")}
        except Exception:  # noqa: BLE001
            pass
        return info

    def api_status(self, s: Settings) -> dict:
        """Modo api: a API direta do worker está respondendo?"""
        host = "127.0.0.1" if s.api_host in ("0.0.0.0", "") else s.api_host
        info = {"enabled": s.backend == "api", "url": f"http://{host}:{s.api_port}", "port": s.api_port,
                "host": s.api_host, "reachable": False, "capacity": None, "processed": None}
        if s.backend != "api":
            return info
        try:
            with httpx.Client(timeout=2.0) as c:
                r = c.get(f"{info['url']}/healthz")
                info["reachable"] = r.status_code == 200
                if info["reachable"] and s.api_key:
                    h = c.get(f"{info['url']}/v1/health", headers={"Authorization": f"Bearer {s.api_key}"})
                    if h.status_code == 200:
                        d = h.json()
                        info["capacity"], info["processed"] = d.get("capacity"), d.get("processed")
        except Exception:  # noqa: BLE001
            pass
        return info

    def status(self) -> dict:
        s = self.settings()
        return {
            "time": datetime.now().strftime("%H:%M:%S"),
            "worker_id": load_or_create_worker_id(s.worker_id_file),
            "worker": self.ctl.status(),
            "engine": self.engine_status(s),
            "api": self.api_status(s),
            "gpu": gpu_info(),
            "llama_procs": [p for p in list_processes(("llama-server",))],
            "effective": {
                "model": s.resolved_model_path.name, "model_path": str(s.resolved_model_path),
                "models_dirs": [str(d) for d in s.models_dirs], "backend": s.backend, "collection": s.collection,
                "engine_url": s.engine_url, "start_engine": s.start_engine, "slots": s.llamacpp_parallel,
                "concurrency": s.worker_concurrency, "ctx_total": s.llamacpp_ctx_total, "kv_type": s.llamacpp_kv_type,
                "temperature": s.temperature, "top_p": s.top_p, "max_tokens": s.max_tokens,
                "repeat_penalty": getattr(s, "repeat_penalty", None), "frequency_penalty": getattr(s, "frequency_penalty", None),
                "presence_penalty": getattr(s, "presence_penalty", None), "system_prompt": s.system_prompt,
                "status_flow": f"{s.status_pending} → {s.status_processing} → {s.status_done} / {s.status_error}",
                "api_url": f"http://{'127.0.0.1' if s.api_host in ('0.0.0.0', '') else s.api_host}:{s.api_port}",
                "api_host": s.api_host, "api_port": s.api_port, "api_max_queue": s.api_max_queue,
                "memory_dir": str(Path(s.local_data_dir) / "storage"),
                "agent_enabled": s.agent_enabled, "agent_tools": s.agent_tools, "agent_workspace": s.agent_workspace,
                "agent_max_steps": s.agent_max_steps,
            },
            "access": self.access_summary(s),
            "log": tail(LOG_DIR / "worker.log", 60),
            "console": tail(LOG_DIR / "worker-console.log", 25),
            "engine_log": tail(LOG_DIR / "llama-server.log", 8),
        }

    def config(self) -> dict:
        file_values = read_env(self.env_file)
        s = self.settings()
        defaults = {
            "GGUF_FILE": s.gguf_file, "MODELS_DIR": s.models_dir, "LLAMACPP_DIR": s.llamacpp_dir,
            "LLAMACPP_PARALLEL": s.llamacpp_parallel, "WORKER_CONCURRENCY": 0, "LLAMACPP_CTX_TOTAL": s.llamacpp_ctx_total,
            "LLAMACPP_KV_TYPE": s.llamacpp_kv_type, "LLAMACPP_THREADS": s.llamacpp_threads, "LLAMACPP_EXTRA_ARGS": s.llamacpp_extra_args,
            "GPU_OVERFLOW": getattr(s, "gpu_overflow", "cpu"),
            "ENGINE_PORT": s.engine_port, "START_ENGINE": str(s.start_engine).lower(), "ENGINE_URL": s.engine_url,
            "ENGINE_API_KEY": s.engine_api_key, "ENGINE_MODEL": s.engine_model, "ENGINE_TIMEOUT_S": s.engine_timeout_s,
            "TEMPERATURE": s.temperature, "TOP_P": s.top_p, "MAX_TOKENS": s.max_tokens,
            "REPEAT_PENALTY": getattr(s, "repeat_penalty", 1.2), "FREQUENCY_PENALTY": getattr(s, "frequency_penalty", 0.5),
            "PRESENCE_PENALTY": getattr(s, "presence_penalty", 0.3), "SYSTEM_PROMPT": s.system_prompt,
            "RAG_PREFIX": s.rag_prefix, "RECENT_TURNS": s.recent_turns, "RETRIEVE_TOP_K": s.retrieve_top_k,
            "SUMMARY_TRIGGER_TURNS": s.summary_trigger_turns, "MAX_CONTEXT_CHARS": s.max_context_chars, "MAX_TURNS_STORED": s.max_turns_stored,
            "BACKEND": s.backend, "FIREBASE_CREDENTIALS": s.firebase_credentials, "FIREBASE_STORAGE_BUCKET": s.firebase_storage_bucket,
            "FIREBASE_PROJECT_ID": s.firebase_project_id, "COLLECTION": s.collection, "LOCKS_COLLECTION": s.locks_collection,
            "STATUS_PENDING": s.status_pending, "STATUS_PROCESSING": s.status_processing, "STATUS_DONE": s.status_done,
            "STATUS_ERROR": s.status_error, "POLL_INTERVAL_S": s.poll_interval_s, "POLL_INTERVAL_MAX_S": s.poll_interval_max_s,
            "CLAIM_BATCH": s.claim_batch, "STALE_MINUTES": s.stale_minutes, "MAX_ATTEMPTS": s.max_attempts,
            "AUTO_START_WORKER": "false", "PANEL_PORT": 8765, "MODEL_MENU": str(s.model_menu).lower(), "LOG_LEVEL": s.log_level,
            "API_HOST": s.api_host, "API_PORT": s.api_port, "API_KEY": s.api_key, "API_ALLOWED_IPS": s.api_allowed_ips,
            "API_MAX_QUEUE": s.api_max_queue, "API_QUEUE_TIMEOUT_S": s.api_queue_timeout_s, "LOCAL_DATA_DIR": s.local_data_dir,
            "API_TLS": str(s.api_tls).lower(), "API_LAN_REQUIRE_TLS": str(s.api_lan_require_tls).lower(),
            "AGENT_ENABLED": str(s.agent_enabled).lower(), "AGENT_TOOLS": s.agent_tools, "AGENT_WORKSPACE": s.agent_workspace,
            "AGENT_ALLOW_ANY_PATH": str(s.agent_allow_any_path).lower(), "AGENT_MAX_STEPS": s.agent_max_steps,
            "AGENT_VERIFY": str(s.agent_verify).lower(), "AGENT_TEMPERATURE": s.agent_temperature, "AGENT_MAX_TOKENS": s.agent_max_tokens,
            "AGENT_TOOL_TIMEOUT_S": s.agent_tool_timeout_s, "AGENT_TOOL_OUTPUT_CHARS": s.agent_tool_output_chars,
            "AGENT_CONTEXT_CHARS": s.agent_context_chars, "AGENT_HTTP_ALLOWED_HOSTS": s.agent_http_allowed_hosts,
            "AGENT_EXTRA_PROMPT": s.agent_extra_prompt, "AGENT_RUN_TTL_S": s.agent_run_ttl_s,
            "AGENT_BLOCKED_COMMANDS": s.agent_blocked_commands,
            "PUBLIC_URL": s.public_url, "TUNNEL_COMMAND": s.tunnel_command,
        }
        values = {k: str(file_values.get(k, defaults.get(k, ""))) for k in SCHEMA_KEYS}
        return {"values": values, "in_file": sorted(file_values.keys()), "schema": SCHEMA, "presets": PRESETS,
                "defaults": {k: str(v) for k, v in defaults.items()}, "env_file": str(self.env_file)}


    # ---- acesso de qualquer lugar (aba 🌐 Acesso)
    def access_summary(self, s: Settings) -> dict:
        urls = ngrok_tunnels()
        pub = s.public_url
        return {"public_url": pub, "tunnel_configured": bool(s.tunnel_command), "tunnel_own": self.tunnel.running(),
                "tunnel_online": bool(pub) and any(u.rstrip("/") == pub for u in urls) or (not pub and bool(urls)),
                "ngrok_urls": urls}

    def access(self) -> dict:
        s = self.settings()
        ip = lan_ip()
        model = s.openai_model_name or s.engine_model
        impressao = None
        if s.api_tls:                  # o worker cria o certificado ao subir; antes disso não há impressão digital
            from . import tls
            impressao = tls.impressao_do_arquivo(tls.pasta_tls(s.local_data_dir) / tls.CERTIFICADO)
        return {**self.access_summary(s), "model": model, "api_key": s.api_key, "api_port": s.api_port,
                "public_base": f"{s.public_url}/v1" if s.public_url else "",
                "lan_base": f"http://{ip}:{s.api_port}/v1" if ip else "", "local_base": f"http://127.0.0.1:{s.api_port}/v1",
                "lan_tls_base": f"https://{ip}:{s.api_port}/v1" if ip and impressao else "",
                "tls_fingerprint": impressao or "", "tls_enabled": s.api_tls, "lan_require_tls": s.api_lan_require_tls,
                "openai_enabled": s.openai_enabled, "public_agent": s.api_public_agent, "tunnel_command": s.tunnel_command,
                "context_per_request": s.llamacpp_ctx_total // max(1, s.llamacpp_parallel),
                "max_tokens": s.openai_max_tokens}

    def test_access(self, which: str) -> dict:
        """Um único pedido real a /v1/models pelo endereço escolhido (public | lan | lan_tls | local).
        lan_tls confere o certificado deste worker (o mesmo que o chat de outro PC fixa)."""
        a = self.access()
        base = {"public": a["public_base"], "lan": a["lan_base"], "lan_tls": a["lan_tls_base"],
                "local": a["local_base"]}.get(which) or ""
        if not base:
            return {"ok": False, "error": "endereço não configurado"}
        verify: bool | ssl.SSLContext = True
        if which == "lan_tls":
            from . import tls
            verify = ssl.create_default_context(cafile=str(tls.pasta_tls(self.settings().local_data_dir) / tls.CERTIFICADO))
            verify.check_hostname = False      # o IP pode mudar (DHCP); quem garante é o certificado fixado
        t0 = time.perf_counter()          # time.time() no Windows (Python < 3.13) só anda de ~16 em ~16 ms
        try:
            r = httpx.get(f"{base}/models", timeout=15, verify=verify,
                          headers={"Authorization": f"Bearer {a['api_key']}", "ngrok-skip-browser-warning": "1"})
            ms = round((time.perf_counter() - t0) * 1000)
            if r.status_code == 200:
                ids = [m.get("id") for m in r.json().get("data", [])]
                return {"ok": True, "base": base, "ms": ms, "models": ids}
            return {"ok": False, "base": base, "ms": ms, "error": f"HTTP {r.status_code}: {r.text[:200]}"}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "base": base, "error": f"{type(exc).__name__}: {exc}"}

    def start_tunnel(self) -> dict:
        return self.tunnel.start(self.settings().tunnel_command)

    # ---- escrita / ações
    def save_config(self, values: dict) -> dict:
        clean = {k: str(v).strip() if not isinstance(v, str) else v.strip() for k, v in values.items() if k in SCHEMA_KEYS}
        saved = write_env(self.env_file, clean)
        return {"ok": True, "saved": saved}

    def set_default_model(self, name: str) -> dict:
        s = self.settings()
        names = {m.name: m for m in list_models(s.models_dirs)}
        if name not in names:
            return {"ok": False, "error": f"modelo '{name}' não está nas pastas configuradas"}
        write_env(self.env_file, {"GGUF_FILE": name})
        return {"ok": True, "default": name}

    def clear_vram(self, comfy: bool = False) -> dict:
        before = gpu_info()
        actions: list[str] = []
        if self.ctl.running():
            self.ctl.stop()
            actions.append("worker encerrado")
        actions += kill_orphans()
        if comfy:
            try:
                r = httpx.post("http://127.0.0.1:8188/free", json={"unload_models": True, "free_memory": True}, timeout=5)
                actions.append(f"ComfyUI /free → HTTP {r.status_code}")
            except Exception as exc:  # noqa: BLE001
                actions.append(f"ComfyUI não respondeu ({type(exc).__name__})")
        time.sleep(2.5)
        return {"ok": True, "actions": actions or ["nada para encerrar"], "before": before, "after": gpu_info()}


# --------------------------------------------------------------------------- HTTP
def make_handler(panel: Panel):
    class Handler(BaseHTTPRequestHandler):
        server_version = "worker-panel/1.0"

        def log_message(self, fmt, *args):  # silencioso
            log.debug(fmt, *args)

        def _json(self, payload, code: int = 200):
            body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b""
            return json.loads(raw.decode("utf-8")) if raw else {}

        def do_GET(self):  # noqa: N802
            u = urlparse(self.path)
            try:
                if u.path in ("/", "/index.html"):
                    html = (STATIC / "index.html").read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html)))
                    self.end_headers()
                    self.wfile.write(html)
                elif u.path == "/api/status":
                    self._json(panel.status())
                elif u.path == "/api/config":
                    self._json(panel.config())
                elif u.path == "/api/access":
                    self._json(panel.access())
                elif u.path == "/api/models":
                    self._json(panel.models())
                elif u.path == "/api/log":
                    n = int(parse_qs(u.query).get("lines", ["200"])[0])
                    self._json({"worker": tail(LOG_DIR / "worker.log", n), "console": tail(LOG_DIR / "worker-console.log", n),
                                "engine": tail(LOG_DIR / "llama-server.log", n)})
                else:
                    self._json({"error": "rota desconhecida"}, HTTPStatus.NOT_FOUND)
            except Exception as exc:  # noqa: BLE001
                log.exception("GET %s", u.path)
                self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)

        def do_POST(self):  # noqa: N802
            u = urlparse(self.path)
            try:
                body = self._body()
                if u.path == "/api/config":
                    self._json(panel.save_config(body.get("values", {})))
                elif u.path == "/api/models/default":
                    self._json(panel.set_default_model(str(body.get("name", ""))))
                elif u.path == "/api/worker/start":
                    self._json(panel.ctl.start(body.get("model") or None))
                elif u.path == "/api/worker/stop":
                    self._json(panel.ctl.stop())
                elif u.path == "/api/access/test":
                    self._json(panel.test_access(str(body.get("which", "public"))))
                elif u.path == "/api/tunnel/start":
                    self._json(panel.start_tunnel())
                elif u.path == "/api/tunnel/stop":
                    self._json(panel.tunnel.stop())
                elif u.path == "/api/vram/clear":
                    self._json(panel.clear_vram(bool(body.get("comfy", False))))
                else:
                    self._json({"error": "rota desconhecida"}, HTTPStatus.NOT_FOUND)
            except Exception as exc:  # noqa: BLE001
                log.exception("POST %s", u.path)
                self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)

    return Handler


def serve(panel: Panel, port: int, open_browser: bool = True) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(panel))
    url = f"http://127.0.0.1:{port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    return server


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Painel local do worker")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)

    LOG_DIR.mkdir(exist_ok=True)
    logging.basicConfig(level="INFO", format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(LOG_DIR / "panel.log", encoding="utf-8")])
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:  # noqa: BLE001
        pass

    env = load_env_file(ENV_FILE)
    port = args.port or int(os.environ.get("PANEL_PORT", env.get("PANEL_PORT", "8765")))
    port = free_port(port)
    panel = Panel()
    server = serve(panel, port, open_browser=not args.no_browser)
    s = panel.settings()
    print("=" * 72)
    print(f" Painel do worker: http://127.0.0.1:{port}   (worker_llm id {load_or_create_worker_id(s.worker_id_file)})")
    print(f" modelo padrão: {s.resolved_model_path.name}")
    print(" Feche esta janela para encerrar painel, worker e motor.")
    print("=" * 72)
    if str(env.get("AUTO_START_WORKER", "false")).lower() in ("1", "true", "yes", "sim", "on"):
        print(" AUTO_START_WORKER ligado: iniciando o worker com o modelo padrão ...")
        for line in kill_orphans():
            print(f"   sobra de outra sessão: {line}")
        panel.ctl.start(None)
    if s.tunnel_command:
        r = panel.start_tunnel()
        print(f" túnel público: {r.get('info') or ('iniciado, PID ' + str(r.get('pid'))) if r.get('ok') else r.get('error')}")
    if s.public_url:
        print(f" API de qualquer lugar: {s.public_url}/v1   (aba Acesso do painel)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        if panel.ctl.running():
            panel.ctl.stop()
        if panel.tunnel.running():
            panel.tunnel.stop()
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
