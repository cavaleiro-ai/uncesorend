"""JSON montado e lido DENTRO dos buffers travados.

Se o corpo do pedido fosse montado com json.dumps, a conversa inteira viraria uma str do Python a cada envio
(cópia que não dá para zerar). Aqui o texto vai direto do buffer da mensagem para o buffer do pedido, já com o
escape do JSON. Na volta, o conteúdo de cada trecho ("content") é desescapado direto para o buffer da resposta.
Só os pedaços que aparecem na tela viram str.
"""
from __future__ import annotations

import json

from .memoria import BufferSeguro, com_capacidade

_ESCAPE_CURTO = {0x22: b'\\"', 0x5C: b"\\\\", 0x08: b"\\b", 0x09: b"\\t", 0x0A: b"\\n", 0x0C: b"\\f", 0x0D: b"\\r"}
_HEX = b"0123456789abcdef"


def _especial(b: int) -> bool:
    return b < 0x20 or b == 0x22 or b == 0x5C


def tamanho_escapado(mv: memoryview) -> int:
    n = len(mv)
    for b in mv:
        if _especial(b):
            n += 1 if b in _ESCAPE_CURTO else 5
    return n


def escapar_em(mv: memoryview, destino: memoryview, pos: int) -> int:
    """Escreve mv (UTF-8 válido) escapado como conteúdo de string JSON em destino[pos:]. Devolve a nova posição.
    Trechos sem caractere especial são copiados de uma vez."""
    ini = 0
    for i, b in enumerate(mv):
        if not _especial(b):
            continue
        if i > ini:
            destino[pos:pos + i - ini] = mv[ini:i]
            pos += i - ini
        esc = _ESCAPE_CURTO.get(b)
        if esc is None:
            esc = b"\\u00" + bytes((_HEX[b >> 4], _HEX[b & 15]))
        destino[pos:pos + len(esc)] = esc
        pos += len(esc)
        ini = i + 1
    if len(mv) > ini:
        destino[pos:pos + len(mv) - ini] = mv[ini:]
        pos += len(mv) - ini
    return pos


def montar_corpo(mensagens: list[tuple[str, BufferSeguro]], extras: dict) -> BufferSeguro:
    """{"messages":[{"role":...,"content":"..."}...], <extras>} num buffer travado de tamanho exato.
    `extras` (modelo, stream, max_tokens...) não tem conteúdo do usuário e é serializado normalmente."""
    partes_fixas = []
    total = len(b'{"messages":[') + len(b"]") + 1
    for i, (papel, buf) in enumerate(mensagens):
        cab = (b"," if i else b"") + b'{"role":' + json.dumps(papel).encode("ascii") + b',"content":"'
        partes_fixas.append(cab)
        total += len(cab) + tamanho_escapado(buf.conteudo()) + len(b'"}')
    cauda = b"}"
    if extras:
        cauda = b"," + json.dumps(extras, ensure_ascii=True, separators=(",", ":"))[1:].encode("ascii")
    total += len(cauda) - 1
    corpo = BufferSeguro(total)
    mv = corpo._mv()
    pos = 0
    for pedaco in (b'{"messages":[',):
        mv[pos:pos + len(pedaco)] = pedaco
        pos += len(pedaco)
    for cab, (_papel, buf) in zip(partes_fixas, mensagens):
        mv[pos:pos + len(cab)] = cab
        pos += len(cab)
        pos = escapar_em(buf.conteudo(), mv, pos)
        mv[pos:pos + 2] = b'"}'
        pos += 2
    mv[pos:pos + 1] = b"]"
    pos += 1
    mv[pos:pos + len(cauda)] = cauda
    pos += len(cauda)
    del mv
    corpo.definir_tamanho(pos)
    return corpo


# ------------------------------------------------------------------------------------------- leitura
def _achar(mv: memoryview, padrao: bytes, ini: int = 0) -> int:
    """Procura `padrao` em mv sem copiar mv (só compara fatias da memoryview)."""
    n, k, primeiro = len(mv), len(padrao), padrao[0]
    i = ini
    while i <= n - k:
        if mv[i] == primeiro and mv[i:i + k] == padrao:
            return i
        i += 1
    return -1


def _utf8(cp: int, destino: BufferSeguro) -> BufferSeguro:
    """Codifica um código Unicode em UTF-8 direto no buffer (sem criar bytes do Python)."""
    if cp < 0x80:
        seq = (cp,)
    elif cp < 0x800:
        seq = (0xC0 | cp >> 6, 0x80 | cp & 0x3F)
    elif cp < 0x10000:
        seq = (0xE0 | cp >> 12, 0x80 | cp >> 6 & 0x3F, 0x80 | cp & 0x3F)
    else:
        seq = (0xF0 | cp >> 18, 0x80 | cp >> 12 & 0x3F, 0x80 | cp >> 6 & 0x3F, 0x80 | cp & 0x3F)
    destino = com_capacidade(destino, destino.tamanho + len(seq))
    for b in seq:
        destino.anexar_byte(b)
    return destino


def _hex4(mv: memoryview, i: int) -> int:
    v = 0
    for b in mv[i:i + 4]:
        v = v * 16 + (b - 48 if 48 <= b <= 57 else (b | 0x20) - 87)
    return v


_DESESCAPE = {0x22: 0x22, 0x5C: 0x5C, 0x2F: 0x2F, 0x62: 0x08, 0x66: 0x0C, 0x6E: 0x0A, 0x72: 0x0D, 0x74: 0x09}


def string_json_para(mv: memoryview, i: int, destino: BufferSeguro) -> tuple[BufferSeguro, int]:
    """Lê a string JSON que começa em mv[i] (logo depois da aspa) e anexa o texto desescapado em `destino`.
    Devolve (destino, posição depois da aspa final). O destino pode ser trocado por um maior (o antigo é zerado)."""
    n = len(mv)
    ini = i
    while i < n:
        b = mv[i]
        if b != 0x22 and b != 0x5C:
            i += 1
            continue
        if i > ini:
            destino = com_capacidade(destino, destino.tamanho + i - ini)
            destino.anexar(mv[ini:i])
        if b == 0x22:
            return destino, i + 1
        esc = mv[i + 1] if i + 1 < n else 0
        if esc == 0x75:                                                # \uXXXX
            cp = _hex4(mv, i + 2)
            i += 6
            if 0xD800 <= cp < 0xDC00 and i + 6 <= n and mv[i] == 0x5C and mv[i + 1] == 0x75:
                baixo = _hex4(mv, i + 2)
                if 0xDC00 <= baixo < 0xE000:
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (baixo - 0xDC00)
                    i += 6
            destino = _utf8(cp, destino)
        else:
            destino = com_capacidade(destino, destino.tamanho + 1)
            destino.anexar_byte(_DESESCAPE.get(esc, esc))
            i += 2
        ini = i
    raise ValueError("string JSON sem fim")


def valor_texto(mv: memoryview, chave: bytes) -> str | None:
    """Valor curto e sem conteúdo do usuário (ex.: finish_reason) como str. None se a chave não existe ou é null."""
    i = _achar(mv, b'"' + chave + b'":')
    if i < 0:
        return None
    i += len(chave) + 3
    while i < len(mv) and mv[i] in (0x20, 0x09):
        i += 1
    if i >= len(mv) or mv[i] != 0x22:
        return None
    fim = i + 1
    while fim < len(mv) and mv[fim] != 0x22:
        fim += 1
    return str(mv[i + 1:fim], "utf-8", "replace")[:80]


def anexar_conteudo(mv: memoryview, destino: BufferSeguro) -> tuple[BufferSeguro, bool]:
    """Acha "content":"..." no JSON de um evento de streaming e anexa o texto ao destino.
    A aspa antes de content garante que não pega "reasoning_content", e dentro de strings as aspas sempre vêm
    escapadas, então o padrão só casa com a chave. Devolve (destino, achou)."""
    i = _achar(mv, b'"content":')
    if i < 0:
        return destino, False
    i += 10
    while i < len(mv) and mv[i] in (0x20, 0x09):
        i += 1
    if i >= len(mv) or mv[i] != 0x22:
        return destino, False                                          # null
    destino, _fim = string_json_para(mv, i + 1, destino)
    return destino, True


def limite_utf8(mv: memoryview, ini: int, fim: int) -> int:
    """Recua `fim` para não cortar um caractere UTF-8 no meio (para exibir o pedaço já completo)."""
    k = fim
    while k > ini and k > fim - 4:
        b = mv[k - 1]
        if b < 0x80:
            return fim
        if b >= 0xC0:                                                   # começo de sequência
            precisa = 2 if b < 0xE0 else 3 if b < 0xF0 else 4
            return fim if fim - (k - 1) >= precisa else k - 1
        k -= 1
    return fim
