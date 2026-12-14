"""Menu interativo de escolha do modelo GGUF na inicialização do worker.

Lista os arquivos .gguf em MODELS_DIR, mostra tamanho e se cabem na VRAM livre, e deixa o usuário
escolher pelo número. Enter = modelo padrão (GGUF_FILE do worker.env). Sem terminal interativo
(stdin não é TTY), `--no-menu` ou MODEL_MENU=false: usa o padrão direto.
"""
from __future__ import annotations

import subprocess
import sys
import threading
from pathlib import Path

from .config import Settings

GB = 1024 ** 3


def list_models(models_dir: str | Path | list[Path]) -> list[Path]:
    """Todos os .gguf das pastas informadas (str com ';' ou lista). Nome repetido: vale a primeira pasta."""
    if isinstance(models_dir, (str, Path)):
        dirs = [Path(p.strip()) for p in str(models_dir).split(";") if p.strip()]
    else:
        dirs = list(models_dir)
    seen: dict[str, Path] = {}
    for d in dirs:
        if not d.exists():
            continue
        for p in d.glob("*.gguf"):
            if p.is_file() and p.name.lower() not in seen:
                seen[p.name.lower()] = p
    return sorted(seen.values(), key=lambda p: p.name.lower())


def gpu_free_gib() -> float | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10, check=True).stdout.strip().splitlines()[0]
        used, total = (int(x) for x in out.split(","))
        return (total - used) / 1024
    except Exception:  # noqa: BLE001
        return None


def vram_needed_gib(model: Path, settings: Settings) -> float:
    per_token = 80 * 1024 if settings.llamacpp_kv_type.startswith("q8") else 160 * 1024
    return model.stat().st_size / GB + settings.llamacpp_ctx_total * per_token / GB + 1.0


def _read_line_with_timeout(prompt: str, timeout_s: float) -> str | None:
    """input() com tempo limite (None se expirar). A thread fica bloqueada até o processo sair; é daemon."""
    result: list[str] = []

    def _reader() -> None:
        try:
            result.append(input(prompt))
        except EOFError:
            result.append("")

    t = threading.Thread(target=_reader, daemon=True)
    t.start()
    t.join(timeout_s if timeout_s > 0 else None)
    if t.is_alive():
        return None
    return result[0] if result else ""


def pick_by_choice(models: list[Path], choice: str, default: Path) -> Path | None:
    """Aceita número (1-based), nome do arquivo ou trecho único do nome; vazio = padrão."""
    c = (choice or "").strip()
    if not c:
        return default
    if c.isdigit():
        i = int(c)
        return models[i - 1] if 1 <= i <= len(models) else None
    exact = [m for m in models if m.name.lower() == c.lower()]
    if exact:
        return exact[0]
    partial = [m for m in models if c.lower() in m.name.lower()]
    return partial[0] if len(partial) == 1 else None


def choose_model(settings: Settings, *, choice: str | None = None, interactive: bool | None = None,
                 out=sys.stdout) -> Path:
    """Devolve o caminho do GGUF escolhido. Levanta FileNotFoundError se não houver modelos."""
    models = list_models(settings.models_dirs)
    if not models:
        raise FileNotFoundError(f"nenhum .gguf em {settings.models_dir}; rode o instalar.bat da pasta principal ou copie um modelo para lá")
    default = settings.resolved_model_path
    if default not in models:
        default = models[0]

    if choice is not None:
        picked = pick_by_choice(models, choice, default)
        if picked is None:
            raise ValueError(f"modelo '{choice}' não encontrado em {settings.models_dir}")
        return picked

    if interactive is None:
        interactive = settings.model_menu and sys.stdin is not None and sys.stdin.isatty()
    if not interactive:
        return default

    free = gpu_free_gib()
    print("", file=out)
    print("Modelos disponíveis em " + " ; ".join(str(d) for d in settings.models_dirs) + ":", file=out)
    many_dirs = len(settings.models_dirs) > 1
    for i, m in enumerate(models, 1):
        size = m.stat().st_size / GB
        need = vram_needed_gib(m, settings)
        if free is None:
            fit = ""
        elif need <= free:
            fit = f"cabe na VRAM ({need:.1f} de {free:.1f} GB livres)"
        else:
            fit = f"PODE FALTAR VRAM ({need:.1f} GB necessários, {free:.1f} livres)"
        mark = "  <- padrão" if m == default else ""
        where = f"  [{m.parent}]" if many_dirs else ""
        print(f"  [{i}] {m.name}  {size:6.2f} GiB  {fit}{mark}{where}", file=out)
    default_idx = models.index(default) + 1
    hint = f" (sem resposta em {settings.model_menu_timeout_s:.0f}s usa o padrão)" if settings.model_menu_timeout_s > 0 else ""
    while True:
        answer = _read_line_with_timeout(f"Escolha o modelo [Enter = {default_idx}]{hint}: ", settings.model_menu_timeout_s)
        if answer is None:
            print(f"\nsem resposta: usando o padrão [{default_idx}]", file=out)
            return default
        picked = pick_by_choice(models, answer, default)
        if picked is not None:
            return picked
        print(f"  opção inválida: digite um número de 1 a {len(models)} ou parte do nome", file=out)
