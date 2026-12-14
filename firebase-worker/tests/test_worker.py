"""Testes do worker com backend local (mesma atomicidade do Firebase) e LLM falsa."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from worker.backends.local_backend import LocalBackend  # noqa: E402
from worker.config import Settings  # noqa: E402
from worker.identity import DIGITS, load_or_create_worker_id  # noqa: E402
from worker.llm import LLMError  # noqa: E402
from worker.main import Worker  # noqa: E402
from worker.rag import ChatMemory, RagManager, Turn  # noqa: E402

STATUSES = {"pending": "pending", "processing": "processing", "done": "completed", "error": "error"}


class FakeLLM:
    def __init__(self, fail_times: int = 0, retryable: bool = True):
        self.calls: list[list[dict]] = []
        self.fail_times, self.retryable = fail_times, retryable

    def chat(self, messages, max_tokens=None, temperature=None):
        self.calls.append(messages)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise LLMError("falha simulada", retryable=self.retryable)
        last = messages[-1]["content"]
        if "Resumo atualizado" in last:
            return "RESUMO: " + last[-60:].replace("\n", " ")
        return f"resposta para [{last}]"

    def health(self):
        return True

    def close(self):
        pass


@pytest.fixture
def env(tmp_path):
    s = Settings()
    s.backend, s.local_data_dir = "local", str(tmp_path / "data")
    s.recent_turns, s.retrieve_top_k, s.summary_trigger_turns, s.max_attempts = 3, 2, 2, 3
    backend = LocalBackend(s.local_data_dir, STATUSES, stale_minutes=15)
    llm = FakeLLM()
    return s, backend, llm


def make_worker(s, backend, llm, wid=111111111111111111, concurrency=None):
    return Worker(s, backend, llm, wid, concurrency=concurrency)


def step(w):
    """Uma rodada do worker: assume tarefas e espera as threads terminarem."""
    worked = w.run_once()
    w.wait_idle(10)
    return worked


# ------------------------------------------------------------------ identidade
def test_worker_id_has_18_digits_and_persists(tmp_path):
    f = tmp_path / "id.txt"
    a = load_or_create_worker_id(f)
    b = load_or_create_worker_id(f)
    assert a == b and len(str(a)) == DIGITS and 10 ** 17 <= a < 10 ** 18
    f.write_text("123", encoding="utf-8")  # inválido: regenera
    c = load_or_create_worker_id(f)
    assert len(str(c)) == DIGITS and c != 123


# ------------------------------------------------------------------ fila
def test_claim_is_exclusive_between_workers(env):
    s, backend, llm = env
    task = backend.seed("t1", 10, "olá")
    assert backend.claim(task, 111111111111111111) is True
    assert backend.claim(task, 222222222222222222) is False
    got = backend.get("t1")
    assert got.status == "processing" and got.id_worker == 111111111111111111
    assert backend.find_pending(10) == []


def test_chat_lock_serializes_same_chat(env):
    s, backend, llm = env
    t1 = backend.seed("t1", 10, "primeira")
    t2 = backend.seed("t2", 10, "segunda")
    t3 = backend.seed("t3", 20, "outro chat")
    assert backend.claim(t1, 1) is True
    assert backend.claim(t2, 2) is False        # mesmo chat travado pelo worker 1
    assert backend.claim(t3, 2) is True         # outro chat pode
    backend.complete(t1, 1, "ok", "local://rag/10.json")
    assert backend.claim(t2, 2) is True         # trava liberada


def test_process_flow_sets_response_and_rag_link(env):
    s, backend, llm = env
    backend.seed("t1", 10, "Qual é a capital do Brasil?")
    w = make_worker(s, backend, llm)
    assert step(w) is True
    doc = backend.get("t1")
    assert doc.status == "completed" and doc.id_worker == w.worker_id
    assert doc.data["resposta"].startswith("resposta para [Qual é a capital")
    assert doc.rag_storage_link == "local://rag/10.json"
    mem = json.loads(backend.storage_download("rag/10.json"))
    assert mem["codigo_chat"] == 10 and len(mem["turns"]) == 1 and mem["turns"][0]["doc_id"] == "t1"
    assert step(w) is False               # nada mais pendente


def test_second_message_uses_history_from_link(env):
    s, backend, llm = env
    backend.seed("t1", 10, "Meu nome é Carlos.")
    w = make_worker(s, backend, llm)
    step(w)
    link = backend.get("t1").rag_storage_link
    backend.seed("t2", 10, "Qual é o meu nome?", rag_storage_link=link)   # outro servidor propaga o link
    step(w)
    sent = llm.calls[-1]
    roles = [m["role"] for m in sent]
    assert roles[0] == "system" and roles[-1] == "user"
    assert any(m["role"] == "user" and "Meu nome é Carlos" in m["content"] for m in sent)
    assert any(m["role"] == "assistant" for m in sent)
    mem = json.loads(backend.storage_download("rag/10.json"))
    assert len(mem["turns"]) == 2


def test_history_found_even_without_link(env):
    s, backend, llm = env
    backend.seed("t1", 10, "Gosto de café.")
    w = make_worker(s, backend, llm)
    step(w)
    backend.seed("t2", 10, "Do que eu gosto?")           # sem link: usa o caminho padrão rag/10.json
    step(w)
    assert any("Gosto de café" in m["content"] for m in llm.calls[-1])


def test_summary_and_retrieval(env):
    s, backend, llm = env
    rag = RagManager(backend, s, llm)
    mem = ChatMemory(codigo_chat=5)
    for i in range(8):
        topic = "aquário de peixes tropicais" if i == 1 else f"assunto genérico número {i}"
        mem.turns.append(Turn(f"d{i}", f"Pergunta sobre {topic}", f"Resposta {i}", "2026-01-01T00:00:00+00:00"))
    # recent_turns=3 -> 5 antigas; summary_trigger=2 -> resume
    assert rag.maybe_summarize(mem) is True
    assert mem.summary.startswith("RESUMO:") and mem.summarized_upto == 5
    msgs = rag.build_messages(mem, "me fale mais do aquário e dos peixes tropicais")
    joined = "\n".join(m["content"] for m in msgs if m["role"] == "system")
    assert "Resumo da conversa" in joined
    assert "aquário de peixes tropicais" in joined       # recuperado por sobreposição de palavras
    assert sum(1 for m in msgs if m["role"] == "user") == 3 + 1   # 3 recentes + pergunta atual


def test_context_budget_trims_oldest_recent(env):
    s, backend, llm = env
    s.max_context_chars = 600
    rag = RagManager(backend, s, llm)
    mem = ChatMemory(codigo_chat=7, turns=[Turn(f"d{i}", "x" * 200, "y" * 200, "") for i in range(3)])
    msgs = rag.build_messages(mem, "pergunta")
    assert sum(len(m["content"]) for m in msgs) <= 600 + len("pergunta") + len(s.system_prompt)
    assert msgs[-1] == {"role": "user", "content": "pergunta"}


def test_llm_failure_retries_then_errors(env):
    s, backend, llm = env
    llm.fail_times = 10
    backend.seed("t1", 10, "oi")
    w = make_worker(s, backend, llm)
    step(w)
    d = backend.get("t1")
    assert d.status == "pending" and d.id_worker == 0 and d.tentativas == 1 and "falha simulada" in d.data["erro"]
    step(w)
    assert backend.get("t1").tentativas == 2
    step(w)
    d = backend.get("t1")
    assert d.status == "error" and d.tentativas == 3


def test_non_retryable_llm_error_goes_straight_to_error(env):
    s, backend, llm = env
    llm.fail_times, llm.retryable = 1, False
    backend.seed("t1", 10, "oi")
    step(make_worker(s, backend, llm))
    assert backend.get("t1").status == "error"


def test_reap_stale_returns_task_to_queue(env):
    s, backend, llm = env
    t = backend.seed("t1", 10, "oi")
    assert backend.claim(t, 999999999999999999)
    backend.simulate_stale("t1", minutes=30)
    assert backend.reap_stale(15) == 1
    d = backend.get("t1")
    assert d.status == "pending" and d.id_worker == 0 and d.tentativas == 1
    assert backend.claim(d, 111111111111111111) is True     # trava também foi liberada


def test_requeue_current_on_shutdown(env):
    s, backend, llm = env
    t = backend.seed("t1", 10, "oi")
    w = make_worker(s, backend, llm)
    assert backend.claim(t, w.worker_id)
    w.current = t
    w.requeue_current()
    d = backend.get("t1")
    assert d.status == "pending" and d.id_worker == 0


def test_empty_prompt_is_ignored_not_claimed(env):
    s, backend, llm = env
    backend.seed("vazio", 0, "   ")
    backend.seed("ok", 10, "pergunta real")
    w = make_worker(s, backend, llm)
    assert step(w) is True
    assert backend.get("ok").status == "completed"
    v = backend.get("vazio")
    assert v.status == "pending" and v.id_worker == 0
    assert llm.calls and all("pergunta real" in m["content"] for m in llm.calls[0] if m["role"] == "user")


def test_firebase_backend_link_parsing():
    pytest.importorskip("google.cloud.firestore", reason="modo Firebase: bibliotecas de requirements-firebase.txt")
    from worker.backends.firebase_backend import FirebaseBackend
    fb = FirebaseBackend.__new__(FirebaseBackend)
    assert fb.link_to_path("https://firebasestorage.googleapis.com/v0/b/x.appspot.com/o/rag%2F10.json?alt=media&token=abc") == "rag/10.json"
    assert fb.link_to_path("gs://x.appspot.com/rag/10.json") == "rag/10.json"
    assert fb.link_to_path("https://storage.googleapis.com/x.appspot.com/rag/10.json") == "rag/10.json"
    assert fb.link_to_path("") is None and fb.link_to_path("https://example.com/a") is None


def test_concurrency_processes_two_chats_in_parallel(env):
    import threading, time as _t
    s, backend, llm = env

    class SlowLLM(FakeLLM):
        def __init__(self):
            super().__init__(); self.in_flight = 0; self.max_in_flight = 0; self._lk = threading.Lock()
        def chat(self, messages, max_tokens=None, temperature=None):
            with self._lk:
                self.in_flight += 1; self.max_in_flight = max(self.max_in_flight, self.in_flight)
            _t.sleep(0.3)
            try:
                return super().chat(messages, max_tokens, temperature)
            finally:
                with self._lk:
                    self.in_flight -= 1

    slow = SlowLLM()
    backend.seed("a", 10, "primeira"); backend.seed("b", 20, "segunda"); backend.seed("c", 30, "terceira")
    w = make_worker(s, backend, slow, concurrency=2)
    assert w.run_once() is True
    assert w.active_count == 2                      # dois slots ocupados, o terceiro espera
    assert w.run_once() is False                    # sem slot livre
    assert w.wait_idle(10)
    assert step(w) is True and w.wait_idle(10)      # terceira tarefa
    assert all(backend.get(i).status == "completed" for i in ("a", "b", "c"))
    assert slow.max_in_flight == 2


# ------------------------------------------------------------------ menu de modelos
def test_model_menu_choice_and_defaults(tmp_path):
    from worker.model_menu import choose_model, list_models, pick_by_choice
    s = Settings()
    s.models_dir = str(tmp_path)
    (tmp_path / "b-Q6_K.gguf").write_bytes(b"x" * 10)
    (tmp_path / "a-Q4_K_M.gguf").write_bytes(b"x" * 20)
    (tmp_path / "nao-e-modelo.txt").write_bytes(b"x")
    models = list_models(tmp_path)
    assert [m.name for m in models] == ["a-Q4_K_M.gguf", "b-Q6_K.gguf"]
    s.gguf_file = "b-Q6_K.gguf"
    assert choose_model(s, interactive=False).name == "b-Q6_K.gguf"          # sem menu: padrao
    assert choose_model(s, choice="1").name == "a-Q4_K_M.gguf"               # numero
    assert choose_model(s, choice="q6_k").name == "b-Q6_K.gguf"              # trecho unico
    assert choose_model(s, choice="").name == "b-Q6_K.gguf"                  # vazio = padrao
    with pytest.raises(ValueError):
        choose_model(s, choice="9")
    with pytest.raises(ValueError):
        choose_model(s, choice="gguf")                                       # trecho ambiguo
    s.gguf_file = "inexistente.gguf"
    assert choose_model(s, interactive=False).name == "a-Q4_K_M.gguf"       # padrao ausente: primeiro da lista
    assert pick_by_choice(models, "2", models[0]).name == "b-Q6_K.gguf"


def test_model_menu_no_models(tmp_path):
    from worker.model_menu import choose_model
    s = Settings(); s.models_dir = str(tmp_path / "vazio")
    with pytest.raises(FileNotFoundError):
        choose_model(s, interactive=False)


def test_model_menu_interactive_reads_answer(tmp_path, monkeypatch):
    import io
    from worker import model_menu
    s = Settings(); s.models_dir = str(tmp_path); s.gguf_file = "b.gguf"
    (tmp_path / "a.gguf").write_bytes(b"x"); (tmp_path / "b.gguf").write_bytes(b"x")
    answers = iter(["9", "1"])                                                # invalida, depois valida
    monkeypatch.setattr(model_menu, "_read_line_with_timeout", lambda prompt, t: next(answers))
    monkeypatch.setattr(model_menu, "gpu_free_gib", lambda: 20.0)
    out = io.StringIO()
    picked = model_menu.choose_model(s, interactive=True, out=out)
    assert picked.name == "a.gguf"
    text = out.getvalue()
    assert "[1] a.gguf" in text and "[2] b.gguf" in text and "<- padrão" in text and "opção inválida" in text


def test_main_parse_args():
    from worker.main import parse_args
    a = parse_args(["--model", "2"]); assert a.model == "2" and a.no_menu is False
    a = parse_args(["--no-menu"]); assert a.no_menu is True and a.model is None
    a = parse_args([]); assert a.model is None


def test_model_menu_multiple_dirs(tmp_path):
    from worker.model_menu import choose_model, list_models
    d1, d2 = tmp_path / "um", tmp_path / "dois"; d1.mkdir(); d2.mkdir()
    (d1 / "q6.gguf").write_bytes(b"1"); (d1 / "repetido.gguf").write_bytes(b"1")
    (d2 / "q4.gguf").write_bytes(b"2"); (d2 / "repetido.gguf").write_bytes(b"22")
    s = Settings(); s.models_dir = f"{d1};{d2};{tmp_path / 'nao-existe'}"
    assert [p.name for p in list_models(s.models_dirs)] == ["q4.gguf", "q6.gguf", "repetido.gguf"]
    assert list_models(s.models_dirs)[2].parent == d1                 # nome repetido: vale a primeira pasta
    s.gguf_file = "q4.gguf"
    assert s.resolved_model_path == d2 / "q4.gguf"                    # padrao encontrado na segunda pasta
    assert choose_model(s, interactive=False) == d2 / "q4.gguf"
    s.gguf_file = "inexistente.gguf"
    assert s.resolved_model_path == d1 / "inexistente.gguf"           # ausente: aponta para a primeira pasta


def test_engine_args_gpu_overflow_modes(tmp_path):
    from worker.engine_boot import EngineProcess
    s = Settings(); s.models_dir = str(tmp_path); s.gguf_file = "m.gguf"
    (tmp_path / "m.gguf").write_bytes(b"x")
    s.gpu_overflow = "cpu"
    e = EngineProcess(s)
    args = e.build_args()
    assert "-ngl" not in args and "GGML_CUDA_ENABLE_UNIFIED_MEMORY" not in e.build_env()   # -ngl automatico (fit)
    s.gpu_overflow = "ram"
    args = e.build_args()
    assert args[args.index("-ngl") + 1] == "999" and e.build_env()["GGML_CUDA_ENABLE_UNIFIED_MEMORY"] == "1"
    assert "-fa" in args and args[args.index("-np") + 1] == str(s.llamacpp_parallel)
