/* Tela do chat (roda dentro da webview). Conversa com extension.js por postMessage. */
(function () {
  'use strict';
  const vscode = acquireVsCodeApi();
  const $ = (s, el) => (el || document).querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const saved = vscode.getState() || {};
  const st = {
    chat: null, busy: false, status: { state: 'checking' }, model: 'dolphin', root: null,
    editor: { file: null, selection: null }, includeFile: false, includeSelection: true,
    files: [], mode: saved.mode || 'agent', draft: saved.draft || '',
  };
  let streamEl = null;
  let streamText = '';
  let raf = 0;
  const codes = new Map();
  let codeSeq = 0;

  // ------------------------------------------------------------------ markdown
  marked.use({
    gfm: true, breaks: false,
    renderer: {
      html(h) { return esc(typeof h === 'string' ? h : h.text); },
      code(code, info) {
        const text = typeof code === 'string' ? code : code.text;
        const lang = String((typeof code === 'string' ? info : code.lang) || '').split(/\s+/)[0];
        const id = 'c' + (++codeSeq);
        codes.set(id, { text, lang });
        return `<div class="code"><div class="bar"><span class="lang">${esc(lang || 'código')}</span>` +
          `<button data-code="${id}" data-act="copy" title="Copiar">Copiar</button>` +
          `<button data-code="${id}" data-act="insert" title="Inserir no cursor (ou trocar a seleção) do editor">Inserir</button>` +
          `<button data-code="${id}" data-act="applyFile" title="Substituir o arquivo aberto por este código (mostra o diff antes)">Aplicar</button>` +
          `<button data-code="${id}" data-act="newFile" title="Abrir em um arquivo novo">Novo</button></div>` +
          `<pre><code>${esc(text)}</code></pre></div>`;
      },
    },
  });
  const md = (t) => { try { return marked.parse(String(t || '')); } catch { return `<p>${esc(t)}</p>`; } };

  // ------------------------------------------------------------------ estrutura
  const app = $('#app');
  app.innerHTML = `
    <div class="top">
      <span class="status" id="status" title="Clique para testar a conexão"><i class="dot"></i><span>conectando…</span></span>
      <span class="title" id="title"></span>
      <button class="icon-btn" id="btn-hist" title="Conversas anteriores">🕘</button>
      <button class="icon-btn" id="btn-new" title="Nova conversa">＋</button>
      <button class="icon-btn" id="btn-cfg" title="Configurações">⚙</button>
    </div>
    <div id="banner"></div>
    <div class="msgs" id="msgs"></div>
    <div class="composer">
      <div class="chips" id="chips"></div>
      <div class="box">
        <textarea id="input" rows="2" placeholder="Pergunte ou peça uma tarefa… (Enter envia, Shift+Enter quebra linha)"></textarea>
        <div class="tools-row">
          <select id="mode" title="Agente: lê, edita arquivos e roda comandos (com sua aprovação). Chat: só conversa.">
            <option value="agent">🛠 Agente</option><option value="chat">💬 Chat</option>
          </select>
          <button class="icon-btn" id="btn-attach" title="Anexar arquivos (@)">📎</button>
          <span class="spacer"></span>
          <button class="send" id="send">Enviar</button>
        </div>
      </div>
      <div class="hint" id="hint"></div>
    </div>`;
  const msgs = $('#msgs');
  const input = $('#input');
  const sendBtn = $('#send');
  const modeSel = $('#mode');
  input.value = st.draft;
  modeSel.value = st.mode;

  const persist = () => vscode.setState({ mode: st.mode, draft: input.value });
  const nearBottom = () => msgs.scrollHeight - msgs.scrollTop - msgs.clientHeight < 80;
  const toBottom = (force) => { if (force || nearBottom()) msgs.scrollTop = msgs.scrollHeight; };

  // ------------------------------------------------------------------ render
  function renderAll() {
    codes.clear();
    msgs.innerHTML = '';
    const ui = (st.chat && st.chat.ui) || [];
    if (!ui.length) {
      msgs.innerHTML = `<div class="empty"><div class="logo">🐬</div><h2>Dolphin</h2>
        <p>Seu modelo no PC da 3090. ${st.mode === 'agent' ? 'Modo <b>Agente</b>: lê e edita o projeto com sua aprovação.' : 'Modo <b>Chat</b>: só conversa.'}</p>
        <div class="sugg">
          <button data-sugg="Explique a estrutura deste projeto.">Explique a estrutura deste projeto</button>
          <button data-sugg="Procure bugs no arquivo aberto e corrija.">Procure bugs no arquivo aberto e corrija</button>
          <button data-sugg="Escreva testes para o arquivo aberto.">Escreva testes para o arquivo aberto</button>
        </div></div>`;
    }
    for (const it of ui) msgs.appendChild(itemEl(it));
    $('#title').textContent = st.chat && st.chat.ui.length ? st.chat.title : '';
    toBottom(true);
  }

  function itemEl(it) {
    if (it.k === 'user') {
      const d = document.createElement('div');
      d.className = 'msg user';
      d.textContent = it.text;
      if (it.att && it.att.length) {
        const a = document.createElement('div');
        a.className = 'att';
        a.innerHTML = it.att.map((x) => `<span class="chip"><span>📄 ${esc(x)}</span></span>`).join('');
        d.appendChild(a);
      }
      return d;
    }
    if (it.k === 'assistant') {
      const d = document.createElement('div');
      d.className = 'msg assistant';
      d.innerHTML = md(it.text);
      return d;
    }
    if (it.k === 'tool') return toolEl(it);
    const d = document.createElement('div');
    d.className = 'note' + (it.k === 'error' ? ' error' : '');
    d.textContent = it.text;
    return d;
  }

  const TOOL = {
    list_files: ['📁', 'Listar arquivos', (a) => a.pattern || '**/*'],
    read_file: ['📖', 'Ler', (a) => a.path + (a.start_line ? `:${a.start_line}-${a.end_line || ''}` : '')],
    search_text: ['🔎', 'Buscar', (a) => `"${a.query}"` + (a.pattern ? ` em ${a.pattern}` : '')],
    edit_file: ['✏️', 'Editar', (a) => a.path],
    write_file: ['📝', 'Gravar', (a) => a.path],
    run_command: ['▶', 'Comando', (a) => a.command],
  };
  const STATUS = { running: '<span class="spin">◌</span>', awaiting: 'aguardando você', done: '✓', error: 'erro', denied: 'recusado' };

  function toolEl(it) {
    const d = document.createElement('div');
    d.dataset.tool = it.id;
    fillTool(d, it);
    return d;
  }
  function fillTool(d, it) {
    const [ic, nm, arg] = TOOL[it.name] || ['🔧', it.name, (a) => JSON.stringify(a)];
    const a = it.args || {};
    let argText = '';
    try { argText = arg(a); } catch { argText = ''; }
    const wasOpen = d.classList.contains('open');
    d.className = `tool ${it.status}` + (wasOpen || it.status === 'awaiting' ? ' open' : '');
    const openable = a.path && /^(read_file|edit_file|write_file)$/.test(it.name);
    let body = '';
    if (it.name === 'edit_file' && a.old_text !== undefined) {
      body += `<pre>− ${esc(String(a.old_text).split('\n').join('\n− '))}\n+ ${esc(String(a.new_text || '').split('\n').join('\n+ '))}</pre>`;
    } else if (it.name === 'write_file' && a.content !== undefined) {
      body += `<pre>${esc(String(a.content).slice(0, 3000))}</pre>`;
    }
    if (it.result) body += `<pre>${esc(it.result)}</pre>`;
    let approve = '';
    if (it.status === 'awaiting' && it.approval) {
      const p = it.approval;
      approve = `<div class="approve"><div class="q">${esc(p.title)}?</div>${p.detail ? `<pre>${esc(p.detail)}</pre>` : ''}
        ${p.kind === 'edit' ? '<div class="note">O diff está aberto no editor.</div>' : ''}
        <div class="btns"><button class="btn primary" data-approve="${esc(it.id)}" data-ok="1" data-kind="${esc(p.kind)}">Aprovar</button>
        <button class="btn" data-approve="${esc(it.id)}" data-ok="0" data-kind="${esc(p.kind)}">Recusar</button>
        <button class="btn" data-approve="${esc(it.id)}" data-ok="1" data-always="1" data-kind="${esc(p.kind)}" title="Não perguntar de novo nesta conversa">Sempre ${p.kind === 'command' ? 'rodar comandos' : 'aprovar edições'}</button></div></div>`;
    }
    d.innerHTML = `<div class="head"><span class="ic">${ic}</span><span class="nm">${esc(nm)}</span>
      <span class="arg" ${openable ? `data-open="${esc(a.path)}" style="cursor:pointer;text-decoration:underline dotted"` : ''} title="${esc(argText)}">${esc(argText)}</span>
      <span class="st">${STATUS[it.status] || ''}</span></div>${approve}<div class="body">${body}</div>`;
  }

  function renderChips() {
    const c = $('#chips');
    const e = st.editor;
    let h = '';
    if (e.selection) {
      h += `<span class="chip ${st.includeSelection ? 'on' : ''}" data-chip="sel" title="Incluir a seleção na mensagem"><span>✂ ${esc(base(e.file))}:${e.selection.start}-${e.selection.end}</span></span>`;
    }
    if (e.file) {
      h += `<span class="chip ${st.includeFile ? 'on' : ''}" data-chip="file" title="Incluir o arquivo aberto inteiro na mensagem"><span>📄 ${esc(base(e.file))}</span></span>`;
    }
    for (const f of st.files) h += `<span class="chip on" data-rm="${esc(f)}" title="${esc(f)} — clique para remover"><span>📎 ${esc(base(f))}</span><span class="x">✕</span></span>`;
    c.innerHTML = h;
    c.style.display = h ? 'flex' : 'none';
  }
  const base = (p) => String(p || '').split(/[\\/]/).pop();

  function renderStatus() {
    const s = st.status;
    const el = $('#status');
    const label = { online: `${st.model} · online`, offline: 'offline', nokey: 'sem chave', checking: 'conectando…' }[s.state] || s.state;
    el.innerHTML = `<i class="dot ${s.state}"></i><span>${esc(label)}</span>`;
    el.title = s.state === 'online' ? `Conectado em ${s.ms} ms. Clique para testar de novo.` : (s.text || 'Clique para testar de novo');
    const b = $('#banner');
    if (s.state === 'nokey') {
      b.innerHTML = '<div class="banner bad">Falta a chave da API. <button data-act="setKey">Configurar chave</button></div>';
    } else if (s.state === 'offline') {
      b.innerHTML = `<div class="banner bad"><span>Servidor fora do ar: ${esc(s.text || '')}</span><button data-act="retryStatus">Tentar de novo</button></div>`;
    } else b.innerHTML = '';
  }

  function renderBusy() {
    sendBtn.textContent = st.busy ? 'Parar' : 'Enviar';
    sendBtn.classList.toggle('stop', st.busy);
    $('#hint').textContent = st.busy ? 'Gerando… você pode digitar a próxima mensagem.' : (st.mode === 'agent' ? 'Agente: edições e comandos pedem sua aprovação.' : '');
  }

  function scheduleStream() {
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      if (!streamEl) return;
      const stick = nearBottom();
      streamEl.innerHTML = md(streamText);
      streamEl.classList.add('cursor');
      if (stick) toBottom(true);
    });
  }

  function thinking(on) {
    let t = $('#thinking');
    if (on && !t) {
      t = document.createElement('div');
      t.id = 'thinking';
      t.className = 'thinking';
      t.innerHTML = '<span class="spin">◌</span> pensando…';
      msgs.appendChild(t);
      toBottom();
    } else if (!on && t) t.remove();
  }

  // ------------------------------------------------------------------ envio
  function send() {
    if (st.busy) { vscode.postMessage({ type: 'stop' }); return; }
    const text = input.value.trim();
    if (!text) return;
    vscode.postMessage({
      type: 'send', text, mode: st.mode, files: st.files,
      includeFile: st.includeFile, includeSelection: !!(st.editor.selection && st.includeSelection),
    });
    input.value = '';
    st.files = [];
    st.includeFile = false;
    autosize();
    renderChips();
    persist();
  }

  function autosize() {
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, window.innerHeight * 0.4) + 'px';
  }

  // ------------------------------------------------------------------ histórico
  function showHistory(chats) {
    let ov = $('#overlay');
    if (!ov) {
      ov = document.createElement('div');
      ov.id = 'overlay';
      ov.className = 'overlay';
      document.body.appendChild(ov);
    }
    const fmt = (t) => new Date(t).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
    ov.innerHTML = `<div class="top"><span class="title">Conversas</span><button class="icon-btn" data-close="1" title="Fechar">✕</button></div>
      <div class="list">${chats === null ? '<div class="note">carregando…</div>' : (chats.length ? chats.map((c) => `
        <div class="item" data-open-chat="${esc(c.id)}"><span class="t">${esc(c.title)}</span><span class="d">${fmt(c.updated)}</span>
        <button class="icon-btn" data-del-chat="${esc(c.id)}" title="Apagar">🗑</button></div>`).join('') : '<div class="note">Nenhuma conversa salva ainda.</div>')}</div>`;
  }
  const closeHistory = () => { const o = $('#overlay'); if (o) o.remove(); };

  // ------------------------------------------------------------------ eventos
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!st.busy) send(); }
  });
  input.addEventListener('input', () => {
    autosize();
    persist();
    if (input.value.endsWith('@') && (input.value.length === 1 || /\s@$/.test(input.value))) {
      input.value = input.value.slice(0, -1);
      vscode.postMessage({ type: 'pickFiles' });
    }
  });
  sendBtn.addEventListener('click', send);
  modeSel.addEventListener('change', () => { st.mode = modeSel.value; vscode.postMessage({ type: 'setMode', mode: st.mode }); persist(); renderBusy(); if (!st.chat || !st.chat.ui.length) renderAll(); });
  $('#btn-new').addEventListener('click', () => vscode.postMessage({ type: 'newChat' }));
  $('#btn-hist').addEventListener('click', () => { showHistory(null); vscode.postMessage({ type: 'history' }); });
  $('#btn-cfg').addEventListener('click', () => vscode.postMessage({ type: 'settings' }));
  $('#btn-attach').addEventListener('click', () => vscode.postMessage({ type: 'pickFiles' }));
  $('#status').addEventListener('click', () => { st.status = { state: 'checking' }; renderStatus(); vscode.postMessage({ type: 'retryStatus' }); });

  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-code],[data-approve],[data-chip],[data-rm],[data-sugg],[data-act],[data-open],[data-open-chat],[data-del-chat],[data-close],.tool .head');
    if (!t) return;
    if (t.dataset.code) {
      const c = codes.get(t.dataset.code);
      if (!c) return;
      vscode.postMessage({ type: t.dataset.act, text: c.text, lang: c.lang });
      if (t.dataset.act === 'copy') { t.textContent = 'Copiado'; setTimeout(() => { t.textContent = 'Copiar'; }, 1200); }
    } else if (t.dataset.approve) {
      vscode.postMessage({ type: 'approve', id: t.dataset.approve, ok: t.dataset.ok === '1', always: !!t.dataset.always, kind: t.dataset.kind });
      t.closest('.approve')?.remove();
    } else if (t.dataset.chip) {
      if (t.dataset.chip === 'sel') st.includeSelection = !st.includeSelection;
      else st.includeFile = !st.includeFile;
      renderChips();
    } else if (t.dataset.rm) {
      st.files = st.files.filter((f) => f !== t.dataset.rm);
      renderChips();
    } else if (t.dataset.sugg) {
      input.value = t.dataset.sugg;
      if (/arquivo aberto/.test(t.dataset.sugg)) st.includeFile = true;
      renderChips();
      send();
    } else if (t.dataset.act) {
      vscode.postMessage({ type: t.dataset.act });
    } else if (t.dataset.open) {
      e.stopPropagation();
      vscode.postMessage({ type: 'openFile', path: t.dataset.open });
    } else if (t.dataset.delChat) {
      e.stopPropagation();
      vscode.postMessage({ type: 'deleteChat', id: t.dataset.delChat });
    } else if (t.dataset.openChat) {
      vscode.postMessage({ type: 'openChat', id: t.dataset.openChat });
      closeHistory();
    } else if (t.dataset.close) {
      closeHistory();
    } else if (t.classList.contains('head')) {
      t.parentElement.classList.toggle('open');
    }
  });

  // ------------------------------------------------------------------ mensagens da extensão
  window.addEventListener('message', (ev) => {
    const m = ev.data;
    switch (m.type) {
      case 'init':
        st.chat = m.chat; st.busy = m.busy; st.model = m.model; st.root = m.root;
        if (m.chat && m.chat.mode) { st.mode = m.chat.mode; modeSel.value = st.mode; }
        streamEl = null;
        closeHistory();
        renderAll(); renderBusy(); renderStatus(); renderChips();
        break;
      case 'status': st.status = m; renderStatus(); break;
      case 'editor': {
        const changedSel = JSON.stringify(st.editor.selection) !== JSON.stringify(m.selection);
        st.editor = { file: m.file, selection: m.selection };
        if (changedSel && m.selection) st.includeSelection = true;
        renderChips();
        break;
      }
      case 'user':
        if (!st.chat.ui.length) msgs.innerHTML = '';
        st.chat.ui.push(m.item);
        st.chat.title = m.title;
        $('#title').textContent = m.title;
        msgs.appendChild(itemEl(m.item));
        toBottom(true);
        break;
      case 'busy':
        st.busy = m.busy;
        renderBusy();
        if (!m.busy) thinking(false);
        break;
      case 'assistantStart':
        thinking(true);
        streamText = '';
        streamEl = document.createElement('div');
        streamEl.className = 'msg assistant';
        break;
      case 'delta':
        if (!streamEl) break;
        if (!streamEl.isConnected) { thinking(false); msgs.appendChild(streamEl); }
        streamText += m.text;
        scheduleStream();
        break;
      case 'assistantEnd':
        thinking(false);
        if (streamEl) {
          if (m.text && m.text.trim()) {
            if (!streamEl.isConnected) msgs.appendChild(streamEl);
            streamEl.classList.remove('cursor');
            streamEl.innerHTML = md(m.text);
            st.chat.ui.push({ k: 'assistant', text: m.text });
          } else streamEl.remove();
        }
        streamEl = null;
        toBottom();
        break;
      case 'tool': {
        thinking(false);
        const ex = msgs.querySelector(`[data-tool="${CSS.escape(m.item.id)}"]`);
        const idx = st.chat.ui.findIndex((x) => x.k === 'tool' && x.id === m.item.id);
        if (idx >= 0) st.chat.ui[idx] = m.item; else st.chat.ui.push(m.item);
        if (ex) fillTool(ex, m.item); else msgs.appendChild(toolEl(m.item));
        toBottom();
        if (m.item.status === 'done' || m.item.status === 'error' || m.item.status === 'denied') thinking(st.busy);
        break;
      }
      case 'info':
      case 'error': {
        const d = itemEl({ k: m.type, text: m.text });
        msgs.appendChild(d);
        toBottom(true);
        break;
      }
      case 'attach':
        for (const f of m.files) if (!st.files.includes(f)) st.files.push(f);
        renderChips();
        input.focus();
        break;
      case 'prefill':
        input.value = m.text;
        if (m.includeSelection) st.includeSelection = true;
        if (m.mode) { st.mode = m.mode; modeSel.value = m.mode; }
        renderChips(); autosize(); input.focus();
        input.setSelectionRange(input.value.length, input.value.length);
        break;
      case 'showHistory': showHistory(null); break;
      case 'history': showHistory(m.chats); break;
      default: break;
    }
  });

  renderAll(); renderBusy(); renderStatus(); renderChips(); autosize();
  vscode.postMessage({ type: 'ready' });
  input.focus();
})();
