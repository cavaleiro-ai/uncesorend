"""Baixa o arquivo GGUF do modelo (com retomada) para a pasta models/. Quem chama é o instalar.ps1.

Uso:  .venv/Scripts/python app/download_model.py [--file OUTRO_QUANT.gguf] [--dir PASTA]
      .venv/Scripts/python app/download_model.py --list      (lista os GGUFs do repositorio)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from huggingface_hub import HfApi, hf_hub_download

from common import ROOT, load_config


def list_files(repo: str, current: str, models_dir) -> int:
    """Imprime os .gguf do repositorio com tamanho, marcando o configurado e os ja baixados."""
    info = HfApi().model_info(repo, files_metadata=True)
    files = sorted(
        (s for s in (info.siblings or []) if s.rfilename.endswith(".gguf")),
        key=lambda s: s.size or 0,
    )
    print(f"Repositorio: https://huggingface.co/{repo}")
    print(f"{'':2} {'arquivo':70} {'tamanho':>10}")
    for s in files:
        mark = "*" if s.rfilename == current else " "
        have = "v" if (models_dir / s.rfilename).exists() else " "
        size = f"{(s.size or 0) / 1024**3:.2f} GiB"
        print(f"{mark}{have} {s.rfilename:70} {size:>10}")
    print()
    print("* = configurado em config.json   v = ja baixado em models/")
    print("Para baixar outro: .venv/Scripts/python app/download_model.py --file NOME.gguf")
    return 0


def main() -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(description="Download do modelo GGUF")
    parser.add_argument("--repo", default=cfg["model_repo"])
    parser.add_argument("--file", default=cfg["model_file"])
    parser.add_argument("--dir", help="pasta de destino (padrão: models_dir do config.json)")
    parser.add_argument("--list", action="store_true", help="lista os arquivos GGUF do repositorio e sai")
    args = parser.parse_args()

    if args.list:
        return list_files(args.repo, cfg["model_file"], ROOT / cfg["models_dir"])

    models_dir = Path(args.dir) if args.dir else ROOT / cfg["models_dir"]
    models_dir.mkdir(parents=True, exist_ok=True)
    target = models_dir / args.file

    # Tamanho esperado, para pular o download se o arquivo ja estiver completo.
    expected = None
    try:
        info = HfApi().model_info(args.repo, files_metadata=True)
        for sib in info.siblings or []:
            if sib.rfilename == args.file:
                expected = sib.size
                break
    except Exception as exc:  # sem internet, segue sem verificar
        print(f"[aviso] nao foi possivel consultar o Hugging Face: {exc}")

    if target.exists() and (expected is None or target.stat().st_size == expected):
        print(f"[ok] modelo ja presente: {target} ({target.stat().st_size / 1024**3:.2f} GB)")
        return 0

    print(f"[download] {args.repo} :: {args.file}")
    if expected:
        print(f"[download] tamanho esperado: {expected / 1024**3:.2f} GB")
    hf_hub_download(
        repo_id=args.repo,
        filename=args.file,
        local_dir=str(models_dir),
    )
    size = target.stat().st_size
    if expected and size != expected:
        print(f"[erro] tamanho diferente do esperado ({size} != {expected}); rode de novo.")
        return 1
    print(f"[ok] salvo em {target} ({size / 1024**3:.2f} GB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
