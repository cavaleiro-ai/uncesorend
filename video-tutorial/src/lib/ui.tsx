import React from 'react';
import {Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, clamp, EASE, MONO, SANS} from '../theme';

/** Aparece com mola no quadro `at` (fica escondido antes). */
export const Pop: React.FC<{at: number; children: React.ReactNode; style?: React.CSSProperties; from?: number; until?: number}> = ({
  at,
  children,
  style,
  from = 0.6,
  until,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = spring({frame: frame - at, fps, config: {damping: 14}});
  const out = until === undefined ? 1 : interpolate(frame, [until, until + 10], [1, 0], clamp);
  if (frame < at) return null;
  return (
    <div style={{opacity: Math.min(p, out), scale: String(interpolate(p, [0, 1], [from, 1])), ...style}}>{children}</div>
  );
};

/** Desliza de baixo e aparece em `at`. */
export const Slide: React.FC<{at: number; children: React.ReactNode; style?: React.CSSProperties; dx?: number; dy?: number; until?: number}> = ({
  at,
  children,
  style,
  dx = 0,
  dy = 60,
  until,
}) => {
  const frame = useCurrentFrame();
  const p = interpolate(frame, [at, at + 18], [0, 1], {...clamp, easing: EASE});
  const out = until === undefined ? 1 : interpolate(frame, [until, until + 10], [1, 0], clamp);
  if (frame < at) return null;
  return <div style={{opacity: Math.min(p, out), translate: `${(1 - p) * dx}px ${(1 - p) * dy}px`, ...style}}>{children}</div>;
};

/** Texto digitado a partir de `at`. */
export const Typed: React.FC<{at: number; text: string; cps?: number; caret?: boolean; style?: React.CSSProperties}> = ({
  at,
  text,
  cps = 22,
  caret = true,
  style,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const n = Math.max(0, Math.min(text.length, Math.floor(((frame - at) / fps) * cps)));
  const typing = frame >= at && n < text.length;
  return (
    <span style={style}>
      {text.slice(0, n)}
      {caret && (typing || (frame >= at && Math.floor(frame / 15) % 2 === 0)) ? <span style={{opacity: 0.8}}>▍</span> : null}
    </span>
  );
};

/** Teclas do teclado (cada uma acende no seu quadro). */
export const Keys: React.FC<{keys: [string, number][]; size?: number}> = ({keys, size = 1}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return (
    <div style={{display: 'flex', gap: 22 * size, alignItems: 'center'}}>
      {keys.map(([k, at], i) => {
        const p = spring({frame: frame - at, fps, config: {damping: 12}});
        const press = frame >= at && frame < at + 6;
        return (
          <React.Fragment key={k}>
            {i > 0 ? <span style={{fontSize: 60 * size, color: C.dim, opacity: frame >= at ? 1 : 0.25}}>+</span> : null}
            <div
              style={{
                minWidth: 150 * size,
                padding: `${22 * size}px ${30 * size}px`,
                borderRadius: 20 * size,
                background: frame >= at ? '#1c2742' : '#111827',
                border: `3px solid ${frame >= at ? C.cyan : C.border}`,
                borderBottomWidth: press ? 3 : 10 * size,
                boxShadow: frame >= at ? `0 0 40px ${C.cyan}55` : 'none',
                fontSize: 54 * size,
                fontWeight: 800,
                textAlign: 'center',
                fontFamily: SANS,
                opacity: interpolate(p, [0, 1], [0.35, 1]),
                translate: `0px ${press ? 8 : 0}px`,
              }}
            >
              {k}
            </div>
          </React.Fragment>
        );
      })}
    </div>
  );
};

export type Cam = {f: number; x: number; y: number; z: number};
/** Print com câmera: lista de pontos {quadro, centro x/y no print, zoom}. */
export const ShotCam: React.FC<{
  src: string;
  iw: number;
  ih: number;
  width: number;
  height: number;
  cam: Cam[];
  children?: (s: number) => React.ReactNode;
}> = ({src, iw, ih, width, height, cam, children}) => {
  const frame = useCurrentFrame();
  const base = width / iw;
  const fs = cam.map((c) => c.f);
  const pick = (k: 'x' | 'y' | 'z') => (cam.length === 1 ? cam[0][k] : interpolate(frame, fs, cam.map((c) => c[k]), {...clamp, easing: EASE}));
  const s = base * pick('z');
  const cx = pick('x');
  const cy = pick('y');
  const tx = Math.min(0, Math.max(width - iw * s, width / 2 - cx * s));
  const ty = Math.min(0, Math.max(height - ih * s, height / 2 - cy * s));
  return (
    <div style={{position: 'relative', width, height, overflow: 'hidden', background: C.bg}}>
      <div style={{position: 'absolute', left: tx, top: ty, width: iw * s, height: ih * s}}>
        <Img src={staticFile(src)} style={{width: '100%', height: '100%', display: 'block'}} />
        {children?.(s)}
      </div>
    </div>
  );
};

/** Mostra só entre os quadros [a, b) com fade. */
export const Between: React.FC<{a: number; b?: number; children: React.ReactNode; style?: React.CSSProperties}> = ({a, b, children, style}) => {
  const frame = useCurrentFrame();
  if (frame < a - 1 || (b !== undefined && frame >= b + 8)) return null;
  const o = Math.min(interpolate(frame, [a, a + 8], [0, 1], clamp), b === undefined ? 1 : interpolate(frame, [b, b + 8], [1, 0], clamp));
  return <div style={{position: 'absolute', inset: 0, opacity: o, ...style}}>{children}</div>;
};

/** Lista de arquivos estilo Explorador do Windows. */
export const Explorer: React.FC<{files: [string, string][]; pick?: string; pickAt?: number; note?: string}> = ({files, pick, pickAt = 0, note}) => {
  const frame = useCurrentFrame();
  const sel = pick !== undefined && frame >= pickAt;
  return (
    <div style={{padding: '14px 0'}}>
      {files.map(([icon, name]) => {
        const target = name === pick;
        return (
          <div
            key={name}
            style={{
              height: 64,
              display: 'flex',
              alignItems: 'center',
              gap: 20,
              padding: '0 28px',
              fontSize: 32,
              background: target && sel ? `${C.cyan}30` : 'transparent',
              borderLeft: `6px solid ${target && sel ? C.cyan : 'transparent'}`,
              fontWeight: target ? 800 : 400,
              color: target ? C.text : C.dim,
            }}
          >
            <span>{icon}</span>
            {name}
            {target && sel && note ? <span style={{marginLeft: 'auto', fontSize: 24, color: C.cyan, fontWeight: 700}}>{note}</span> : null}
          </div>
        );
      })}
    </div>
  );
};

/** Linhas de terminal que aparecem digitadas em seus quadros. */
export const TermLines: React.FC<{lines: [number, string, string?][]; size?: number}> = ({lines, size = 28}) => {
  const frame = useCurrentFrame();
  return (
    <div style={{fontFamily: MONO, fontSize: size, lineHeight: 1.65}}>
      {lines.map(([at, t, color]) =>
        frame >= at ? (
          <div key={t + at} style={{color: color || C.text, whiteSpace: 'pre'}}>
            {t.slice(0, Math.floor(interpolate(frame, [at, at + 12], [0, t.length], clamp)))}
          </div>
        ) : null,
      )}
    </div>
  );
};

/** Barra de progresso que enche entre `a` e `b`. */
export const Progress: React.FC<{a: number; b: number; label?: (p: number) => string; width?: number}> = ({a, b, label, width = 760}) => {
  const frame = useCurrentFrame();
  const p = interpolate(frame, [a, b], [0, 100], {...clamp, easing: EASE});
  return (
    <div style={{width}}>
      <div style={{height: 32, borderRadius: 8, background: '#1e293b', overflow: 'hidden'}}>
        <div style={{height: '100%', width: `${p}%`, background: `linear-gradient(90deg, ${C.cyan}, ${C.violet})`}} />
      </div>
      {label ? <div style={{fontFamily: MONO, color: C.dim, fontSize: 24, marginTop: 8}}>{label(p)}</div> : null}
    </div>
  );
};

/** Etiqueta/pílula colorida. */
export const Pill: React.FC<{children: React.ReactNode; color?: string; size?: number; solid?: boolean; style?: React.CSSProperties}> = ({
  children,
  color = C.cyan,
  size = 36,
  solid,
  style,
}) => (
  <div
    style={{
      display: 'inline-flex',
      alignItems: 'center',
      gap: 14,
      padding: `${size * 0.35}px ${size * 0.8}px`,
      borderRadius: 999,
      fontSize: size,
      fontWeight: 800,
      color: solid ? '#071018' : color,
      background: solid ? color : `${color}1f`,
      border: `3px solid ${color}`,
      boxShadow: `0 0 30px ${color}33`,
      whiteSpace: 'nowrap',
      ...style,
    }}
  >
    {children}
  </div>
);

/** Cartão com ícone, título e texto. */
export const Card: React.FC<{icon: React.ReactNode; title: React.ReactNode; text?: React.ReactNode; color?: string; width?: number}> = ({
  icon,
  title,
  text,
  color = C.cyan,
  width = 400,
}) => (
  <div
    style={{
      width,
      padding: '38px 30px',
      borderRadius: 28,
      background: C.panel,
      border: `3px solid ${color}`,
      boxShadow: `0 0 50px ${color}2a`,
      textAlign: 'center',
    }}
  >
    <div style={{fontSize: 96, lineHeight: 1.1}}>{icon}</div>
    <div style={{fontSize: 46, fontWeight: 800, marginTop: 14, color}}>{title}</div>
    {text ? <div style={{fontSize: 32, color: C.dim, marginTop: 10, lineHeight: 1.3}}>{text}</div> : null}
  </div>
);

/** Campo de formulário (rótulo + valor digitado). */
export const Field: React.FC<{label: string; value: string; at: number; width?: number; focus?: boolean; mono?: boolean}> = ({
  label,
  value,
  at,
  width = 1000,
  mono = true,
}) => {
  const frame = useCurrentFrame();
  const active = frame >= at;
  return (
    <div style={{width, marginBottom: 26}}>
      <div style={{fontSize: 26, color: C.dim, fontFamily: MONO, marginBottom: 8}}>{label}</div>
      <div
        style={{
          height: 66,
          borderRadius: 12,
          background: '#0b1222',
          border: `3px solid ${active ? C.cyan : C.border}`,
          display: 'flex',
          alignItems: 'center',
          padding: '0 22px',
          fontSize: 30,
          fontFamily: mono ? MONO : SANS,
          overflow: 'hidden',
          whiteSpace: 'nowrap',
        }}
      >
        <Typed at={at} text={value} cps={38} caret={active} />
      </div>
    </div>
  );
};

/** Botão de interface. */
export const Btn: React.FC<{children: React.ReactNode; color?: string; style?: React.CSSProperties}> = ({children, color = C.cyan, style}) => (
  <div
    style={{
      display: 'inline-block',
      padding: '16px 32px',
      borderRadius: 14,
      background: color,
      color: '#06101f',
      fontWeight: 800,
      fontSize: 32,
      ...style,
    }}
  >
    {children}
  </div>
);

/** Moldura de destaque em coordenadas da tela (não do print). */
export const Ring: React.FC<{x: number; y: number; w: number; h: number; at: number; color?: string; label?: string; until?: number}> = ({
  x,
  y,
  w,
  h,
  at,
  color = C.yellow,
  label,
  until,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  if (frame < at || (until !== undefined && frame > until + 10)) return null;
  const p = spring({frame: frame - at, fps, config: {damping: 14}});
  const out = until === undefined ? 1 : interpolate(frame, [until, until + 10], [1, 0], clamp);
  return (
    <div
      style={{
        position: 'absolute',
        left: x - 10,
        top: y - 10,
        width: w + 20,
        height: h + 20,
        border: `5px solid ${color}`,
        borderRadius: 16,
        boxShadow: `0 0 ${24 + 18 * Math.sin((frame - at) / 5)}px ${color}aa`,
        scale: String(interpolate(p, [0, 1], [1.2, 1])),
        opacity: Math.min(p, out),
      }}
    >
      {label ? (
        <div
          style={{
            position: 'absolute',
            top: -62,
            left: 0,
            whiteSpace: 'nowrap',
            background: color,
            color: '#111',
            fontWeight: 800,
            fontSize: 30,
            padding: '8px 18px',
            borderRadius: 10,
          }}
        >
          {label}
        </div>
      ) : null}
    </div>
  );
};
