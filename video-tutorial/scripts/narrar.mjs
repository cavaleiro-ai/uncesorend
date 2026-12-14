// Gera a narração (ElevenLabs, com tempo por caractere) e src/narracao.json com as palavras da legenda.
// Uso: EL_KEY=<chave> node scripts/narrar.mjs [id-da-cena ...]   (a chave nunca é gravada em arquivo)
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {ROTEIRO} from './roteiro.mjs';

const KEY = process.env.EL_KEY;
const VOICE = process.env.EL_VOICE || 'KmKG5YNAqLtKaL3CyApW'; // Adonis (profissional, pt-BR)
const MODEL = 'eleven_multilingual_v2';
const SETTINGS = {stability: 0.5, similarity_boost: 0.8, style: 0.15, use_speaker_boost: true};
const ROOT = path.resolve(import.meta.dirname, '..');
const AUDIO = path.join(ROOT, 'scripts', 'audio-bruto'); // como veio da ElevenLabs (com respiração)
const FINAL = path.join(ROOT, 'public', 'audio'); // limpo pelo respiros.py
const OUT = path.join(ROOT, 'scripts', 'narracao-cache.json'); // com o tempo por caractere
const LEAN = path.join(ROOT, 'src', 'narracao.json'); // só o que o vídeo usa
fs.mkdirSync(AUDIO, {recursive: true});
fs.mkdirSync(FINAL, {recursive: true});

const tokens = (text) =>
  [...text.matchAll(/\{([^|}]+)\|([^}]+)\}|(\S+)/g)].map((m) => (m[3] ? {show: m[3], say: m[3]} : {show: m[1], say: m[2]}));
const spoken = (text) => tokens(text).map((t) => t.say).join(' ');

const old = fs.existsSync(OUT) ? JSON.parse(fs.readFileSync(OUT, 'utf8')) : {scenes: []};
const only = process.argv.slice(2);
const scenes = [];
for (let i = 0; i < ROTEIRO.length; i++) {
  const {id, text} = ROTEIRO[i];
  const say = spoken(text);
  const hash = crypto.createHash('sha1').update(VOICE + MODEL + JSON.stringify(SETTINGS) + say).digest('hex').slice(0, 12);
  const mp3 = path.join(AUDIO, `${id}.mp3`);
  const prev = old.scenes.find((s) => s.id === id);
  let alignment;
  if (prev && prev.hash === hash && fs.existsSync(mp3) && !only.includes(id)) {
    alignment = prev.alignment;
  } else {
    if (!KEY) throw new Error('defina EL_KEY');
    const body = {
      text: say,
      model_id: MODEL,
      voice_settings: SETTINGS,
      previous_text: i ? spoken(ROTEIRO[i - 1].text) : undefined,
      next_text: i < ROTEIRO.length - 1 ? spoken(ROTEIRO[i + 1].text) : undefined,
    };
    const r = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${VOICE}/with-timestamps?output_format=mp3_44100_128`, {
      method: 'POST',
      headers: {'xi-api-key': KEY, 'Content-Type': 'application/json'},
      body: JSON.stringify(body),
    });
    if (!r.ok) throw new Error(`${id}: HTTP ${r.status} ${(await r.text()).slice(0, 300)}`);
    const j = await r.json();
    fs.writeFileSync(mp3, Buffer.from(j.audio_base64, 'base64'));
    alignment = j.alignment;
    console.log('gerado', id, say.length, 'caracteres');
  }
  // palavras: posição de cada token na fala -> tempo do 1º e do último caractere
  const words = [];
  let pos = 0;
  for (const t of tokens(text)) {
    const a = pos, b = pos + t.say.length - 1;
    pos += t.say.length + 1;
    const st = alignment.character_start_times_seconds, en = alignment.character_end_times_seconds;
    words.push({text: t.show, startMs: Math.round(st[a] * 1000), endMs: Math.round(en[Math.min(b, en.length - 1)] * 1000)});
  }
  scenes.push({id, audio: `audio/${id}.mp3`, raw: mp3, out: path.join(FINAL, `${id}.mp3`), hash, words, alignment});
}
fs.writeFileSync(OUT, JSON.stringify({scenes: scenes.map(({raw, out, ...r}) => r)}, null, 0));
// tira as respirações, encurta as pausas e grava src/narracao.json com os tempos novos
const BRUTO = path.join(ROOT, 'scripts', 'bruto.json');
fs.writeFileSync(BRUTO, JSON.stringify({scenes: scenes.map(({alignment, hash, ...r}) => r)}));
execFileSync('python', [path.join(ROOT, 'scripts', 'respiros.py'), BRUTO, LEAN], {stdio: 'inherit'});
// apaga o áudio de cenas que saíram do roteiro (cena renomeada ou removida), só arquivos sNN-*.mp3
const ids = new Set(ROTEIRO.map((s) => s.id));
for (const dir of [AUDIO, FINAL]) {
  for (const f of fs.readdirSync(dir)) {
    if (/^s\d{2}-.+\.mp3$/.test(f) && !ids.has(f.slice(0, -4))) {
      fs.rmSync(path.join(dir, f));
      console.log('apagado (cena fora do roteiro):', path.relative(ROOT, path.join(dir, f)));
    }
  }
}
