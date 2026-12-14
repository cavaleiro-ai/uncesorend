import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {Background, Caption, Cursor, Hl, Rise, StepHeader, Window} from '../components';
import {C, clamp, EASE, MONO} from '../theme';

const ALVO = 'instalar.bat';
const FILES = [
  ['📁', 'app'],
  ['📁', 'firebase-worker'],
  ['⚙️', ALVO],
  ['🚀', 'start.bat'],
  ['💬', 'start_chat.bat'],
];
const LINES: [number, string, string][] = [
  [60, '[1/6] Conferindo este PC ........ OK', C.text],
  [68, '[2/6] Python 3.12 ............... OK', C.text],
  [76, '[3/6] Chat no navegador ......... OK', C.text],
  [84, '[4/6] Servidor (API) ............ OK', C.text],
  [92, '[5/6] Motor llama.cpp (CUDA) .... OK', C.text],
  [100, '[6/6] Baixando o modelo Q6_K', C.yellow],
];

export const Instalar: React.FC = () => {
  const frame = useCurrentFrame();
  const sel = frame >= 38;
  const pct = interpolate(frame, [108, 165], [0, 100], {...clamp, easing: EASE});
  return (
    <Background>
      <StepHeader step="PASSO 1" title="Instalar (só uma vez)" />
      <Rise delay={6} style={{position: 'absolute', left: 110, top: 300}}>
        <Window title="C:\uncesorend" width={700} mono>
          <div style={{padding: '18px 0'}}>
            {FILES.map(([icon, name]) => {
              const target = name === ALVO;
              return (
                <div
                  key={name}
                  style={{
                    height: 66,
                    display: 'flex',
                    alignItems: 'center',
                    gap: 20,
                    padding: '0 30px',
                    fontSize: 34,
                    background: target && sel ? `${C.cyan}33` : 'transparent',
                    borderLeft: `6px solid ${target && sel ? C.cyan : 'transparent'}`,
                    fontWeight: target ? 800 : 400,
                    color: target ? C.text : C.dim,
                  }}
                >
                  <span>{icon}</span>
                  {name}
                  {target && sel ? <span style={{marginLeft: 'auto', fontSize: 26, color: C.cyan}}>2 cliques</span> : null}
                </div>
              );
            })}
          </div>
        </Window>
      </Rise>
      {frame >= 52 ? (
        <Rise style={{position: 'absolute', left: 870, top: 300}}>
          <Window title="Instalador" width={940} mono>
            <div style={{padding: '22px 30px', fontFamily: MONO, fontSize: 26, lineHeight: 1.5, height: 400, background: '#000'}}>
              {LINES.map(([f, t, color]) =>
                frame >= f ? (
                  <div key={t} style={{color}}>
                    {t.slice(0, Math.floor(interpolate(frame, [f, f + 8], [0, t.length], clamp)))}
                  </div>
                ) : null,
              )}
              {frame >= 108 ? (
                <div style={{marginTop: 10}}>
                  <div style={{height: 30, borderRadius: 8, background: '#1e293b', overflow: 'hidden'}}>
                    <div style={{height: '100%', width: `${pct}%`, background: `linear-gradient(90deg, ${C.cyan}, ${C.violet})`}} />
                  </div>
                  <div style={{color: C.dim, fontSize: 22, marginTop: 4}}>
                    {((18 * pct) / 100).toFixed(1).replace('.', ',')} de 18 GB · {Math.round(pct)}%
                  </div>
                </div>
              ) : null}
              {frame >= 168 ? <div style={{color: C.green, fontWeight: 700, marginTop: 8}}>✔ Pronto! Instalação concluída.</div> : null}
            </div>
          </Window>
        </Rise>
      ) : null}
      <Cursor
        path={[
          {f: 10, x: 900, y: 900},
          {f: 32, x: 330, y: 537},
          {f: 60, x: 330, y: 537},
          {f: 80, x: 600, y: 940},
        ]}
        clicks={[36, 42]}
      />
      <Caption delay={14}>
        Dê <Hl>dois cliques</Hl> em <Hl color={C.yellow}>instalar.bat</Hl>: ele baixa tudo sozinho.
      </Caption>
    </Background>
  );
};
