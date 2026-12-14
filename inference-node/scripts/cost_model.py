"""Modelo de custo e receita do nó de inferência: capacidade de tokens por hora, custo por 1M tokens,
receita, lucro e ponto de equilíbrio por configuração de hardware.

Uso: python scripts/cost_model.py [--in 1500] [--out 300] [--price-in 0.20] [--price-out 0.90] [--md]
Edite CONFIGS abaixo para incluir outra máquina. Números "medido" vêm de scripts/bench_engine.py
na RTX 3090 deste projeto (14/09/2026); "estimado" = extrapolação explicada no relatório.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass

HOURS_MONTH = 730


@dataclass
class Config:
    name: str
    price_hr: float          # US$/hora da máquina
    engine: str              # motor/quantização
    conc: int                # conversas simultâneas usadas na medição/estimativa
    decode_single: float     # tok/s de geração com 1 conversa
    decode_agg: float        # tok/s de geração agregados com `conc` conversas
    prefill_agg: float       # tok/s de leitura de prompt agregados
    basis: str               # "medido" | "estimado"


CONFIGS = [
    Config("1x RTX 3090 · 64 GB · Xeon E5-2693 v3", 0.177, "llama.cpp Q6_K (4 slots)", 4, 36.4, 99.4, 795, "medido"),
    Config("1x RTX 3090 · 64 GB · Xeon E5-2693 v3", 0.177, "llama.cpp Q4_K_M (8 slots)", 8, 49.1, 164.9, 850, "medido*"),
    Config("2x RTX 3090 · 129 GB · Xeon E5-2696 v3", 0.317, "llama.cpp Q6_K (8 slots, split)", 8, 36.0, 150.0, 1100, "estimado"),
    Config("2x RTX 3090 · 129 GB · Xeon E5-2696 v3", 0.317, "vLLM FP8 (16 seqs, TP=2)", 16, 55.0, 350.0, 2000, "estimado"),
    Config("1x RTX 4090 · 64 GB", 0.451, "llama.cpp Q6_K (4 slots)", 4, 46.0, 150.0, 1100, "estimado"),
    Config("1x RTX 4090 · 64 GB", 0.451, "llama.cpp Q4_K_M (8 slots)", 8, 62.0, 280.0, 1300, "estimado"),
]


def fmt_k(n: float) -> str:
    return f"{n / 1000:,.0f} mil" if n < 1_000_000 else f"{n / 1_000_000:,.2f} M"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="tok_in", type=int, default=1500, help="tokens de entrada por requisição")
    ap.add_argument("--out", dest="tok_out", type=int, default=300, help="tokens de saída por requisição")
    ap.add_argument("--price-in", type=float, default=0.20, help="US$ por 1M tokens de entrada cobrados")
    ap.add_argument("--price-out", type=float, default=0.90, help="US$ por 1M tokens de saída cobrados")
    ap.add_argument("--util", default="25,50,100", help="ocupações (%%) para as colunas de lucro")
    ap.add_argument("--engine", default="", help="filtra configurações cujo motor contém este texto (ex.: Q6_K)")
    a = ap.parse_args()
    utils = [int(u) for u in a.util.split(",")]
    global CONFIGS
    if a.engine:
        CONFIGS = [c for c in CONFIGS if a.engine.lower() in c.engine.lower()]

    print(f"Perfil de requisição: {a.tok_in} tokens de entrada + {a.tok_out} de saída | "
          f"preço de venda: US$ {a.price_in:.2f}/M entrada, US$ {a.price_out:.2f}/M saída | mês = {HOURS_MONTH} h\n")

    # ---- Tabela 1: capacidade por hora ----
    print("### Capacidade por hora (máquina 100% ocupada)\n")
    print("| Configuração | Motor | Base | Só saída (tok/h) | Só entrada (tok/h) | Perfil misto: req/h | entrada/h | saída/h |")
    print("|---|---|---|---:|---:|---:|---:|---:|")
    rows = []
    for c in CONFIGS:
        sec_per_req = a.tok_in / c.prefill_agg + a.tok_out / c.decode_agg   # tempo de GPU por requisição, saturado
        req_h = 3600 / sec_per_req
        in_h, out_h = req_h * a.tok_in, req_h * a.tok_out
        rows.append((c, req_h, in_h, out_h))
        print(f"| {c.name} | {c.engine} | {c.basis} | {fmt_k(c.decode_agg * 3600)} | {fmt_k(c.prefill_agg * 3600)} | "
              f"{req_h:,.0f} | {fmt_k(in_h)} | {fmt_k(out_h)} |")

    # ---- Tabela 2: custo por token ----
    print("\n### Custo por 1M tokens (perfil misto, 100% ocupada)\n")
    print("| Configuração | Motor | US$/h | US$/mês | Custo por req. | US$ por 1M tokens (entrada+saída) | Custo p/ 1M só saída |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for c, req_h, in_h, out_h in rows:
        cost_req = c.price_hr / req_h
        cost_per_m = c.price_hr / ((in_h + out_h) / 1e6)
        cost_out_only = c.price_hr / (c.decode_agg * 3600 / 1e6)
        print(f"| {c.name} | {c.engine} | {c.price_hr:.3f} | {c.price_hr * HOURS_MONTH:,.0f} | "
              f"{cost_req * 100:.4f} ¢ | {cost_per_m:.3f} | {cost_out_only:.2f} |")

    # ---- Tabela 3: receita e lucro ----
    print(f"\n### Receita e lucro por mês (preço US$ {a.price_in:.2f}/M entrada, {a.price_out:.2f}/M saída)\n")
    header = "| Configuração | Motor | Receita/h a 100% | Margem a 100% | Ocupação de equilíbrio | " + \
             " | ".join(f"Lucro/mês a {u}%" for u in utils) + " |"
    print(header)
    print("|---|---|---:|---:|---:|" + "---:|" * len(utils))
    for c, req_h, in_h, out_h in rows:
        rev_h = in_h / 1e6 * a.price_in + out_h / 1e6 * a.price_out
        margin = (rev_h - c.price_hr) / rev_h if rev_h else 0
        breakeven = c.price_hr / rev_h if rev_h else float("inf")
        profits = " | ".join(f"{(rev_h * u / 100 - c.price_hr) * HOURS_MONTH:,.0f}" for u in utils)
        print(f"| {c.name} | {c.engine} | {rev_h:.3f} | {margin * 100:.0f}% | {breakeven * 100:.0f}% | {profits} |")


if __name__ == "__main__":
    main()
