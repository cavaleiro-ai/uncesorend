"""python -B -X utf8 -m cofre [--pc ID] [--llama URL]

A ordem importa: primeiro desligar os dumps de falha e proteger o processo, depois instalar os tratadores de
encerramento, e só então abrir a janela (que bloqueia a captura de tela antes de ter qualquer conteúdo).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True

from . import memoria, protecao  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cofre", description="Notas e conversa só na memória RAM.")
    ap.add_argument("--pc", help="id do PC (do chat) para a conversa começar nele")
    ap.add_argument("--llama", help="endereço do modelo deste PC (padrão: o do config.json)")
    args = ap.parse_args(argv)

    estado = {"dumps": protecao.desligar_dumps(), "processo": memoria.proteger_processo()}
    enc = protecao.Encerramento()
    enc.instalar()

    from .interface import TITULO, JanelaCofre
    if not protecao.instancia_unica("uncesorend-cofre", TITULO):
        return 0                                        # já aberto: a janela existente veio para a frente
    JanelaCofre(RAIZ, enc, estado, pc_inicial=args.pc, llama_url=args.llama).rodar()
    enc.apagar_e_sair(0, "janela fechada")
    return 0


if __name__ == "__main__":
    sys.exit(main())
