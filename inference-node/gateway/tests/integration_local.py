"""Teste de integração local (não é coletado pelo pytest): exercita gateway + exemplo de servidor 1
contra um motor real (llama-server ou vLLM) já em execução.

Pré-requisitos em execução: motor em ENGINE_URL, gateway em GW, servidor 1 de exemplo em S1.
Uso: python tests/integration_local.py
"""
from __future__ import annotations

import json
import os
import sys
import time

import httpx

GW = os.environ.get("GW", "http://127.0.0.1:8090")
S1 = os.environ.get("S1", "http://127.0.0.1:9000")
KEY = os.environ.get("KEY", "chave-de-teste-local-0123456789")
AUTH = {"Authorization": f"Bearer {KEY}"}
c = httpx.Client(timeout=120)
failures: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'OK ' if cond else 'FALHA'}] {name}" + (f" -> {detail}" if detail else ""))
    if not cond:
        failures.append(name)


def wait_http(url: str, timeout: float = 60, **kw) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if c.get(url, **kw).status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(1)
    raise SystemExit(f"{url} não respondeu em {timeout}s")


def wait_result(job_id: str, timeout: float = 180) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = c.get(f"{S1}/result/{job_id}").json()
        if r.get("status") != "pending":
            return r
        time.sleep(0.5)
    raise SystemExit(f"resultado de {job_id} não chegou em {timeout}s")


print("== aguardando gateway e servidor 1")
wait_http(f"{GW}/healthz")
wait_http(f"{S1}/nodes")
time.sleep(1.5)  # primeira checagem de saúde do pool

print("== 1) saúde do nó e visão do servidor 1")
h = c.get(f"{GW}/v1/health", headers=AUTH).json()
check("gateway /v1/health status ok", h["status"] == "ok", f"engine={h['engine']} capacity={h['capacity']}")
nodes = c.get(f"{S1}/nodes").json()
n1 = next(n for n in nodes if n["name"] == "node1")
n2 = next(n for n in nodes if n["name"] == "node2")
check("servidor 1 vê node1 saudável", n1["healthy"] is True, str(n1["capacity"]))
check("servidor 1 vê node2 (inexistente) como fora", n2["healthy"] is False, str(n2["last_error"]))

print("== 2) fluxo completo: /ask -> nó -> callback -> resultado + débito de créditos")
credits_before = c.get(f"{S1}/users/alice").json()["credits"]
t0 = time.time()
r = c.post(f"{S1}/ask", json={"user_id": "alice", "message": "Responda em uma frase: qual é a capital do Brasil?", "max_tokens": 60})
check("POST /ask aceito", r.status_code == 200, r.text[:200])
ask = r.json()
check("job foi para o node1 (failover pulou node2)", ask["node"] == "node1", f"attempts={ask['attempts']}")
res = wait_result(ask["job_id"])
elapsed = time.time() - t0
check("resultado entregue via callback", res.get("status") == "ok", f"{elapsed:.1f}s | {res.get('answer', '')[:120]!r}")
check("resposta menciona Brasília", "bras" in res.get("answer", "").lower())
credits_after = c.get(f"{S1}/users/alice").json()["credits"]
check("créditos debitados", credits_after < credits_before, f"{credits_before} -> {credits_after} (custo {res.get('cost')}, tokens {res.get('tokens')})")
check("tok/s informado", res.get("tokens_per_second", 0) > 0, f"{res.get('tokens_per_second')} tok/s")

print("== 3) usuário sem créditos é barrado no servidor 1")
r = c.post(f"{S1}/ask", json={"user_id": "carol", "message": "oi"})
check("usuário desconhecido -> 404", r.status_code == 404)

print("== 4) saturação: MAX_ACTIVE=2 + MAX_QUEUE=2 -> 5º pedido recebe 503 no servidor 1")
accepted, rejected = [], []
for i in range(5):
    r = c.post(f"{S1}/ask", json={"user_id": "alice", "message": f"Escreva um parágrafo sobre o número {i}.", "max_tokens": 120})
    (accepted if r.status_code == 200 else rejected).append((r.status_code, r.json()))
cap = c.get(f"{GW}/v1/capacity", headers=AUTH).json()
check("4 aceitos e 1 rejeitado com 503", len(accepted) == 4 and len(rejected) == 1 and rejected[0][0] == 503,
      f"aceitos={len(accepted)} rejeitados={[s for s, _ in rejected]} capacidade={cap}")
check("nó reporta accepting=false enquanto lotado", cap["accepting"] is False, str(cap))
results = [wait_result(a[1]["job_id"]) for a in accepted]
check("os 4 jobs aceitos concluíram", all(r.get("status") == "ok" for r in results), f"tok/s: {[r.get('tokens_per_second') for r in results]}")
cap = c.get(f"{GW}/v1/capacity", headers=AUTH).json()
check("capacidade liberada após conclusão", cap["active"] == 0 and cap["queued"] == 0 and cap["accepting"], str(cap))

print("== 5) streaming via servidor 1 (/stream -> nó /v1/chat/completions)")
pieces = []
with c.stream("POST", f"{S1}/stream", json={"user_id": "alice", "message": "Conte de um a cinco, só os números.", "max_tokens": 40}) as r:
    check("stream HTTP 200 text/event-stream", r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream"))
    for line in r.iter_lines():
        if line.startswith("data:") and line[5:].strip() != "[DONE]":
            pieces.append(line[5:].strip())
check("stream entregou tokens", len(pieces) >= 3, f"{len(pieces)} pedaços: {''.join(pieces)[:80]!r}")

print("== 6) cancelamento de job em geração direto no nó")
r = c.post(f"{GW}/v1/jobs", headers=AUTH, json={"job_id": "cancel-me", "user_id": "u", "messages": [{"role": "user", "content": "Escreva um texto muito longo sobre o oceano."}], "params": {"max_tokens": 1500}})
check("job longo aceito", r.status_code == 202, r.text[:120])
time.sleep(1.5)
st = c.get(f"{GW}/v1/jobs/cancel-me", headers=AUTH).json()["status"]
r = c.delete(f"{GW}/v1/jobs/cancel-me", headers=AUTH)
time.sleep(0.5)
final = c.get(f"{GW}/v1/jobs/cancel-me", headers=AUTH).json()
check("cancelado durante a geração", st == "running" and r.status_code == 200 and final["status"] == "cancelled", f"antes={st} depois={final['status']} erro={final.get('error')}")
cap = c.get(f"{GW}/v1/capacity", headers=AUTH).json()
check("slot liberado após cancelar", cap["active"] == 0, str(cap))

print("== 7) segurança: sem chave -> 401; métricas disponíveis")
check("sem chave -> 401", c.get(f"{GW}/v1/health").status_code == 401)
m = c.get(f"{GW}/metrics", headers=AUTH).text
check("métricas Prometheus", 'node_jobs_total{status="completed"}' in m and "node_completion_tokens_total" in m)

print()
if failures:
    print(f"FALHAS ({len(failures)}): " + "; ".join(failures))
    sys.exit(1)
print("INTEGRAÇÃO OK: todos os passos passaram")
