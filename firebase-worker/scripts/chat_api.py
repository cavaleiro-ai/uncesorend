"""Cliente de linha de comando da API direta do worker (BACKEND=api): chat com memória e AGENTE com ferramentas.

Uso (na pasta firebase-worker, com o venv e o worker iniciado em modo api):
    python scripts/chat_api.py --chat 1001 "Olá, quem é você?"                 # chat simples (memória por chat)
    python scripts/chat_api.py --chat 1001 --stream "Repita a minha primeira pergunta"
    python scripts/chat_api.py --chat 1001 --memory | --forget                 # ver / apagar a memória do chat
    python scripts/chat_api.py --health                                        # estado e capacidade do worker

    python scripts/chat_api.py --agent --chat 2001 "Crie um script Python que liste os 5 maiores arquivos da pasta e rode-o"
    python scripts/chat_api.py --agent --tools                                 # ferramentas disponíveis no worker
    python scripts/chat_api.py --agent --continue RUN_ID --output "resultado"  # devolver o resultado de uma ferramenta SUA
    opções do agente: --steps N  --no-verify  --allow shell,python  --workspace nome  --no-stream  --system "perfil"

URL e chave vêm do worker.env (API_PORT / API_KEY); use --url e --key para falar com um worker em outro PC.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from worker.config import Settings  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
except Exception:  # noqa: BLE001
    pass


def _short(obj, n: int = 160) -> str:
    s = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    s = s.replace("\n", "⏎ ")
    return s if len(s) <= n else s[: n - 1] + "…"


def _print_events(r: httpx.Response) -> dict | None:
    """Mostra os eventos SSE do agente de forma legível; devolve o payload de done/needs_tool/error."""
    kind, last = None, None
    for line in r.iter_lines():
        if line.startswith("event:"):
            kind = line[6:].strip()
            continue
        if not line.startswith("data:"):
            continue
        d = json.loads(line[5:])
        if kind == "start":
            print(f"▶ execução {d['run_id']} · worker {d['worker_id']} · até {d['max_steps']} passos · ferramentas: {', '.join(d['tools'])}")
            print(f"  pasta de trabalho: {d['workspace']}")
        elif kind == "step":
            print(f"\n── passo {d['step']} ──")
        elif kind == "text":
            if d["content"].replace(chr(96), "").strip() or not d["content"].strip():
                print(d["content"], end="", flush=True)
        elif kind == "tool_call":
            print(f"\n  ⚙ {d['name']} {_short(d['arguments'], 300)}" + ("   [ferramenta do CLIENTE]" if d.get("client") else ""))
        elif kind == "tool_result":
            print(f"  ↳ {'ok' if d['ok'] else 'ERRO'} em {d['duration_ms']} ms: {_short(d['output'], 400)}" + ("  (repetido!)" if d.get("repeated") else ""))
        elif kind == "verify":
            print(f"\n  ✔ autoverificação: {d['result']}")
        elif kind == "format_error":
            print(f"\n  ⚠ formato inválido devolvido ao modelo: {'; '.join(d['errors'])}")
        elif kind == "max_steps":
            print("\n  ⚠ limite de passos atingido: pedindo resumo")
        elif kind in ("done", "needs_tool", "error"):
            last = (kind, d)
    print()
    return {"kind": last[0], **last[1]} if last else None


def _finish_agent(d: dict, started: float) -> int:
    kind = d.pop("kind", d.get("status"))
    if kind == "error" or d.get("status") == "error":
        print(f"✖ erro: {d.get('detail') or d.get('warnings')}")
        return 1
    if d.get("status") == "needs_tool":
        p = d["pending_tool_call"]
        print("⏸ O agente precisa que VOCÊ execute uma ferramenta sua e devolva o resultado:")
        print(f"   ferramenta: {p['name']}\n   argumentos: {json.dumps(p['arguments'], ensure_ascii=False)}")
        print(f"   depois rode: python scripts/chat_api.py --agent --continue {p['run_id']} --output \"<resultado>\"  (ou --fail)")
        return 0
    t = d.get("timings", {})
    n = len([s for s in d.get("steps", []) if s.get("tool")])
    print(f"══ {d.get('status')} em {time.perf_counter() - started:.1f}s · {n} chamada(s) de ferramenta · usadas: "
          f"{', '.join(d.get('tools_used') or []) or 'nenhuma'} · LLM {t.get('llm_ms', 0) / 1000:.1f}s · ferramentas {t.get('tools_ms', 0) / 1000:.1f}s ══")
    for w in d.get("warnings") or []:
        print(f"  ⚠ {w}")
    return 0


def main() -> int:
    s = Settings.load()
    host = "127.0.0.1" if s.api_host in ("0.0.0.0", "") else s.api_host
    ap = argparse.ArgumentParser(description="Cliente da API direta do worker (chat e agente)")
    ap.add_argument("prompt", nargs="?", help="mensagem (chat) ou tarefa (--agent)")
    ap.add_argument("--chat", type=int, default=1001, help="codigo_chat (inteiro que identifica a conversa)")
    ap.add_argument("--url", default=f"http://{host}:{s.api_port}", help="base da API (padrão: worker.env)")
    ap.add_argument("--key", default=s.api_key, help="API_KEY (padrão: worker.env)")
    ap.add_argument("--stream", action="store_true", help="chat: mostrar a resposta aparecendo (SSE)")
    ap.add_argument("--no-stream", action="store_true", help="agente: esperar e imprimir o JSON final em vez dos eventos")
    ap.add_argument("--system", default=None, help="system prompt (perfil) só para este pedido")
    ap.add_argument("--max-tokens", type=int, default=None)
    ap.add_argument("--memory", action="store_true", help="mostrar a memória do chat")
    ap.add_argument("--forget", action="store_true", help="apagar a memória do chat")
    ap.add_argument("--health", action="store_true", help="estado do worker")
    ap.add_argument("--timeout", type=float, default=1800.0)
    ag = ap.add_argument_group("agente")
    ag.add_argument("--agent", action="store_true", help="enviar como TAREFA para o agente (POST /v1/agent)")
    ag.add_argument("--tools", action="store_true", help="listar as ferramentas do agente")
    ag.add_argument("--steps", type=int, default=None, help="máximo de passos (padrão: AGENT_MAX_STEPS do worker)")
    ag.add_argument("--no-verify", action="store_true", help="sem o passo de autoverificação")
    ag.add_argument("--allow", default=None, help="só estas ferramentas (CSV), ex.: read_file,list_dir")
    ag.add_argument("--workspace", default=None, help="subpasta da pasta de trabalho para esta tarefa")
    ag.add_argument("--continue", dest="run_id", default=None, help="run_id de uma execução pausada (needs_tool)")
    ag.add_argument("--output", default="", help="resultado da sua ferramenta para --continue")
    ag.add_argument("--fail", action="store_true", help="marcar o resultado de --continue como falha")
    a = ap.parse_args()

    headers = {"Authorization": f"Bearer {a.key}"} if a.key else {}
    with httpx.Client(base_url=a.url.rstrip("/"), headers=headers, timeout=httpx.Timeout(a.timeout, connect=10)) as c:
        try:
            if a.health:
                print(json.dumps(c.get("/v1/health").json(), ensure_ascii=False, indent=2))
                return 0
            if a.tools:
                print(json.dumps(c.get("/v1/agent/tools").json(), ensure_ascii=False, indent=2))
                return 0
            if a.memory:
                r = c.get(f"/v1/memory/{a.chat}")
                print(json.dumps(r.json(), ensure_ascii=False, indent=2))
                return 0 if r.status_code == 200 else 1
            if a.forget:
                print(json.dumps(c.delete(f"/v1/memory/{a.chat}").json(), ensure_ascii=False))
                return 0

            # ---------------- agente
            if a.run_id:
                body = {"ok": not a.fail, "output": a.output, "stream": not a.no_stream}
                started = time.perf_counter()
                if a.no_stream:
                    r = c.post(f"/v1/agent/{a.run_id}/continue", json=body)
                    print(json.dumps(r.json(), ensure_ascii=False, indent=2))
                    return 0 if r.status_code == 200 else 1
                with c.stream("POST", f"/v1/agent/{a.run_id}/continue", json=body) as r:
                    if r.status_code != 200:
                        r.read()
                        print(f"HTTP {r.status_code}: {r.text}")
                        return 1
                    last = _print_events(r)
                return _finish_agent(last, started) if last else 1
            if a.agent:
                if not a.prompt:
                    ap.error("informe a tarefa, ex.: --agent --chat 2001 \"Liste os arquivos .txt e some os tamanhos\"")
                body: dict = {"codigo_chat": a.chat, "task": a.prompt, "stream": not a.no_stream, "verify": not a.no_verify}
                if a.steps:
                    body["max_steps"] = a.steps
                if a.allow:
                    body["allowed_tools"] = [x.strip() for x in a.allow.split(",") if x.strip()]
                if a.workspace:
                    body["workspace"] = a.workspace
                if a.system is not None:
                    body["system_prompt"] = a.system
                if a.max_tokens:
                    body["max_tokens"] = a.max_tokens
                started = time.perf_counter()
                if a.no_stream:
                    r = c.post("/v1/agent", json=body)
                    print(json.dumps(r.json(), ensure_ascii=False, indent=2))
                    return 0 if r.status_code == 200 else 1
                with c.stream("POST", "/v1/agent", json=body) as r:
                    if r.status_code != 200:
                        r.read()
                        print(f"HTTP {r.status_code}: {r.text}")
                        return 1
                    last = _print_events(r)
                return _finish_agent(last, started) if last else 1

            # ---------------- chat
            if not a.prompt:
                ap.error("informe a mensagem (ou --health / --memory / --forget / --agent --tools)")
            body = {"codigo_chat": a.chat, "prompt": a.prompt}
            if a.system is not None:
                body["system_prompt"] = a.system
            if a.max_tokens:
                body["max_tokens"] = a.max_tokens
            t0 = time.perf_counter()
            if a.stream:
                body["stream"] = True
                done = None
                with c.stream("POST", "/v1/chat", json=body) as r:
                    if r.status_code != 200:
                        r.read()
                        print(f"HTTP {r.status_code}: {r.text}")
                        return 1
                    kind = None
                    for line in r.iter_lines():
                        if line.startswith("event:"):
                            kind = line[6:].strip()
                        elif line.startswith("data:"):
                            data = json.loads(line[5:])
                            if kind == "delta":
                                print(data["content"], end="", flush=True)
                            elif kind == "done":
                                done = data
                            elif kind == "error":
                                print(f"\n[erro da LLM] {data.get('detail')}")
                                return 1
                print()
                if done:
                    t = done["timings"]
                    print(f"--- {t['generation_ms'] / 1000:.1f}s de geração, {t['queued_ms']} ms em fila, "
                          f"memória com {done['memory']['turns']} trocas (worker {done['worker_id']})")
                return 0
            r = c.post("/v1/chat", json=body)
            if r.status_code != 200:
                print(f"HTTP {r.status_code}: {r.text}")
                return 1
            d = r.json()
            print(d["resposta"])
            t = d["timings"]
            print(f"--- {t['generation_ms'] / 1000:.1f}s de geração, {t['queued_ms']} ms em fila, "
                  f"memória com {d['memory']['turns']} trocas (worker {d['worker_id']}); total {time.perf_counter() - t0:.1f}s")
            return 0
        except httpx.HTTPError as exc:
            print(f"[erro] não consegui falar com a API em {a.url}: {exc!r}\n"
                  "       o worker está rodando em modo api? (start.bat -> Iniciar; BACKEND=api no worker.env)")
            return 1


if __name__ == "__main__":
    sys.exit(main())
