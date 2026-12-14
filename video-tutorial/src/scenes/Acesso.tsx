import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {Background, Caption, Cursor, Highlight, Hl, Rise, Shot, StepHeader, Window} from '../components';
import {C, clamp} from '../theme';

export const Acesso: React.FC = () => {
  const frame = useCurrentFrame();
  const toast = interpolate(frame, [128, 136, 165, 175], [0, 1, 1, 0], clamp);
  return (
    <Background>
      <StepHeader step="PASSO 3" title="Copiar endereço e chave" />
      <Rise delay={4} style={{position: 'absolute', left: 260, top: 240}}>
        <Window title="Painel  ·  aba 🌐 Acesso" width={1400}>
          <Shot src="img/painel-acesso.png" iw={1360} ih={1040} width={1400} height={540} focus={[360, 260]} zoom={2} zoomFrom={22} zoomTo={58}>
            {(s) => (
              <>
                <Highlight s={s} x={56} y={198} w={530} h={24} delay={62} label="1 · Endereço" color={C.cyan} />
                <Highlight s={s} x={56} y={254} w={400} h={24} delay={92} label="2 · Chave (clique para copiar)" color={C.yellow} labelPos="right" />
              </>
            )}
          </Shot>
        </Window>
      </Rise>
      <Cursor
        path={[
          {f: 70, x: 1500, y: 900},
          {f: 110, x: 840, y: 600},
        ]}
        clicks={[122]}
      />
      <div
        style={{
          position: 'absolute',
          left: 900,
          top: 640,
          opacity: toast,
          scale: String(interpolate(toast, [0, 1], [0.8, 1])),
          background: C.green,
          color: '#05210f',
          fontWeight: 800,
          fontSize: 38,
          padding: '14px 28px',
          borderRadius: 14,
        }}
      >
        ✔ Copiado!
      </div>
      <Caption delay={20}>
        Na aba <Hl>🌐 Acesso</Hl> estão os dados para <Hl color={C.yellow}>qualquer programa</Hl> usar o seu modelo.
      </Caption>
    </Background>
  );
};
