// Tira fotos de quadros de cada cena (sem renderizar o vídeo todo). Uso: node scripts/check.mjs [s05 s08 ...]
import path from 'node:path';
import fs from 'node:fs';
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';

const ROOT = path.resolve(import.meta.dirname, '..');
const OUT = path.join(ROOT, 'out', 'check-full');
fs.mkdirSync(OUT, {recursive: true});
const {scenes} = JSON.parse(fs.readFileSync(path.join(ROOT, 'src', 'narracao.json'), 'utf8'));
const only = process.argv.slice(2);
const serveUrl = await bundle({entryPoint: path.join(ROOT, 'src', 'index.ts')});
const composition = await selectComposition({serveUrl, id: 'TutorialCompleto'});
let start = 0;
for (const s of scenes) {
  const len = 8 + Math.ceil((s.durationMs / 1000) * 30) + 18;
  if (!only.length || only.some((o) => s.id.startsWith(o))) {
    for (const [tag, frac] of [['a', 0.45], ['b', 0.9]]) {
      const frame = start + Math.round(len * frac);
      try {
        await renderStill({serveUrl, composition, frame, output: path.join(OUT, `${s.id}-${tag}.png`), scale: 0.4});
      } catch (e) {
        console.log('ERRO', s.id, String(e.message).split('\n')[0]);
        break;
      }
    }
    console.log('ok', s.id);
  }
  start += len - 10;
}
