"""Integração com a LLM REAL (llama-server em ENGINE_URL) e backend local.
Simula o 'outro servidor' criando documentos e mostra o worker respondendo com memória por chat.

Uso: ENGINE_URL=http://127.0.0.1:8182/v1 python tests/integration_local.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from worker.backends.local_backend import LocalBackend  # noqa: E402
from worker.config import Settings  # noqa: E402
from worker.identity import generate_worker_id  # noqa: E402
from worker.llm import LLMClient  # noqa: E402
from worker.main import Worker  # noqa: E402

url = os.environ.get("ENGINE_URL", "http://127.0.0.1:8182/v1")
s = Settings()
s.backend = "local"
s.local_data_dir = tempfile.mkdtemp(prefix="worker-int-")
s.max_tokens = int(os.environ.get("MAX_TOKENS", "120"))
statuses = {"pending": s.status_pending, "processing": s.status_processing, "done": s.status_done, "error": s.status_error}
backend = LocalBackend(s.local_data_dir, statuses, s.stale_minutes)
llm = LLMClient(url, s.engine_model, timeout_s=600, max_tokens=s.max_tokens)
assert llm.health(), f"LLM não responde em {url}"
w = Worker(s, backend, llm, generate_worker_id())
print(f"worker_llm id={w.worker_id}  LLM={url}  dados={s.local_data_dir}\n")

# chat 100: duas mensagens em sequência (a segunda depende da primeira); chat 200: uma mensagem
backend.seed("doc-a", 100, "Meu nome é Rafael e eu moro em Curitiba. Responda só confirmando em uma frase.")
backend.seed("doc-c", 200, "Diga em uma frase o que é um worker de fila.")
assert w.run_once() and w.run_once()
for doc_id in ("doc-a", "doc-c"):
    d = backend.get(doc_id)
    print(f"[{doc_id}] status={d.status} worker={d.id_worker} link={d.rag_storage_link}\n   resposta: {d.data['resposta'][:200]!r}")

link = backend.get("doc-a").rag_storage_link
backend.seed("doc-b", 100, "Qual é o meu nome e em que cidade eu moro? Responda em uma frase.", rag_storage_link=link)
assert w.run_once()
d = backend.get("doc-b")
print(f"[doc-b] status={d.status}\n   resposta: {d.data['resposta'][:200]!r}")
mem = json.loads(backend.storage_download("rag/100.json"))
print(f"\nmemória do chat 100: {len(mem['turns'])} trocas, resumo={'sim' if mem['summary'] else 'não'}")
ok = d.status == s.status_done and ("rafael" in d.data["resposta"].lower() or "curitiba" in d.data["resposta"].lower())
print("\nINTEGRAÇÃO OK: o modelo usou a memória do chat" if ok else "\nATENÇÃO: a resposta não citou os dados anteriores (modelo pequeno?)")
print(f"tarefas processadas: {w.processed}; pendentes restantes: {len(backend.find_pending(10))}")
