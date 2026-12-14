'use strict';
/**
 * Teste da tela do chat (media/chat.js) num DOM simulado (jsdom): render de markdown e código, streaming,
 * cartões de ferramenta com aprovação, chips de contexto, envio e histórico.
 *   NODE_PATH=<pasta com jsdom> node test/ui.js
 */
const fs = require('fs');
const path = require('path');
const { JSDOM } = require('jsdom');

const media = path.join(__dirname, '..', 'media');
const dom = new JSDOM('<!doctype html><html><body><div id="app"></div></body></html>', { runScripts: 'outside-only', pretendToBeVisual: true });
const { window } = dom;
const sent = [];
let state;
window.acquireVsCodeApi = () => ({ postMessage: (m) => sent.push(m), getState: () => state, setState: (s) => { state = s; } });
window.CSS = { escape: (s) => String(s).replace(/"/g, '\\"') };
window.eval(fs.readFileSync(path.join(media, 'marked.min.js'), 'utf8'));
window.eval(fs.readFileSync(path.join(media, 'chat.js'), 'utf8'));
const doc = window.document;
const $ = (s) => doc.querySelector(s);
const post = (m) => window.dispatchEvent(new window.MessageEvent('message', { data: m }));
const tick = () => new Promise((r) => setTimeout(r, 40));
const ok = (c, m) => { console.log((c ? 'ok - ' : 'FALHOU - ') + m); if (!c) process.exitCode = 1; };

(async () => {
  ok(sent[0] && sent[0].type === 'ready', 'avisa a extensão que está pronta');
  post({ type: 'init', chat: { id: 'a', title: 'x', mode: 'agent', ui: [] }, busy: false, model: 'dolphin' });
  post({ type: 'status', state: 'online', models: ['dolphin'], ms: 200 });
  await tick();
  ok(/dolphin · online/.test($('#status').textContent), 'status online no topo');
  ok($('.empty') && doc.querySelectorAll('[data-sugg]').length === 3, 'tela inicial com sugestões');

  post({ type: 'status', state: 'nokey' });
  ok(/Configurar chave/.test($('#banner').textContent), 'aviso de chave faltando');
  post({ type: 'status', state: 'online', models: ['dolphin'], ms: 200 });

  // chips de contexto
  post({ type: 'editor', file: 'src/app.py', selection: { start: 3, end: 9, chars: 120 } });
  await tick();
  const chips = [...doc.querySelectorAll('#chips .chip')].map((c) => c.textContent.trim());
  ok(chips.some((c) => /app\.py:3-9/.test(c)) && chips.some((c) => /📄 app\.py/.test(c)), `chips: ${chips.join(' | ')}`);

  // envio
  const input = $('#input');
  input.value = 'Corrija isto';
  input.dispatchEvent(new window.KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
  const s = sent.find((m) => m.type === 'send');
  ok(s && s.text === 'Corrija isto' && s.mode === 'agent' && s.includeSelection === true && s.includeFile === false, 'Enter envia com a seleção');
  ok(input.value === '', 'caixa limpa após enviar');

  // streaming com markdown e código
  post({ type: 'user', item: { k: 'user', text: 'Corrija isto', att: ['app.py:3-9'] }, title: 'Corrija isto' });
  post({ type: 'busy', busy: true });
  ok($('#send').textContent === 'Parar', 'botão vira Parar');
  post({ type: 'assistantStart' });
  ok($('#thinking'), 'indicador "pensando"');
  for (const piece of ['Aqui está:\n\n```py', 'thon\nprint("oi")\n', '```\n\n**pronto** <script>alert(1)</script>']) post({ type: 'delta', text: piece });
  await new Promise((r) => setTimeout(r, 80));
  const live = doc.querySelectorAll('.msg.assistant');
  ok(live.length === 1 && /pronto/.test(live[0].textContent), 'texto aparece durante o streaming');
  post({ type: 'assistantEnd', text: 'Aqui está:\n\n```python\nprint("oi")\n```\n\n**pronto** <script>alert(1)</script>' });
  const a = doc.querySelector('.msg.assistant');
  ok(a.querySelector('.code .lang').textContent === 'python' && a.querySelectorAll('.code .bar button').length === 4, 'bloco de código com linguagem e 4 botões');
  ok(!a.querySelector('script') && /&lt;script&gt;|<script>/.test(a.innerHTML) && a.querySelector('strong'), 'HTML do modelo é escapado; markdown renderizado');
  a.querySelector('[data-act="insert"]').click();
  ok(sent.some((m) => m.type === 'insert' && m.text === 'print("oi")'), 'botão Inserir manda o código');

  // ferramenta com aprovação
  post({ type: 'tool', item: { k: 'tool', id: 't1', name: 'edit_file', args: { path: 'src/app.py', old_text: 'a - b', new_text: 'a + b' }, status: 'running' } });
  post({ type: 'tool', item: { k: 'tool', id: 't1', name: 'edit_file', args: { path: 'src/app.py', old_text: 'a - b', new_text: 'a + b' }, status: 'awaiting', approval: { kind: 'edit', title: 'Editar src/app.py', detail: '1 linha(s) → 1 linha(s)' } } });
  const card = doc.querySelectorAll('[data-tool="t1"]');
  ok(card.length === 1 && /Editar src\/app\.py\?/.test(card[0].textContent), 'cartão da ferramenta atualizado no lugar, com a pergunta');
  card[0].querySelector('[data-approve][data-ok="1"]:not([data-always])').click();
  ok(sent.some((m) => m.type === 'approve' && m.id === 't1' && m.ok === true), 'Aprovar responde à extensão');
  post({ type: 'tool', item: { k: 'tool', id: 't1', name: 'edit_file', args: { path: 'src/app.py' }, status: 'done', result: 'src/app.py alterado.' } });
  ok(/✓/.test(doc.querySelector('[data-tool="t1"] .st').textContent), 'cartão marca concluído');
  doc.querySelector('[data-tool="t1"] [data-open]').click();
  ok(sent.some((m) => m.type === 'openFile' && m.path === 'src/app.py'), 'clicar no caminho abre o arquivo');

  post({ type: 'busy', busy: false });
  ok($('#send').textContent === 'Enviar', 'botão volta a Enviar');
  post({ type: 'error', text: 'Erro 401: chave' });
  ok(doc.querySelector('.note.error'), 'erro aparece no chat');

  // anexos e histórico
  post({ type: 'attach', files: ['lib/x.js'] });
  ok([...doc.querySelectorAll('#chips .chip')].some((c) => /x\.js/.test(c.textContent)), 'arquivo anexado vira chip');
  $('#btn-hist').click();
  post({ type: 'history', chats: [{ id: 'a', title: 'Corrija isto', updated: Date.now(), n: 4 }] });
  ok(doc.querySelector('#overlay [data-open-chat="a"]'), 'lista de conversas');
  doc.querySelector('#overlay [data-open-chat="a"]').click();
  ok(sent.some((m) => m.type === 'openChat' && m.id === 'a') && !doc.querySelector('#overlay'), 'abrir conversa fecha a lista');

  // reabrir conversa salva renderiza tudo
  post({ type: 'init', chat: { id: 'a', title: 'Corrija isto', mode: 'chat', ui: [
    { k: 'user', text: 'oi' }, { k: 'assistant', text: 'olá **mundo**' },
    { k: 'tool', id: 't9', name: 'run_command', args: { command: 'npm test' }, status: 'denied', result: 'O usuário recusou.' }] }, busy: false, model: 'dolphin' });
  ok(doc.querySelectorAll('.msg').length === 2 && doc.querySelector('[data-tool="t9"]') && $('#mode').value === 'chat', 'conversa salva reaberta (mensagens, ferramenta, modo)');
})().catch((e) => { console.error('ERRO', e); process.exitCode = 1; });
