'use strict';
const vscode = require('vscode');
const path = require('path');
const os = require('os');
const crypto = require('crypto');
const { Client } = require('./lib/api');
const { runTurn } = require('./lib/agent');
const { TOOLS, chatSystem, agentSystem } = require('./lib/prompts');
const tools = require('./lib/tools');

const SECRET = 'dolphin.apiKey';
const STORE = 'dolphin.chats';
const LAST = 'dolphin.lastChat';
const MAX_CHATS = 40;
const MAX_ATTACH = 60000;

let ctx;
let lastEditor;
let tabPanel; // única aba do chat (estilo Claude Code)
const sessions = new Set();

// --------------------------------------------------------------------------- utilidades
const cfg = () => vscode.workspace.getConfiguration('dolphin');
const newId = () => crypto.randomBytes(6).toString('hex');
const relPath = (fsPath) => {
  const r = tools.root();
  return r && !path.relative(r, fsPath).startsWith('..') ? path.relative(r, fsPath).replace(/\\/g, '/') : fsPath;
};

async function getClient(interactive) {
  let key = await ctx.secrets.get(SECRET);
  if (!key && interactive) key = await askKey();
  if (!key) return null;
  const c = cfg();
  return new Client({
    baseUrl: c.get('baseUrl'), apiKey: key, model: c.get('model'),
    temperature: c.get('temperature'), maxTokens: c.get('maxTokens'),
  });
}

async function askKey() {
  const key = await vscode.window.showInputBox({
    title: 'Dolphin: chave da API',
    prompt: 'Cole a API_KEY do worker.env (painel do PC da 3090 → aba 🌐 Acesso → clique na chave). Fica guardada no cofre do editor.',
    password: true, ignoreFocusOut: true,
    validateInput: (v) => (v.trim().length < 8 ? 'chave curta demais' : (/^API_KEY=/i.test(v.trim()) ? 'cole só o que vem depois de API_KEY=' : null)),
  });
  if (!key) return null;
  await ctx.secrets.store(SECRET, key.trim());
  sessions.forEach((s) => s.checkStatus());
  return key.trim();
}

function loadChats() { return ctx.globalState.get(STORE, []); }
async function saveChat(chat) {
  const list = loadChats().filter((c) => c.id !== chat.id);
  list.unshift(chat);
  await ctx.globalState.update(STORE, list.slice(0, MAX_CHATS));
  await ctx.globalState.update(LAST, chat.id);
}

function langOf(file) {
  const ext = path.extname(file).slice(1).toLowerCase();
  return { js: 'javascript', ts: 'typescript', py: 'python', md: 'markdown', yml: 'yaml', ps1: 'powershell', sh: 'bash', bat: 'bat' }[ext] || ext || '';
}

// --------------------------------------------------------------------------- sessão (uma por webview)
class Session {
  constructor(webview, kind) {
    this.webview = webview;
    this.kind = kind; // 'view' | 'panel'
    this.busy = false;
    this.abort = null;
    this.approvals = new Map();
    this.always = new Set();
    this.reset();
    webview.onDidReceiveMessage((m) => this.onMessage(m).catch((e) => this.post({ type: 'error', text: String(e.message || e) })));
    sessions.add(this);
  }

  reset(chat) {
    this.chat = chat || { id: newId(), title: 'Nova conversa', updated: Date.now(), mode: cfg().get('defaultMode') || 'agent', history: [], ui: [] };
    this.always = new Set();
  }

  post(m) { try { this.webview.postMessage(m); } catch { /* webview fechada */ } }

  dispose() {
    this.abort?.abort();
    this.approvals.forEach((r) => r(false));
    sessions.delete(this);
  }

  init() {
    this.post({
      type: 'init', chat: this.chat, busy: this.busy, model: cfg().get('model'),
      baseUrl: cfg().get('baseUrl'), root: tools.root(),
    });
    this.sendEditorContext();
    this.checkStatus();
  }

  async checkStatus() {
    const key = await ctx.secrets.get(SECRET);
    if (!key) { this.post({ type: 'status', state: 'nokey' }); return; }
    const c = await getClient(false);
    const t0 = Date.now();
    try {
      const ac = new AbortController();
      const timer = setTimeout(() => ac.abort(), 10000);
      const models = await c.models(ac.signal);
      clearTimeout(timer);
      this.post({ type: 'status', state: 'online', models, ms: Date.now() - t0 });
    } catch (e) {
      this.post({ type: 'status', state: 'offline', text: e.name === 'AbortError' ? 'sem resposta em 10 s' : e.message });
    }
  }

  sendEditorContext() {
    const ed = vscode.window.activeTextEditor || lastEditor;
    if (!ed || ed.document.uri.scheme !== 'file') { this.post({ type: 'editor', file: null }); return; }
    const sel = ed.selection;
    this.post({
      type: 'editor',
      file: relPath(ed.document.uri.fsPath),
      selection: sel && !sel.isEmpty ? { start: sel.start.line + 1, end: sel.end.line + 1, chars: ed.document.getText(sel).length } : null,
    });
  }

  // ---- mensagens da webview
  async onMessage(m) {
    switch (m.type) {
      case 'ready': return this.init();
      case 'send': return this.send(m);
      case 'stop': this.abort?.abort(); this.approvals.forEach((r) => r(false)); return undefined;
      case 'approve': {
        const r = this.approvals.get(m.id);
        if (r) { this.approvals.delete(m.id); if (m.always) this.always.add(m.kind); r(!!m.ok); }
        return undefined;
      }
      case 'newChat': return this.newChat();
      case 'setMode': this.chat.mode = m.mode === 'chat' ? 'chat' : 'agent'; return undefined;
      case 'history': return this.post({ type: 'history', chats: loadChats().map((c) => ({ id: c.id, title: c.title, updated: c.updated, n: c.ui.length })) });
      case 'openChat': {
        if (this.busy) return this.post({ type: 'error', text: 'Espere a resposta terminar (ou clique em Parar).' });
        const c = loadChats().find((x) => x.id === m.id);
        if (c) { this.reset(c); this.init(); }
        return undefined;
      }
      case 'deleteChat': {
        await ctx.globalState.update(STORE, loadChats().filter((c) => c.id !== m.id));
        return this.onMessage({ type: 'history' });
      }
      case 'pickFiles': return this.pickFiles();
      case 'setKey': await askKey(); return undefined;
      case 'settings': return vscode.commands.executeCommand('workbench.action.openSettings', 'dolphin');
      case 'retryStatus': return this.checkStatus();
      case 'copy': await vscode.env.clipboard.writeText(m.text); return undefined;
      case 'insert': return insertCode(m.text);
      case 'applyFile': return applyToFile(m.text);
      case 'newFile': {
        const doc = await vscode.workspace.openTextDocument({ content: m.text, language: m.lang || undefined });
        return vscode.window.showTextDocument(doc);
      }
      case 'openFile': {
        try {
          const t = tools.resolve(m.path);
          const doc = await vscode.workspace.openTextDocument(t.uri);
          return vscode.window.showTextDocument(doc, { preview: true });
        } catch { return undefined; }
      }
      default: return undefined;
    }
  }

  async newChat() {
    if (this.busy) { this.abort?.abort(); }
    this.reset();
    this.init();
  }

  async pickFiles() {
    const uris = await vscode.workspace.findFiles('**/*', '**/{node_modules,.git,.venv,venv,__pycache__,dist,build,out}/**', 3000);
    const items = uris.map((u) => ({ label: path.basename(u.fsPath), description: relPath(path.dirname(u.fsPath)), path: relPath(u.fsPath) }))
      .sort((a, b) => a.path.localeCompare(b.path));
    const picked = await vscode.window.showQuickPick(items, { canPickMany: true, title: 'Anexar arquivos à mensagem', matchOnDescription: true });
    if (picked && picked.length) this.post({ type: 'attach', files: picked.map((p) => p.path) });
  }

  async buildUserContent(m) {
    let content = m.text || '';
    const labels = [];
    const ed = vscode.window.activeTextEditor || lastEditor;
    const files = [...(m.files || [])];
    if (m.includeFile && ed && ed.document.uri.scheme === 'file') {
      const r = relPath(ed.document.uri.fsPath);
      if (!files.includes(r)) files.unshift(r);
    }
    if (m.includeSelection && ed && !ed.selection.isEmpty) {
      const s = ed.selection;
      const r = relPath(ed.document.uri.fsPath);
      const text = ed.document.getText(s).slice(0, MAX_ATTACH);
      content += `\n\n<selecao arquivo="${r}" linhas="${s.start.line + 1}-${s.end.line + 1}">\n\`\`\`${langOf(r)}\n${text}\n\`\`\`\n</selecao>`;
      labels.push(`${path.basename(r)}:${s.start.line + 1}-${s.end.line + 1}`);
    }
    for (const f of files) {
      try {
        const t = tools.resolve(f);
        let text = await tools.readText(t.uri);
        if (text.length > MAX_ATTACH) text = text.slice(0, MAX_ATTACH) + '\n…(arquivo cortado)';
        content += `\n\n<arquivo caminho="${t.rel}">\n\`\`\`${langOf(t.rel)}\n${text}\n\`\`\`\n</arquivo>`;
        labels.push(path.basename(t.rel));
      } catch (e) {
        labels.push(`${f} (não lido)`);
      }
    }
    return { content, labels };
  }

  async send(m) {
    if (this.busy) return;
    const text = String(m.text || '').trim();
    if (!text) return;
    const client = await getClient(true);
    if (!client) { this.post({ type: 'error', text: 'Configure a chave da API para conversar.' }); return; }
    this.chat.mode = m.mode === 'chat' ? 'chat' : 'agent';
    const { content, labels } = await this.buildUserContent({ ...m, text });
    const chat = this.chat;
    if (!chat.history.length) chat.title = text.replace(/\s+/g, ' ').slice(0, 60);
    chat.history.push({ role: 'user', content });
    const userItem = { k: 'user', text, att: labels };
    chat.ui.push(userItem);
    this.post({ type: 'user', item: userItem, title: chat.title });

    this.busy = true;
    this.abort = new AbortController();
    this.post({ type: 'busy', busy: true });
    const agent = chat.mode === 'agent';
    const c = cfg();
    const extra = c.get('systemPrompt') || '';
    const system = { role: 'system', content: agent ? agentSystem({ root: tools.root(), os: `${os.type()} ${os.release()}`, extra }) : chatSystem(extra) };
    let current = null;

    try {
      await runTurn({
        client, system, history: chat.history, signal: this.abort.signal,
        tools: agent ? TOOLS : undefined,
        executeTool: agent ? (call) => this.runTool(call) : undefined,
        maxSteps: c.get('agent.maxSteps'), contextTokens: c.get('contextTokens'), maxTokens: c.get('maxTokens'),
        events: {
          onStart: () => { current = { k: 'assistant', text: '' }; this.post({ type: 'assistantStart' }); },
          onDelta: (d) => { if (current) current.text += d; this.post({ type: 'delta', text: d }); },
          onAssistant: (content) => {
            if (current && content.trim()) chat.ui.push({ k: 'assistant', text: content });
            current = null;
            this.post({ type: 'assistantEnd', text: content });
          },
          onNudge: () => this.post({ type: 'info', text: 'pedindo para executar o que anunciou…' }),
        },
      });
    } catch (e) {
      const canceled = this.abort.signal.aborted || /cancelad|abort/i.test(String(e.message));
      const msg = canceled ? 'Interrompido.' : String(e.message || e);
      if (current && current.text.trim()) {
        chat.ui.push({ k: 'assistant', text: current.text });
        chat.history.push({ role: 'assistant', content: current.text });
      }
      chat.ui.push({ k: canceled ? 'info' : 'error', text: msg });
      this.post({ type: 'assistantEnd', text: current ? current.text : '' });
      this.post({ type: canceled ? 'info' : 'error', text: msg });
      if (!canceled) this.checkStatus();
    } finally {
      // histórico consistente: tool_call sem resposta quebra o próximo pedido
      fixDangling(chat.history);
      this.busy = false;
      this.abort = null;
      chat.updated = Date.now();
      this.post({ type: 'busy', busy: false });
      await saveChat(chat);
    }
  }

  async runTool({ id, name, args }) {
    const item = { k: 'tool', id, name, args, status: 'running' };
    this.chat.ui.push(item);
    this.post({ type: 'tool', item });
    const approve = (info) => {
      if (this.always.has(info.kind)) return Promise.resolve(true);
      item.status = 'awaiting';
      item.approval = info;
      this.post({ type: 'tool', item });
      return new Promise((resolve) => this.approvals.set(id, resolve)).then((ok) => {
        item.status = ok ? 'running' : 'denied';
        delete item.approval;
        this.post({ type: 'tool', item });
        return ok;
      });
    };
    let result;
    try {
      result = await tools.execute(name, args, approve, this.abort?.signal);
      if (item.status !== 'denied') item.status = /^ERRO/.test(result) ? 'error' : 'done';
    } catch (e) {
      result = `ERRO: ${e.message || e}`;
      item.status = 'error';
    }
    item.result = String(result).slice(0, 4000);
    this.post({ type: 'tool', item });
    return result;
  }
}

function fixDangling(history) {
  for (let i = 0; i < history.length; i++) {
    const m = history[i];
    if (m.role !== 'assistant' || !m.tool_calls) continue;
    for (const tc of m.tool_calls) {
      const answered = history.slice(i + 1).some((x) => x.role === 'tool' && x.tool_call_id === tc.id);
      if (!answered) {
        let j = i + 1;
        while (j < history.length && history[j].role === 'tool') j++;
        history.splice(j, 0, { role: 'tool', tool_call_id: tc.id, content: 'Interrompido pelo usuário.' });
      }
    }
  }
}

// --------------------------------------------------------------------------- ações de código
function targetEditor() {
  const ed = vscode.window.activeTextEditor || lastEditor;
  if (!ed) vscode.window.showWarningMessage('Dolphin: abra um arquivo no editor primeiro.');
  return ed;
}

async function insertCode(text) {
  const ed = targetEditor();
  if (!ed) return;
  await vscode.window.showTextDocument(ed.document, ed.viewColumn);
  await ed.edit((b) => {
    if (ed.selection.isEmpty) b.insert(ed.selection.active, text);
    else b.replace(ed.selection, text);
  });
}

async function applyToFile(text) {
  const ed = targetEditor();
  if (!ed) return;
  const doc = ed.document;
  const t = { abs: doc.uri.fsPath, uri: doc.uri, rel: relPath(doc.uri.fsPath) };
  const prop = vscode.Uri.from({ scheme: 'dolphin-proposed', path: `/apply/${Date.now()}/${path.basename(t.abs)}` });
  proposedText.set(prop.toString(), text);
  await vscode.commands.executeCommand('vscode.diff', doc.uri, prop, `Dolphin: substituir ${path.basename(t.abs)} pelo código`, { preview: true });
  const ok = await vscode.window.showInformationMessage(`Substituir o conteúdo de ${t.rel} pelo bloco de código?`, { modal: true }, 'Substituir');
  if (ok !== 'Substituir') return;
  const edit = new vscode.WorkspaceEdit();
  edit.replace(doc.uri, new vscode.Range(doc.positionAt(0), doc.positionAt(doc.getText().length)), text);
  await vscode.workspace.applyEdit(edit);
  await vscode.window.showTextDocument(doc);
}
const proposedText = new Map();

// --------------------------------------------------------------------------- webview
function html(webview) {
  const nonce = crypto.randomBytes(16).toString('base64');
  const uri = (f) => webview.asWebviewUri(vscode.Uri.joinPath(ctx.extensionUri, 'media', f));
  return `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src ${webview.cspSource} 'unsafe-inline'; font-src ${webview.cspSource}; img-src ${webview.cspSource} data:; script-src 'nonce-${nonce}';">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="${uri('chat.css')}"><title>Dolphin</title></head>
<body><div id="app"></div>
<script nonce="${nonce}" src="${uri('marked.min.js')}"></script>
<script nonce="${nonce}" src="${uri('chat.js')}"></script></body></html>`;
}

function setup(webview, kind) {
  webview.options = { enableScripts: true, localResourceRoots: [vscode.Uri.joinPath(ctx.extensionUri, 'media')] };
  webview.html = html(webview);
  return new Session(webview, kind);
}

class ViewProvider {
  resolveWebviewView(view) {
    this.session?.dispose();
    this.session = setup(view.webview, 'view');
    const last = ctx.globalState.get(LAST);
    const chat = last && loadChats().find((c) => c.id === last);
    if (chat) this.session.reset(chat);
    view.onDidDispose(() => this.session?.dispose());
    view.onDidChangeVisibility(() => { if (view.visible) this.session?.sendEditorContext(); });
  }
}

// --------------------------------------------------------------------------- ativação
function activate(context) {
  ctx = context;
  const provider = new ViewProvider();
  lastEditor = vscode.window.activeTextEditor;

  // botão fixo na barra de status (canto inferior esquerdo), estilo "Claude Code"
  const statusItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 1000);
  statusItem.text = '$(comment-discussion) Dolphin';
  statusItem.tooltip = 'Abrir o chat do Dolphin em uma aba';
  statusItem.command = 'dolphin.openInTab';
  statusItem.show();
  context.subscriptions.push(statusItem);

  context.subscriptions.push(
    vscode.workspace.registerTextDocumentContentProvider('dolphin-proposed', {
      provideTextDocumentContent: (u) => proposedText.get(u.toString()) ?? tools.proposedProvider.provideTextDocumentContent(u),
    }),
    vscode.window.registerWebviewViewProvider('dolphin.chat', provider, { webviewOptions: { retainContextWhenHidden: true } }),
    vscode.window.onDidChangeActiveTextEditor((ed) => {
      if (ed && ed.document.uri.scheme === 'file') lastEditor = ed;
      sessions.forEach((s) => s.sendEditorContext());
    }),
    vscode.window.onDidChangeTextEditorSelection((e) => {
      if (e.textEditor.document.uri.scheme === 'file') lastEditor = e.textEditor;
      sessions.forEach((s) => s.sendEditorContext());
    }),
    vscode.workspace.onDidChangeConfiguration((e) => { if (e.affectsConfiguration('dolphin')) sessions.forEach((s) => s.init()); }),
    vscode.commands.registerCommand('dolphin.newChat', () => {
      vscode.commands.executeCommand('dolphin.chat.focus');
      provider.session?.newChat();
    }),
    vscode.commands.registerCommand('dolphin.history', () => {
      vscode.commands.executeCommand('dolphin.chat.focus');
      provider.session?.post({ type: 'showHistory' });
      provider.session?.onMessage({ type: 'history' });
    }),
    vscode.commands.registerCommand('dolphin.openInTab', () => {
      if (tabPanel) { tabPanel.reveal(vscode.ViewColumn.Active); return; }
      tabPanel = vscode.window.createWebviewPanel('dolphin.tab', 'Dolphin', vscode.ViewColumn.Active,
        { enableScripts: true, retainContextWhenHidden: true, localResourceRoots: [vscode.Uri.joinPath(ctx.extensionUri, 'media')] });
      tabPanel.iconPath = vscode.Uri.joinPath(ctx.extensionUri, 'media', 'icon.svg');
      const s = setup(tabPanel.webview, 'panel');
      const last = ctx.globalState.get(LAST);
      const chat = last && loadChats().find((c) => c.id === last);
      if (chat) s.reset(chat);
      tabPanel.onDidDispose(() => { s.dispose(); tabPanel = undefined; });
    }),
    vscode.commands.registerCommand('dolphin.setApiKey', askKey),
    vscode.commands.registerCommand('dolphin.clearApiKey', async () => {
      await ctx.secrets.delete(SECRET);
      sessions.forEach((s) => s.checkStatus());
      vscode.window.showInformationMessage('Dolphin: chave removida.');
    }),
    vscode.commands.registerCommand('dolphin.settings', () => vscode.commands.executeCommand('workbench.action.openSettings', 'dolphin')),
    vscode.commands.registerCommand('dolphin.askSelection', async () => {
      await vscode.commands.executeCommand('dolphin.chat.focus');
      provider.session?.sendEditorContext();
      provider.session?.post({ type: 'prefill', text: 'Explique este trecho: ', includeSelection: true });
    }),
    vscode.commands.registerCommand('dolphin.fixSelection', async () => {
      await vscode.commands.executeCommand('dolphin.chat.focus');
      provider.session?.sendEditorContext();
      provider.session?.post({ type: 'prefill', text: 'Corrija os problemas deste trecho e aplique no arquivo.', includeSelection: true, mode: 'agent' });
    }),
  );
}

function deactivate() { sessions.forEach((s) => s.dispose()); }

module.exports = { activate, deactivate };
