"""Identificação única do worker: número aleatório de 18 dígitos, criado na primeira execução e guardado em arquivo."""
from __future__ import annotations

import secrets
from pathlib import Path

DIGITS = 18


def generate_worker_id() -> int:
    """Inteiro com exatamente 18 dígitos (primeiro dígito 1-9). Cabe em int64 (Firestore)."""
    return 10 ** (DIGITS - 1) + secrets.randbelow(9 * 10 ** (DIGITS - 1))


def load_or_create_worker_id(path: str | Path) -> int:
    p = Path(path)
    if p.exists():
        text = p.read_text(encoding="utf-8").strip()
        if text.isdigit() and len(text) == DIGITS:
            return int(text)
    wid = generate_worker_id()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(str(wid), encoding="utf-8")
    return wid
