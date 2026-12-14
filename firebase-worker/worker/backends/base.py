"""Contrato dos backends: fila de tarefas (documentos) + armazenamento da memória por chat."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Task:
    id: str
    codigo_chat: int
    prompt: str
    status: str
    id_worker: int
    rag_storage_link: str
    tentativas: int = 0
    data: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, doc_id: str, d: dict[str, Any]) -> "Task":
        def as_int(v: Any) -> int:
            try:
                return int(v or 0)
            except (TypeError, ValueError):
                return 0
        return cls(
            id=doc_id,
            codigo_chat=as_int(d.get("codigo_chat")),
            prompt=str(d.get("prompt") or ""),
            status=str(d.get("status") or ""),
            id_worker=as_int(d.get("id_worker")),
            rag_storage_link=str(d.get("rag_storage_link") or ""),
            tentativas=as_int(d.get("tentativas")),
            data=dict(d),
        )


class Backend(ABC):
    """Todas as operações de fila são atômicas em relação a outros workers."""

    # ---- fila ----
    @abstractmethod
    def find_pending(self, limit: int) -> list[Task]:
        """Documentos com status pendente e id_worker == 0."""

    @abstractmethod
    def claim(self, task: Task, worker_id: int) -> bool:
        """Tenta assumir a tarefa: só vence se ainda estiver pendente, sem dono, e o chat não estiver
        travado por outro worker. Em caso de sucesso: status=processing, id_worker=worker_id e trava do chat."""

    @abstractmethod
    def heartbeat(self, task: Task, worker_id: int) -> None:
        """Renova worker_updated_at e a trava do chat (tarefa longa)."""

    @abstractmethod
    def complete(self, task: Task, worker_id: int, resposta: str, rag_link: str) -> None:
        """status=done, resposta, rag_storage_link; libera a trava do chat."""

    @abstractmethod
    def fail(self, task: Task, worker_id: int, error: str, *, retry: bool) -> None:
        """retry=True: volta para pending com id_worker=0 e tentativas+1. retry=False: status=error. Libera a trava."""

    @abstractmethod
    def release_lock(self, codigo_chat: int, worker_id: int) -> None:
        """Libera a trava do chat se for deste worker."""

    @abstractmethod
    def reap_stale(self, stale_minutes: int) -> int:
        """Devolve à fila tarefas 'processing' cujo worker parou de dar sinal. Retorna quantas."""

    # ---- armazenamento da memória (RAG) ----
    @abstractmethod
    def storage_download(self, path: str) -> bytes | None:
        """Conteúdo do objeto ou None se não existir."""

    @abstractmethod
    def storage_upload(self, path: str, data: bytes, content_type: str = "application/json") -> str:
        """Grava o objeto e devolve o link a ser salvo em rag_storage_link."""

    @abstractmethod
    def link_to_path(self, link: str) -> str | None:
        """Converte um rag_storage_link (URL/gs://) no caminho do objeto; None se não reconhecer."""

    def close(self) -> None:  # noqa: B027
        pass
