'use strict';
/** Implementação das ferramentas do modo agente dentro do VS Code / Cursor. */
const vscode = require('vscode');
const path = require('path');
const cp = require('child_process');

const EXCLUDE = '**/{node_modules,.git,.venv,venv,__pycache__,dist,build,out,.next,target,.idea}/**';
const MAX_READ = 60000;
const MAX_OUT = 8000;

function root() {
  const f = vscode.workspace.workspaceFolders;
  return f && f.length ? f[0].uri.fsPath : null;
}

function resolve(p) {
  if (!p) throw new Error('caminho vazio');
  const r = root();
  const abs = path.isAbsolute(p) ? path.normalize(p) : path.join(r || process.cwd(), p);
  const inside = r ? !path.relative(r, abs).startsWith('..') && !path.isAbsolute(path.relative(r, abs)) : false;
  return { abs, uri: vscode.Uri.file(abs), inside, rel: r ? path.relative(r, abs).replace(/\\/g, '/') : abs };
}

async function readText(uri) {
  const open = vscode.workspace.textDocuments.find((d) => d.uri.fsPath === uri.fsPath);
  if (open) return open.getText();
  const bytes = await vscode.workspace.fs.readFile(uri);
  return Buffer.from(bytes).toString('utf8');
}

async function exists(uri) {
  try { await vscode.workspace.fs.stat(uri); return true; } catch { return false; }
}

// ---- conteúdo proposto, mostrado no diff antes da aprovação
const proposed = new Map();
const proposedProvider = {
  onDidChange: undefined,
  provideTextDocumentContent: (uri) => proposed.get(uri.toString()) ?? '',
};
let seq = 0;

async function showDiff(target, newText, title) {
  const prop = vscode.Uri.from({ scheme: 'dolphin-proposed', path: '/' + (++seq) + '/' + path.basename(target.abs) });
  proposed.set(prop.toString(), newText);
  const left = (await exists(target.uri)) ? target.uri : vscode.Uri.from({ scheme: 'dolphin-proposed', path: '/vazio/' + path.basename(target.abs) });
  await vscode.commands.executeCommand('vscode.diff', left, prop, title, { preview: true, preserveFocus: true });
}

async function writeText(target, text) {
  const doc = vscode.workspace.textDocuments.find((d) => d.uri.fsPath === target.abs);
  if (doc) {
    const edit = new vscode.WorkspaceEdit();
    edit.replace(doc.uri, new vscode.Range(doc.positionAt(0), doc.positionAt(doc.getText().length)), text);
    await vscode.workspace.applyEdit(edit);
    await doc.save();
  } else {
    await vscode.workspace.fs.createDirectory(vscode.Uri.file(path.dirname(target.abs)));
    await vscode.workspace.fs.writeFile(target.uri, Buffer.from(text, 'utf8'));
  }
}

function closeProposedTabs() {
  try {
    for (const g of vscode.window.tabGroups.all) {
      for (const t of g.tabs) {
        const inp = t.input;
        if (inp && inp.modified && inp.modified.scheme === 'dolphin-proposed') vscode.window.tabGroups.close(t);
      }
    }
  } catch { /* API antiga */ }
}

/**
 * Executa uma ferramenta. approve(info) -> Promise<boolean> pede confirmação ao usuário no chat.
 * info: { title, detail, kind: 'edit' | 'command' | 'read' }
 */
async function execute(name, args, approve, signal) {
  const cfg = vscode.workspace.getConfiguration('dolphin');
  switch (name) {
    case 'list_files': {
      const pattern = args.pattern || '**/*';
      const uris = await vscode.workspace.findFiles(pattern, EXCLUDE, 400);
      const r = root();
      const list = uris.map((u) => (r ? path.relative(r, u.fsPath) : u.fsPath).replace(/\\/g, '/')).sort();
      return list.length ? list.join('\n') + (list.length >= 400 ? '\n…(lista cortada em 400)' : '') : '(nenhum arquivo)';
    }
    case 'read_file': {
      const t = resolve(args.path);
      if (!t.inside && !(await approve({ kind: 'read', title: `Ler arquivo fora do projeto: ${t.abs}` }))) return 'O usuário recusou.';
      const text = await readText(t.uri);
      const lines = text.split(/\r?\n/);
      const a = Math.max(1, Number(args.start_line) || 1);
      const b = Math.min(lines.length, Number(args.end_line) || lines.length);
      let out = '';
      for (let i = a; i <= b; i++) {
        out += `${i}: ${lines[i - 1]}\n`;
        if (out.length > MAX_READ) { out += `…(cortado na linha ${i} de ${lines.length}; use start_line)`; break; }
      }
      return out || '(arquivo vazio)';
    }
    case 'search_text': {
      const q = String(args.query || '').toLowerCase();
      if (!q) return 'ERRO: query vazia';
      const uris = await vscode.workspace.findFiles(args.pattern || '**/*', EXCLUDE, 2000);
      const r = root();
      const hits = [];
      for (const u of uris) {
        if (signal?.aborted || hits.length >= 80) break;
        let text;
        try {
          const st = await vscode.workspace.fs.stat(u);
          if (st.size > 1_000_000) continue;
          text = await readText(u);
        } catch { continue; }
        if (text.includes('\u0000')) continue;
        const lines = text.split(/\r?\n/);
        for (let i = 0; i < lines.length && hits.length < 80; i++) {
          if (lines[i].toLowerCase().includes(q)) {
            hits.push(`${(r ? path.relative(r, u.fsPath) : u.fsPath).replace(/\\/g, '/')}:${i + 1}: ${lines[i].trim().slice(0, 200)}`);
          }
        }
      }
      return hits.length ? hits.join('\n') : 'nenhum resultado';
    }
    case 'edit_file': {
      const t = resolve(args.path);
      if (!(await exists(t.uri))) return `ERRO: ${t.rel} não existe (use write_file para criar)`;
      const cur = await readText(t.uri);
      const eol = cur.includes('\r\n') ? '\r\n' : '\n';
      let oldT = String(args.old_text ?? '');
      let newT = String(args.new_text ?? '');
      if (!cur.includes(oldT) && eol === '\r\n') { oldT = oldT.replace(/\r?\n/g, '\r\n'); newT = newT.replace(/\r?\n/g, '\r\n'); }
      if (!oldT) return 'ERRO: old_text vazio';
      const n = cur.split(oldT).length - 1;
      if (n === 0) return 'ERRO: old_text não foi encontrado no arquivo. Leia o arquivo de novo e copie o trecho exatamente.';
      if (n > 1) return `ERRO: old_text aparece ${n} vezes. Inclua mais linhas ao redor para ficar único.`;
      const next = cur.replace(oldT, () => newT);
      if (!cfg.get('agent.autoApproveEdits')) {
        await showDiff(t, next, `Dolphin: alteração em ${t.rel}`);
        const ok = await approve({ kind: 'edit', title: `Editar ${t.rel}`, detail: diffSummary(oldT, newT) });
        closeProposedTabs();
        if (!ok) return 'O usuário recusou esta alteração.';
      }
      await writeText(t, next);
      return `${t.rel} alterado.`;
    }
    case 'write_file': {
      const t = resolve(args.path);
      const content = String(args.content ?? '');
      const existed = await exists(t.uri);
      if (!cfg.get('agent.autoApproveEdits')) {
        await showDiff(t, content, `Dolphin: ${existed ? 'reescrever' : 'criar'} ${t.rel}`);
        const ok = await approve({ kind: 'edit', title: `${existed ? 'Reescrever' : 'Criar'} ${t.rel}`, detail: `${content.split('\n').length} linhas` });
        closeProposedTabs();
        if (!ok) return 'O usuário recusou.';
      }
      await writeText(t, content);
      return `${t.rel} ${existed ? 'reescrito' : 'criado'} (${content.split('\n').length} linhas).`;
    }
    case 'run_command': {
      const command = String(args.command || '').trim();
      if (!command) return 'ERRO: comando vazio';
      if (!(await approve({ kind: 'command', title: 'Rodar comando', detail: command }))) return 'O usuário recusou este comando.';
      return await runShell(command, root() || process.cwd(), Number(cfg.get('agent.commandTimeoutSeconds')) || 120, signal);
    }
    default:
      return `ERRO: ferramenta desconhecida "${name}". Use: list_files, read_file, search_text, edit_file, write_file, run_command.`;
  }
}

function diffSummary(oldT, newT) {
  const a = oldT.split('\n').length;
  const b = newT.split('\n').length;
  return `${a} linha(s) → ${b} linha(s)`;
}

function runShell(command, cwd, timeoutS, signal) {
  return new Promise((resolveP) => {
    const win = process.platform === 'win32';
    const shell = win ? 'powershell.exe' : '/bin/bash';
    const argv = win ? ['-NoProfile', '-NonInteractive', '-Command', command] : ['-lc', command];
    const child = cp.spawn(shell, argv, { cwd, windowsHide: true });
    let out = '';
    const add = (b) => { out += b.toString(); if (out.length > 200000) out = out.slice(-100000); };
    child.stdout.on('data', add);
    child.stderr.on('data', add);
    const kill = () => { try { win ? cp.exec(`taskkill /F /T /PID ${child.pid}`) : child.kill('SIGKILL'); } catch { /* */ } };
    const timer = setTimeout(() => { out += `\n…(tempo esgotado: ${timeoutS} s)`; kill(); }, timeoutS * 1000);
    signal?.addEventListener('abort', kill, { once: true });
    child.on('close', (code) => {
      clearTimeout(timer);
      let text = out.trim();
      if (text.length > MAX_OUT) text = text.slice(0, MAX_OUT / 2) + '\n…(saída cortada)…\n' + text.slice(-MAX_OUT / 2);
      resolveP(`código de saída: ${code}\n${text || '(sem saída)'}`);
    });
    child.on('error', (e) => { clearTimeout(timer); resolveP(`ERRO ao iniciar o comando: ${e.message}`); });
  });
}

module.exports = { execute, proposedProvider, root, resolve, readText };
