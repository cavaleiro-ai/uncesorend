"""Benchmark de concorrência do nó: envia N jobs simultâneos e mede latência e throughput.

Uso: python scripts/benchmark.py --url https://node1.exemplo.com --key CHAVE --jobs 16 --max-tokens 256
Só depende de httpx.
"""
from __future__ import annotations

import argparse
import asyncio
import statistics
import time
import uuid

import httpx

PROMPTS = [
    "Explique em um parágrafo o que é aprendizado de máquina.",
    "Escreva uma lista de cinco dicas para dormir melhor.",
    "Resuma a história da internet em poucas frases.",
    "Descreva o ciclo da água para uma criança de dez anos.",
]


async def run_job(client: httpx.AsyncClient, url: str, headers: dict, i: int, max_tokens: int) -> dict:
    job_id = f"bench-{uuid.uuid4().hex[:12]}"
    t0 = time.perf_counter()
    r = await client.post(f"{url}/v1/jobs", headers=headers, json={
        "job_id": job_id, "user_id": f"bench-{i}",
        "messages": [{"role": "user", "content": PROMPTS[i % len(PROMPTS)]}],
        "params": {"max_tokens": max_tokens},
    })
    if r.status_code not in (200, 202):
        return {"ok": False, "error": f"submit HTTP {r.status_code}: {r.text[:120]}"}
    while True:
        await asyncio.sleep(0.5)
        d = (await client.get(f"{url}/v1/jobs/{job_id}", headers=headers)).json()
        if d["status"] in ("completed", "failed", "cancelled"):
            break
    total = time.perf_counter() - t0
    if d["status"] != "completed":
        return {"ok": False, "error": str(d.get("error"))}
    res = d["result"]
    return {"ok": True, "latency_s": total, "tokens": res["usage"]["completion_tokens"],
            "queued_ms": res["timings"]["queued_ms"], "tps": res["timings"]["tokens_per_second"]}


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--jobs", type=int, default=16)
    ap.add_argument("--max-tokens", type=int, default=256)
    args = ap.parse_args()
    url = args.url.rstrip("/")
    headers = {"Authorization": f"Bearer {args.key}"}
    async with httpx.AsyncClient(timeout=600) as client:
        cap = (await client.get(f"{url}/v1/capacity", headers=headers)).json()
        print("capacidade do nó:", cap)
        t0 = time.perf_counter()
        results = await asyncio.gather(*(run_job(client, url, headers, i, args.max_tokens) for i in range(args.jobs)))
        wall = time.perf_counter() - t0
    ok = [r for r in results if r["ok"]]
    bad = [r for r in results if not r["ok"]]
    print(f"\njobs: {args.jobs}  concluídos: {len(ok)}  falhas: {len(bad)}  tempo total: {wall:.1f}s")
    if ok:
        toks = sum(r["tokens"] for r in ok)
        lat = [r["latency_s"] for r in ok]
        print(f"tokens gerados: {toks}  throughput agregado: {toks / wall:.1f} tok/s")
        print(f"latência por job: média {statistics.mean(lat):.1f}s  p50 {statistics.median(lat):.1f}s  máx {max(lat):.1f}s")
        print(f"tok/s por job (média): {statistics.mean(r['tps'] for r in ok):.1f}")
        print(f"espera na fila (média): {statistics.mean(r['queued_ms'] for r in ok):.0f} ms")
    for r in bad[:5]:
        print("falha:", r["error"])


if __name__ == "__main__":
    asyncio.run(main())
