"""Backend Firebase: Firestore (fila de tarefas com transações) + Storage (memória por chat)."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, unquote, urlparse

from google.cloud import firestore as gcf
from google.cloud.firestore_v1 import FieldFilter, Increment, SERVER_TIMESTAMP, transactional

from .base import Backend, Task

log = logging.getLogger("worker.firebase")


def _now() -> datetime:
    return datetime.now(timezone.utc)


class FirebaseBackend(Backend):
    """Use `FirebaseBackend.from_service_account(...)` em produção ou injete `db`/`bucket` (emulador/testes)."""

    def __init__(self, db: gcf.Client, bucket, collection: str, locks_collection: str,
                 statuses: dict[str, str], stale_minutes: int = 15):
        self.db = db
        self.bucket = bucket
        self.col = db.collection(collection)
        self.locks = db.collection(locks_collection)
        self.st = statuses
        self.stale = timedelta(minutes=stale_minutes)

    @classmethod
    def from_service_account(cls, credentials_path: str, storage_bucket: str, collection: str,
                             locks_collection: str, statuses: dict[str, str], stale_minutes: int = 15,
                             project_id: str = "") -> "FirebaseBackend":
        import firebase_admin
        from firebase_admin import credentials, firestore, storage

        options = {"storageBucket": storage_bucket}
        if project_id:
            options["projectId"] = project_id
        if not firebase_admin._apps:  # noqa: SLF001
            firebase_admin.initialize_app(credentials.Certificate(credentials_path), options)
        return cls(firestore.client(), storage.bucket(), collection, locks_collection, statuses, stale_minutes)

    # ------------------------------------------------------------------ fila
    def find_pending(self, limit: int) -> list[Task]:
        q = (self.col.where(filter=FieldFilter("status", "==", self.st["pending"]))
             .where(filter=FieldFilter("id_worker", "==", 0)).limit(limit))
        return [Task.from_dict(s.id, s.to_dict() or {}) for s in q.stream()]

    def claim(self, task: Task, worker_id: int) -> bool:
        task_ref = self.col.document(task.id)
        lock_ref = self.locks.document(str(task.codigo_chat))
        st, stale = self.st, self.stale

        @transactional
        def _claim(tx: gcf.Transaction) -> bool:
            snap = task_ref.get(transaction=tx)
            if not snap.exists:
                return False
            d = snap.to_dict() or {}
            if d.get("status") != st["pending"] or int(d.get("id_worker") or 0) != 0:
                return False
            lock = lock_ref.get(transaction=tx)
            now = _now()
            if lock.exists:
                ld = lock.to_dict() or {}
                exp = ld.get("expires_at")
                if int(ld.get("id_worker") or 0) != worker_id and exp is not None and exp > now:
                    return False  # outro worker está atendendo este chat
            tx.set(lock_ref, {"id_worker": worker_id, "codigo_chat": task.codigo_chat,
                              "task_id": task.id, "expires_at": now + stale, "updated_at": SERVER_TIMESTAMP})
            tx.update(task_ref, {"status": st["processing"], "id_worker": worker_id,
                                 "worker_updated_at": SERVER_TIMESTAMP})
            return True

        try:
            return bool(_claim(self.db.transaction()))
        except Exception as exc:  # noqa: BLE001  (contenção: outro worker venceu)
            log.info("claim de %s perdido: %s", task.id, type(exc).__name__)
            return False

    def heartbeat(self, task: Task, worker_id: int) -> None:
        self.col.document(task.id).update({"worker_updated_at": SERVER_TIMESTAMP})
        self.locks.document(str(task.codigo_chat)).set(
            {"id_worker": worker_id, "expires_at": _now() + self.stale, "updated_at": SERVER_TIMESTAMP}, merge=True)

    def complete(self, task: Task, worker_id: int, resposta: str, rag_link: str) -> None:
        self.col.document(task.id).update({
            "status": self.st["done"], "resposta": resposta, "rag_storage_link": rag_link,
            "worker_updated_at": SERVER_TIMESTAMP, "erro": "",
        })
        self.release_lock(task.codigo_chat, worker_id)

    def fail(self, task: Task, worker_id: int, error: str, *, retry: bool) -> None:
        update = {"erro": error[:1000], "worker_updated_at": SERVER_TIMESTAMP, "tentativas": Increment(1)}
        if retry:
            update.update({"status": self.st["pending"], "id_worker": 0})
        else:
            update["status"] = self.st["error"]
        self.col.document(task.id).update(update)
        self.release_lock(task.codigo_chat, worker_id)

    def release_lock(self, codigo_chat: int, worker_id: int) -> None:
        lock_ref = self.locks.document(str(codigo_chat))

        @transactional
        def _release(tx: gcf.Transaction) -> None:
            snap = lock_ref.get(transaction=tx)
            if snap.exists and int((snap.to_dict() or {}).get("id_worker") or 0) == worker_id:
                tx.delete(lock_ref)

        try:
            _release(self.db.transaction())
        except Exception as exc:  # noqa: BLE001
            log.warning("não foi possível liberar a trava do chat %s: %s", codigo_chat, exc)

    def reap_stale(self, stale_minutes: int) -> int:
        cutoff = _now() - timedelta(minutes=stale_minutes)
        n = 0
        for snap in self.col.where(filter=FieldFilter("status", "==", self.st["processing"])).stream():
            d = snap.to_dict() or {}
            updated = d.get("worker_updated_at")
            if updated is not None and updated > cutoff:
                continue
            ref = snap.reference
            st = self.st

            @transactional
            def _reset(tx: gcf.Transaction, ref=ref) -> bool:
                cur = ref.get(transaction=tx).to_dict() or {}
                upd = cur.get("worker_updated_at")
                if cur.get("status") != st["processing"] or (upd is not None and upd > cutoff):
                    return False
                tx.update(ref, {"status": st["pending"], "id_worker": 0, "tentativas": Increment(1),
                                "erro": "worker parou de responder", "worker_updated_at": SERVER_TIMESTAMP})
                return True

            try:
                if _reset(self.db.transaction()):
                    n += 1
                    codigo = int(d.get("codigo_chat") or 0)
                    self.locks.document(str(codigo)).delete()
            except Exception as exc:  # noqa: BLE001
                log.warning("reap de %s falhou: %s", snap.id, exc)
        return n

    # ------------------------------------------------------------------ storage
    def storage_download(self, path: str) -> bytes | None:
        blob = self.bucket.blob(path)
        if not blob.exists():
            return None
        return blob.download_as_bytes()

    def storage_upload(self, path: str, data: bytes, content_type: str = "application/json") -> str:
        blob = self.bucket.blob(path)
        token = None
        if blob.exists():
            blob.reload()
            token = (blob.metadata or {}).get("firebaseStorageDownloadTokens")
        token = token or uuid.uuid4().hex
        blob.metadata = {"firebaseStorageDownloadTokens": token}
        blob.upload_from_string(data, content_type=content_type)
        return f"https://firebasestorage.googleapis.com/v0/b/{self.bucket.name}/o/{quote(path, safe='')}?alt=media&token={token}"

    def link_to_path(self, link: str) -> str | None:
        if not link:
            return None
        if link.startswith("gs://"):
            rest = link[5:]
            return rest.split("/", 1)[1] if "/" in rest else None
        u = urlparse(link)
        if "firebasestorage" in u.netloc and "/o/" in u.path:
            return unquote(u.path.split("/o/", 1)[1])
        if u.netloc == "storage.googleapis.com":
            parts = u.path.lstrip("/").split("/", 1)
            return unquote(parts[1]) if len(parts) == 2 else None
        return None
