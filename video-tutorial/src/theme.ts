import {loadFont as loadInter} from '@remotion/google-fonts/Inter';
import {loadFont as loadMono} from '@remotion/google-fonts/JetBrainsMono';
import {Easing} from 'remotion';

export const {fontFamily: SANS} = loadInter('normal', {weights: ['400', '600', '800'], subsets: ['latin']});
export const {fontFamily: MONO} = loadMono('normal', {weights: ['400', '700'], subsets: ['latin']});

export const C = {
  bg: '#070b16',
  panel: '#0f1626',
  border: '#22304a',
  text: '#eef2ff',
  dim: '#93a3c3',
  cyan: '#22d3ee',
  violet: '#a78bfa',
  green: '#34d399',
  yellow: '#fbbf24',
};

export const EASE = Easing.bezier(0.16, 1, 0.3, 1);
export const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
