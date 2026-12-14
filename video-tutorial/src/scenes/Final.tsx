import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Background, Highlight, Rise, Shot, Window} from '../components';
import {C, clamp} from '../theme';

export const Final: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const end = spring({frame: frame - 95, fps, config: {damping: 15}});
  return (
    <Background>
      <Rise delay={0} style={{position: 'absolute', left: 110, top: 150}}>
        <Window title="Cursor  ·  💬 Dolphin" width={780}>
          <Shot src="img/dolphin-chat-agente.png" iw={1140} ih={1230} width={780} height={700} focus={[400, 470]} zoom={1.25} zoomFrom={10} zoomTo={50}>
            {(s) => <Highlight s={s} x={30} y={547} w={436} h={44} delay={50} label="Você aprova cada mudança" color={C.green} />}
          </Shot>
        </Window>
      </Rise>
      <div style={{position: 'absolute', left: 980, top: 300, right: 110}}>
        <Rise delay={10}>
          <div style={{fontSize: 100, fontWeight: 800, letterSpacing: -2}}>Pronto! 🎉</div>
        </Rise>
        <Rise delay={22}>
          <div style={{fontSize: 52, fontWeight: 600, lineHeight: 1.3, marginTop: 24}}>
            Converse com o <span style={{color: C.cyan}}>seu modelo</span> dentro do Cursor, de <span style={{color: C.violet}}>qualquer lugar</span>.
          </div>
        </Rise>
      </div>
      {/* cartão final */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: `rgba(7,11,22,${interpolate(end, [0, 1], [0, 0.94])})`,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          opacity: interpolate(frame, [95, 100], [0, 1], clamp),
        }}
      >
        <div style={{scale: String(interpolate(end, [0, 1], [0.8, 1])), opacity: end, textAlign: 'center'}}>
          <div style={{fontSize: 44, color: C.dim, letterSpacing: 4, fontWeight: 700}}>NO VÍDEO COMPLETO</div>
          <div style={{fontSize: 92, fontWeight: 800, marginTop: 16}}>
            Os <span style={{color: C.cyan}}>9 passos</span>, do zero
          </div>
          <div style={{fontSize: 42, color: C.dim, marginTop: 22}}>usar pela internet · Cursor e VS Code · seus programas · segurança</div>
        </div>
      </div>
    </Background>
  );
};
