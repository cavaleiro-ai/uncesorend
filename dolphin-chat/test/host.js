'use strict';
/**
 * Teste do lado "editor" (extension.js + lib/tools.js) com um VS Code simulado e o servidor real.
 * Cria um projeto temporário, abre o chat, manda uma pergunta no modo Chat e uma tarefa no modo Agente
 * (aprovando tudo como o usuário faria) e confere o arquivo alterado e o histórico salvo.
 *   node test/host.js [baseUrl]
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const Module = require('module');

const envFile = process.env.DOLPHIN_ENV || path.join(__dirname, '..', '..', 'firebase-worker', 'worker.env');
const KEY = (fs.readFileSync(envFile, 'utf8').match(/^API_KEY=(.*)$/m) || [])[1]?.trim();
const BASE = process.argv[2] || 'http://127.0.0.1:8790/v1';

const proj = fs.mkdtempSync(path.join(os.tmpdir(), 'dolphin-proj-'));
fs.mkdirSync(path.join(proj, 'src'));
fs.writeFileSync(path.join(proj, 'src', 'calc.py'), 'def media(xs):\n    return sum(xs) / (len(xs) + 1)\n');
fs.writeFileSync(path.join(proj, 'README.md'), '# Calc\n');

// ------------------------------------------------------------------ VS Code simulado
class Uri {
  constructor(o) { Object.assign(this, o); this.fsPath = o.fsPath || path.normalize(o.path || ''); }
  static file(p) { return new Uri({ scheme: 'file', path: p, fsPath: path.normalize(p) }); }
  static from(o) { return new Uri({ ...o, fsPath: o.path }); }
  static joinPath(u, ...p) { return Uri.file(path.join(u.fsPath, ...p)); }
  toString() { return `${this.scheme}:${this.path}`; }
}
const settings = { baseUrl: BASE, model: 'dolphin', defaultMode: 'agent', temperature: 0.3, maxTokens: 2048, contextTokens: 32768,
  systemPrompt: '', 'agent.maxSteps': 10, 'agent.autoApproveEdits': false, 'agent.commandTimeoutSeconds': 60 };
const store = new Map();
const secrets = new Map([['dolphin.apiKey', KEY]]);
const commands = {};
const diffs = [];
const walk = (dir) => fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(path.join(dir, e.name)) : [path.join(dir, e.name)]));
const globRe = (g) => new RegExp('^' + g.replace(/[.+^${}()|[\]\\]/g, '\\$&').replace(/\*\*\//g, '(.*/)?').replace(/\*\*/g, '.*').replace(/\*/g, '[^/]*') + '$');

const vscode = {
  Uri,
  Range: class { constructor(a, b) { this.a = a; this.b = b; } },
  WorkspaceEdit: class { constructor() { this.ops = []; } replace(uri, range, text) { this.ops.push({ uri, text }); } },
  ViewColumn: { Beside: 2, Active: -1 },
  StatusBarAlignment: { Left: 1, Right: 2 },
  workspace: {
    workspaceFolders: [{ uri: Uri.file(proj) }],
    textDocuments: [],
    getConfiguration: () => ({ get: (k) => settings[k] }),
    findFiles: async (pattern) => walk(proj).filter((f) => globRe(pattern).test(path.relative(proj, f).replace(/\\/g, '/'))).map(Uri.file),
    fs: {
      readFile: async (u) => fs.readFileSync(u.fsPath),
      writeFile: async (u, b) => fs.writeFileSync(u.fsPath, b),
      stat: async (u) => fs.statSync(u.fsPath),
      createDirectory: async (u) => fs.mkdirSync(u.fsPath, { recursive: true }),
    },
    applyEdit: async (e) => { e.ops.forEach((o) => fs.writeFileSync(o.uri.fsPath, o.text)); return true; },
    openTextDocument: async () => ({}),
    registerTextDocumentContentProvider: () => ({ dispose() {} }),
    onDidChangeConfiguration: () => ({ dispose() {} }),
  },
  window: {
    activeTextEditor: undefined,
    tabGroups: { all: [] },
    registerWebviewViewProvider: (id, p) => { vscode._provider = p; return { dispose() {} }; },
    onDidChangeActiveTextEditor: () => ({ dispose() {} }),
    onDidChangeTextEditorSelection: () => ({ dispose() {} }),
    showInputBox: async () => undefined,
    showWarningMessage: () => {}, showInformationMessage: async () => undefined,
    showTextDocument: async () => ({}),
    createStatusBarItem: () => ({ text: '', tooltip: '', command: '', show() {}, hide() {}, dispose() {} }),
    createWebviewPanel: () => ({ webview: { options: {}, html: '', cspSource: '', asWebviewUri: (u) => u, postMessage: async () => true, onDidReceiveMessage: () => ({ dispose() {} }) }, reveal() {}, onDidDispose() {}, iconPath: null }),
  },
  commands: {
    registerCommand: (id, f) => { commands[id] = f; return { dispose() {} }; },
    executeCommand: async (id, ...a) => { if (id === 'vscode.diff') diffs.push(a[2]); },
  },
  env: { clipboard: { writeText: async () => {} } },
};
const origLoad = Module._load;
Module._load = function (req, ...rest) { return req === 'vscode' ? vscode : origLoad.call(this, req, ...rest); };

// ------------------------------------------------------------------ webview simulada
const received = [];
let listener;
let onMsg = () => {};
const webview = {
  options: {}, html: '', cspSource: 'vscode-resource:',
  asWebviewUri: (u) => u,
  postMessage: (m) => { m = JSON.parse(JSON.stringify(m)); received.push(m); onMsg(m); return Promise.resolve(true); }, // a webview real recebe cópia
  onDidReceiveMessage: (f) => { listener = f; return { dispose() {} }; },
};
const view = { webview, visible: true, onDidDispose: () => {}, onDidChangeVisibility: () => {} };

const ok = (c, m) => { console.log((c ? 'ok - ' : 'FALHOU - ') + m); if (!c) process.exitCode = 1; };
const waitFor = (pred, ms = 180000) => new Promise((res, rej) => {
  const t0 = Date.now();
  const iv = setInterval(() => { if (pred()) { clearInterval(iv); res(); } else if (Date.now() - t0 > ms) { clearInterval(iv); rej(new Error('tempo esgotado')); } }, 50);
});

(async () => {
  const ext = require('../extension');
  ext.activate({
    extensionUri: Uri.file(path.join(__dirname, '..')), subscriptions: [],
    globalState: { get: (k, d) => (store.has(k) ? store.get(k) : d), update: async (k, v) => { store.set(k, v); } },
    secrets: { get: async (k) => secrets.get(k), store: async (k, v) => secrets.set(k, v), delete: async (k) => secrets.delete(k) },
  });
  vscode._provider.resolveWebviewView(view);
  ok(/Content-Security-Policy/.test(webview.html) && /chat\.js/.test(webview.html), 'HTML da webview com CSP e scripts');

  listener({ type: 'ready' });
  await waitFor(() => received.some((m) => m.type === 'status'), 20000);
  const status = received.find((m) => m.type === 'status');
  ok(status.state === 'online', `status: ${status.state} ${status.models || status.text || ''}`);
  ok(received.some((m) => m.type === 'init' && m.chat.ui.length === 0), 'init com conversa vazia');

  // ---- modo Chat
  received.length = 0;
  listener({ type: 'send', text: 'Responda só com o número: quanto é 7 vezes 8?', mode: 'chat', files: [] });
  await waitFor(() => received.some((m) => m.type === 'busy' && m.busy === false));
  const deltas = received.filter((m) => m.type === 'delta').length;
  const end = received.find((m) => m.type === 'assistantEnd');
  ok(deltas > 0 && /56/.test(end.text), `chat: ${deltas} pedaços, resposta "${end.text.trim().slice(0, 60)}"`);
  ok(!received.some((m) => m.type === 'tool'), 'modo chat não usa ferramentas');

  // ---- modo Agente com anexo; aprova tudo como o usuário
  received.length = 0;
  onMsg = (m) => {
    if (m.type === 'tool' && m.item.status === 'awaiting') {
      setTimeout(() => listener({ type: 'approve', id: m.item.id, ok: true, kind: m.item.approval.kind }), 30);
    }
  };
  const t0 = Date.now();
  listener({ type: 'send', text: 'A função media em src/calc.py calcula errado. Corrija o arquivo.', mode: 'agent', files: [] });
  await waitFor(() => received.some((m) => m.type === 'busy' && m.busy === false));
  const toolsUsed = [...new Set(received.filter((m) => m.type === 'tool').map((m) => `${m.item.name}:${m.item.status}`))];
  const asked = received.some((m) => m.type === 'tool' && m.item.status === 'awaiting');
  const code = fs.readFileSync(path.join(proj, 'src', 'calc.py'), 'utf8');
  console.log('   ferramentas:', toolsUsed.join(', '));
  console.log('   arquivo agora:', JSON.stringify(code));
  ok(/len\(xs\)\s*\)?\s*$/m.test(code) && !/\+ 1\)/.test(code), `agente corrigiu src/calc.py (${Date.now() - t0} ms)`);
  ok(asked && diffs.length > 0, `pediu aprovação e abriu o diff (${diffs.join(' | ')})`);
  const errors = received.filter((m) => m.type === 'error');
  ok(!errors.length, 'sem erros' + (errors.length ? ': ' + errors.map((e) => e.text).join('; ') : ''));

  // ---- recusa de comando
  received.length = 0;
  onMsg = (m) => {
    if (m.type === 'tool' && m.item.status === 'awaiting') setTimeout(() => listener({ type: 'approve', id: m.item.id, ok: false, kind: m.item.approval.kind }), 30);
  };
  listener({ type: 'send', text: 'Rode o comando python --version usando a ferramenta run_command.', mode: 'agent', files: [] });
  await waitFor(() => received.some((m) => m.type === 'busy' && m.busy === false));
  ok(received.some((m) => m.type === 'tool' && m.item.name === 'run_command' && m.item.status === 'denied'), 'comando recusado não roda');

  // ---- histórico salvo
  const chats = store.get('dolphin.chats') || [];
  ok(chats.length === 1 && chats[0].ui.length >= 4 && chats[0].title.startsWith('Responda'), `histórico salvo (${chats[0]?.ui.length} itens)`);
  const hist = chats[0].history;
  const dangling = hist.filter((m) => m.role === 'assistant' && m.tool_calls)
    .flatMap((m) => m.tool_calls).filter((tc) => !hist.some((x) => x.role === 'tool' && x.tool_call_id === tc.id));
  ok(!dangling.length, 'nenhuma chamada de ferramenta sem resposta no histórico');

  // ---- parar no meio
  received.length = 0;
  onMsg = () => {};
  listener({ type: 'send', text: 'Escreva um texto longo de 600 palavras sobre a história da computação.', mode: 'chat', files: [] });
  await waitFor(() => received.filter((m) => m.type === 'delta').length > 5, 60000);
  listener({ type: 'stop' });
  await waitFor(() => received.some((m) => m.type === 'busy' && m.busy === false), 30000);
  ok(received.some((m) => m.type === 'info' && /Interrompido/.test(m.text)), 'botão Parar interrompe o streaming');

  fs.rmSync(proj, { recursive: true, force: true });
  ext.deactivate();
  setTimeout(() => process.exit(process.exitCode || 0), 200);
})().catch((e) => { console.error('ERRO', e); process.exit(1); });
