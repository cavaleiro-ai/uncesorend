"""Tira as respirações da narração e encurta as pausas, mantendo legenda e animações sincronizadas.

Em cada pausa entre palavras (e antes da 1ª / depois da última) procura o trecho BAIXO (respiração, ruído),
troca por silêncio e encurta para um tempo natural (fim de frase > vírgula > entre palavras). Trechos com
fala (tempos da ElevenLabs às vezes erram) nunca são cortados. Depois remapeia o tempo de cada palavra.

Uso: python scripts/respiros.py scripts/bruto.json src/narracao.json
"""
import json, subprocess, sys
import numpy as np

SR = 44100
FR = int(0.010 * SR)            # quadros de análise de 10 ms
QUIET_DB = -21.0                # abaixo disso (suavizado) = respiração/ruído, não fala
MIN_RUN_MS = 90                 # trecho baixo mínimo para mexer
EDGE_MS = 60                    # quanto olhar para dentro das palavras vizinhas
PAUSA = {'fim': 380, 'virgula': 230, 'palavra': 120}   # pausa que fica (ms)
FADE = int(0.012 * SR)


def load(p):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-f', 's16le', '-ac', '1', '-ar', str(SR), '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def save(a, p):
    pcm = (np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes()
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 's16le', '-ac', '1', '-ar', str(SR), '-i', '-', '-c:a', 'libmp3lame', '-b:a', '160k', p], input=pcm, check=True)


def frame_db(a):
    n = len(a) // FR
    e = a[: n * FR].reshape(n, FR)
    db = 20 * np.log10(np.sqrt((e ** 2).mean(1)) + 1e-9)
    # suaviza (máximo em 50 ms) para não cortar consoantes fracas no meio da fala
    k = 5
    pad = np.pad(db, (k // 2, k // 2), mode='edge')
    return np.array([pad[i:i + k].max() for i in range(n)])


def frame_zcr(a):
    n = len(a) // FR
    e = a[: n * FR].reshape(n, FR)
    z = (np.abs(np.diff(np.sign(e), axis=1)) > 0).mean(1)
    return np.convolve(z, np.ones(3) / 3, mode='same')


def frame_raw_db(a):
    n = len(a) // FR
    e = a[: n * FR].reshape(n, FR)
    return 20 * np.log10(np.sqrt((e ** 2).mean(1)) + 1e-9)


BREATH_ZCR = 0.12   # acima disso o som é chiado (sem tom de voz): respiração
BREATH_MAX_DB = -9  # respiração mais alta que isso é improvável
GUARD = 3           # quadros (30 ms) protegidos junto de cada palavra (o "s" de "se", "só")


def quiet_run(db, f0, f1, zcr=None, rdb=None, i0=None, i1=None):
    """Maior sequência cortável em [f0, f1): baixa, ou chiado (respiração) entre i0 e i1."""
    def cuttable(i):
        if db[i] < QUIET_DB:
            return True
        return zcr is not None and i0 <= i < i1 and ((zcr[i] > BREATH_ZCR and rdb[i] < BREATH_MAX_DB) or rdb[i] < -30)
    best, cur = (0, 0), None
    for i in range(max(0, f0), min(len(db), f1)):
        if cuttable(i):
            cur = i if cur is None else cur
            if i + 1 - cur > best[1] - best[0]:
                best = (cur, i + 1)
        else:
            cur = None
    return best


def kind(word):
    t = word.rstrip()
    return 'fim' if t[-1:] in '.?!' else 'virgula' if t[-1:] in ',;:' else 'palavra'


def process(raw, out, words):
    a = load(raw)
    db = frame_db(a)
    zcr, rdb = frame_zcr(a), frame_raw_db(a)
    ms2f = lambda ms: int(ms / 10)
    cuts = []  # (ini, fim, manter_ms) em amostras: trecho vira silêncio com 'manter_ms' de duração
    # antes da 1ª palavra: só um respiro curto
    r = quiet_run(db, 0, ms2f(words[0]['startMs'] + EDGE_MS))
    if r[1] - r[0] > 0 and r[0] == 0:
        cuts.append((0, r[1] * FR, 60))
    for i in range(len(words) - 1):
        g0, g1 = words[i]['endMs'], words[i + 1]['startMs']
        f0, f1 = ms2f(g0 - EDGE_MS), min(len(db), ms2f(g1 + EDGE_MS))
        # a respiração (chiado) só pode ser cortada entre o 1º e o último silêncio de verdade da pausa:
        # assim o "s" colado numa palavra ("só", "dados") fica, e o fôlego separado por silêncio sai
        dips = [k for k in range(f0, f1) if rdb[k] < -30]
        i0 = dips[0] if dips else ms2f(g0) + GUARD
        i1 = dips[-1] + 1 if dips else ms2f(g1) - GUARD
        r = quiet_run(db, f0, f1, zcr, rdb, i0, i1)
        if (r[1] - r[0]) * 10 >= MIN_RUN_MS:
            cuts.append((r[0] * FR, r[1] * FR, PAUSA[kind(words[i]['text'])]))
    # depois da última palavra
    r = quiet_run(db, ms2f(words[-1]['endMs'] - EDGE_MS), len(db))
    if r[1] - r[0] > 0:
        cuts.append((r[0] * FR, len(a), 150))

    # monta o áudio novo e o mapa de tempo (origem -> destino)
    parts, mapping, pos, dst = [], [], 0, 0
    for c0, c1, keep_ms in sorted(cuts):
        if c0 < pos:
            continue
        seg = a[pos:c0].copy()
        if len(seg) > 2 * FADE:
            seg[-FADE:] *= np.linspace(1, 0, FADE)
            if pos > 0:
                seg[:FADE] *= np.linspace(0, 1, FADE)
        mapping.append((pos, c0, dst))
        parts.append(seg)
        dst += len(seg)
        keep = min(c1 - c0, int(keep_ms / 1000 * SR))
        parts.append(np.zeros(keep, np.float32))
        mapping.append((c0, c1, dst, keep))  # trecho comprimido
        dst += keep
        pos = c1
    tail = a[pos:].copy()
    if len(tail) > FADE and pos > 0:
        tail[:FADE] *= np.linspace(0, 1, FADE)
    mapping.append((pos, len(a), dst))
    parts.append(tail)
    new = np.concatenate(parts)
    save(new, out)

    def remap(ms):
        s = ms / 1000 * SR
        for m in mapping:
            if m[0] <= s <= m[1]:
                if len(m) == 4:  # dentro de uma pausa comprimida
                    frac = (s - m[0]) / max(1, m[1] - m[0])
                    return round((m[2] + frac * m[3]) / SR * 1000)
                return round((m[2] + s - m[0]) / SR * 1000)
        return round(len(new) / SR * 1000)

    new_words = [{'text': w['text'], 'startMs': remap(w['startMs']), 'endMs': remap(w['endMs'])} for w in words]
    return new_words, round(len(new) / SR * 1000), len(a) / SR, len(cuts)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    data = json.load(open(src, encoding='utf8'))
    out = []
    tot0 = tot1 = 0
    for s in data['scenes']:
        words, dur, old, n = process(s['raw'], s['out'], s['words'])
        tot0 += old
        tot1 += dur / 1000
        out.append({'id': s['id'], 'audio': s['audio'], 'durationMs': dur, 'words': words})
        print(f"{s['id']}: {old:.1f}s -> {dur / 1000:.1f}s ({n} pausas limpas)")
    json.dump({'scenes': out}, open(dst, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print(f'total: {tot0 / 60:.2f} min -> {tot1 / 60:.2f} min')


if __name__ == '__main__':
    main()
