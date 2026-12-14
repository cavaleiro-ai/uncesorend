import React from 'react';
import {linearTiming, TransitionSeries} from '@remotion/transitions';
import {fade} from '@remotion/transitions/fade';
import {S01, S02, S03, S04, S05, S06} from './full/s01_06';
import {S07, S08, S09, S10, S11, S12} from './full/s07_12';
import {S13, S14, S15, S16, S17, S18} from './full/s13_18';
import {S19, S20, S21, S22, S23, S24, S25} from './full/s19_25';
import {sceneFrames, SCENES, TRANSITION} from './lib/narr';

const BY_ID: Record<string, React.FC> = {
  's01-abertura': S01, 's02-como-funciona': S02, 's03-requisitos': S03, 's04-ver-vram': S04, 's05-baixar': S05,
  's06-instalar': S06, 's07-pronto': S07, 's08-ligar': S08, 's09-chave': S09, 's10-painel': S10,
  's11-testar': S11, 's12-rede-casa': S12, 's13-ngrok-conta': S13, 's14-ngrok-arquivo': S14, 's15-ngrok-painel': S15,
  's16-dados': S16, 's17-extensao': S17, 's18-configurar': S18, 's19-usar-chat': S19, 's20-outros': S20,
  's21-windows': S21, 's22-trocar-modelo': S22, 's23-seguranca': S23, 's24-problemas': S24, 's25-fim': S25,
};

/** Vídeo completo: uma cena por trecho de narração, com fade curto entre elas. */
export const FullVideo: React.FC = () => (
  <TransitionSeries>
    {SCENES.flatMap((s, i) => {
      const Scene = BY_ID[s.id];
      const seq = (
        <TransitionSeries.Sequence key={s.id} name={s.id} durationInFrames={sceneFrames(s)}>
          <Scene />
        </TransitionSeries.Sequence>
      );
      return i === 0 ? [seq] : [<TransitionSeries.Transition key={`t${i}`} presentation={fade()} timing={linearTiming({durationInFrames: TRANSITION})} />, seq];
    })}
  </TransitionSeries>
);
