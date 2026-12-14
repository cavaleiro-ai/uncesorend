"""Memória protegida do cofre: buffers fora do heap do Python, travados na RAM e zerados ao apagar.

Por que não guardar o conteúdo em str/bytes do Python: esses objetos são imutáveis, o interpretador pode copiá-los
sem avisar e, quando são liberados, a memória volta ao alocador sem ser apagada. Aqui o conteúdo fica numa região
só nossa, que nós mesmos travamos, zeramos e devolvemos ao sistema.

Medidas (requisitos 2 e 3):
- Alocação própria: VirtualAlloc (Windows) ou mmap anônimo (Linux/macOS), em páginas inteiras.
- Travamento contra paginação: VirtualLock (Windows) ou mlock (Linux/macOS). No Windows o número de páginas que
  um processo pode travar é limitado pelo conjunto de trabalho mínimo; por isso subimos esse mínimo
  (SetProcessWorkingSetSizeEx com QUOTA_LIMITS_HARDWS_MIN_ENABLE) antes de travar. O mínimo "duro" também faz o
  Windows manter na RAM as demais páginas do processo (Python, Tk) até esse tamanho.
  Se o travamento falhar, levanta TravamentoFalhou: quem chamou avisa o usuário e NÃO guarda o conteúdo.
- Zerar sem ser otimizado: RtlZeroMemory (Windows), explicit_bzero (Linux/glibc) ou memset_s (macOS). A chamada
  sai do Python por ctypes para uma função de uma biblioteca do sistema: nenhum compilador enxerga a escrita como
  "inútil" e a remove (o problema que o SecureZeroMemory resolve em C). Depois de zerar, conferimos byte a byte
  antes de devolver a memória.
- Fora dos dumps de falha: WerRegisterExcludedMemoryBlock (Windows 10+) e MADV_DONTDUMP (Linux), quando houver.

Nada neste arquivo grava em disco nem usa rede.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import mmap
import os
import sys
import threading
import weakref

WINDOWS = sys.platform == "win32"
LINUX = sys.platform.startswith("linux")
PAGINA = mmap.PAGESIZE
MB = 1024 * 1024
LIMITE_TRAVADO = 1536 * MB          # teto de memória travada do cofre inteiro
MINIMO_PROCESSO = 256 * MB          # conjunto de trabalho mínimo "duro" do processo (Windows)
FOLGA_WS = 64 * MB                  # folga acima da memória travada ao subir o mínimo


class TravamentoFalhou(RuntimeError):
    """A memória não pôde ser travada na RAM. Avise o usuário e não guarde o conteúdo."""


class MemoriaApagada(RuntimeError):
    """Uso de um buffer que já foi apagado."""


# ---------------------------------------------------------------------------------------------- sistema
if WINDOWS:
    from ctypes import wintypes as _w

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    def _api(nome, retorno, *args):
        f = getattr(_k32, nome)
        f.restype, f.argtypes = retorno, list(args)
        return f

    _VirtualAlloc = _api("VirtualAlloc", ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, _w.DWORD, _w.DWORD)
    _VirtualFree = _api("VirtualFree", _w.BOOL, ctypes.c_void_p, ctypes.c_size_t, _w.DWORD)
    _VirtualLock = _api("VirtualLock", _w.BOOL, ctypes.c_void_p, ctypes.c_size_t)
    _VirtualUnlock = _api("VirtualUnlock", _w.BOOL, ctypes.c_void_p, ctypes.c_size_t)
    _RtlZeroMemory = _api("RtlZeroMemory", None, ctypes.c_void_p, ctypes.c_size_t)
    _GetCurrentProcess = _api("GetCurrentProcess", _w.HANDLE)
    _GetWS = _api("GetProcessWorkingSetSizeEx", _w.BOOL, _w.HANDLE, ctypes.POINTER(ctypes.c_size_t),
                  ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(_w.DWORD))
    _SetWS = _api("SetProcessWorkingSetSizeEx", _w.BOOL, _w.HANDLE, ctypes.c_size_t, ctypes.c_size_t, _w.DWORD)
    _QueryWSEx = _api("K32QueryWorkingSetEx", _w.BOOL, _w.HANDLE, ctypes.c_void_p, _w.DWORD)
    try:
        _WerExcluir = _api("WerRegisterExcludedMemoryBlock", ctypes.c_long, ctypes.c_void_p, _w.DWORD)
        _WerIncluir = _api("WerUnregisterExcludedMemoryBlock", ctypes.c_long, ctypes.c_void_p)
    except AttributeError:                                   # Windows antigo
        _WerExcluir = _WerIncluir = None
    _crt = ctypes.CDLL("ucrtbase")
    MEM_COMMIT, MEM_RESERVE, MEM_RELEASE, PAGE_READWRITE = 0x1000, 0x2000, 0x8000, 0x04
    HARDWS_MIN_ENABLE, HARDWS_MAX_DISABLE = 0x1, 0x8

    class _InfoWS(ctypes.Structure):                         # PSAPI_WORKING_SET_EX_INFORMATION
        _fields_ = [("endereco", ctypes.c_void_p), ("atributos", ctypes.c_size_t)]
else:
    _crt = ctypes.CDLL(ctypes.util.find_library("c") or None, use_errno=True)
    _crt.mlock.argtypes = _crt.munlock.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    _explicit_bzero = getattr(_crt, "explicit_bzero", None)          # glibc 2.25+, BSDs
    if _explicit_bzero is not None:
        _explicit_bzero.argtypes, _explicit_bzero.restype = [ctypes.c_void_p, ctypes.c_size_t], None
    _memset_s = getattr(_crt, "memset_s", None)                      # macOS (C11 anexo K)
    if _memset_s is not None:
        _memset_s.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_size_t]
    MADV_DONTDUMP, MADV_WIPEONFORK = 16, 18                          # Linux

_crt.memchr.restype = ctypes.c_void_p
_crt.memchr.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t]


def _zerar(endereco: int, n: int) -> None:
    """Zera n bytes com a função "segura" do sistema (não removível por otimização)."""
    if n <= 0:
        return
    if WINDOWS:
        _RtlZeroMemory(endereco, n)
    elif _explicit_bzero is not None:
        _explicit_bzero(endereco, n)
    elif _memset_s is not None:
        _memset_s(endereco, n, 0, n)
    else:                                                            # ainda é uma chamada externa opaca
        ctypes.memset(endereco, 0, n)


_OFFSET_BYTES = sys.getsizeof(b"") - 1                               # onde começam os dados de um bytes no CPython


def _offset_confere() -> bool:
    teste = bytes(range(7, 47))
    return ctypes.string_at(id(teste) + _OFFSET_BYTES, len(teste)) == teste


_ZERAR_BYTES_OK = _offset_confere()


def zerar_bytes(obj) -> None:
    """Zera o conteúdo de um bytes/bytearray TEMPORÁRIO que só nós referenciamos (ex.: resultado de .encode()).

    bytes vazios e de 1 caractere são objetos compartilhados do interpretador e nunca são tocados. str nunca é
    zerada: o CPython reaproveita e interna strings, e zerá-las corromperia o programa (limitação documentada)."""
    if isinstance(obj, bytearray):
        if obj:
            arr = (ctypes.c_char * len(obj)).from_buffer(obj)
            _zerar(ctypes.addressof(arr), len(obj))
            del arr
    elif isinstance(obj, bytes) and len(obj) > 1 and _ZERAR_BYTES_OK:
        _zerar(id(obj) + _OFFSET_BYTES, len(obj))


def _conferir_zerado(endereco: int, n: int) -> bool:
    amostra = ctypes.string_at(endereco, n)
    ok = amostra.count(0) == n
    zerar_bytes(amostra)                                             # se sobrou algo, não deixa cópia
    return ok


# ------------------------------------------------------------------------------------- conjunto de trabalho
_estado = {"travado": 0, "processo": None}
_TRAVA = threading.RLock()


def _ws_atual() -> tuple[int, int, int]:
    mn, mx, fl = ctypes.c_size_t(), ctypes.c_size_t(), _w.DWORD()
    _GetWS(_GetCurrentProcess(), ctypes.byref(mn), ctypes.byref(mx), ctypes.byref(fl))
    return mn.value, mx.value, fl.value


def _garantir_ws(extra: int) -> None:
    """Windows: sobe o conjunto de trabalho mínimo (duro) para caber `extra` bytes a mais travados."""
    alvo = max(MINIMO_PROCESSO, _estado["travado"] + extra + FOLGA_WS)
    minimo, maximo, flags = _ws_atual()
    if minimo >= alvo and flags & HARDWS_MIN_ENABLE:
        return
    if not _SetWS(_GetCurrentProcess(), alvo, max(maximo, alvo * 2), HARDWS_MIN_ENABLE | HARDWS_MAX_DISABLE):
        raise TravamentoFalhou(f"o Windows não deixou reservar {alvo // MB} MB de RAM para o cofre "
                               f"(erro {ctypes.get_last_error()})")


def proteger_processo() -> dict:
    """Chamado uma vez na abertura. Windows: mínimo duro de 256 MB (o processo inteiro fica na RAM até esse
    tamanho). Linux: mlockall se o limite RLIMIT_MEMLOCK permitir (senão só os buffers são travados)."""
    with _TRAVA:
        if WINDOWS:
            try:
                _garantir_ws(0)
                mn, _mx, fl = _ws_atual()
                _estado["processo"] = {"ok": bool(fl & HARDWS_MIN_ENABLE),
                                       "detalhe": f"processo inteiro mantido na RAM até {mn // MB} MB"}
            except TravamentoFalhou as exc:
                _estado["processo"] = {"ok": False, "detalhe": str(exc)}
        elif LINUX:
            import resource
            mole, _duro = resource.getrlimit(resource.RLIMIT_MEMLOCK)
            if mole == resource.RLIM_INFINITY and _crt.mlockall(1 | 2) == 0:       # MCL_CURRENT | MCL_FUTURE
                _estado["processo"] = {"ok": True, "detalhe": "mlockall: processo inteiro travado"}
            else:
                _estado["processo"] = {"ok": False, "detalhe": "mlockall indisponível (RLIMIT_MEMLOCK); só os "
                                                               "buffers do cofre são travados"}
        else:
            _estado["processo"] = {"ok": False, "detalhe": "só os buffers do cofre são travados (mlock)"}
        return dict(_estado["processo"])


# ------------------------------------------------------------------------------------------- alocação
def _alocar(cap: int):
    if WINDOWS:
        end = _VirtualAlloc(None, cap, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
        if not end:
            raise MemoryError("VirtualAlloc falhou")
        return end, None
    m = mmap.mmap(-1, cap, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS, prot=mmap.PROT_READ | mmap.PROT_WRITE)
    tmp = ctypes.c_char.from_buffer(m)
    end = ctypes.addressof(tmp)
    del tmp                                                          # solta a exportação: o mmap continua aberto
    if LINUX:
        _crt.madvise(ctypes.c_void_p(end), ctypes.c_size_t(cap), MADV_DONTDUMP)      # fora de core dumps
        _crt.madvise(ctypes.c_void_p(end), ctypes.c_size_t(cap), MADV_WIPEONFORK)    # filho de fork vê zeros
    return end, m


def _travar(end: int, cap: int) -> None:
    if WINDOWS:
        _garantir_ws(cap)
        if not _VirtualLock(end, cap):
            raise TravamentoFalhou(f"VirtualLock falhou (erro {ctypes.get_last_error()})")
    elif _crt.mlock(end, cap) != 0:
        raise TravamentoFalhou(f"mlock falhou: {os.strerror(ctypes.get_errno())}")


def _destravar(end: int, cap: int) -> None:
    if WINDOWS:
        _VirtualUnlock(end, cap)
    else:
        _crt.munlock(end, cap)


def _devolver(end: int, cap: int, m) -> None:
    if WINDOWS:
        _VirtualFree(end, 0, MEM_RELEASE)
    else:
        m.close()


def _excluir_do_dump(end: int, cap: int) -> bool:
    if WINDOWS and _WerExcluir is not None:
        return _WerExcluir(end, cap) == 0                            # limite do Windows: 512 blocos por processo
    return LINUX                                                     # MADV_DONTDUMP já aplicado em _alocar


# ------------------------------------------------------------------------------------------- buffer
_VIVOS: "weakref.WeakSet[BufferSeguro]" = weakref.WeakSet()
ESTATISTICA = {"criados": 0, "apagados": 0, "zerados_conferidos": 0, "falhas_de_zeragem": 0}
ao_liberar = None          # gancho dos testes: chamado com (endereco, tamanho) depois de zerar e antes de devolver


class BufferSeguro:
    """Região de memória travada na RAM, mutável, que é zerada ao apagar. Nunca vira str/bytes aqui dentro."""

    __slots__ = ("_end", "_cap", "_tam", "_wer", "_mmap", "__weakref__")

    def __init__(self, capacidade: int):
        cap = max(PAGINA, -(-int(capacidade) // PAGINA) * PAGINA)
        self._end = None
        with _TRAVA:
            if _estado["travado"] + cap > LIMITE_TRAVADO:
                raise TravamentoFalhou(f"limite de {LIMITE_TRAVADO // MB} MB de memória travada do cofre atingido")
            end, m = _alocar(cap)
            try:
                _travar(end, cap)
            except BaseException:
                _zerar(end, cap)
                _devolver(end, cap, m)
                raise
            self._end, self._mmap, self._cap, self._tam = end, m, cap, 0
            _estado["travado"] += cap
            self._wer = _excluir_do_dump(end, cap)
            _VIVOS.add(self)
            ESTATISTICA["criados"] += 1

    # ---- leitura
    @property
    def capacidade(self) -> int:
        return self._cap

    @property
    def tamanho(self) -> int:
        return self._tam

    @property
    def endereco(self) -> int:
        if self._end is None:
            raise MemoriaApagada("buffer já apagado")
        return self._end

    @property
    def vivo(self) -> bool:
        return self._end is not None

    def _mv(self) -> memoryview:
        """Visão da capacidade inteira. Uso interno e curto: não guarde depois de apagar o buffer."""
        if self._end is None:
            raise MemoriaApagada("buffer já apagado")
        return memoryview((ctypes.c_ubyte * self._cap).from_address(self._end)).cast("B")

    def conteudo(self) -> memoryview:
        return self._mv()[:self._tam]

    def texto(self, ini: int = 0, fim: int | None = None) -> str:
        """Só para exibir na tela: cria uma str do Python (cópia que não dá para zerar; ver limitações)."""
        return str(self._mv()[ini:self._tam if fim is None else fim], "utf-8", "replace")

    def buscar_byte(self, valor: int, ini: int = 0, fim: int | None = None) -> int:
        """Posição do byte `valor` em [ini, fim) ou -1, sem copiar o conteúdo (memchr do C)."""
        fim = self._tam if fim is None else fim
        if ini >= fim:
            return -1
        p = _crt.memchr(self.endereco + ini, valor, fim - ini)
        return -1 if not p else p - self._end

    # ---- escrita
    def escrever(self, dados, pos: int = 0) -> None:
        src = memoryview(dados)
        if src.format != "B" or src.ndim != 1:
            src = src.cast("B")                                      # ex.: arrays do ctypes ("<B")
        n = src.nbytes
        if pos < 0 or pos + n > self._cap:
            raise ValueError("dados maiores que o buffer")
        with _TRAVA:
            self._mv()[pos:pos + n] = src
            self._tam = max(self._tam, pos + n)

    def anexar(self, dados) -> None:
        self.escrever(dados, self._tam)

    def anexar_byte(self, valor: int) -> None:
        if self._tam >= self._cap:
            raise ValueError("buffer cheio")
        with _TRAVA:
            self._mv()[self._tam] = valor
            self._tam += 1

    def definir_tamanho(self, n: int) -> None:
        if not 0 <= n <= self._cap:
            raise ValueError("tamanho fora do buffer")
        with _TRAVA:
            if n < self._tam:
                _zerar(self.endereco + n, self._tam - n)
            self._tam = n

    # ---- apagar
    def zerar(self) -> None:
        """Zera a capacidade inteira e mantém o buffer reservado (vazio)."""
        with _TRAVA:
            if self._end is not None:
                _zerar(self._end, self._cap)
                self._tam = 0

    def apagar(self) -> bool:
        """Zera, confere que ficou zerado, destrava e devolve a memória ao sistema. Pode ser chamado de novo."""
        with _TRAVA:
            if self._end is None:
                return True
            end, cap, m = self._end, self._cap, self._mmap
            _zerar(end, cap)
            ok = _conferir_zerado(end, cap)
            if ao_liberar is not None:
                ao_liberar(end, cap)
            if self._wer and WINDOWS and _WerIncluir is not None:
                _WerIncluir(end)
            _destravar(end, cap)
            _devolver(end, cap, m)
            self._end, self._mmap, self._tam = None, None, 0
            _estado["travado"] -= cap
            _VIVOS.discard(self)
            ESTATISTICA["apagados"] += 1
            ESTATISTICA["zerados_conferidos" if ok else "falhas_de_zeragem"] += 1
            return ok

    def __del__(self):
        try:
            self.apagar()
        except Exception:  # noqa: BLE001  (encerramento do interpretador)
            pass

    # ---- verificação
    def travado(self) -> bool | None:
        """True se TODAS as páginas estão na RAM e travadas (Windows: QueryWorkingSetEx, bits Valid e Locked;
        Linux: campo Locked de /proc/self/smaps). None quando o sistema não informa."""
        if self._end is None:
            return False
        if WINDOWS:
            n = self._cap // PAGINA
            info = (_InfoWS * n)()
            for i in range(n):
                info[i].endereco = self._end + i * PAGINA
            if not _QueryWSEx(_GetCurrentProcess(), info, ctypes.sizeof(info)):
                return False
            return all((e.atributos & 1) and (e.atributos >> 22) & 1 for e in info)
        if LINUX:
            return _linux_travado(self._end, self._cap)
        return None


def _linux_travado(end: int, cap: int) -> bool | None:
    try:
        with open("/proc/self/smaps", encoding="ascii", errors="replace") as fh:   # leitura, não escrita
            dentro = False
            for linha in fh:
                partes = linha.split()
                if partes and "-" in partes[0] and len(partes) >= 5:
                    ini, fim = (int(x, 16) for x in partes[0].split("-"))
                    dentro = ini <= end < fim
                elif dentro and linha.startswith("Locked:"):
                    return int(partes[1]) * 1024 >= cap
    except OSError:
        return None
    return None


def com_capacidade(buf: BufferSeguro | None, minimo: int) -> BufferSeguro:
    """Devolve um buffer com pelo menos `minimo` bytes de capacidade, com o mesmo conteúdo. Quando precisa
    crescer, copia para um buffer novo e APAGA o antigo (zerado) — nunca ficam duas cópias vivas."""
    if buf is not None and buf.capacidade >= minimo:
        return buf
    novo = BufferSeguro(max(minimo, buf.capacidade * 2 if buf is not None else 0))
    if buf is not None:
        if buf.tamanho:
            novo.escrever(buf.conteudo())
        buf.apagar()
    return novo


def de_texto(texto: str) -> BufferSeguro:
    """Copia uma str (vinda da tela) para um buffer travado. O bytes temporário do .encode() é zerado; a str
    em si é do Tk/Python e não dá para zerar (limitação documentada)."""
    tmp = texto.encode("utf-8")
    try:
        buf = BufferSeguro(max(1, len(tmp)))
        buf.escrever(tmp)
        return buf
    finally:
        zerar_bytes(tmp)


# ------------------------------------------------------------------------------------------- todos
def zerar_todos(liberar: bool = True) -> tuple[int, int]:
    """Apaga todos os buffers vivos. Devolve (quantos havia, quantos foram conferidos zerados).

    liberar=False só zera e confere (sem devolver a memória): é o modo seguro a partir de outra thread
    (sinal do console, aviso de suspensão), porque a thread principal ainda pode estar usando um buffer."""
    with _TRAVA:
        vivos = list(_VIVOS)
        ok = 0
        for b in vivos:
            if liberar:
                ok += bool(b.apagar())
            elif b.vivo:
                b.zerar()
                ok += _conferir_zerado(b.endereco, b.capacidade)
        return len(vivos), ok


def resumo() -> dict:
    with _TRAVA:
        vivos = [b for b in _VIVOS if b.vivo]
        return {"buffers": len(vivos), "bytes_travados": _estado["travado"],
                "todos_travados": all(b.travado() is not False for b in vivos),
                "processo": _estado["processo"]}


def teste_de_travamento() -> tuple[bool, str]:
    """Na abertura: trava um buffer de teste e confere com o sistema que as páginas estão mesmo travadas."""
    try:
        b = BufferSeguro(PAGINA * 4)
    except TravamentoFalhou as exc:
        return False, str(exc)
    try:
        b.escrever(b"\x01" * 16)
        r = b.travado()
        if r is False:
            return False, "o sistema não confirmou as páginas travadas"
        return True, "páginas travadas na RAM (confirmado pelo sistema)" if r else "travamento pedido (o sistema não informa)"
    finally:
        b.apagar()
