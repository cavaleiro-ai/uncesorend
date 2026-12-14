import React from 'react';
import {Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Background, Rise} from '../components';
import {C, clamp} from '../theme';

export const Intro: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const pop = spring({frame, fps, config: {damping: 11}});
  return (
    <Background>
      <div style={{position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center'}}>
        <div
          style={{
            width: 220,
            height: 220,
            borderRadius: 56,
            background: `linear-gradient(135deg, ${C.cyan}, ${C.violet})`,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            scale: String(pop),
            rotate: `${interpolate(pop, [0, 1], [-25, 0])}deg`,
            boxShadow: `0 0 ${60 + 20 * Math.sin(frame / 8)}px ${C.cyan}77`,
          }}
        >
          <Img src={staticFile('img/icon.png')} style={{width: 170, height: 170}} />
        </div>
        <Rise delay={12}>
          <div style={{fontSize: 110, fontWeight: 800, marginTop: 50, letterSpacing: -2, textAlign: 'center'}}>
            Seu próprio <span style={{color: C.cyan}}>ChatGPT</span>
            <br />
            rodando no <span style={{color: C.violet}}>seu PC</span>
          </div>
        </Rise>
        <Rise delay={30}>
          <div style={{fontSize: 46, color: C.dim, marginTop: 28}}>Passo a passo completo, para quem nunca fez isso</div>
        </Rise>
        <div
          style={{
            marginTop: 40,
            height: 8,
            borderRadius: 4,
            background: `linear-gradient(90deg, ${C.cyan}, ${C.violet})`,
            width: interpolate(frame, [40, 90], [0, 620], clamp),
          }}
        />
      </div>
    </Background>
  );
};
