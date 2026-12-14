import React from 'react';
import {useCurrentFrame} from 'remotion';
import {Cursor, Highlight, StepHeader} from '../components';
import {useAt} from '../lib/narr';
import {Between, Explorer, Keys, Pill, Pop, ShotCam, Slide, TermLines} from '../lib/ui';
import {C, MONO} from '../theme';
import {scene, WinAt} from './parts';

/* 7 · Instalação concluída: o que abrir */
export const S07 = scene('s07-pronto', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const pronto = at('Pronto');
  const OPCOES: [string, number, string][] = [
    ['1', at('1', 1, true), '💬 chat no navegador'],
    ['2', at('2', 1, true), '🖥️ servidor (painel)'],
  ];
  return (
    <>
      <StepHeader step="FIM DA INSTALAÇÃO" title="Pronto: escolha o que abrir" />
      <WinAt x={110} y={290} w={1060} title="Instalador  ·  C:\uncesorend" mono>
        <div style={{padding: '22px 28px', height: 440, background: '#000'}}>
          <TermLines
            size={25}
            lines={[
              [0, '[6/6] Modelo ........................ OK'],
              [6, 'Ajustando as configurações', '#7dd3fc'],
              [12, '      chat e servidor: o mesmo motor e o mesmo modelo', C.green],
              [pronto, '====================================================', C.green],
              [pronto + 4, ' Pronto! Instalação concluída em 23 min 41 s.', C.green],
              [at('pergunta'), ' O que abrir agora? 1 = chat, 2 = servidor, 0 = nada'],
            ]}
          />
          <div style={{display: 'flex', gap: 56, marginTop: 30}}>
            {OPCOES.map(([k, f, txt]) => (
              <div key={k} style={{display: 'flex', alignItems: 'center', gap: 20, opacity: frame >= f ? 1 : 0.3}}>
                <Keys keys={[[k, f]]} size={0.6} />
                <span style={{fontSize: 28, fontWeight: 700}}>{txt}</span>
              </div>
            ))}
          </div>
        </div>
      </WinAt>
      <Pop at={at('mesmo')} style={{position: 'absolute', left: 1210, top: 290}}>
        <div style={{width: 600, borderRadius: 22, border: `2px solid ${C.border}`, background: C.panel, padding: 28, textAlign: 'center'}}>
          <div style={{display: 'flex', justifyContent: 'center', gap: 44, fontSize: 36, fontWeight: 800}}>
            <span>💬 Chat</span>
            <span>🖥️ Servidor</span>
          </div>
          <div style={{fontSize: 56, color: C.dim, margin: '6px 0'}}>⬇</div>
          <div style={{fontSize: 36, fontWeight: 800, color: C.green}}>🧠 o mesmo modelo</div>
          <div style={{fontSize: 26, color: C.dim, marginTop: 8}}>baixado uma vez só</div>
        </div>
      </Pop>
      <Pop at={at('16')} style={{position: 'absolute', left: 1210, top: 650}}>
        <Pill color={C.cyan} size={30}>🎮 16 GB: ajustado sozinho ✔</Pill>
      </Pop>
    </>
  );
});

/* 8 · Ligar */
export const S08 = scene('s08-ligar', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const st = at('start.bat');
  const nav = at('navegador');
  const ini = at('carregar');
  const verde = at('verdes');
  return (
    <>
      <StepHeader step="PASSO 3" title="Ligar o servidor" />
      <Between a={0} b={at('janela')} style={{display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
        <div style={{textAlign: 'center', scale: frame >= st && frame < st + 10 ? '0.92' : '1'}}>
          <div style={{fontSize: 150}}>▶️</div>
          <div style={{fontSize: 44, fontWeight: 800}}>start.bat</div>
          <div style={{fontSize: 28, color: C.dim}}>pasta principal: C:\uncesorend</div>
        </div>
      </Between>
      <Cursor path={[{f: st - 24, x: 1300, y: 850}, {f: st, x: 975, y: 520}, {f: st + 20, x: 975, y: 520}]} clicks={[st + 2, st + 8]} />
      <WinAt x={360} y={330} w={1200} title="C:\Windows\system32\cmd.exe" at={at('janela')} until={nav} mono>
        <div style={{padding: 26, height: 300, background: '#000'}}>
          <TermLines lines={[[at('janela') + 4, 'Painel em http://127.0.0.1:8765'], [at('janela') + 18, 'Servidor rodando...'], [at('aberta'), '>> NÃO FECHE ESTA JANELA <<', C.yellow]]} size={32} />
        </div>
      </WinAt>
      <WinAt x={260} y={270} w={1400} title="127.0.0.1:8765  ·  Painel" at={nav}>
        <ShotCam
          src="img/painel-estado.png"
          iw={1360}
          ih={755}
          width={1400}
          height={520}
          cam={[
            {f: nav, x: 680, y: 260, z: 1},
            {f: verde - 8, x: 680, y: 260, z: 1},
            {f: verde + 4, x: 420, y: 60, z: 1.8},
          ]}
        >
          {(s) => <Highlight s={s} x={222} y={10} w={378} h={32} delay={verde + 4} label="Verde = funcionando" color={C.green} labelPos="bottom" />}
        </ShotCam>
      </WinAt>
      <Pop at={ini} until={at('funcionando') - 12} style={{position: 'absolute', right: 110, top: 120}}>
        <Pill color={C.cyan} size={36}>⚡ o worker inicia sozinho</Pill>
      </Pop>
      <Pop at={at('funcionando')} style={{position: 'absolute', right: 110, top: 120}}>
        <Pill color={C.green} solid size={42}>✅ Funcionando!</Pill>
      </Pop>
    </>
  );
});

/* 9 · A chave */
export const S09 = scene('s09-chave', () => {
  const at = useAt();
  const f = at('fechar');
  return (
    <>
      <StepHeader step="IMPORTANTE" title="A sua chave secreta" />
      <div style={{position: 'absolute', top: 300, left: 0, right: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 34}}>
        <Pop at={at('chave')}>
          <div style={{display: 'flex', alignItems: 'center', gap: 30}}>
            <div style={{fontSize: 130}}>🔑</div>
            <div style={{fontFamily: MONO, fontSize: 52, padding: '22px 36px', borderRadius: 18, background: C.panel, border: `3px solid ${C.yellow}`}}>
              a1b2c3••••••••••••d4e5
            </div>
          </div>
        </Pop>
        <div style={{display: 'flex', gap: 28}}>
          <Pop at={at('API')}>
            <Pill color={C.cyan}>nome: API key</Pill>
          </Pop>
          <Pop at={at('senha')}>
            <Pill color={C.violet}>🔒 funciona como uma senha</Pill>
          </Pop>
        </div>
        <Pop at={at('Guarde')}>
          <Pill color="#f87171" size={40}>🤫 Guarde e não mostre para ninguém</Pill>
        </Pop>
      </div>
      <Slide at={f} style={{position: 'absolute', left: 660, top: 760}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 24, padding: '14px 24px', borderRadius: 16, background: C.panel, border: `2px solid ${C.border}`}}>
          <div style={{fontSize: 30, color: C.dim}}>janela preta do servidor</div>
          <div style={{width: 56, height: 46, borderRadius: 8, background: '#e81123', color: '#fff', fontSize: 34, display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 800}}>✕</div>
          <div style={{fontSize: 30, fontWeight: 800, color: C.yellow}}>= desliga tudo</div>
        </div>
      </Slide>
      <Cursor path={[{f: f, x: 1300, y: 1000}, {f: f + 16, x: 1040, y: 805}]} clicks={[f + 22]} />
    </>
  );
});

/* 10 · Tour pelo painel */
const TABS: Record<string, [number, number]> = {estado: [40, 60], modelo: [245, 66], config: [349, 104], perfis: [494, 57], log: [748, 38]};
const TabRing: React.FC<{s: number; tab: keyof typeof TABS; at: number}> = ({s, tab, at}) => (
  <Highlight s={s} x={TABS[tab][0]} y={72} w={TABS[tab][1]} h={24} delay={at} color={C.cyan} />
);
export const S10 = scene('s10-painel', () => {
  const at = useAt();
  const mo = at('Modelo');
  const co = at('Configuracao');
  const pe = at('Perfis');
  const lo = at('Log');
  const box = {x: 200, y: 260, w: 1520, h: 560};
  return (
    <>
      <StepHeader step="O PAINEL" title="Tour rápido" />
      <WinAt x={box.x} y={box.y} w={box.w} title="127.0.0.1:8765  ·  Painel">
        <div style={{position: 'relative', width: box.w, height: box.h}}>
          <Between a={0} b={mo}>
            <ShotCam src="img/painel-estado.png" iw={1360} ih={755} width={box.w} height={box.h} cam={[{f: 0, x: 680, y: 260, z: 1}]}>
              {(s) => <TabRing s={s} tab="estado" at={at('Estado')} />}
            </ShotCam>
          </Between>
          <Between a={mo} b={co}>
            <ShotCam src="img/painel-modelo.png" iw={1360} ih={320} width={box.w} height={box.h} cam={[{f: 0, x: 680, y: 160, z: 1}]}>
              {(s) => (
                <>
                  <TabRing s={s} tab="modelo" at={mo + 4} />
                  <Highlight s={s} x={905} y={203} w={116} h={20} delay={at('cabe')} label="cabe na placa?" color={C.yellow} labelPos="bottom" />
                </>
              )}
            </ShotCam>
          </Between>
          <Between a={co} b={pe}>
            <ShotCam src="img/painel-config.png" iw={1360} ih={1040} width={box.w} height={box.h} cam={[{f: co, x: 680, y: 250, z: 1}, {f: at('ajuda') - 6, x: 680, y: 250, z: 1}, {f: at('ajuda') + 8, x: 260, y: 240, z: 2}]}>
              {(s) => (
                <>
                  <TabRing s={s} tab="config" at={co + 4} />
                  <Highlight s={s} x={55} y={214} w={20} h={20} delay={at('ajuda') + 8} label="ⓘ ajuda" color={C.yellow} labelPos="right" />
                </>
              )}
            </ShotCam>
          </Between>
          <Between a={pe} b={lo}>
            <ShotCam src="img/painel-perfis.png" iw={1360} ih={1040} width={box.w} height={box.h} cam={[{f: 0, x: 680, y: 250, z: 1}]}>
              {(s) => <TabRing s={s} tab="perfis" at={pe + 4} />}
            </ShotCam>
          </Between>
          <Between a={lo}>
            <ShotCam src="img/painel-log.png" iw={1360} ih={845} width={box.w} height={box.h} cam={[{f: 0, x: 680, y: 250, z: 1}]}>
              {(s) => <TabRing s={s} tab="log" at={lo + 4} />}
            </ShotCam>
          </Between>
        </div>
      </WinAt>
    </>
  );
});

/* 11 · Testar */
export const S11 = scene('s11-testar', () => {
  const at = useAt();
  const t = at('Testar');
  return (
    <>
      <StepHeader step="PASSO 4" title="Testar" />
      <WinAt x={260} y={270} w={1400} title="Painel  ·  aba 🌐 Acesso" at={0}>
        <ShotCam src="img/painel-acesso.png" iw={1360} ih={1040} width={1400} height={540} cam={[{f: 0, x: 680, y: 300, z: 1}, {f: t - 14, x: 680, y: 300, z: 1}, {f: t, x: 300, y: 420, z: 1.8}]}>
          {(s) => <Highlight s={s} x={222} y={412} w={100} h={31} delay={t} label="Testar rede local" color={C.cyan} />}
        </ShotCam>
      </WinAt>
      <Cursor path={[{f: t - 10, x: 1200, y: 900}, {f: t + 10, x: 766, y: 607}, {f: t + 40, x: 766, y: 607}]} clicks={[t + 16]} />
      <Pop at={at('certo')} style={{position: 'absolute', left: 850, top: 640}}>
        <Pill color={C.green} solid size={40}>✔ respondeu em 0,2 s</Pill>
      </Pop>
      <WinAt x={1060} y={300} w={760} title="Terminal (opcional)" at={at('curl')} mono>
        <div style={{padding: 22, fontFamily: MONO, fontSize: 22, lineHeight: 1.6, background: '#000'}}>
          <div style={{color: C.green}}>curl http://127.0.0.1:8790/v1/models \</div>
          <div style={{color: C.green}}>  -H "Authorization: Bearer SUA_CHAVE"</div>
          <div style={{color: C.dim}}>{'{"data":[{"id":"dolphin"}]}'}</div>
        </div>
      </WinAt>
    </>
  );
});

/* 12 · Rede de casa */
export const S12 = scene('s12-rede-casa', () => {
  const at = useAt();
  const frame = useCurrentFrame();
  const d = at('direito');
  const ex = at('Executar');
  return (
    <>
      <StepHeader step="PASSO 5" title="Usar nos PCs da sua casa" />
      <WinAt x={110} y={290} w={700} title="C:\uncesorend\firebase-worker" at={at('firebase') - 6} mono>
        <Explorer
          files={[
            ['📁', 'docs'],
            ['📁', 'worker'],
            ['🛡️', 'firewall_api.bat'],
            ['🧹', 'limpar_vram.bat'],
            ['⚙️', 'start_worker.bat'],
          ]}
          pick="firewall_api.bat"
          pickAt={d}
        />
      </WinAt>
      {frame >= d + 4 && frame < at('libera') + 10 ? (
        <div style={{position: 'absolute', left: 520, top: 530, width: 520, borderRadius: 12, background: '#2b2b2b', border: '2px solid #454545', boxShadow: '0 20px 60px #000b', padding: 8, fontSize: 30}}>
          {['Abrir', '🛡️ Executar como administrador', 'Editar', 'Copiar'].map((i) => (
            <div key={i} style={{padding: '14px 18px', borderRadius: 8, background: i.includes('administrador') && frame >= ex ? '#04395e' : 'transparent', fontWeight: i.includes('administrador') ? 800 : 400}}>
              {i}
            </div>
          ))}
        </div>
      ) : null}
      <Cursor path={[{f: d - 20, x: 900, y: 900}, {f: d, x: 340, y: 516}, {f: ex - 10, x: 340, y: 516}, {f: ex, x: 700, y: 625}, {f: ex + 30, x: 700, y: 625}]} clicks={[d + 2, ex + 4]} />
      <Pop at={at('libera')} style={{position: 'absolute', left: 110, top: 740}}>
        <Pill color={C.green} size={34}>🛡️ Porta 8790 liberada no firewall</Pill>
      </Pop>
      <WinAt x={880} y={290} w={930} title="Painel  ·  aba 🌐 Acesso" at={at('endereco')}>
        <ShotCam src="img/painel-acesso.png" iw={1360} ih={1040} width={930} height={420} cam={[{f: 0, x: 330, y: 240, z: 1.6}]}>
          {(s) => <Highlight s={s} x={56} y={228} w={460} h={22} delay={at('endereco') + 10} label="endereço da rede local" color={C.cyan} />}
        </ShotCam>
      </WinAt>
    </>
  );
});
