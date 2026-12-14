"""Imagens das notas, sempre dentro de buffers travados.

A imagem chega da área de transferência no formato DIB do Windows (CF_DIB) e é copiada direto para um buffer
travado (area_transferencia.py). Para mostrar, convertemos para PPM (formato que o Tk lê) em outro buffer
travado, já reduzida para caber na tela, usando fatias com passo de memoryview (sem laços por pixel e sem cópias
no heap do Python). O Tk precisa receber um bytes: essa cópia é zerada logo depois que o Tk a lê. A cópia que o
próprio Tk guarda dos pixels é da biblioteca de interface (limitação documentada); ao apagar a nota a imagem do
Tk é zerada com blank() e destruída.
"""
from __future__ import annotations

import struct

from .memoria import BufferSeguro, zerar_bytes

BI_RGB, BI_BITFIELDS = 0, 3


class ImagemInvalida(ValueError):
    pass


def info_dib(buf: BufferSeguro) -> dict:
    """Lê o cabeçalho BITMAPINFOHEADER (ou V4/V5) do DIB. Só 24 e 32 bits por pixel."""
    mv = buf.conteudo()
    if len(mv) < 40:
        raise ImagemInvalida("imagem incompleta")
    tam_cab, largura, altura, _planos, bits, comp = struct.unpack_from("<IiiHHI", mv, 0)
    cores = struct.unpack_from("<I", mv, 32)[0]
    if tam_cab < 40 or largura <= 0 or altura == 0 or bits not in (24, 32) or comp not in (BI_RGB, BI_BITFIELDS):
        raise ImagemInvalida("formato de imagem não suportado (use uma captura de tela ou copie a imagem de novo)")
    deslocamento = tam_cab
    if comp == BI_BITFIELDS:
        mascaras = struct.unpack_from("<III", mv, 40)              # dentro do cabeçalho V4/V5 ou logo depois
        if mascaras != (0xFF0000, 0xFF00, 0xFF):
            raise ImagemInvalida("formato de cores da imagem não suportado")
        if tam_cab == 40:
            deslocamento += 12
    deslocamento += cores * 4
    linha = ((largura * bits + 31) // 32) * 4
    h = abs(altura)
    if deslocamento + linha * h > len(mv):
        raise ImagemInvalida("imagem incompleta")
    return {"largura": largura, "altura": h, "bytes_px": bits // 8, "linha": linha, "inicio": deslocamento,
            "de_baixo_para_cima": altura > 0}


def dib_para_ppm(buf: BufferSeguro, lado_max: int = 1400) -> tuple[BufferSeguro, int, int]:
    """Converte para PPM (P6, RGB) num buffer travado novo, reduzindo por amostragem para caber em lado_max."""
    d = info_dib(buf)
    larg, alt, bpp = d["largura"], d["altura"], d["bytes_px"]
    passo = max(1, -(-max(larg, alt) // lado_max))
    l2, a2 = len(range(0, larg, passo)), len(range(0, alt, passo))
    cab = b"P6\n%d %d\n255\n" % (l2, a2)
    ppm = BufferSeguro(len(cab) + l2 * a2 * 3)
    dst = ppm._mv()
    src = buf.conteudo()
    dst[0:len(cab)] = cab
    base = len(cab)
    for j in range(a2):
        y = j * passo
        linha_src = (alt - 1 - y) if d["de_baixo_para_cima"] else y
        ini = d["inicio"] + linha_src * d["linha"]
        fim = ini + bpp * larg
        o = base + j * l2 * 3
        dst[o:o + 3 * l2:3] = src[ini + 2:fim:bpp * passo]         # R (o DIB guarda B, G, R[, A])
        dst[o + 1:o + 3 * l2:3] = src[ini + 1:fim:bpp * passo]     # G
        dst[o + 2:o + 3 * l2:3] = src[ini:fim:bpp * passo]         # B
    del dst, src
    ppm.definir_tamanho(base + l2 * a2 * 3)
    return ppm, l2, a2


def foto_tk(master, ppm: BufferSeguro, largura: int, altura: int):
    """Cria a imagem do Tk a partir do PPM. O bytes intermediário (exigência do Tk) é zerado logo depois."""
    import tkinter as tk
    foto = tk.PhotoImage(master=master, width=largura, height=altura)
    dados = bytes(ppm.conteudo())
    try:
        foto.put(dados)
    finally:
        zerar_bytes(dados)
        del dados
    return foto


def dib_sintetico(largura: int, altura: int, cor=(200, 30, 60), bits: int = 32) -> BufferSeguro:
    """DIB de teste (BI_RGB, de baixo para cima) com um retângulo de `cor` e borda branca. Usado pelos testes."""
    bpp = bits // 8
    linha = ((largura * bits + 31) // 32) * 4
    total = 40 + linha * altura
    buf = BufferSeguro(total)
    mv = buf._mv()
    mv[0:40] = struct.pack("<IiiHHIIiiII", 40, largura, altura, 1, bits, BI_RGB, linha * altura, 2835, 2835, 0, 0)
    r, g, b = cor
    for y in range(altura):
        o = 40 + y * linha
        for x in range(largura):
            borda = x == 0 or y == 0 or x == largura - 1 or y == altura - 1
            px = (255, 255, 255) if borda else (b, g, r)
            mv[o + x * bpp:o + x * bpp + 3] = bytes(px)
            if bpp == 4:
                mv[o + x * bpp + 3] = 255
    del mv
    buf.definir_tamanho(total)
    return buf
