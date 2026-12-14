import React from 'react';
import {Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Cursor, Rise, StepHeader} from '../components';
import {useAt} from '../lib/narr';
import {Between, Card, Keys, Pill, Pop, Progress, Ring, TermLines, Typed} from '../lib/ui';
import {C, clamp, MONO} from '../theme';
import {scene, WinAt, WinLogo} from './parts';

/* 1 · Abertura */
export const S01 = scene('s01-abertura', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const pop = spring({frame, fps, config: {damping: 11}});
  return (
    <div style={{position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', paddingTop: 80}}>
      <div
        style={{
          width: 190,
          height: 190,
          borderRadius: 50,
          background: `linear-gradient(135deg, ${C.cyan}, ${C.violet})`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          scale: String(pop),
          rotate: `${interpolate(pop, [0, 1], [-25, 0])}deg`,
          boxShadow: `0 0 ${60 + 20 * Math.sin(frame / 8)}px ${C.cyan}77`,
        }}
      >
        <Img src={staticFile('img/icon.png')} style={{width: 146, height: 146}} />
      </div>
      <Rise delay={6}>
        <div style={{fontSize: 104, fontWeight: 800, marginTop: 40, letterSpacing: -2, textAlign: 'center', lineHeight: 1.08}}>
          Seu próprio <span style={{color: C.cyan}}>ChatGPT</span>
        </div>
      </Rise>
      <Rise delay={at('computador')}>
        <div style={{fontSize: 104, fontWeight: 800, letterSpacing: -2, textAlign: 'center'}}>
          rodando no <span style={{color: C.violet}}>seu computador</span>
        </div>
      </Rise>
      <div style={{display: 'flex', gap: 30, marginTop: 50}}>
        <Pop at={at('mensalidade')}>
          <Pill color={C.green}>💸 Sem mensalidade</Pill>
        </Pop>
        <Pop at={at('limite')}>
          <Pill color={C.cyan}>♾️ Sem limite de mensagens</Pill>
        </Pop>
        <Pop at={at('dados')}>
          <Pill color={C.violet}>🔒 Seus dados ficam com você</Pill>
        </Pop>
      </div>
      <Pop at={at('passo')} style={{marginTop: 46}}>
        <Pill color={C.yellow} solid size={40}>
          Passo a passo · do zero · para iniciantes
        </Pill>
      </Pop>
    </div>
  );
});

/* 2 · O que vamos montar */
const Arrow: React.FC<{at: number}> = ({at}) => {
  const frame = useCurrentFrame();
  const w = interpolate(frame, [at, at + 14], [0, 70], clamp);
  return (
    <div style={{width: 90, display: 'flex', alignItems: 'center'}}>
      <div style={{height: 6, width: w, background: C.dim, borderRadius: 3}} />
      {frame > at + 12 ? <div style={{color: C.dim, fontSize: 40, marginLeft: -8}}>▶</div> : null}
    </div>
  );
};
export const S02 = scene('s02-como-funciona', () => {
  const at = useAt();
  return (
    <>
      <StepHeader step="COMO FUNCIONA" title="O que nós vamos montar" />
      <div style={{position: 'absolute', top: 330, left: 0, right: 0, display: 'flex', justifyContent: 'center', alignItems: 'center'}}>
        <Pop at={at('placa')}>
          <Card icon="🎮" title="Placa de vídeo" text="roda o modelo de IA" color={C.green} width={340} />
        </Pop>
        <Arrow at={at('worker')} />
        <Pop at={at('worker')}>
          <Card icon="⚙️" title="Worker" text="recebe as perguntas e responde" color={C.cyan} width={340} />
        </Pop>
        <Arrow at={at('painel')} />
        <Pop at={at('painel')}>
          <Card icon="🖥️" title="Painel" text="controle tudo com cliques" color={C.violet} width={340} />
        </Pop>
        <Arrow at={at('tunel')} />
        <Pop at={at('tunel')}>
          <Card icon="🌍" title="Túnel" text="use de qualquer lugar" color={C.yellow} width={340} />
        </Pop>
      </div>
    </>
  );
});

/* 3 · Requisitos */
export const S03 = scene('s03-requisitos', () => {
  const at = useAt();
  return (
    <>
      <StepHeader step="ANTES DE COMEÇAR" title="O que você precisa" />
      <div style={{position: 'absolute', top: 300, left: 0, right: 0, display: 'flex', justifyContent: 'center', gap: 36}}>
        <Pop at={at('NVIDIA')}>
          <Card icon="🎮" title="Placa NVIDIA" text="16 a 24 GB de memória de vídeo" color={C.cyan} />
        </Pop>
        <Pop at={at('Windows')}>
          <Card icon={<div style={{height: 110, display: 'flex', alignItems: 'center', justifyContent: 'center'}}><WinLogo /></div>} title="Windows" text="versão 10 ou 11" color={C.violet} />
        </Pop>
        <Pop at={at('25')}>
          <Card icon="💾" title="25 GB livres" text="no disco, de preferência SSD" color={C.green} />
        </Pop>
        <Pop at={at('ngrok')}>
          <Card icon="🌍" title="Conta no ngrok" text="grátis, só para usar fora de casa" color={C.yellow} />
        </Pop>
      </div>
      <Pop at={at('programar')} style={{position: 'absolute', top: 730, left: 0, right: 0, display: 'flex', justifyContent: 'center'}}>
        <Pill color={C.green} size={40}>✔ Não precisa saber programar</Pill>
      </Pop>
    </>
  );
});

/* 4 · Ver a VRAM */
export const S04 = scene('s04-ver-vram', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const g = at('Gerenciador');
  const onDesemp = frame >= at('Desempenho');
  const onGpu = frame >= at('GPU');
  return (
    <>
      <StepHeader step="DICA" title="Quanta memória tem a sua placa?" />
      <Between a={0} b={g + 10} style={{display: 'flex', justifyContent: 'center', alignItems: 'center'}}>
        <Keys keys={[['Ctrl', at('Ctrl')], ['Shift', at('Shift')], ['Esc', at('Esc')]]} />
      </Between>
      <WinAt x={260} y={270} w={1400} title="Gerenciador de Tarefas" at={g}>
        <div style={{height: 60, display: 'flex', gap: 40, alignItems: 'center', padding: '0 30px', borderBottom: `2px solid ${C.border}`, fontSize: 26}}>
          {['Processos', 'Desempenho', 'Histórico de aplicativos', 'Inicializar'].map((t) => (
            <span key={t} style={{color: t === 'Desempenho' && onDesemp ? C.cyan : C.dim, fontWeight: t === 'Desempenho' && onDesemp ? 800 : 400, borderBottom: t === 'Desempenho' && onDesemp ? `4px solid ${C.cyan}` : 'none', paddingBottom: 6}}>
              {t}
            </span>
          ))}
        </div>
        <div style={{display: 'flex', height: 446}}>
          <div style={{width: 420, borderRight: `2px solid ${C.border}`, padding: '10px 0'}}>
            {[
              ['CPU', '12%'],
              ['Memória', '9,8/32 GB'],
              ['Disco 0 (C:)', 'SSD'],
              ['Ethernet', '1 Gbps'],
              ['GPU 0', 'NVIDIA RTX 3090'],
            ].map(([a, b]) => {
              const on = a === 'GPU 0' && onGpu;
              return (
                <div key={a} style={{height: 80, padding: '10px 26px', background: on ? `${C.cyan}2a` : 'transparent', borderLeft: `6px solid ${on ? C.cyan : 'transparent'}`}}>
                  <div style={{fontSize: 28, fontWeight: 700}}>{a}</div>
                  <div style={{fontSize: 22, color: C.dim}}>{b}</div>
                </div>
              );
            })}
          </div>
          <div style={{flex: 1, padding: '20px 30px', opacity: onGpu ? 1 : 0.25}}>
            <div style={{fontSize: 40, fontWeight: 800}}>GPU · NVIDIA GeForce RTX 3090</div>
            <svg width="900" height="150" style={{marginTop: 14}}>
              <rect x="0" y="0" width="900" height="150" fill="#0b1222" stroke={C.border} />
              <polyline fill="none" stroke={C.cyan} strokeWidth="3" points={Array.from({length: 46}, (_, i) => `${i * 20},${110 - 30 * Math.abs(Math.sin((i + frame / 6) / 3))}`).join(' ')} />
            </svg>
            <div style={{fontSize: 28, color: C.dim, marginTop: 20}}>Utilização 3%</div>
            <div style={{fontSize: 34, marginTop: 12, display: 'flex', justifyContent: 'space-between', width: 880}}>
              <span>Memória dedicada da GPU</span>
              <b style={{color: C.green}}>1,2 / 24,0 GB</b>
            </div>
          </div>
        </div>
      </WinAt>
      <Ring x={710} y={692} w={900} h={50} at={at('dedicada')} label="Este número" color={C.yellow} />
      <Pop at={at('16')} style={{position: 'absolute', left: 1080, top: 770}}>
        <Pill color={C.green} solid size={40}>16 GB ou mais = pronto ✅</Pill>
      </Pop>
    </>
  );
});

/* 5 · Baixar (um comando) */
const COMANDO = 'irm https://raw.githubusercontent.com/cavaleiro-ai/uncesorend/main/instalar-web.ps1 | iex';
export const S05 = scene('s05-baixar', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const win = at('Windows');
  const ps = at('PowerShell');
  const enter1 = at('Enter');
  const gh = at('GitHub');
  const copie = at('copie');
  const cole = at('cole');
  const enter2 = at('Enter', 2);
  const pasta = at('pasta');
  const pref = at('Prefere');
  return (
    <>
      <StepHeader step="PASSO 1" title="Baixar o projeto: um comando" />
      {/* tecla Windows → PowerShell */}
      <Between a={0} b={enter1} style={{display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 50}}>
        <Keys keys={[['⊞ Win', win]]} size={0.8} />
        <div style={{width: 720, height: 96, borderRadius: 18, background: '#0b1222', border: `3px solid ${frame >= ps ? C.cyan : C.border}`, display: 'flex', alignItems: 'center', gap: 16, padding: '0 28px', fontSize: 44}}>
          🔍 <Typed at={ps} text="PowerShell" cps={12} />
        </div>
        <Pop at={enter1 - 8}>
          <Pill color={C.cyan} size={34}>Enter ↵</Pill>
        </Pop>
      </Between>
      {/* janela do PowerShell */}
      <WinAt x={110} y={290} w={1060} title="Windows PowerShell" at={enter1} until={pref} mono>
        <div style={{padding: '22px 26px', height: 440, background: '#012456', fontFamily: MONO, fontSize: 23, lineHeight: 1.6, wordBreak: 'break-all'}}>
          <div>
            PS C:\Users\voce&gt; {frame >= cole ? <Typed at={cole} text={COMANDO} cps={70} caret={frame < enter2} /> : null}
          </div>
          {frame >= enter2 + 4 ? <div style={{color: C.cyan, marginTop: 18}}>Baixando o projeto para C:\uncesorend ...</div> : null}
          {frame >= enter2 + 22 ? <div style={{color: C.cyan}}>Projeto baixado. Abrindo o instalador ...</div> : null}
          {frame >= pasta + 6 ? <div style={{color: '#7dd3fc', marginTop: 18}}>[1/6] Conferindo este PC</div> : null}
        </div>
      </WinAt>
      {/* página do projeto: o comando com o botão de copiar */}
      <WinAt x={1210} y={290} w={600} title="github.com/cavaleiro-ai/uncesorend" at={gh} until={pref} mono>
        <div style={{padding: '22px 24px', height: 440}}>
          <div style={{fontSize: 30, fontWeight: 800}}>Passo 1 — Baixar o projeto</div>
          <div style={{fontSize: 23, color: C.dim, margin: '10px 0 18px'}}>Opção A — um comando (recomendada)</div>
          <div style={{position: 'relative', borderRadius: 10, background: '#161b22', border: `3px solid ${frame >= copie ? C.green : C.border}`, padding: '18px 74px 18px 18px', fontFamily: MONO, fontSize: 21, lineHeight: 1.5, wordBreak: 'break-all'}}>
            {COMANDO}
            <div style={{position: 'absolute', right: 10, top: 10, padding: '4px 12px', borderRadius: 8, background: frame >= copie ? C.green : '#30363d', color: frame >= copie ? '#05210f' : C.text, fontSize: 24, fontWeight: 800}}>
              {frame >= copie + 6 ? '✓' : '⧉'}
            </div>
          </div>
          {frame >= copie + 6 ? <div style={{marginTop: 18, fontSize: 24, color: C.green, fontWeight: 700}}>✓ copiado</div> : null}
        </div>
      </WinAt>
      <Cursor
        path={[
          {f: copie - 22, x: 1500, y: 860},
          {f: copie, x: 1758, y: 462},
          {f: cole - 14, x: 1758, y: 462},
          {f: cole, x: 640, y: 420},
          {f: enter2 + 10, x: 640, y: 420},
          {f: enter2 + 30, x: 1000, y: 980},
        ]}
        clicks={[copie + 2, cole + 2]}
      />
      <Pop at={pasta} until={pref} style={{position: 'absolute', left: 110, top: 800}}>
        <Pill color={C.green} size={32}>📁 C:\uncesorend · e a instalação já começa</Pill>
      </Pop>
      {/* sem comandos: ZIP */}
      <Pop at={pref} style={{position: 'absolute', top: 250, left: 0, right: 0, display: 'flex', justifyContent: 'center'}}>
        <Pill color={C.dim} size={36}>Sem comandos? Pelo ZIP:</Pill>
      </Pop>
      <div style={{position: 'absolute', top: 360, left: 0, right: 0, display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 34}}>
        <Pop at={at('ZIP')}>
          <Card icon="📦" title="Download ZIP" text="botão verde Code" color={C.dim} width={400} />
        </Pop>
        <Pop at={at('extraia') - 6}>
          <div style={{fontSize: 70, color: C.dim}}>➜</div>
        </Pop>
        <Pop at={at('extraia')}>
          <Card icon="📁" title="C:\uncesorend" text="Extrair tudo" color={C.cyan} width={400} />
        </Pop>
        <Pop at={at('instalar.bat') - 6}>
          <div style={{fontSize: 70, color: C.dim}}>➜</div>
        </Pop>
        <Pop at={at('instalar.bat')}>
          <Card icon="⚙️" title="instalar.bat" text="dois cliques" color={C.green} width={400} />
        </Pop>
      </div>
    </>
  );
});

/* 6 · Instalar (automático) */
export const S06 = scene('s06-instalar', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const py = at('Python');
  const m = at('modelo');
  const VERSOES: [string, string, string, number][] = [
    ['24 GB', 'Q6_K', '18 GB', at('24')],
    ['16 GB', 'Q4_K_M', '13,4 GB', at('16')],
  ];
  return (
    <>
      <StepHeader step="PASSO 2" title="Instalar: tudo automático" />
      <WinAt x={110} y={290} w={1060} title="Instalador  ·  C:\uncesorend" mono>
        <div style={{padding: '22px 28px', height: 440, background: '#000'}}>
          <TermLines
            size={25}
            lines={[
              [at('confere'), '[1/6] Conferindo este PC', '#7dd3fc'],
              [at('placa'), '      placa: RTX 3090, 24 GB · modelo: Q6_K', C.green],
              [py, '[2/6] Python 3.12 .................. OK'],
              [py + 14, '[3/6] Chat no navegador ............ OK'],
              [py + 28, '[4/6] Servidor (API) ............... OK'],
              [at('motor'), '[5/6] Motor llama.cpp (CUDA) ....... OK'],
              [m, '[6/6] Baixando o modelo Q6_K (18 GB)', C.yellow],
            ]}
          />
          {frame >= m ? (
            <div style={{marginTop: 14}}>
              <Progress a={m} b={at('cair')} width={990} label={(p) => `${((18 * p) / 100).toFixed(1).replace('.', ',')} de 18 GB · ${Math.round(p)}%`} />
            </div>
          ) : null}
        </div>
      </WinAt>
      <Pop at={at('versão')} style={{position: 'absolute', left: 1210, top: 290}}>
        <div style={{width: 600, borderRadius: 22, border: `2px solid ${C.border}`, background: C.panel, padding: 26}}>
          <div style={{fontSize: 32, fontWeight: 800, marginBottom: 16}}>A versão que cabe na placa</div>
          {VERSOES.map(([placa, q, tam, f]) => {
            const on = frame >= f;
            return (
              <div
                key={q}
                style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 32, padding: '18px 14px', borderTop: `1px solid ${C.border}`, borderRadius: 10, background: on ? `${C.green}22` : 'transparent', color: on ? C.text : C.dim, fontWeight: on ? 800 : 400}}
              >
                <span>🎮 {placa}</span>
                <span style={{fontFamily: MONO, color: on ? C.green : C.dim}}>{q}</span>
                <span>{tam}</span>
              </div>
            );
          })}
          <div style={{fontSize: 24, color: C.dim, marginTop: 12}}>o instalador escolhe sozinho</div>
        </div>
      </Pop>
      <Pop at={at('demorada')} style={{position: 'absolute', left: 1210, top: 650}}>
        <Pill color={C.yellow} size={30}>⏳ uns 20 min com 100 Mbit/s</Pill>
      </Pop>
      <Pop at={at('cair')} style={{position: 'absolute', left: 1210, top: 740}}>
        <Pill color={C.green} size={30}>🔁 caiu? rode de novo</Pill>
      </Pop>
    </>
  );
});
