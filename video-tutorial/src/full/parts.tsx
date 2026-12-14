import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {Window} from '../components';
import {Narrated} from '../lib/narr';
import {C, clamp, EASE, MONO} from '../theme';

/** Cria a cena narrada a partir do corpo (que usa useAt). */
export const scene = (id: string, Body: React.FC) => {
  const S: React.FC = () => (
    <Narrated id={id}>
      <Body />
    </Narrated>
  );
  S.displayName = id;
  return S;
};

/** Janela posicionada na tela, entrando de baixo em `at`. */
export const WinAt: React.FC<{
  x: number;
  y: number;
  w: number;
  title: string;
  at?: number;
  until?: number;
  mono?: boolean;
  children: React.ReactNode;
}> = ({x, y, w, title, at = 0, until, mono, children}) => {
  const frame = useCurrentFrame();
  if (frame < at || (until !== undefined && frame > until + 12)) return null;
  const p = interpolate(frame, [at, at + 18], [0, 1], {...clamp, easing: EASE});
  const out = until === undefined ? 1 : interpolate(frame, [until, until + 12], [1, 0], clamp);
  return (
    <div style={{position: 'absolute', left: x, top: y, opacity: Math.min(p, out), translate: `0px ${(1 - p) * 70}px`}}>
      <Window title={title} width={w} mono={mono}>
        {children}
      </Window>
    </div>
  );
};

export const WinLogo: React.FC<{size?: number}> = ({size = 52}) => (
  <div style={{display: 'inline-grid', gridTemplateColumns: `${size}px ${size}px`, gap: size / 7}}>
    {[0, 1, 2, 3].map((i) => (
      <div key={i} style={{width: size, height: size, background: '#38bdf8', borderRadius: 4}} />
    ))}
  </div>
);

/** Editor tipo Cursor/VS Code com barra de status e o botão Dolphin. */
export const EditorFrame: React.FC<{x: number; y: number; w: number; h: number; children?: React.ReactNode}> = ({x, y, w, h, children}) => (
  <div
    style={{
      position: 'absolute',
      left: x,
      top: y,
      width: w,
      height: h,
      borderRadius: 16,
      overflow: 'hidden',
      border: `2px solid ${C.border}`,
      background: '#181818',
      boxShadow: '0 40px 120px rgba(0,0,0,.6)',
    }}
  >
    <div style={{height: 44, background: '#1f1f1f', display: 'flex', alignItems: 'center', padding: '0 18px', gap: 10, color: '#9d9d9d', fontSize: 22}}>
      {['#f87171', '#fbbf24', '#34d399'].map((c) => (
        <div key={c} style={{width: 14, height: 14, borderRadius: 7, background: c}} />
      ))}
      <span style={{marginLeft: 16}}>meu-projeto — Cursor</span>
    </div>
    <div style={{position: 'absolute', top: 44, bottom: 34, left: 0, width: 64, background: '#1b1b1b', borderRight: '1px solid #2b2b2b'}}>
      {['📄', '🔍', '⎇', '🧩'].map((i, k) => (
        <div key={k} style={{height: 64, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 28, opacity: 0.55}}>
          {i}
        </div>
      ))}
    </div>
    <div style={{position: 'absolute', top: 64, left: 100, right: 40, fontFamily: MONO, fontSize: 24, lineHeight: 1.7, color: '#5c6680'}}>
      {['def media(xs):', '    return sum(xs) / len(xs)', '', 'print(media([4, 8, 15]))', '', '# ...'].map((l, i) => (
        <div key={i} style={{whiteSpace: 'pre'}}>
          <span style={{display: 'inline-block', width: 50, color: '#3b4252'}}>{i + 1}</span>
          {l}
        </div>
      ))}
    </div>
    {children}
    <div
      style={{
        position: 'absolute',
        bottom: 0,
        left: 0,
        right: 0,
        height: 34,
        background: '#0078d4',
        display: 'flex',
        alignItems: 'center',
        gap: 30,
        padding: '0 20px',
        fontSize: 20,
        color: '#fff',
      }}
    >
      <span>⎇ main</span>
      <span style={{fontWeight: 700}}>💬 Dolphin</span>
      <span style={{marginLeft: 'auto'}}>Python · UTF-8</span>
    </div>
  </div>
);

/** Paleta de comandos (Ctrl+Shift+P) no topo do editor. */
export const Palette: React.FC<{x: number; y: number; w?: number; children: React.ReactNode}> = ({x, y, w = 820, children}) => (
  <div
    style={{
      position: 'absolute',
      left: x,
      top: y,
      width: w,
      borderRadius: 12,
      background: '#252526',
      border: '2px solid #454545',
      boxShadow: '0 20px 60px rgba(0,0,0,.7)',
      padding: 12,
      fontSize: 26,
    }}
  >
    {children}
  </div>
);

export const PalInput: React.FC<{children: React.ReactNode}> = ({children}) => (
  <div style={{height: 54, borderRadius: 8, background: '#3c3c3c', border: '2px solid #0078d4', display: 'flex', alignItems: 'center', padding: '0 16px', color: '#ddd'}}>
    {children}
  </div>
);

export const PalItem: React.FC<{children: React.ReactNode; on?: boolean}> = ({children, on}) => (
  <div style={{height: 50, marginTop: 8, borderRadius: 6, display: 'flex', alignItems: 'center', padding: '0 16px', background: on ? '#04395e' : 'transparent', color: on ? '#fff' : '#bbb'}}>
    {children}
  </div>
);
