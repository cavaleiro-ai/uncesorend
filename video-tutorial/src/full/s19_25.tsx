import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Highlight, StepHeader} from '../components';
import {useAt} from '../lib/narr';
import {Between, Card, Field, Keys, Pill, Pop, ShotCam, Slide, Typed} from '../lib/ui';
import {C, clamp, MONO} from '../theme';
import {scene, WinAt} from './parts';

/* 19 · Os dois modos */
export const S19 = scene('s19-usar-chat', () => {
  const at = useAt();
  const ag = at('Agente');
  return (
    <>
      <StepHeader step="PASSO 7" title="Os dois modos do chat" />
      <WinAt x={110} y={270} w={820} title="Cursor  ·  💬 Dolphin">
        <div style={{position: 'relative', width: 820, height: 560}}>
          <Between a={0} b={ag}>
            <ShotCam src="img/dolphin-chat-chat.png" iw={1140} ih={1230} width={820} height={560} cam={[{f: 0, x: 570, y: 380, z: 1}]}>
              {(s) => <Highlight s={s} x={850} y={188} w={265} h={30} delay={at('copiar')} label="copiar · inserir · aplicar" color={C.cyan} labelPos="bottom" />}
            </ShotCam>
          </Between>
          <Between a={ag}>
            <ShotCam src="img/dolphin-chat-agente.png" iw={1140} ih={1230} width={820} height={560} cam={[{f: 0, x: 500, y: 430, z: 1.15}]}>
              {(s) => (
                <>
                  <Highlight s={s} x={20} y={604} w={330} h={44} delay={at('diferenca')} label="a diferença" color={C.yellow} labelPos="bottom" />
                  <Highlight s={s} x={30} y={547} w={436} h={44} delay={at('Aprovar')} label="Aprovar ou Recusar" color={C.green} />
                </>
              )}
            </ShotCam>
          </Between>
        </div>
      </WinAt>
      <div style={{position: 'absolute', left: 1000, top: 290, width: 820}}>
        <Slide at={at('Chat', 2)}>
          <div style={{fontSize: 54, fontWeight: 800, color: C.cyan}}>💬 Chat</div>
          <div style={{fontSize: 36, color: C.dim, marginTop: 6}}>só conversa · código com botões</div>
        </Slide>
        <Slide at={ag} style={{marginTop: 50}}>
          <div style={{fontSize: 54, fontWeight: 800, color: C.violet}}>🛠 Agente</div>
          <div style={{fontSize: 36, color: C.dim, marginTop: 6}}>lê o projeto · propõe mudanças · roda comandos</div>
        </Slide>
        <Pop at={at('aprovacao')} style={{marginTop: 46}}>
          <Pill color={C.green} size={36}>✋ sempre pede a sua aprovação</Pill>
        </Pop>
      </div>
    </>
  );
});

/* 20 · Outras opções */
export const S20 = scene('s20-outros', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const q = at('qualquer');
  const tr = at('trocar');
  return (
    <>
      <StepHeader step="OUTRAS OPÇÕES" title="Cline, Continue e seus programas" />
      <div style={{position: 'absolute', right: 110, top: 120, display: 'flex', gap: 20}}>
        <Pop at={at('Cline')}>
          <Pill color={C.cyan}>Cline</Pill>
        </Pop>
        <Pop at={at('Continue')}>
          <Pill color={C.violet}>Continue</Pill>
        </Pop>
      </div>
      <WinAt x={110} y={270} w={860} title="Cline  ·  API Configuration" at={at('Cline', 2) - 4}>
        <div style={{padding: '26px 34px', height: 540}}>
          <div style={{fontSize: 26, color: C.dim, fontFamily: MONO, marginBottom: 8}}>API Provider</div>
          <div style={{height: 66, borderRadius: 12, background: '#0b1222', border: `3px solid ${frame >= at('Compatible') ? C.green : C.border}`, display: 'flex', alignItems: 'center', padding: '0 22px', fontSize: 30, fontWeight: 800, marginBottom: 26}}>
            {frame >= at('Compatible') ? 'OpenAI Compatible ▾' : 'OpenRouter ▾'}
          </div>
          <Field label="Base URL" value="https://seu-dominio.ngrok-free.dev/v1" at={at('endereco')} width={790} />
          <Field label="API Key" value="••••••••••••••••••••" at={at('chave')} width={790} />
          <Field label="Model ID" value="dolphin" at={at('dolphin')} width={790} />
        </div>
      </WinAt>
      <WinAt x={1010} y={270} w={800} title="meu_programa.py" at={q} mono>
        <div style={{padding: '24px 28px', fontFamily: MONO, fontSize: 25, lineHeight: 1.75, height: 540, background: '#0b1020'}}>
          <div style={{color: C.violet}}>from openai import OpenAI</div>
          <br />
          <div>client = OpenAI(</div>
          <div style={{background: frame >= tr ? `${C.yellow}2a` : 'transparent', color: frame >= tr ? C.yellow : C.text}}>  base_url="https://seu-dominio…/v1",</div>
          <div style={{background: frame >= tr ? `${C.yellow}2a` : 'transparent', color: frame >= tr ? C.yellow : C.text}}>  api_key="SUA_CHAVE",</div>
          <div>)</div>
          <div>r = client.chat.completions.create(</div>
          <div>  model="dolphin", messages=[...])</div>
        </div>
      </WinAt>
      <Pop at={at('guia')} style={{position: 'absolute', left: 1010, top: 830 - 40}}>
        <Pill color={C.cyan} size={28}>📘 exemplos completos no guia</Pill>
      </Pop>
    </>
  );
});

/* 21 · Ligar com o Windows */
const Box: React.FC<{x: number; y: number; at: number; n: string; title: string; children: React.ReactNode}> = ({x, y, at, n, title, children}) => (
  <Pop at={at} from={0.85} style={{position: 'absolute', left: x, top: y}}>
    <div style={{width: 830, height: 250, borderRadius: 24, background: C.panel, border: `2px solid ${C.border}`, padding: '24px 32px'}}>
      <div style={{fontSize: 30, fontWeight: 800, color: C.cyan}}>
        {n} · <span style={{color: C.text}}>{title}</span>
      </div>
      <div style={{marginTop: 22}}>{children}</div>
    </div>
  </Pop>
);
export const S21 = scene('s21-windows', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const nunca = at('nunca');
  return (
    <>
      <StepHeader step="PASSO 8" title="Ligar junto com o Windows" />
      <Box x={110} y={280} at={at('Windows', 2)} n="1" title="Win + R">
        <div style={{display: 'flex', alignItems: 'center', gap: 30}}>
          <Keys keys={[['⊞ Win', at('Windows', 2)], ['R', at('R', 1, true)]]} size={0.55} />
          <div style={{flex: 1, height: 62, borderRadius: 10, background: '#0b1222', border: `3px solid ${C.cyan}`, display: 'flex', alignItems: 'center', padding: '0 18px', fontFamily: MONO, fontSize: 30}}>
            <Typed at={at('shell:startup')} text="shell:startup" cps={14} />
          </div>
        </div>
      </Box>
      <Box x={980} y={280} at={at('atalho')} n="2" title="Pasta Inicializar">
        <div style={{display: 'flex', alignItems: 'center', gap: 24, fontSize: 32}}>
          📁 Inicializar
          <div style={{translate: `${interpolate(frame, [at('arraste'), at('arraste') + 20], [300, 0], clamp)}px 0px`, opacity: interpolate(frame, [at('arraste'), at('arraste') + 8], [0, 1], clamp), padding: '10px 20px', borderRadius: 12, border: `2px dashed ${C.cyan}`, fontWeight: 700}}>
            ↪ start.bat - Atalho
          </div>
        </div>
      </Box>
      <Box x={110} y={560} at={at('energia')} n="3" title="Energia">
        <div style={{display: 'flex', alignItems: 'center', gap: 24, fontSize: 32}}>
          Suspender o computador:
          <div style={{padding: '10px 24px', borderRadius: 10, background: frame >= nunca ? C.green : '#334155', color: frame >= nunca ? '#05210f' : C.text, fontWeight: 800}}>
            {frame >= nunca ? 'Nunca' : 'Após 30 min'}
          </div>
        </div>
      </Box>
      <Box x={980} y={560} at={at('worker')} n="4" title="No painel: já vem ligado">
        <div style={{display: 'flex', alignItems: 'center', gap: 26, fontFamily: MONO, fontSize: 34}}>
          AUTO_START_WORKER =
          <div style={{width: 100, height: 52, borderRadius: 26, background: C.green, position: 'relative'}}>
            <div style={{position: 'absolute', top: 6, left: 54, width: 40, height: 40, borderRadius: 20, background: '#fff'}} />
          </div>
          <b style={{color: C.green}}>true</b>
        </div>
        <div style={{fontSize: 24, color: C.dim, marginTop: 14}}>o painel abre e o worker inicia sozinho</div>
      </Box>
      <Pop at={at('ligar', 2)} style={{position: 'absolute', right: 110, top: 120}}>
        <Pill color={C.green} solid size={40}>✅ Liga sozinho</Pill>
      </Pop>
    </>
  );
});

/* 22 · Trocar de modelo */
export const S22 = scene('s22-trocar-modelo', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const g = at('.gguf');
  const pa = at('Parar');
  return (
    <>
      <StepHeader step="EXTRA" title="Trocar de modelo" />
      <WinAt x={110} y={290} w={620} title="C:\uncesorend\models" mono>
        <div style={{padding: '14px 0', height: 260}}>
          <div style={{height: 70, display: 'flex', alignItems: 'center', gap: 18, padding: '0 26px', fontSize: 28, color: C.dim}}>🧠 Dolphin-…-Q4_K_M.gguf</div>
          {frame >= g ? (
            <div
              style={{
                height: 70,
                display: 'flex',
                alignItems: 'center',
                gap: 18,
                padding: '0 26px',
                fontSize: 28,
                fontWeight: 800,
                background: `${C.green}22`,
                translate: `0px ${interpolate(frame, [g, g + 16], [-120, 0], clamp)}px`,
                opacity: interpolate(frame, [g, g + 8], [0, 1], clamp),
              }}
            >
              🧠 novo-modelo.gguf <span style={{marginLeft: 'auto', color: C.green, fontSize: 24}}>novo</span>
            </div>
          ) : null}
        </div>
      </WinAt>
      <WinAt x={780} y={290} w={1030} title="Painel" at={at('Modelo') - 4}>
        <div style={{position: 'relative', width: 1030, height: 480}}>
          <Between a={0} b={pa}>
            <ShotCam src="img/painel-modelo.png" iw={1360} ih={320} width={1030} height={480} cam={[{f: 0, x: 680, y: 160, z: 1}]}>
              {(s) => (
                <>
                  <Highlight s={s} x={53} y={203} w={18} h={18} delay={at('selecione')} label="1 · selecione" color={C.cyan} labelPos="bottom" />
                  <Highlight s={s} x={310} y={250} w={137} h={40} delay={at('Tornar')} label="2 · Tornar padrão" color={C.yellow} labelPos="bottom" />
                </>
              )}
            </ShotCam>
          </Between>
          <Between a={pa}>
            <ShotCam src="img/painel-estado.png" iw={1360} ih={755} width={1030} height={480} cam={[{f: 0, x: 400, y: 640, z: 1.4}]}>
              {(s) => (
                <>
                  <Highlight s={s} x={362} y={680} w={129} h={40} delay={pa} label="3 · Parar" color="#f87171" />
                  <Highlight s={s} x={43} y={680} w={308} h={40} delay={at('Iniciar')} label="4 · Iniciar" color={C.green} />
                </>
              )}
            </ShotCam>
          </Between>
        </div>
      </WinAt>
      <Pop at={at('continuam')} style={{position: 'absolute', left: 110, top: 640}}>
        <Pill color={C.green} size={32}>✔ seus programas continuam iguais</Pill>
      </Pop>
    </>
  );
});

/* 23 · Segurança */
export const S23 = scene('s23-seguranca', () => {
  const at = useAt();
  return (
    <>
      <StepHeader step="SEGURANÇA" title="Três cuidados" />
      <div style={{position: 'absolute', top: 290, left: 0, right: 0, display: 'flex', justifyContent: 'center', gap: 40}}>
        <Pop at={at('Um', 1, true)}>
          <Card icon="🔑" title="Não compartilhe a chave" text="vazou? troque em Configuração e reinicie o worker" color={C.yellow} width={540} />
        </Pop>
        <Pop at={at('Dois', 1, true)}>
          <Card icon="🛡️" title="Internet: só conversa" text="o que mexe no seu PC fica bloqueado de fora" color={C.cyan} width={540} />
        </Pop>
        <Pop at={at('Tres', 1, true)}>
          <Card icon="🚫" title="Não publique segredos" text={<>nunca envie <b style={{color: C.text}}>worker.env</b> nem <b style={{color: C.text}}>ngrok.yml</b></>} color="#f87171" width={540} />
        </Pop>
      </div>
    </>
  );
});

/* 24 · Problemas */
export const S24 = scene('s24-problemas', () => {
  const at = useAt();
  return (
    <>
      <StepHeader step="PROBLEMAS" title="Se algo der errado" />
      <div style={{position: 'absolute', top: 290, left: 0, right: 0, display: 'flex', justifyContent: 'center', gap: 30}}>
        <Pop at={at('401')}>
          <Card icon={<b style={{fontFamily: MONO}}>401</b>} title="Chave errada" text="copie de novo pelo painel" color="#f87171" width={410} />
        </Pop>
        <Pop at={at('502')}>
          <Card icon={<b style={{fontFamily: MONO}}>502</b>} title="Worker parado" text="clique em ▶ Iniciar" color={C.yellow} width={410} />
        </Pop>
        <Pop at={at('3200')}>
          <Card icon={<b style={{fontFamily: MONO}}>3200</b>} title="Túnel desligado" text="ligue o PC ou o túnel" color={C.violet} width={410} />
        </Pop>
        <Pop at={at('lento')}>
          <Card icon="🐢" title="Muito lento" text="use a versão menor (Q4_K_M)" color={C.cyan} width={410} />
        </Pop>
      </div>
      <Pop at={at('tabela')} style={{position: 'absolute', top: 740, left: 0, right: 0, display: 'flex', justifyContent: 'center'}}>
        <Pill color={C.cyan} size={32}>📘 tabela completa no README</Pill>
      </Pop>
    </>
  );
});

/* 25 · Encerramento */
const STEPS = ['Instalar', 'Ligar o servidor', 'Testar', 'Rede de casa', 'Internet (ngrok)', 'Cursor / VS Code', 'Ligar com o Windows', 'Segurança'];
export const S25 = scene('s25-fim', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const end = at('qualquer');
  const bons = at('Bons');
  const b = spring({frame: frame - bons, fps, config: {damping: 13}});
  return (
    <>
      <div style={{position: 'absolute', left: 140, top: 130}}>
        {STEPS.map((s, i) => {
          const t = 8 + (i * (end - 8)) / STEPS.length;
          const on = frame >= t;
          return (
            <div key={s} style={{display: 'flex', alignItems: 'center', gap: 24, height: 78, fontSize: 40, fontWeight: 700, color: on ? C.text : '#46526b'}}>
              <div style={{width: 50, height: 50, borderRadius: 25, background: on ? C.green : 'transparent', border: `3px solid ${on ? C.green : '#46526b'}`, color: '#05210f', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 32, scale: on ? String(interpolate(frame, [t, t + 6], [1.4, 1], clamp)) : '1'}}>
                {on ? '✓' : ''}
              </div>
              {s}
            </div>
          );
        })}
      </div>
      <div style={{position: 'absolute', left: 860, top: 190, right: 110}}>
        <Pop at={0}>
          <div style={{fontSize: 120, fontWeight: 800, letterSpacing: -2}}>Pronto! 🎉</div>
        </Pop>
        <Pop at={at('README')} style={{marginTop: 30}}>
          <Pill color={C.cyan} size={36}>📘 guia completo: README do projeto</Pill>
        </Pop>
        <div style={{marginTop: 60, opacity: b, scale: String(interpolate(b, [0, 1], [0.8, 1])), fontSize: 92, fontWeight: 800, background: `linear-gradient(90deg, ${C.cyan}, ${C.violet})`, WebkitBackgroundClip: 'text', color: 'transparent'}}>
          Bons projetos!
        </div>
      </div>
    </>
  );
});
