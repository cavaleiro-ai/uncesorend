import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Background, Caption, Hl, StepHeader} from '../components';
import {C} from '../theme';

const WinLogo: React.FC = () => (
  <div style={{display: 'inline-grid', gridTemplateColumns: '58px 58px', gap: 8, margin: '14px 0 8px'}}>
    {[0, 1, 2, 3].map((i) => (
      <div key={i} style={{width: 58, height: 58, background: '#38bdf8', borderRadius: 4}} />
    ))}
  </div>
);

const Card: React.FC<{icon: React.ReactNode; title: string; text: string; delay: number; color: string}> = ({icon, title, text, delay, color}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = spring({frame: frame - delay, fps, config: {damping: 13}});
  return (
    <div
      style={{
        width: 500,
        padding: '48px 40px',
        borderRadius: 28,
        background: C.panel,
        border: `3px solid ${color}`,
        boxShadow: `0 0 50px ${color}33`,
        textAlign: 'center',
        opacity: p,
        scale: String(interpolate(p, [0, 1], [0.7, 1])),
        translate: `0px ${interpolate(p, [0, 1], [80, 0])}px`,
      }}
    >
      <div style={{fontSize: 120}}>{icon}</div>
      <div style={{fontSize: 54, fontWeight: 800, marginTop: 14, color}}>{title}</div>
      <div style={{fontSize: 38, color: C.dim, marginTop: 12, lineHeight: 1.3}}>{text}</div>
    </div>
  );
};

export const Requisitos: React.FC = () => (
  <Background>
    <StepHeader step="ANTES DE COMEÇAR" title="O que você precisa" />
    <div style={{position: 'absolute', top: 330, left: 0, right: 0, display: 'flex', justifyContent: 'center', gap: 60}}>
      <Card icon="🎮" title="Placa NVIDIA" text="16 a 24 GB de memória de vídeo" delay={14} color={C.cyan} />
      <Card icon={<WinLogo />} title="Windows" text="versão 10 ou 11" delay={24} color={C.violet} />
      <Card icon="💾" title="25 GB livres" text="no disco (de preferência SSD)" delay={34} color={C.green} />
    </div>
    <Caption delay={50}>
      Não precisa saber programar: <Hl>o instalador baixa tudo sozinho.</Hl>
    </Caption>
  </Background>
);
