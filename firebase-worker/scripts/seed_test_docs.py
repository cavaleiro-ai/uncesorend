"""Cria documentos de teste na coleção do Firestore (papel do 'outro servidor') e acompanha o resultado.

Uso (na pasta firebase-worker, com o venv e o worker.env configurados):
    python scripts/seed_test_docs.py --chat 1001 --prompt "Olá, quem é você?"
    python scripts/seed_test_docs.py --chat 1001 --prompt "Repita o que eu perguntei antes" --link-from-last
    python scripts/seed_test_docs.py --list
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from worker.config import Settings  # noqa: E402
from worker.main import make_backend  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chat", type=int, default=1001)
    ap.add_argument("--prompt", default="Olá! Em uma frase, quem é você?")
    ap.add_argument("--link-from-last", action="store_true", help="copia o rag_storage_link do último documento concluído deste chat")
    ap.add_argument("--list", action="store_true", help="só lista os documentos da coleção")
    ap.add_argument("--wait", type=int, default=180, help="segundos para acompanhar até concluir (0 = não esperar)")
    a = ap.parse_args()

    s = Settings.load()
    backend = make_backend(s)
    if s.backend != "firebase":
        print("Este script é para o backend firebase (BACKEND=firebase no worker.env).")
        return 1
    col = backend.col
    if a.list:
        for snap in col.limit(50).stream():
            d = snap.to_dict() or {}
            print(f"{snap.id}: status={d.get('status')} worker={d.get('id_worker')} chat={d.get('codigo_chat')} "
                  f"link={'sim' if d.get('rag_storage_link') else 'não'} prompt={str(d.get('prompt'))[:50]!r}")
        return 0

    link = ""
    if a.link_from_last:
        from google.cloud.firestore_v1 import FieldFilter
        for snap in col.where(filter=FieldFilter("codigo_chat", "==", a.chat)).where(filter=FieldFilter("status", "==", s.status_done)).stream():
            link = (snap.to_dict() or {}).get("rag_storage_link") or link
    ref = col.document()
    ref.set({"status": s.status_pending, "id_worker": 0, "codigo_chat": a.chat, "prompt": a.prompt,
             "resposta": "", "rag_storage_link": link})
    print(f"documento criado: {ref.id} (chat {a.chat}, link={'sim' if link else 'não'})")
    if a.wait <= 0:
        return 0
    t0 = time.time()
    while time.time() - t0 < a.wait:
        d = ref.get().to_dict() or {}
        if d.get("status") in (s.status_done, s.status_error):
            print(f"status={d.get('status')} worker={d.get('id_worker')} em {time.time() - t0:.0f}s")
            print("resposta:", d.get("resposta"))
            print("rag_storage_link:", d.get("rag_storage_link"))
            if d.get("erro"):
                print("erro:", d.get("erro"))
            return 0
        time.sleep(2)
    print("ainda não concluído; o worker está rodando?")
    return 2


if __name__ == "__main__":
    sys.exit(main())
