"""Utilitarios compartilhados: leitura do config.json e caminhos do projeto."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"


def load_config() -> dict:
    # utf-8-sig tolera BOM (arquivos salvos pelo Bloco de Notas ou pelo PowerShell)
    with CONFIG_PATH.open("r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def model_path(cfg: dict | None = None) -> Path:
    cfg = cfg or load_config()
    return ROOT / cfg["models_dir"] / cfg["model_file"]


def server_exe(cfg: dict | None = None) -> Path:
    cfg = cfg or load_config()
    return ROOT / cfg["llama_cpp_dir"] / "llama-server.exe"


def server_url(cfg: dict | None = None) -> str:
    cfg = cfg or load_config()
    return f"http://{cfg['server_host']}:{cfg['server_port']}"


# ----------------------------------------------------------------- onde o modelo roda
# Cada conversa escolhe onde o modelo roda: "local" (o llama-server deste PC) ou um dos PCs salvos.
# Um PC salvo é outro computador da rede (ou da internet): o worker (API compatível com a OpenAI, porta
# 8790, com chave) ou outro chat aberto com `start_chat.bat --server-only`.
#   {"default": "local" | id,  "pcs": [{"id", "name", "url", "key", "cert"}]}
# "default" = onde as conversas novas começam (e o que o start_chat.bat abre).
# "cert" = certificado do worker daquele PC, fixado no primeiro contato por https (app/tls_pc.py); vazio = http.
# Fica em local_data/ (fora do Git) porque guarda as chaves.
ENGINE_FILE = ROOT / "local_data" / "chat_engine.json"
PC_FIELDS = ("id", "name", "url", "key", "cert")


def host_of(url: str) -> str:
    root = split_base(url)[0]
    return root.split("://", 1)[-1] or "outro PC"


def load_engine() -> dict:
    try:
        data = json.loads(ENGINE_FILE.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError
    except (FileNotFoundError, ValueError):
        data = {}
    if "pcs" not in data and data.get("url"):           # formato antigo: um só "outro PC"
        data = {"default": "pc1" if data.get("mode") == "remote" else "local",
                "pcs": [{"id": "pc1", "name": "Outro PC", "url": data["url"], "key": data.get("key", "")}]}
    pcs = []
    for p in data.get("pcs") or []:
        if isinstance(p, dict) and p.get("id") and p.get("url"):
            pc = {k: str(p.get(k) or "") for k in PC_FIELDS}
            pc["name"] = pc["name"].strip() or host_of(pc["url"])
            pcs.append(pc)
    default = str(data.get("default") or "local")
    if default != "local" and not any(p["id"] == default for p in pcs):
        default = "local"
    return {"default": default, "pcs": pcs}


def save_engine(engine: dict) -> None:
    ENGINE_FILE.parent.mkdir(parents=True, exist_ok=True)
    clean = {"default": str(engine.get("default") or "local"),
             "pcs": [{k: str(p.get(k) or "") for k in PC_FIELDS} for p in engine.get("pcs") or []]}
    ENGINE_FILE.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")


def split_base(url: str) -> tuple[str, str]:
    """'192.168.0.5:8790/v1/' -> ('http://192.168.0.5:8790', 'http://192.168.0.5:8790/v1')."""
    u = str(url or "").strip().strip('"').rstrip("/")
    if u and "://" not in u:
        u = "http://" + u
    for tail in ("/chat/completions", "/models"):
        if u.endswith(tail):
            u = u[: -len(tail)]
    root = u[:-3] if u.endswith("/v1") else u
    return root, root + "/v1"
