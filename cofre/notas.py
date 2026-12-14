"""Notas de texto e de imagem, só na memória travada.

Este arquivo não importa rede, não abre arquivos e não tem salvar/exportar/abrir (requisitos funcionais e 9).
O texto de cada nota mora num BufferSeguro; a imagem, no DIB original (também travado). A janela só guarda a
cópia que está aparecendo na tela.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from .memoria import BufferSeguro, de_texto

_ids = itertools.count(1)


@dataclass(eq=False)
class Nota:
    tipo: str                                   # "texto" | "imagem"
    buf: BufferSeguro | None
    id: int = field(default_factory=lambda: next(_ids))
    largura: int = 0                            # imagem
    altura: int = 0
    numero: int = 0                             # "Imagem 3" na lista

    def titulo(self) -> str:
        """Título para a lista. Para texto é a primeira linha (aparece na tela, como o próprio texto)."""
        if self.tipo == "imagem":
            return f"Imagem {self.numero}  ({self.largura}×{self.altura})"
        if self.buf is None or not self.buf.tamanho:
            return "Nota vazia"
        fim = self.buf.buscar_byte(0x0A)
        fim = self.buf.tamanho if fim < 0 else fim
        t = self.buf.texto(0, min(fim, 160)).strip()
        return (t[:48] + "…") if len(t) > 48 else (t or "Nota vazia")


class Notas:
    def __init__(self):
        self._lista: list[Nota] = []
        self._imagens = 0

    def listar(self) -> list[Nota]:
        return list(self._lista)

    def __len__(self) -> int:
        return len(self._lista)

    def criar_texto(self, texto: str = "") -> Nota:
        nota = Nota("texto", de_texto(texto) if texto else None)
        self._lista.insert(0, nota)
        return nota

    def atualizar_texto(self, nota: Nota, texto: str) -> None:
        """Troca o conteúdo: grava o novo num buffer novo e APAGA (zera) o antigo."""
        novo = de_texto(texto) if texto else None
        antigo, nota.buf = nota.buf, novo
        if antigo is not None:
            antigo.apagar()

    def criar_imagem(self, dib: BufferSeguro, largura: int, altura: int) -> Nota:
        self._imagens += 1
        nota = Nota("imagem", dib, largura=largura, altura=altura, numero=self._imagens)
        self._lista.insert(0, nota)
        return nota

    def apagar(self, nota: Nota) -> None:
        if nota.buf is not None:
            nota.buf.apagar()
            nota.buf = None
        if nota in self._lista:
            self._lista.remove(nota)

    def apagar_todas(self) -> None:
        for n in list(self._lista):
            self.apagar(n)
        self._imagens = 0
