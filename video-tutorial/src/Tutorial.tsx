import React from 'react';
import {linearTiming, TransitionSeries} from '@remotion/transitions';
import {fade} from '@remotion/transitions/fade';
import {slide} from '@remotion/transitions/slide';
import {useVideoConfig} from 'remotion';
import {Acesso} from './scenes/Acesso';
import {Final} from './scenes/Final';
import {Instalar} from './scenes/Instalar';
import {Intro} from './scenes/Intro';
import {Ligar} from './scenes/Ligar';
import {Requisitos} from './scenes/Requisitos';

/** Amostra de 30 s: 6 cenas (32 s somadas) menos 5 transições de 12 quadros. */
export const Tutorial: React.FC = () => {
  const {fps} = useVideoConfig();
  return (
    <TransitionSeries>
      <TransitionSeries.Sequence name="Abertura" durationInFrames={4 * fps}>
        <Intro />
      </TransitionSeries.Sequence>
      <TransitionSeries.Transition presentation={fade()} timing={linearTiming({durationInFrames: 12})} />
      <TransitionSeries.Sequence name="Requisitos" durationInFrames={5 * fps}>
        <Requisitos />
      </TransitionSeries.Sequence>
      <TransitionSeries.Transition presentation={slide({direction: 'from-right'})} timing={linearTiming({durationInFrames: 12})} />
      <TransitionSeries.Sequence name="Passo 1 - Instalar" durationInFrames={6 * fps}>
        <Instalar />
      </TransitionSeries.Sequence>
      <TransitionSeries.Transition presentation={slide({direction: 'from-right'})} timing={linearTiming({durationInFrames: 12})} />
      <TransitionSeries.Sequence name="Passo 2 - Ligar" durationInFrames={6 * fps}>
        <Ligar />
      </TransitionSeries.Sequence>
      <TransitionSeries.Transition presentation={slide({direction: 'from-right'})} timing={linearTiming({durationInFrames: 12})} />
      <TransitionSeries.Sequence name="Passo 3 - Acesso" durationInFrames={6 * fps}>
        <Acesso />
      </TransitionSeries.Sequence>
      <TransitionSeries.Transition presentation={fade()} timing={linearTiming({durationInFrames: 12})} />
      <TransitionSeries.Sequence name="Final" durationInFrames={5 * fps}>
        <Final />
      </TransitionSeries.Sequence>
    </TransitionSeries>
  );
};
