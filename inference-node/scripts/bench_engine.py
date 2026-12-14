"""Benchmark direto do motor (llama-server/vLLM, API OpenAI): mede tokens/s de prompt e de geração
sob concorrência, usando os timings reportados pelo motor e o tempo de parede.

Uso: python scripts/bench_engine.py --url http://127.0.0.1:8182 --conc 1,4,8 --max-tokens 256 [--prompt-tokens 1500]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time

import httpx

BASE_TEXT = (
    "A história da computação começa muito antes dos computadores eletrônicos. Ábacos, réguas de cálculo e "
    "máquinas mecânicas de calcular abriram caminho para as ideias de Babbage e Lovelace no século XIX. "
)


def make_prompt(approx_tokens: int, i: int) -> str:
    # ~4 caracteres por token em português; repete texto para atingir o tamanho pedido
    reps = max(1, (approx_tokens * 4) // len(BASE_TEXT))
    body = (BASE_TEXT * reps)[: approx_tokens * 4]
    return f"[pedido {i}] Leia o texto e depois escreva um resumo detalhado em vários parágrafos.\n\n{body}"


async def one(client: httpx.AsyncClient, url: str, i: int, prompt_tokens: int, max_tokens: int) -> dict:
    t0 = time.perf_counter()
    r = await client.post(f"{url}/v1/chat/completions", json={
        "model": "dolphin",
        "messages": [{"role": "user", "content": make_prompt(prompt_tokens, i)}],
        "max_tokens": max_tokens, "temperature": 0.15, "seed": i,
    })
    wall = time.perf_counter() - t0
    d = r.json()
    t = d.get("timings") or {}
    u = d.get("usage") or {}
    return {
        "wall": wall,
        "prompt_n": int(t.get("prompt_n") or u.get("prompt_tokens") or 0),
        "gen_n": int(t.get("predicted_n") or u.get("completion_tokens") or 0),
        "prompt_ms": float(t.get("prompt_ms") or 0), "gen_ms": float(t.get("predicted_ms") or 0),
    }


async def run_level(url: str, conc: int, prompt_tokens: int, max_tokens: int) -> dict:
    async with httpx.AsyncClient(timeout=1800) as client:
        t0 = time.perf_counter()
        res = await asyncio.gather(*(one(client, url, i, prompt_tokens, max_tokens) for i in range(conc)))
        wall = time.perf_counter() - t0
    p = sum(r["prompt_n"] for r in res)
    g = sum(r["gen_n"] for r in res)
    return {
        "conc": conc, "wall_s": wall, "prompt_tokens": p, "gen_tokens": g,
        "prompt_tps_agg": p / wall, "gen_tps_agg": g / wall,
        "gen_tps_per_req": statistics.mean(r["gen_n"] / (r["gen_ms"] / 1000) for r in res if r["gen_ms"]),
        "prompt_tps_per_req": statistics.mean(r["prompt_n"] / (r["prompt_ms"] / 1000) for r in res if r["prompt_ms"]),
        "latency_mean_s": statistics.mean(r["wall"] for r in res),
    }


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--conc", default="1,4,8")
    ap.add_argument("--max-tokens", type=int, default=256)
    ap.add_argument("--prompt-tokens", type=int, default=60)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    url = a.url.rstrip("/")
    # aquecimento
    await run_level(url, 1, 30, 16)
    out = []
    for c in (int(x) for x in a.conc.split(",")):
        r = await run_level(url, c, a.prompt_tokens, a.max_tokens)
        out.append(r)
        print(f"conc={c:>2}  prompt={r['prompt_tokens']:>6} tok  gen={r['gen_tokens']:>6} tok  wall={r['wall_s']:6.1f}s  "
              f"| agregado: prompt {r['prompt_tps_agg']:7.1f} tok/s, geração {r['gen_tps_agg']:6.1f} tok/s "
              f"| por requisição: geração {r['gen_tps_per_req']:5.1f} tok/s, latência {r['latency_mean_s']:5.1f}s", flush=True)
    if a.json:
        print(json.dumps(out, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
