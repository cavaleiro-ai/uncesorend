import React from 'react';
import {AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, clamp, EASE, MONO, SANS} from './theme';

/** Fundo escuro com grade e brilho, igual ao painel. */
export const Background: React.FC<{children?: React.ReactNode}> = ({children}) => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{backgroundColor: C.bg, fontFamily: SANS, color: C.text}}>
      <AbsoluteFill
        style={{
          backgroundImage: `linear-gradient(${C.border}33 1px, transparent 1px), linear-gradient(90deg, ${C.border}33 1px, transparent 1px)`,
          backgroundSize: '64px 64px',
          translate: `0px ${(frame * 0.4) % 64}px`,
        }}
      />
      <AbsoluteFill
        style={{
          background: `radial-gradient(900px 600px at 20% 10%, ${C.violet}22, transparent 70%), radial-gradient(900px 600px at 85% 90%, ${C.cyan}1c, transparent 70%)`,
        }}
      />
      {children}
    </AbsoluteFill>
  );
};

/** Entrada com subida + opacidade a partir de `delay` (frames). */
export const Rise: React.FC<{delay?: number; children: React.ReactNode; style?: React.CSSProperties; dist?: number}> = ({
  delay = 0,
  children,
  style,
  dist = 40,
}) => {
  const frame = useCurrentFrame();
  return (
    <div
      style={{
        opacity: interpolate(frame, [delay, delay + 14], [0, 1], clamp),
        translate: `0px ${interpolate(frame, [delay, delay + 22], [dist, 0], {...clamp, easing: EASE})}px`,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

/** Etiqueta "PASSO N" + título no topo da cena. */
export const StepHeader: React.FC<{step: string; title: string}> = ({step, title}) => (
  <div style={{position: 'absolute', top: 70, left: 110, right: 110}}>
    <Rise>
      <div
        style={{
          display: 'inline-block',
          padding: '10px 22px',
          borderRadius: 999,
          background: `linear-gradient(90deg, ${C.cyan}, ${C.violet})`,
          color: '#06101f',
          fontWeight: 800,
          fontSize: 30,
          letterSpacing: 2,
        }}
      >
        {step}
      </div>
    </Rise>
    <Rise delay={5}>
      <div style={{fontSize: 76, fontWeight: 800, marginTop: 18, letterSpacing: -1}}>{title}</div>
    </Rise>
  </div>
);

/** Legenda explicativa (fala do narrador) na parte de baixo. */
export const Caption: React.FC<{children: React.ReactNode; delay?: number}> = ({children, delay = 10}) => {
  const frame = useCurrentFrame();
  return (
    <div
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        bottom: 64,
        display: 'flex',
        justifyContent: 'center',
        opacity: interpolate(frame, [delay, delay + 12], [0, 1], clamp),
        translate: `0px ${interpolate(frame, [delay, delay + 18], [24, 0], {...clamp, easing: EASE})}px`,
      }}
    >
      <div
        style={{
          maxWidth: 1500,
          padding: '20px 40px',
          borderRadius: 22,
          background: 'rgba(7,11,22,0.88)',
          border: `2px solid ${C.border}`,
          fontSize: 46,
          fontWeight: 600,
          textAlign: 'center',
          lineHeight: 1.25,
        }}
      >
        {children}
      </div>
    </div>
  );
};

export const Hl: React.FC<{children: React.ReactNode; color?: string}> = ({children, color = C.cyan}) => (
  <span style={{color, fontWeight: 800}}>{children}</span>
);

/** Janela (navegador ou programa) com barra superior. */
export const Window: React.FC<{
  title: string;
  width: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
  mono?: boolean;
}> = ({title, width, children, style, mono}) => (
  <div
    style={{
      width,
      borderRadius: 18,
      overflow: 'hidden',
      border: `2px solid ${C.border}`,
      boxShadow: '0 40px 120px rgba(0,0,0,0.6)',
      background: C.panel,
      ...style,
    }}
  >
    <div style={{height: 52, display: 'flex', alignItems: 'center', gap: 10, padding: '0 20px', background: '#16203a'}}>
      {['#f87171', '#fbbf24', '#34d399'].map((c) => (
        <div key={c} style={{width: 16, height: 16, borderRadius: 8, background: c}} />
      ))}
      <div
        style={{
          marginLeft: 18,
          flex: 1,
          height: 32,
          borderRadius: 8,
          background: '#0b1222',
          display: 'flex',
          alignItems: 'center',
          padding: '0 16px',
          fontFamily: mono ? MONO : SANS,
          fontSize: 20,
          color: C.dim,
        }}
      >
        {title}
      </div>
    </div>
    {children}
  </div>
);

/**
 * Print dentro de uma janela, com zoom/enquadramento animado.
 * `focus` = [x, y] em pixels do print original; `zoom` = aproximação final.
 */
export const Shot: React.FC<{
  src: string;
  iw: number;
  ih: number;
  width: number;
  height: number;
  focus: [number, number];
  zoom: number;
  zoomFrom: number;
  zoomTo: number;
  children?: (s: number) => React.ReactNode;
}> = ({src, iw, ih, width, height, focus, zoom, zoomFrom, zoomTo, children}) => {
  const frame = useCurrentFrame();
  const base = width / iw;
  const z = interpolate(frame, [zoomFrom, zoomTo], [1, zoom], {...clamp, easing: EASE});
  const s = base * z;
  // centro da câmera vai do centro do print até o foco
  const cx = interpolate(frame, [zoomFrom, zoomTo], [iw / 2, focus[0]], {...clamp, easing: EASE});
  const cy = interpolate(frame, [zoomFrom, zoomTo], [Math.min(ih / 2, height / base / 2), focus[1]], {...clamp, easing: EASE});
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

/** Moldura que se desenha ao redor de uma área do print (coordenadas do print). */
export const Highlight: React.FC<{
  s: number;
  x: number;
  y: number;
  w: number;
  h: number;
  delay: number;
  label?: string;
  color?: string;
  labelPos?: 'top' | 'bottom' | 'right';
}> = ({s, x, y, w, h, delay, label, color = C.yellow, labelPos = 'top'}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = spring({frame: frame - delay, fps, config: {damping: 14}});
  const pulse = 0.5 + 0.5 * Math.sin((frame - delay) / 5);
  if (frame < delay) return null;
  return (
    <div
      style={{
        position: 'absolute',
        left: x * s - 8,
        top: y * s - 8,
        width: w * s + 16,
        height: h * s + 16,
        border: `5px solid ${color}`,
        borderRadius: 14,
        boxShadow: `0 0 ${20 + pulse * 25}px ${color}aa`,
        scale: String(interpolate(p, [0, 1], [1.25, 1])),
        opacity: p,
      }}
    >
      {label ? (
        <div
          style={{
            position: 'absolute',
            ...(labelPos === 'top' ? {top: -64, left: 0} : labelPos === 'bottom' ? {top: h * s + 26, left: 0} : {top: (h * s) / 2 - 18, left: w * s + 34}),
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

/** Ponteiro do mouse que anda por pontos e "clica" (onda) em `clickAt`. */
export const Cursor: React.FC<{
  path: {f: number; x: number; y: number}[];
  clicks?: number[];
}> = ({path, clicks = []}) => {
  const frame = useCurrentFrame();
  const fs = path.map((p) => p.f);
  const x = interpolate(frame, fs, path.map((p) => p.x), {...clamp, easing: EASE});
  const y = interpolate(frame, fs, path.map((p) => p.y), {...clamp, easing: EASE});
  const ripple = clicks
    .map((c) => frame - c)
    .filter((d) => d >= 0 && d < 18)
    .map((d) => d / 18);
  const press = clicks.some((c) => frame - c >= 0 && frame - c < 5);
  return (
    <div style={{position: 'absolute', left: x, top: y, pointerEvents: 'none', opacity: interpolate(frame, [fs[0], fs[0] + 6], [0, 1], clamp)}}>
      {ripple.map((r, i) => (
        <div
          key={i}
          style={{
            position: 'absolute',
            left: -40 * (0.4 + r),
            top: -40 * (0.4 + r),
            width: 80 * (0.4 + r),
            height: 80 * (0.4 + r),
            borderRadius: '50%',
            border: `4px solid ${C.cyan}`,
            opacity: 1 - r,
          }}
        />
      ))}
      <svg width="46" height="56" viewBox="0 0 23 28" style={{scale: press ? '0.85' : '1', filter: 'drop-shadow(0 4px 8px rgba(0,0,0,.6))'}}>
        <path d="M1 1 L1 22 L7 16.5 L11 26 L15 24.3 L11 15 L19 15 Z" fill="#fff" stroke="#111" strokeWidth="1.6" strokeLinejoin="round" />
      </svg>
    </div>
  );
};
