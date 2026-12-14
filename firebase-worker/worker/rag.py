"""Memória por chat ("RAG"): histórico + resumo + anotações guardados no Storage/disco, um arquivo JSON por codigo_chat.

- Ao responder, o worker carrega a memória do chat (pelo rag_storage_link ou pelo caminho padrão), monta o contexto
  (system prompt + anotações + resumo + trechos antigos relevantes + últimas trocas + pergunta), gera a resposta,
  acrescenta a troca, resume o que ficou velho quando acumula, e regrava o arquivo.
- A recuperação de trechos antigos usa BM25 sobre as palavras (sem modelo de embeddings): termos raros pesam mais.
- Cada troca pode levar metadados (`Turn.meta`): o agente grava ali as ações executadas (ferramentas e alvos), que
  entram no contexto das próximas tarefas e no resumo.
- `notes`: anotações duráveis do chat (ferramenta `remember` do agente), sempre injetadas no contexto.
"""
from __future__ import annotations

import json
import logging
import math
import re
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import ClassVar

from .backends.base import Backend, Task
from .config import Settings
from .llm import LLMClient, LLMError

log = logging.getLogger("worker.rag")

_WORD = re.compile(r"[a-z0-9]{3,}")
_STOP = set("""
que com para uma por mais como mas dos das nos nas este esta esse essa isso aqui ali ela ele eles elas
seu sua seus suas meu minha nosso nossa voce você vocês tem têm ter foi ser são está estão sobre entre
the and for with that this from are was were you your our not have has but they them will can
""".split())


def _norm(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


def tokens(text: str) -> set[str]:
    return {w for w in _WORD.findall(_norm(text)) if w not in _STOP}


def token_counts(text: str) -> Counter:
    return Counter(w for w in _WORD.findall(_norm(text)) if w not in _STOP)


@dataclass
class Turn:
    doc_id: str
    prompt: str
    resposta: str
    ts: str
    meta: dict = field(default_factory=dict)      # ex.: {"kind": "agent", "status": "completed", "actions": ["write_file(a.txt)"]}

    def actions_line(self, limit: int = 300) -> str:
        acts = self.meta.get("actions") if isinstance(self.meta, dict) else None
        if not acts:
            return ""
        line = "; ".join(str(a) for a in acts)
        return "[ações executadas: " + (line if len(line) <= limit else line[:limit] + "…") + "]"

    def searchable(self) -> str:
        return f"{self.prompt}\n{self.resposta}\n{self.actions_line(2000)}"


@dataclass
class ChatMemory:
    codigo_chat: int
    turns: list[Turn] = field(default_factory=list)
    summary: str = ""
    summarized_upto: int = 0
    updated_at: str = ""
    version: int = 2
    notes: list[str] = field(default_factory=list)   # anotações duráveis (ferramenta remember)

    MAX_NOTES: ClassVar[int] = 50
    MAX_NOTE_CHARS: ClassVar[int] = 300

    def add_note(self, note: str) -> bool:
        """Acrescenta uma anotação (sem duplicar, ignorando maiúsculas); mantém as MAX_NOTES mais recentes."""
        text = " ".join(str(note).split())[: self.MAX_NOTE_CHARS].strip()
        if not text:
            return False
        if any(n.casefold() == text.casefold() for n in self.notes):
            return False
        self.notes.append(text)
        if len(self.notes) > self.MAX_NOTES:
            self.notes = self.notes[-self.MAX_NOTES:]
        return True

    def to_json(self) -> bytes:
        d = asdict(self)
        return json.dumps(d, ensure_ascii=False, indent=1).encode("utf-8")

    @classmethod
    def from_json(cls, data: bytes) -> "ChatMemory":
        d = json.loads(data.decode("utf-8-sig"))
        turns = []
        for t in d.get("turns", []):
            meta = t.get("meta") if isinstance(t.get("meta"), dict) else {}
            turns.append(Turn(doc_id=str(t.get("doc_id", "")), prompt=str(t.get("prompt", "")),
                              resposta=str(t.get("resposta", "")), ts=str(t.get("ts", "")), meta=meta))
        notes = [str(n) for n in d.get("notes", []) if str(n).strip()] if isinstance(d.get("notes"), list) else []
        return cls(codigo_chat=int(d.get("codigo_chat") or 0), turns=turns, summary=str(d.get("summary") or ""),
                   summarized_upto=int(d.get("summarized_upto") or 0), updated_at=str(d.get("updated_at") or ""),
                   version=int(d.get("version") or 1), notes=notes)


class RagManager:
    def __init__(self, backend: Backend, settings: Settings, llm: LLMClient):
        self.backend, self.s, self.llm = backend, settings, llm

    # ------------------------------------------------------------------ caminho / carga / gravação
    def path_for(self, codigo_chat: int) -> str:
        return f"{self.s.rag_prefix}{codigo_chat}.json"

    def load(self, codigo_chat: int, link: str = "") -> ChatMemory:
        candidates: list[str] = []
        p = self.backend.link_to_path(link) if link else None
        if p:
            candidates.append(p)
        default = self.path_for(codigo_chat)
        if default not in candidates:
            candidates.append(default)
        for path in candidates:
            try:
                data = self.backend.storage_download(path)
            except Exception as exc:  # noqa: BLE001
                log.warning("chat %s: falha ao baixar %s: %s", codigo_chat, path, exc)
                continue
            if not data:
                continue
            try:
                mem = ChatMemory.from_json(data)
                mem.codigo_chat = codigo_chat
                log.info("chat %s: memória carregada de %s (%d trocas, resumo=%s, %d anotações)", codigo_chat, path,
                         len(mem.turns), bool(mem.summary), len(mem.notes))
                return mem
            except (ValueError, KeyError, TypeError) as exc:
                log.warning("chat %s: memória em %s ilegível (%s); começando nova", codigo_chat, path, exc)
        return ChatMemory(codigo_chat=codigo_chat)

    def save(self, mem: ChatMemory) -> str:
        mem.updated_at = datetime.now(timezone.utc).isoformat()
        return self.backend.storage_upload(self.path_for(mem.codigo_chat), mem.to_json())

    # ------------------------------------------------------------------ contexto
    def retrieve(self, older: list[Turn], prompt: str, k: int) -> list[Turn]:
        """BM25 sobre as trocas antigas (prompt + resposta + ações): termos raros valem mais; devolve em ordem cronológica."""
        if k <= 0 or not older:
            return []
        q = tokens(prompt)
        if not q:
            return []
        docs = [token_counts(t.searchable()) for t in older]
        n = len(docs)
        avgdl = max(1.0, sum(sum(d.values()) for d in docs) / n)
        df = {w: sum(1 for d in docs if w in d) for w in q}
        k1, b = 1.5, 0.75
        scored: list[tuple[float, int]] = []
        for i, d in enumerate(docs):
            dl = sum(d.values()) or 1
            score = 0.0
            for w in q:
                tf = d.get(w, 0)
                if not tf:
                    continue
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                score += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))
            if score > 0:
                scored.append((score, i))
        scored.sort(reverse=True)
        idx = sorted(i for _, i in scored[:k])
        return [older[i] for i in idx]

    @staticmethod
    def _pair(t: Turn) -> str:
        acts = t.actions_line()
        return f"Usuário: {t.prompt}\nAssistente: {t.resposta}" + (f"\n{acts}" if acts else "")

    def build_messages(self, mem: ChatMemory, prompt: str) -> list[dict]:
        msgs: list[dict] = [{"role": "system", "content": self.s.system_prompt}]
        if mem.notes:
            msgs.append({"role": "system", "content": "Anotações guardadas desta conversa (fatos, preferências e decisões a lembrar):\n" +
                         "\n".join(f"- {n}" for n in mem.notes)})
        if mem.summary:
            msgs.append({"role": "system", "content": "Resumo da conversa até aqui:\n" + mem.summary})
        n_recent = min(self.s.recent_turns, len(mem.turns)) if self.s.recent_turns > 0 else 0
        recent = mem.turns[len(mem.turns) - n_recent:] if n_recent else []
        older = mem.turns[: len(mem.turns) - n_recent]
        rel = self.retrieve(older, prompt, self.s.retrieve_top_k)
        if rel:
            msgs.append({"role": "system", "content": "Trechos relevantes de mensagens anteriores desta conversa:\n" +
                         "\n---\n".join(self._pair(t) for t in rel)})
        recent_msgs: list[dict] = []
        for t in recent:
            acts = t.actions_line()
            recent_msgs += [{"role": "user", "content": t.prompt},
                            {"role": "assistant", "content": t.resposta + (f"\n{acts}" if acts else "")}]
        budget = self.s.max_context_chars - len(prompt) - sum(len(m["content"]) for m in msgs)
        while recent_msgs and sum(len(m["content"]) for m in recent_msgs) > budget:
            recent_msgs = recent_msgs[2:]
        msgs += recent_msgs
        msgs.append({"role": "user", "content": prompt})
        return msgs

    # ------------------------------------------------------------------ registro / resumo
    def record(self, mem: ChatMemory, task: Task, prompt: str, resposta: str, meta: dict | None = None) -> None:
        mem.turns.append(Turn(doc_id=task.id, prompt=prompt, resposta=resposta,
                              ts=datetime.now(timezone.utc).isoformat(), meta=dict(meta or {})))
        overflow = len(mem.turns) - self.s.max_turns_stored
        if overflow > 0:
            mem.turns = mem.turns[overflow:]
            mem.summarized_upto = max(0, mem.summarized_upto - overflow)
        self.maybe_summarize(mem)

    def maybe_summarize(self, mem: ChatMemory) -> bool:
        n_old = len(mem.turns) - self.s.recent_turns
        if n_old - mem.summarized_upto < self.s.summary_trigger_turns:
            return False
        chunk = mem.turns[mem.summarized_upto:n_old]
        transcript = "\n".join(self._pair(t) for t in chunk)
        msgs = [
            {"role": "system", "content": "Você mantém o resumo de uma conversa entre um usuário e um assistente (que às vezes "
                                          "executa tarefas com ferramentas). Escreva em português, em até 300 palavras, preservando "
                                          "fatos, nomes, números, caminhos de arquivos, decisões, preferências do usuário e o que foi "
                                          "feito ou ficou pendente. Responda só com o resumo."},
            {"role": "user", "content": f"Resumo atual:\n{mem.summary or '(vazio)'}\n\nNovas mensagens a incorporar:\n{transcript}\n\nResumo atualizado:"},
        ]
        try:
            mem.summary = self.llm.chat(msgs, max_tokens=600, temperature=0.1)
            mem.summarized_upto = n_old
            log.info("chat %s: resumo atualizado (%d trocas resumidas)", mem.codigo_chat, n_old)
            return True
        except LLMError as exc:
            log.warning("chat %s: não foi possível resumir agora: %s", mem.codigo_chat, exc)
            return False
