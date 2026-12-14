"""Armazenamento da memória por chat em disco local (modo API direta: sem Firebase).

Implementa só a parte de *storage* do contrato `Backend` (é tudo o que o `RagManager` usa), gravando
um arquivo por chat em `<root>/<RAG_PREFIX><codigo_chat>.json`. A escrita é atômica (arquivo temporário +
rename), então uma queda no meio nunca deixa a memória corrompida.
"""
from __future__ import annotations

from pathlib import Path

LINK_PREFIX = "file://"


class DiskStorage:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _obj(self, path: str) -> Path:
        rel = path.replace("\\", "/").lstrip("/")
        p = (self.root / rel).resolve()
        if p != self.root and self.root not in p.parents:
            raise ValueError(f"caminho fora da pasta de memória: {path}")
        return p

    # ---- contrato usado pelo RagManager ----
    def storage_download(self, path: str) -> bytes | None:
        p = self._obj(path)
        return p.read_bytes() if p.is_file() else None

    def storage_upload(self, path: str, data: bytes, content_type: str = "application/json") -> str:
        p = self._obj(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(p)
        return LINK_PREFIX + path.replace("\\", "/")

    def link_to_path(self, link: str) -> str | None:
        if link.startswith(LINK_PREFIX):
            return link[len(LINK_PREFIX):]
        return None

    # ---- extras da API ----
    def storage_delete(self, path: str) -> bool:
        p = self._obj(path)
        if p.is_file():
            p.unlink()
            return True
        return False

    def list_files(self, prefix: str) -> list[str]:
        base = self._obj(prefix) if prefix else self.root
        folder = base if base.is_dir() else base.parent
        if not folder.is_dir():
            return []
        return sorted(f.name for f in folder.glob("*.json"))

    def close(self) -> None:
        pass
