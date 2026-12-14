import {Audio} from '@remotion/media';
import React, {createContext, useContext} from 'react';
import {AbsoluteFill, interpolate, Sequence, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import narracao from '../narracao.json';
import {Background} from '../components';
import {C, clamp, EASE, SANS} from '../theme';

export type Word = {text: string; startMs: number; endMs: number};
export type SceneData = {id: string; audio: string; durationMs: number; words: Word[]};
export const SCENES: SceneData[] = (narracao as {scenes: SceneData[]}).scenes.map(({id, audio, durationMs, words}) => ({
  id,
  audio,
  durationMs,
  words,
}));

export const FPS = 30;
export const LEAD = 8; // quadros antes de a voz começar
export const TAIL = 18; // quadros de respiro depois da fala
export const TRANSITION = 10;
export const sceneFrames = (s: SceneData) => LEAD + Math.ceil((s.durationMs / 1000) * FPS) + TAIL;
export const TOTAL_FRAMES = SCENES.reduce((a, s) => a + sceneFrames(s), 0) - TRANSITION * (SCENES.length - 1);

const norm = (s: string) =>
  s
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9_./:-]/g, '')
    .replace(/[.:]+$/, '');

const Ctx = createContext<SceneData | null>(null);
export const useScene = () => {
  const s = useContext(Ctx);
  if (!s) throw new Error('fora de uma cena narrada');
  return s;
};

/**
 * Quadro (relativo à cena) em que a palavra que começa com `key` é dita.
 * `n` = qual ocorrência (1 = primeira); `exact` = palavra inteira igual.
 */
export const useAt = () => {
  const s = useScene();
  return (key: string, n = 1, exact = false, end = false): number => {
    const k = norm(key);
    let seen = 0;
    for (const w of s.words) {
      const t = norm(w.text);
      if (exact ? t === k : t.startsWith(k)) {
        seen++;
        if (seen === n) return LEAD + Math.round(((end ? w.endMs : w.startMs) / 1000) * FPS);
      }
    }
    throw new Error(`palavra "${key}" (${n}ª) não encontrada em ${s.id}`);
  };
};

/** Legenda palavra a palavra: frase atual, palavra falada em destaque. */
const Captions: React.FC<{words: Word[]}> = ({words}) => {
  const frame = useCurrentFrame();
  const ms = ((frame - LEAD) / FPS) * 1000;
  // agrupa em frases curtas: quebra em pontuação ou a cada ~7 palavras
  const chunks: Word[][] = [];
  let cur: Word[] = [];
  words.forEach((w, i) => {
    cur.push(w);
    const next = words[i + 1];
    const punct = /[.,:;?!]$/.test(w.text);
    if (!next || (punct && cur.length >= 3) || cur.length >= 8 || (next && next.startMs - w.endMs > 450)) {
      chunks.push(cur);
      cur = [];
    }
  });
  const idx = chunks.findIndex((c, i) => ms >= c[0].startMs - 120 && (i === chunks.length - 1 || ms < chunks[i + 1][0].startMs - 120));
  if (idx < 0) return null;
  const chunk = chunks[idx];
  const lastEnd = chunk[chunk.length - 1].endMs;
  const fadeOut = idx === chunks.length - 1 ? interpolate(ms, [lastEnd + 300, lastEnd + 600], [1, 0], clamp) : 1;
  const enter = interpolate(ms, [chunk[0].startMs - 120, chunk[0].startMs + 80], [0, 1], {...clamp, easing: EASE});
  return (
    <div style={{position: 'absolute', left: 0, right: 0, bottom: 52, display: 'flex', justifyContent: 'center', opacity: fadeOut}}>
      <div
        style={{
          maxWidth: 1640,
          padding: '16px 34px',
          borderRadius: 20,
          background: 'rgba(4,7,15,0.9)',
          border: `2px solid ${C.border}`,
          fontFamily: SANS,
          fontSize: 50,
          fontWeight: 700,
          lineHeight: 1.25,
          textAlign: 'center',
          translate: `0px ${interpolate(enter, [0, 1], [14, 0])}px`,
          opacity: enter,
        }}
      >
        {chunk.map((w, i) => {
          const active = ms >= w.startMs - 40 && ms < w.endMs + 60;
          const past = ms >= w.endMs + 60;
          return (
            <span
              key={i}
              style={{
                color: active ? C.cyan : past ? C.text : '#7c8aa8',
                textShadow: active ? `0 0 18px ${C.cyan}88` : 'none',
              }}
            >
              {w.text}
              {i < chunk.length - 1 ? ' ' : ''}
            </span>
          );
        })}
      </div>
    </div>
  );
};

/** Moldura de toda cena: fundo, conteúdo, voz e legenda. */
export const Narrated: React.FC<{id: string; children: React.ReactNode}> = ({id, children}) => {
  const s = SCENES.find((x) => x.id === id);
  if (!s) throw new Error(`cena ${id} sem narração`);
  return (
    <Ctx.Provider value={s}>
      <Background>
        <AbsoluteFill>{children}</AbsoluteFill>
        <Sequence from={LEAD} layout="none" name="Narração">
          <Audio src={staticFile(s.audio)} />
        </Sequence>
        <Captions words={s.words} />
      </Background>
    </Ctx.Provider>
  );
};

/** Barra de progresso do vídeo (no topo) com o passo atual. */
export const useFps = () => useVideoConfig().fps;
