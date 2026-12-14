import React from 'react';
import {Composition} from 'remotion';
import {FullVideo} from './FullVideo';
import {TOTAL_FRAMES} from './lib/narr';
import {Tutorial} from './Tutorial';

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="TutorialCompleto" component={FullVideo} durationInFrames={TOTAL_FRAMES} fps={30} width={1920} height={1080} />
    <Composition id="TutorialAmostra" component={Tutorial} durationInFrames={900} fps={30} width={1920} height={1080} />
  </>
);
