import React from 'react';
import {useCurrentFrame} from 'remotion';
import {Cursor, Highlight, StepHeader} from '../components';
import {useAt} from '../lib/narr';
import {Between, Btn, Field, Keys, Pill, Pop, Ring, ShotCam, Typed} from '../lib/ui';
import {C, MONO} from '../theme';
import {EditorFrame, PalInput, PalItem, Palette, scene, WinAt} from './parts';

/* 13 · Conta no ngrok */
export const S13 = scene('s13-ngrok-conta', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const auth = at('Authtoken');
  const dom = at('Domains');
  const side = ['Getting Started', 'Your Authtoken', 'Domains', 'Endpoints', 'Traffic Policy'];
  const active = frame >= dom ? 'Domains' : frame >= auth ? 'Your Authtoken' : 'Getting Started';
  const copy = at('token', 1, true);
  return (
    <>
      <StepHeader step="PASSO 6" title="Internet: crie a conta no ngrok" />
      <Pop at={at('gratuito')} style={{position: 'absolute', right: 110, top: 130}}>
        <Pill color={C.green} solid size={40}>grátis</Pill>
      </Pop>
      <WinAt x={200} y={260} w={1520} title="dashboard.ngrok.com" at={at('conta')} mono>
        <div style={{display: 'flex', height: 560}}>
          <div style={{width: 360, borderRight: `2px solid ${C.border}`, padding: '20px 0'}}>
            {side.map((i) => (
              <div key={i} style={{padding: '18px 28px', fontSize: 28, background: i === active ? `${C.cyan}2a` : 'transparent', borderLeft: `6px solid ${i === active ? C.cyan : 'transparent'}`, fontWeight: i === active ? 800 : 400, color: i === active ? C.text : C.dim}}>
                {i}
              </div>
            ))}
          </div>
          <div style={{flex: 1, padding: '40px 50px', position: 'relative'}}>
            <Between a={0} b={auth}>
              <div style={{padding: '40px 50px'}}>
                <div style={{fontSize: 44, fontWeight: 800}}>Criar conta grátis</div>
                <div style={{marginTop: 30, display: 'flex', flexDirection: 'column', gap: 18, width: 640}}>
                  {['seu e-mail', 'uma senha'].map((p) => (
                    <div key={p} style={{height: 64, borderRadius: 10, border: `2px solid ${C.border}`, padding: '0 20px', display: 'flex', alignItems: 'center', fontSize: 28, color: C.dim}}>{p}</div>
                  ))}
                  <Btn>Sign up</Btn>
                </div>
              </div>
            </Between>
            <Between a={auth} b={dom}>
              <div style={{padding: '40px 50px'}}>
                <div style={{fontSize: 44, fontWeight: 800}}>Your Authtoken</div>
                <div style={{display: 'flex', gap: 20, marginTop: 40}}>
                  <div style={{width: 760, height: 66, borderRadius: 10, background: '#0b1222', border: `2px solid ${C.border}`, display: 'flex', alignItems: 'center', padding: '0 20px', fontFamily: MONO, fontSize: 28}}>
                    2Abc••••••••••••••••••••XyZ
                  </div>
                  <Btn color={frame >= copy + 4 ? C.green : C.cyan}>{frame >= copy + 4 ? '✔ Copiado' : 'Copy'}</Btn>
                </div>
              </div>
            </Between>
            <Between a={dom}>
              <div style={{padding: '40px 50px'}}>
                <div style={{fontSize: 44, fontWeight: 800}}>Domains</div>
                <div style={{marginTop: 40, height: 76, borderRadius: 12, border: `2px solid ${C.green}`, display: 'flex', alignItems: 'center', padding: '0 24px', fontFamily: MONO, fontSize: 34, width: 960}}>
                  seu-dominio<b style={{color: C.cyan}}>.ngrok-free.dev</b>
                  <span style={{marginLeft: 'auto', fontFamily: 'inherit', fontSize: 22, color: C.green}}>✔ free static</span>
                </div>
              </div>
            </Between>
          </div>
        </div>
      </WinAt>
      <Cursor path={[{f: copy - 20, x: 1300, y: 900}, {f: copy, x: 1530, y: 485}, {f: copy + 30, x: 1530, y: 485}, {f: dom - 4, x: 1750, y: 980}]} clicks={[copy + 4]} />
      <Ring x={868} y={456} w={312} h={46} at={at('termina')} label="sempre termina assim" color={C.yellow} />
    </>
  );
});

/* 14 · Arquivos do ngrok */
const YML: [string, string?][] = [
  ['version: 3'],
  ['agent:'],
  ['  authtoken: COLE_SEU_TOKEN_AQUI', 'token'],
  ['endpoints:'],
  ['  - name: uncesorend'],
  ['    url: https://SEU-DOMINIO.ngrok-free.dev', 'dom'],
  ['    upstream:'],
  ['      url: http://127.0.0.1:8790'],
];
export const S14 = scene('s14-ngrok-arquivo', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const cole = at('Cole');
  return (
    <>
      <StepHeader step="PASSO 6" title="Os arquivos do ngrok" />
      <Pop at={at('baixe')} style={{position: 'absolute', left: 110, top: 290}}>
        <Pill color={C.cyan} size={32}>⬇ ngrok para Windows (.zip)</Pill>
      </Pop>
      <WinAt x={110} y={380} w={640} title="C:\uncesorend\ngrok" at={at('pasta')} mono>
        <div style={{padding: '14px 0', height: 220}}>
          {[
            ['⚙️', 'ngrok.exe', at('ngrok.exe')],
            ['📄', 'ngrok.yml', at('arquivo')],
          ].map(([i, n, f]) =>
            frame >= (f as number) ? (
              <div key={n as string} style={{height: 70, display: 'flex', alignItems: 'center', gap: 20, padding: '0 28px', fontSize: 34, fontWeight: 700}}>
                <span>{i}</span>
                {n}
              </div>
            ) : null,
          )}
        </div>
      </WinAt>
      <WinAt x={800} y={290} w={1010} title="ngrok.yml" at={cole} mono>
        <div style={{padding: '26px 30px', fontFamily: MONO, fontSize: 28, lineHeight: '46px', height: 420, background: '#0b1020'}}>
          {YML.map(([l], i) => (frame >= cole + i * 4 ? <div key={i} style={{whiteSpace: 'pre', color: l.includes('SEU') || l.includes('COLE') ? C.yellow : C.text}}>{l}</div> : null))}
        </div>
      </WinAt>
      <Ring x={820} y={460} w={960} h={44} at={at('token')} label="1 · o seu token" color={C.yellow} />
      <Ring x={820} y={598} w={960} h={44} at={at('dominio')} label="2 · o seu domínio" color={C.cyan} />
    </>
  );
});

/* 15 · Ligar o túnel no painel */
export const S15 = scene('s15-ngrok-painel', () => {
  const at = useAt();
  const ac = at('Acesso');
  const sv = at('Salvar');
  const lg = at('Ligar');
  const ts = at('Testar');
  const on = at('online');
  return (
    <>
      <StepHeader step="PASSO 6" title="Ligar o túnel pelo painel" />
      <WinAt x={260} y={270} w={1400} title="Painel  ·  ⚙ Configuração › Painel" until={ac}>
        <div style={{padding: '34px 40px', height: 520}}>
          <Field label="PUBLIC_URL" value="https://seu-dominio.ngrok-free.dev" at={at('dominio')} width={1300} />
          <Field label="TUNNEL_COMMAND" value="C:\uncesorend\ngrok\ngrok.exe start --all --config C:\uncesorend\ngrok\ngrok.yml" at={at('TUNNEL_COMMAND') + 10} width={1300} />
          <div style={{marginTop: 20}}>
            <Btn color={C.violet}>💾 Salvar no worker.env</Btn>
          </div>
        </div>
      </WinAt>
      <Cursor path={[{f: sv - 18, x: 1100, y: 900}, {f: sv, x: 460, y: 700}, {f: sv + 20, x: 460, y: 700}]} clicks={[sv + 4]} />
      <WinAt x={260} y={270} w={1400} title="Painel  ·  aba 🌐 Acesso" at={ac}>
        <ShotCam
          src="img/painel-acesso.png"
          iw={1360}
          ih={1040}
          width={1400}
          height={540}
          cam={[
            {f: ac, x: 680, y: 300, z: 1},
            {f: lg - 4, x: 300, y: 420, z: 1.8},
            {f: on - 8, x: 300, y: 420, z: 1.8},
            {f: on + 4, x: 500, y: 40, z: 1.8},
          ]}
        >
          {(s) => (
            <>
              <Highlight s={s} x={342} y={412} w={93} h={31} delay={lg} label="1 · Ligar túnel" color={C.green} />
              <Highlight s={s} x={60} y={412} w={151} h={31} delay={ts} label="2 · Testar" color={C.cyan} labelPos="bottom" />
              <Highlight s={s} x={481} y={11} w={117} h={29} delay={on + 4} label="internet online" color={C.green} labelPos="bottom" />
            </>
          )}
        </ShotCam>
      </WinAt>
      <Pop at={at('mundo')} style={{position: 'absolute', right: 110, top: 120}}>
        <Pill color={C.green} solid size={42}>🌍 De qualquer lugar!</Pill>
      </Pop>
    </>
  );
});

/* 16 · Os dados de conexão */
const Row: React.FC<{at: number; k: string; v: React.ReactNode; color: string; icon: string}> = ({at, k, v, color, icon}) => (
  <Pop at={at} from={0.85}>
    <div style={{display: 'flex', alignItems: 'center', gap: 30, width: 1500, height: 106, padding: '0 34px', borderRadius: 22, background: C.panel, border: `3px solid ${color}`, marginBottom: 22}}>
      <div style={{fontSize: 56}}>{icon}</div>
      <div style={{width: 280, fontSize: 40, fontWeight: 800, color}}>{k}</div>
      <div style={{fontSize: 40, fontFamily: MONO}}>{v}</div>
    </div>
  </Pop>
);
export const S16 = scene('s16-dados', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  return (
    <>
      <StepHeader step="OS DADOS" title="O que todo programa vai pedir" />
      <div style={{position: 'absolute', top: 280, left: 210}}>
        <Row at={at('endereco')} icon="🌐" k="Base URL" color={C.cyan} v={<>https://seu-dominio.ngrok-free.dev<b style={{color: frame >= at('/v1') ? C.yellow : C.text}}>/v1</b></>} />
        <Row at={at('chave')} icon="🔑" k="API key" color={C.yellow} v="a sua chave secreta" />
        <Row at={at('modelo')} icon="🐬" k="Modelo" color={C.violet} v="dolphin" />
        <Row at={at('contexto')} icon="📏" k="Contexto" color={C.green} v="32 768 tokens" />
      </div>
      <Pop at={at('copiar')} style={{position: 'absolute', right: 110, top: 130}}>
        <Pill color={C.cyan} solid size={34}>📋 aba 🌐 Acesso · 1 clique</Pill>
      </Pop>
    </>
  );
});

/* 17 · Instalar a extensão */
export const S17 = scene('s17-extensao', () => {
  const at = useAt();
  const p = at('P', 1, true);
  const inst = at('Install');
  const arq = at('arquivo');
  const rec = at('recarregue');
  return (
    <>
      <StepHeader step="PASSO 7" title="A extensão Dolphin Chat" />
      <div style={{position: 'absolute', right: 110, top: 110}}>
        <Keys keys={[['Ctrl', at('Ctrl')], ['Shift', at('Shift')], ['P', p]]} size={0.6} />
      </div>
      <EditorFrame x={160} y={270} w={1600} h={590}>
        <Between a={p} b={arq}>
          <Palette x={390} y={60}>
            <PalInput>
              {'>'} <Typed at={inst} text="Install from VSIX" cps={18} />
            </PalInput>
            <PalItem on={useCurrentFrame() >= inst + 20}>Extensions: Install from VSIX...</PalItem>
            <PalItem>Extensions: Install Extensions</PalItem>
          </Palette>
        </Between>
        <Between a={arq} b={rec}>
          <Palette x={390} y={60}>
            <div style={{fontSize: 24, color: '#aaa', padding: '6px 10px'}}>📁 C:\uncesorend\dolphin-chat</div>
            <PalItem>📁 lib</PalItem>
            <PalItem>📁 media</PalItem>
            <PalItem on>🧩 dolphin-chat-0.1.2.vsix</PalItem>
            <div style={{textAlign: 'right', marginTop: 10}}>
              <Btn style={{fontSize: 24, padding: '10px 22px'}}>Instalar</Btn>
            </div>
          </Palette>
        </Between>
        <Between a={rec}>
          <Palette x={390} y={60}>
            <PalInput>
              {'>'} <Typed at={rec + 4} text="Developer: Reload Window" cps={22} />
            </PalInput>
            <PalItem on>Developer: Reload Window</PalItem>
          </Palette>
        </Between>
      </EditorFrame>
    </>
  );
});

/* 18 · Configurar a extensão */
export const S18 = scene('s18-configurar', () => {
  const at = useAt();
  const d = at('Dolphin');
  const cole = at('Cole');
  const pr = at('procure');
  const bt = at('botao');
  const meio = at('meio');
  return (
    <>
      <StepHeader step="PASSO 7" title="Configurar a extensão" />
      <div style={{position: 'absolute', right: 110, top: 110}}>
        <Keys keys={[['Ctrl', at('Ctrl')], ['Shift', at('Shift')], ['P', at('P', 1, true)]]} size={0.6} />
      </div>
      <EditorFrame x={160} y={270} w={1600} h={590}>
        <Between a={at('Ctrl')} b={cole}>
          <Palette x={390} y={60}>
            <PalInput>
              {'>'} <Typed at={d} text="Dolphin: Configurar chave da API" cps={24} />
            </PalInput>
            <PalItem on>Dolphin: Configurar chave da API</PalItem>
          </Palette>
        </Between>
        <Between a={cole} b={pr}>
          <Palette x={390} y={60}>
            <div style={{fontSize: 24, color: '#ccc', padding: '4px 8px 10px'}}>Cole a API_KEY do servidor</div>
            <PalInput>
              <Typed at={cole + 6} text="••••••••••••••••••••••••" cps={40} />
            </PalInput>
          </Palette>
        </Between>
        <Between a={pr} b={meio}>
          <div style={{position: 'absolute', left: 100, right: 40, top: 30, bottom: 50, background: '#1f1f1f', borderRadius: 10, padding: 30}}>
            <div style={{height: 54, borderRadius: 8, background: '#3c3c3c', display: 'flex', alignItems: 'center', padding: '0 18px', fontSize: 26, color: '#ddd'}}>
              🔍 <Typed at={pr + 4} text=" dolphin.baseUrl" cps={20} />
            </div>
            <div style={{marginTop: 30, fontSize: 28, fontWeight: 800}}>Dolphin: Base Url</div>
            <div style={{fontSize: 22, color: '#aaa', margin: '6px 0 12px'}}>Endereço da API compatível com a OpenAI (com /v1)</div>
            <div style={{height: 56, borderRadius: 8, background: '#3c3c3c', border: '2px solid #0078d4', display: 'flex', alignItems: 'center', padding: '0 18px', fontFamily: MONO, fontSize: 26}}>
              <Typed at={at('endereco')} text="https://seu-dominio.ngrok-free.dev/v1" cps={34} />
            </div>
          </div>
        </Between>
        <Between a={meio}>
          <div style={{position: 'absolute', left: 300, top: 50}}>
            <ShotCam src="img/dolphin-chat-chat.png" iw={1140} ih={1230} width={1000} height={480} cam={[{f: 0, x: 570, y: 330, z: 1}]} />
          </div>
        </Between>
      </EditorFrame>
      <Ring x={268} y={826} w={124} h={30} at={bt} label="clique aqui" color={C.yellow} />
      <Cursor path={[{f: bt - 20, x: 1000, y: 700}, {f: bt + 6, x: 330, y: 845}, {f: meio + 10, x: 330, y: 845}]} clicks={[at('inferior') + 6]} />
    </>
  );
});
