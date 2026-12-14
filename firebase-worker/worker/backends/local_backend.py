"""Backend local (arquivos + memória) com a MESMA semântica de atomicidade do Firebase.
Serve para testes automatizados e para rodar o worker sem Firebase (BACKEND=local)."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .base import Backend, Task

LINK_PREFIX = "local://"


class LocalBackend(Backend):
    def __init__(self, data_dir: str | Path, statuses: dict[str, str], stale_minutes: int = 15):
        self.dir = Path(data_dir)
        (self.dir / "storage").mkdir(parents=True, exist_ok=True)
        self.docs_file = self.dir / "docs.json"
        self.st = statuses
        self.stale = timedelta(minutes=stale_minutes)
        self._lock = threading.RLock()
        self._docs: dict[str, dict[str, Any]] = {}
        self._locks: dict[int, dict[str, Any]] = {}
        if self.docs_file.exists():
            self._docs = json.loads(self.docs_file.read_text(encoding="utf-8"))

    # ---- utilidades ----
    def _save(self) -> None:
        self.docs_file.write_text(json.dumps(self._docs, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    def seed(self, doc_id: str, codigo_chat: int, prompt: str, rag_storage_link: str = "") -> Task:
        """Cria um documento pendente (papel do 'outro servidor')."""
        with self._lock:
            self._docs[doc_id] = {
                "status": self.st["pending"], "id_worker": 0, "codigo_chat": codigo_chat,
                "prompt": prompt, "resposta": "", "rag_storage_link": rag_storage_link,
            }
            self._save()
            return Task.from_dict(doc_id, self._docs[doc_id])

    def get(self, doc_id: str) -> Task | None:
        with self._lock:
            d = self._docs.get(doc_id)
            return Task.from_dict(doc_id, d) if d else None

    # ---- fila ----
    def find_pending(self, limit: int) -> list[Task]:
        with self._lock:
            out = [Task.from_dict(k, v) for k, v in self._docs.items()
                   if v.get("status") == self.st["pending"] and int(v.get("id_worker") or 0) == 0]
            return out[:limit]

    def claim(self, task: Task, worker_id: int) -> bool:
        with self._lock:
            d = self._docs.get(task.id)
            if not d or d.get("status") != self.st["pending"] or int(d.get("id_worker") or 0) != 0:
                return False
            lock = self._locks.get(task.codigo_chat)
            now = self._now()
            if lock and lock["id_worker"] != worker_id and lock["expires_at"] > now:
                return False
            self._locks[task.codigo_chat] = {"id_worker": worker_id, "expires_at": now + self.stale, "task_id": task.id}
            d.update({"status": self.st["processing"], "id_worker": worker_id, "worker_updated_at": now.isoformat()})
            self._save()
            return True

    def heartbeat(self, task: Task, worker_id: int) -> None:
        with self._lock:
            d = self._docs.get(task.id)
            now = self._now()
            if d and int(d.get("id_worker") or 0) == worker_id:
                d["worker_updated_at"] = now.isoformat()
            lock = self._locks.get(task.codigo_chat)
            if lock and lock["id_worker"] == worker_id:
                lock["expires_at"] = now + self.stale
            self._save()

    def complete(self, task: Task, worker_id: int, resposta: str, rag_link: str) -> None:
        with self._lock:
            d = self._docs[task.id]
            d.update({"status": self.st["done"], "resposta": resposta, "rag_storage_link": rag_link,
                      "worker_updated_at": self._now().isoformat(), "erro": ""})
            self._save()
        self.release_lock(task.codigo_chat, worker_id)

    def fail(self, task: Task, worker_id: int, error: str, *, retry: bool) -> None:
        with self._lock:
            d = self._docs[task.id]
            d["erro"] = error[:1000]
            d["worker_updated_at"] = self._now().isoformat()
            d["tentativas"] = int(d.get("tentativas") or 0) + 1
            if retry:
                d.update({"status": self.st["pending"], "id_worker": 0})
            else:
                d["status"] = self.st["error"]
            self._save()
        self.release_lock(task.codigo_chat, worker_id)

    def release_lock(self, codigo_chat: int, worker_id: int) -> None:
        with self._lock:
            lock = self._locks.get(codigo_chat)
            if lock and lock["id_worker"] == worker_id:
                del self._locks[codigo_chat]

    def reap_stale(self, stale_minutes: int) -> int:
        cutoff = self._now() - timedelta(minutes=stale_minutes)
        n = 0
        with self._lock:
            for doc_id, d in self._docs.items():
                if d.get("status") != self.st["processing"]:
                    continue
                ts = d.get("worker_updated_at")
                try:
                    updated = datetime.fromisoformat(ts) if ts else None
                except ValueError:
                    updated = None
                if updated is None or updated < cutoff:
                    d.update({"status": self.st["pending"], "id_worker": 0,
                              "tentativas": int(d.get("tentativas") or 0) + 1, "erro": "worker parou de responder"})
                    self._locks.pop(int(d.get("codigo_chat") or 0), None)
                    n += 1
            if n:
                self._save()
        return n

    # ---- storage ----
    def _obj(self, path: str) -> Path:
        return self.dir / "storage" / path.replace("\\", "/")

    def storage_download(self, path: str) -> bytes | None:
        p = self._obj(path)
        return p.read_bytes() if p.exists() else None

    def storage_upload(self, path: str, data: bytes, content_type: str = "application/json") -> str:
        p = self._obj(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(p)
        return LINK_PREFIX + path

    def link_to_path(self, link: str) -> str | None:
        if link.startswith(LINK_PREFIX):
            return link[len(LINK_PREFIX):]
        return None

    # ---- ajuda para testes ----
    def simulate_stale(self, doc_id: str, minutes: int) -> None:
        with self._lock:
            d = self._docs[doc_id]
            d["worker_updated_at"] = (self._now() - timedelta(minutes=minutes)).isoformat()
            self._save()
        time.sleep(0)
