import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Background, Caption, Cursor, Highlight, Hl, Shot, StepHeader, Window} from '../components';
import {C, clamp} from '../theme';

export const Ligar: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const win = spring({frame: frame - 48, fps, config: {damping: 16}});
  return (
    <Background>
      <StepHeader step="PASSO 2" title="Ligar o servidor" />
      {/* ícone do start.bat na área de trabalho */}
      <div
        style={{
          position: 'absolute',
          left: 860,
          top: 420,
          width: 200,
          textAlign: 'center',
          opacity: interpolate(frame, [0, 10, 46, 56], [0, 1, 1, 0], clamp),
          scale: String(interpolate(frame, [36, 40, 44], [1, 0.9, 1], clamp)),
        }}
      >
        <div style={{fontSize: 140}}>▶️</div>
        <div style={{fontSize: 38, fontWeight: 800, marginTop: 6}}>start.bat</div>
      </div>
      <div
        style={{
          position: 'absolute',
          left: 240,
          top: 250,
          opacity: win,
          translate: `0px ${interpolate(win, [0, 1], [200, 0])}px`,
          scale: String(interpolate(win, [0, 1], [0.85, 1])),
        }}
      >
        <Window title="127.0.0.1:8765  ·  Painel" width={1440}>
          <Shot src="img/painel-estado.png" iw={1360} ih={755} width={1440} height={520} focus={[420, 110]} zoom={2} zoomFrom={80} zoomTo={110}>
            {(s) => <Highlight s={s} x={222} y={10} w={378} h={32} delay={112} label="Verde = funcionando ✅" color={C.green} labelPos="bottom" />}
          </Shot>
        </Window>
      </div>
      <Cursor
        path={[
          {f: 4, x: 1300, y: 800},
          {f: 30, x: 965, y: 520},
          {f: 50, x: 965, y: 520},
          {f: 70, x: 1700, y: 1000},
        ]}
        clicks={[34, 40]}
      />
      <Caption delay={60}>
        Dois cliques em <Hl color={C.yellow}>start.bat</Hl>: o painel abre sozinho. Espere ficar <Hl color={C.green}>verde</Hl>.
      </Caption>
    </Background>
  );
};
