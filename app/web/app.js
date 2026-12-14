/* Chat local · Dolphin 24B Venice
 * Conversas no localStorage; configurações no servidor (local_data/chat_settings.json).
 * Conversas só na RAM (botão "Conversa só na RAM", c.ram = true): ficam só na memória desta aba, nunca no
 * localStorage nem nos backups, e somem ao fechar ou recarregar a aba (servidor: app/so_ram.py).
 */
(() => {
"use strict";

// ------------------------------------------------------------------ ícones (monocromáticos)
const P = {
  sidebar: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/>',
  panel: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M15 4v16"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  "plus-circle": '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  sliders: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  chev: '<path d="m6 9 6 6 6-6"/>',
  "arrow-up": '<path d="M12 19V5M5 12l7-7 7 7"/>',
  stop: '<rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor" stroke="none"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  regen: '<path d="M3 12a9 9 0 0 1 15.5-6.2L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-15.5 6.2L3 16"/><path d="M3 21v-5h5"/>',
  pin: '<path d="M12 17v5"/><path d="M9 3h6l-1 6 3 3v2H7v-2l3-3Z"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/>',
  file: '<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8Z"/><path d="M14 3v5h5"/>',
  up: '<path d="m18 15-6-6-6 6"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  rename: '<path d="M4 20h4L19 9l-4-4L4 16Z"/>',
  instagram: '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r="1" fill="currentColor" stroke="none"/>',
  external: '<path d="M7 17 17 7M9 7h8v8"/>',
  dots: '<circle cx="5" cy="12" r="1.2" fill="currentColor"/><circle cx="12" cy="12" r="1.2" fill="currentColor"/><circle cx="19" cy="12" r="1.2" fill="currentColor"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
  "folder-open": '<path d="M3 17V7a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v1"/><path d="M3 17l2.4-6a1.5 1.5 0 0 1 1.4-1H21l-2.6 7.2A1.5 1.5 0 0 1 17 18H4a1 1 0 0 1-1-1Z"/>',
  "folder-plus": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/><path d="M12 10v6M9 13h6"/>',
  group: '<rect x="3" y="4" width="18" height="6" rx="2"/><rect x="3" y="14" width="18" height="6" rx="2"/>',
  "group-plus": '<rect x="3" y="4" width="18" height="6" rx="2"/><path d="M3 15h9M3 19h6"/><path d="M18 13v8M14 17h8"/>',
  archive: '<rect x="3" y="4" width="18" height="4" rx="1"/><path d="M5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8"/><path d="M10 12h4"/>',
  unarchive: '<rect x="3" y="4" width="18" height="4" rx="1"/><path d="M5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8"/><path d="M12 18v-6M9.5 14.5 12 12l2.5 2.5"/>',
  unread: '<path d="M21 12v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h9"/><path d="m3 8 9 6 4-2.7"/><circle cx="19" cy="6" r="2.6"/>',
  read: '<path d="M3 10l9 6 9-6"/><path d="M3 10v9a1 1 0 0 0 1 1h16a1 1 0 0 0 1-1v-9l-9-7Z"/>',
  "pin-off": '<path d="M12 17v5"/><path d="M9 3h6l-1 6 3 3v2H7v-2l3-3Z"/><path d="M3 3l18 18"/>',
  "chev-right": '<path d="m9 6 6 6-6 6"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.3a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.2-2.4 3.6"/><circle cx="12" cy="17" r=".9" fill="currentColor" stroke="none"/>',
  chat: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  alert: '<path d="M12 3.5 2.5 20h19Z"/><path d="M12 10v4.5"/><circle cx="12" cy="17.3" r=".9" fill="currentColor" stroke="none"/>',
  dot: '<circle cx="12" cy="12" r="2" fill="currentColor" stroke="none"/>',
};
const icon = (n) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${P[n] || ""}</svg>`;
const paintIcons = (root = document) => root.querySelectorAll("[data-i]").forEach((el) => {
  if (!el.dataset.painted) { el.insertAdjacentHTML("afterbegin", icon(el.dataset.i)); el.dataset.painted = 1; }
});

const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);

// ------------------------------------------------------------------ markdown seguro
marked.use({
  gfm: true, breaks: true,
  renderer: {
    html(token) { return esc(typeof token === "string" ? token : token.text); },
    code(code, lang) {
      const text = typeof code === "object" ? code.text : code;
      const l = (typeof code === "object" ? code.lang : lang) || "";
      return `<div class="code"><div class="code-head"><span>${esc(l.split(/\s/)[0] || "código")}</span>` +
        `<button data-copy>${icon("copy")}<span>Copiar</span></button></div><pre><code>${esc(text)}</code></pre></div>`;
    },
  },
});
const md = (text) => marked.parse(text || "");

// ------------------------------------------------------------------ estado
const LS_CHATS = "dolphin.chats.v1", LS_CUR = "dolphin.current.v1", LS_UI = "dolphin.ui.v1";
let CONF = null;            // spec, defaults, presets…
let S = {};                 // configurações atuais
let chats = loadChats();
let current = localStorage.getItem(LS_CUR) || null;
const gens = new Map();     // conversas gerando agora: chatId -> AbortController (várias ao mesmo tempo, uma por conversa)
let nextPc = null;          // PC da próxima conversa nova (null = o padrão)
let editIndex = null;
let attachments = [];
let filter = "";
const ui = Object.assign({ sb: window.innerWidth > 760, pn: false }, JSON.parse(localStorage.getItem(LS_UI) || "{}"));

function loadChats() {
  try { return JSON.parse(localStorage.getItem(LS_CHATS) || "[]").filter((c) => c && !c.ram); } catch { return []; }
}
// as conversas só na RAM (c.ram) nunca vão para o localStorage (que fica no disco): só as outras são gravadas
const diskChats = () => chats.filter((c) => !c.ram);
function saveChats() {
  try { localStorage.setItem(LS_CHATS, JSON.stringify(diskChats())); }
  catch { toast("Armazenamento do navegador cheio: apague conversas antigas."); }
  const cur = getChat();
  if (!cur) localStorage.removeItem(LS_CUR);
  else if (!cur.ram) localStorage.setItem(LS_CUR, current);   // o id de uma conversa só na RAM também não
}
const getChat = (id = current) => chats.find((c) => c.id === id);
function saveUi() { localStorage.setItem(LS_UI, JSON.stringify(ui)); }

// ------------------------------------------------------------------ layout
const app = $("#app");
function applyLayout() {
  app.classList.toggle("sb-open", !!ui.sb);
  app.classList.toggle("pn-open", !!ui.pn);
}
$("#sb-close").onclick = () => { ui.sb = false; applyLayout(); saveUi(); };
$("#sb-open").onclick = () => { ui.sb = true; applyLayout(); saveUi(); };
$("#panel-toggle").onclick = () => { ui.pn = !ui.pn; applyLayout(); saveUi(); };
$("#panel-close").onclick = () => { ui.pn = false; applyLayout(); saveUi(); };
$("#open-settings").onclick = () => { ui.pn = true; applyLayout(); saveUi(); };
$("#search-btn").onclick = () => {
  const w = $("#search-wrap"); w.hidden = !w.hidden;
  if (!w.hidden) $("#search").focus(); else { filter = ""; $("#search").value = ""; renderList(); }
};
$("#search").oninput = (e) => { filter = e.target.value.trim().toLowerCase(); renderList(); };

function applyUiSettings() {
  const r = document.documentElement.style;
  r.setProperty("--fs", { sm: "14px", md: "15px", lg: "17px" }[S._font] || "15px");
  r.setProperty("--col", { narrow: "640px", normal: "760px", wide: "1000px", full: "100%" }[S._width] || "760px");
  startSysbar();
  setPlaceholder();
}
function setPlaceholder() {
  $("#input").placeholder = (getChat()?.ram ? "Mensagem só na RAM…" : "Pergunte qualquer coisa…") +
    (S._enter === "ctrl" ? "  (Ctrl+Enter envia)" : "");
}

let toastT;
function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toastT); toastT = setTimeout(() => (t.hidden = true), 2200);
}

// ------------------------------------------------------------------ lista de conversas
// Organização: Fixados · Projetos (pastas) · grupos (seções) · Bate-papos · Arquivados.
const LS_GROUPS = "dolphin.groups.v1";
let groups = loadGroups();
let place = null;            // pasta/grupo da próxima conversa nova ("Nova conversa aqui")
let dragId = null;
function loadGroups() {
  try { const g = JSON.parse(localStorage.getItem(LS_GROUPS) || "{}"); return { projects: g.projects || [], sections: g.sections || [] }; }
  catch { return { projects: [], sections: [] }; }
}
function saveGroups() { localStorage.setItem(LS_GROUPS, JSON.stringify(groups)); }
const listOf = (kind) => (kind === "project" ? groups.projects : groups.sections);
const findGroup = (kind, id) => listOf(kind).find((g) => g.id === id);
const projOf = (c) => (c.project && findGroup("project", c.project) ? c.project : null);
const secOf = (c) => (!projOf(c) && c.section && findGroup("section", c.section) ? c.section : null);
const sbList = $("#sb-list");

function chatItem(c) {
  const pid = chatPc(c), pc = pid !== "local" && pcById(pid);
  const where = pc ? ` · roda no PC "${pc.name}"` : "";
  return `<div class="chat-item${c.id === current ? " active" : ""}${c.unread ? " unread" : ""}" data-id="${c.id}" draggable="${!c.ram}">
    <button class="open" title="${esc(c.title + where)}">${esc(c.title || "Nova conversa")}</button>
    ${pc ? `<small class="pc-tag" title="Roda no PC ${esc(pc.name)}">${esc(pc.name)}</small>` : ""}
    ${gens.has(c.id) ? '<i class="spin gen" title="Respondendo…"></i>' : c.unread ? '<i class="dot" title="Não lida"></i>' : ""}
    ${c.pinned ? `<span class="pin-mark">${icon("pin")}</span>` : ""}
    <span class="acts"><button data-act="more" title="Opções (ou botão direito)">${icon("dots")}</button></span></div>`;
}
function renderList() {
  const q = filter;
  const match = (c) => !q || (c.title || "").toLowerCase().includes(q) ||
    c.messages.some((m) => (m.content || "").toLowerCase().includes(q));
  const all = [...chats].sort((a, b) => b.updated - a.updated).filter(match);
  const disk = all.filter((c) => !c.ram);
  const live = disk.filter((c) => !c.archived), arch = disk.filter((c) => c.archived);
  let h = "";

  // conversas só na RAM: num grupo próprio, sem pastas, fixar nem arquivar (somem ao fechar a aba)
  const ram = all.filter((c) => c.ram);
  if (ram.length) h += `<div class="grp ram"><div class="sb-label">${icon("lock")}<span>Só na RAM</span><small>somem ao fechar a aba</small></div>${ram.map(chatItem).join("")}</div>`;

  const pinned = live.filter((c) => c.pinned);
  if (pinned.length) h += `<div class="grp" data-drop="pin"><div class="sb-label">Fixados</div>${pinned.map(chatItem).join("")}</div>`;

  const group = (kind, g) => {
    const list = live.filter((c) => (kind === "project" ? projOf(c) : secOf(c)) === g.id);
    if (q && !list.length && !g.name.toLowerCase().includes(q)) return "";
    const open = g.open !== false || (q && list.length);
    const head = kind === "project"
      ? `<button class="grp-open">${icon(open ? "folder-open" : "folder")}<span class="nm">${esc(g.name)}</span><small>${list.length || ""}</small></button>`
      : `<button class="grp-open"><span class="nm">${esc(g.name)}</span><small>${list.length || ""}</small>${icon(open ? "chev" : "chev-right")}</button>`;
    return `<div class="grp ${kind}${open ? " open" : ""}" data-drop="${kind}" data-gid="${g.id}">
      <div class="grp-row" data-kind="${kind}" data-gid="${g.id}">${head}
        <button class="grp-more" title="Opções (ou botão direito)">${icon("dots")}</button></div>
      ${open ? `<div class="grp-body">${list.map(chatItem).join("") || `<div class="sb-hint">Vazia · arraste conversas para cá</div>`}</div>` : ""}
    </div>`;
  };
  if (groups.projects.length) {
    const ph = groups.projects.map((g) => group("project", g)).join("");
    if (ph) h += `<div class="sb-label">Projetos</div>${ph}`;
  }
  h += groups.sections.map((g) => group("section", g)).join("");

  const loose = live.filter((c) => !c.pinned && !projOf(c) && !secOf(c));
  if (loose.length || !q) {
    h += `<div class="grp" data-drop="none"><div class="sb-label">Bate-papos</div>${loose.map(chatItem).join("") ||
      `<div class="sb-hint">${diskChats().some((c) => !c.archived) ? "Todas estão em pastas ou grupos." : "Nenhuma conversa ainda."}</div>`}</div>`;
  }
  if (arch.length) {
    const open = ui.arch || !!q;
    h += `<div class="grp archived${open ? " open" : ""}" data-drop="archive">
      <button class="arch-toggle">${icon("archive")}<span>Arquivadas</span><small>${arch.length}</small>${icon(open ? "chev" : "chev-right")}</button>
      ${open ? arch.map(chatItem).join("") : ""}</div>`;
  }
  if (q && !all.length) h += `<div class="sb-hint">Nada encontrado.</div>`;
  sbList.innerHTML = h;
}

function openChat(id) {
  const c = getChat(id); if (!c) return;
  const before = targetId();
  current = id; editIndex = null; place = null;
  if (c.unread) c.unread = false;
  saveChats(); renderList(); renderThread();
  if (targetId() !== before) onTargetChange();
  if (window.innerWidth <= 760) { ui.sb = false; applyLayout(); }
}
function deleteChat(c) {
  if (!confirm(`Apagar a conversa "${c.title}"?`)) return;
  gens.get(c.id)?.abort();
  if (c.ram) c.messages.length = 0;          // solta o texto já: o coletor de memória do navegador recolhe
  chats = chats.filter((x) => x.id !== c.id);
  if (current === c.id) current = null;
  saveChats(); renderList(); renderThread();
}
function placeChat(c, kind, gid) {
  if (kind === "project") { c.project = gid; c.section = null; c.archived = false; }
  else if (kind === "section") { c.section = gid; c.project = null; c.archived = false; }
  else if (kind === "none") { c.project = null; c.section = null; c.archived = false; }
  else if (kind === "pin") { c.pinned = true; c.archived = false; }
  else if (kind === "archive") { c.archived = true; }
  saveChats(); renderList();
}
function inlineEdit(target, value, onDone) {
  const inp = document.createElement("input"); inp.className = "rename"; inp.value = value;
  target.replaceWith(inp); inp.focus(); inp.select();
  let finished = false;
  const done = (ok) => { if (finished) return; finished = true; onDone(ok ? inp.value.trim() : null); };
  inp.onkeydown = (ev) => { if (ev.key === "Enter") done(true); if (ev.key === "Escape") done(false); ev.stopPropagation(); };
  inp.onblur = () => done(true);
  inp.onclick = (ev) => ev.stopPropagation();
}
function renameChat(c) {
  if (c.archived && !ui.arch) { ui.arch = true; saveUi(); renderList(); }
  const it = sbList.querySelector(`.chat-item[data-id="${c.id}"]`); if (!it) return;
  it.querySelector(".acts")?.remove(); it.draggable = false;
  inlineEdit(it.querySelector(".open"), c.title, (v) => { if (v) c.title = v; saveChats(); renderList(); renderThread(); });
}
function renameGroup(kind, id) {
  const g = findGroup(kind, id); if (!g) return;
  const row = sbList.querySelector(`.grp-row[data-kind="${kind}"][data-gid="${id}"]`); if (!row) return;
  row.querySelector(".grp-more")?.remove();
  inlineEdit(row.querySelector(".grp-open"), g.name, (v) => { if (v) g.name = v; saveGroups(); renderList(); });
}
function createGroup(kind, chat) {
  const g = { id: uid(), name: kind === "project" ? "Nova pasta" : "Novo grupo", open: true };
  listOf(kind).push(g); saveGroups();
  if (chat) placeChat(chat, kind, g.id); else renderList();
  renameGroup(kind, g.id);
}
function deleteGroup(kind, id, withChats) {
  const g = findGroup(kind, id); if (!g) return;
  const key = kind === "project" ? "project" : "section";
  const inside = chats.filter((c) => c[key] === id);
  const what = kind === "project" ? "a pasta" : "o grupo";
  const msg = withChats
    ? `Apagar ${what} "${g.name}" e as ${inside.length} conversas dentro? Não dá para desfazer.`
    : `Apagar ${what} "${g.name}"? As ${inside.length} conversas voltam para Bate-papos.`;
  if (!confirm(msg)) return;
  if (withChats) {
    inside.forEach((c) => gens.get(c.id)?.abort());
    chats = chats.filter((c) => c[key] !== id);
    if (current && !getChat(current)) current = null;
  } else inside.forEach((c) => { c[key] = null; });
  if (kind === "project") groups.projects = groups.projects.filter((x) => x.id !== id);
  else groups.sections = groups.sections.filter((x) => x.id !== id);
  saveGroups(); saveChats(); renderList(); renderThread();
}
function moveGroup(kind, id, dir) {
  const l = listOf(kind), i = l.findIndex((g) => g.id === id), j = i + dir;
  if (i < 0 || j < 0 || j >= l.length) return;
  [l[i], l[j]] = [l[j], l[i]]; saveGroups(); renderList();
}

// ---------- menu de contexto (botão direito ou "…")
const ctx = document.createElement("div"); ctx.id = "ctx"; ctx.hidden = true; document.body.append(ctx);
let ctxRuns = [];
function menuHtml(items) {
  return items.filter(Boolean).map((it) => {
    if (it.sep) return '<div class="ctx-sep"></div>';
    if (it.title) return `<div class="ctx-title">${esc(it.title)}</div>`;
    const k = ctxRuns.push(it.run || null) - 1;
    const btn = `<button class="ctx-item${it.danger ? " danger" : ""}${it.sub ? " has-sub" : ""}" data-k="${k}">` +
      `${icon(it.icon || "")}<span>${esc(it.label)}</span>${it.sub ? icon("chev-right") : it.hint ? `<small>${esc(it.hint)}</small>` : ""}</button>`;
    return it.sub ? `<div class="ctx-wrap">${btn}<div class="ctx-sub">${menuHtml(it.sub)}</div></div>` : btn;
  }).join("");
}
function openMenu(items, x, y) {
  ctxRuns = []; ctx.innerHTML = menuHtml(items); ctx.hidden = false;
  ctx.style.left = "0px"; ctx.style.top = "0px";
  const r = ctx.getBoundingClientRect();
  const left = Math.max(8, Math.min(x, innerWidth - r.width - 8));
  const top = Math.max(8, Math.min(y, innerHeight - r.height - 8));
  ctx.style.left = left + "px"; ctx.style.top = top + "px";
  ctx.classList.toggle("flip", left + r.width * 2 + 16 > innerWidth);
  ctx.querySelector(".ctx-item")?.focus({ preventScroll: true });
}
function closeMenu() { ctx.hidden = true; ctx.innerHTML = ""; sbList.querySelectorAll(".menu-on").forEach((e) => e.classList.remove("menu-on")); }
ctx.addEventListener("click", (e) => {
  const b = e.target.closest(".ctx-item"); if (!b) return;
  if (b.classList.contains("has-sub")) { b.parentElement.classList.toggle("open"); return; }
  const run = ctxRuns[+b.dataset.k]; closeMenu(); if (run) run();
});
ctx.addEventListener("contextmenu", (e) => e.preventDefault());
document.addEventListener("mousedown", (e) => { if (!ctx.hidden && !ctx.contains(e.target)) closeMenu(); });
document.addEventListener("keydown", (e) => {
  if (ctx.hidden) return;
  if (e.key === "Escape") { closeMenu(); e.stopPropagation(); return; }
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    const items = [...ctx.querySelectorAll(":scope > .ctx-item, :scope > .ctx-wrap > .ctx-item")];
    const i = items.indexOf(document.activeElement);
    items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length]?.focus(); e.preventDefault();
  }
}, true);
window.addEventListener("resize", closeMenu);
window.addEventListener("blur", closeMenu);
sbList.addEventListener("scroll", closeMenu);

function chatMenu(c) {
  if (c.ram) return [
    { title: "Só na RAM · some ao fechar a aba" },
    { label: "Mudar o nome", icon: "rename", run: () => renameChat(c) },
    { sep: true },
    { label: "Apagar agora", icon: "trash", danger: true, run: () => deleteChat(c) },
  ];
  const inProj = projOf(c), inSec = secOf(c);
  const projects = groups.projects.map((g) => ({ label: g.name, icon: inProj === g.id ? "check" : "folder", run: () => placeChat(c, "project", g.id) }));
  const sections = groups.sections.map((g) => ({ label: g.name, icon: inSec === g.id ? "check" : "group", run: () => placeChat(c, "section", g.id) }));
  return [
    { label: c.unread ? "Marcar como lida" : "Marcar como não lida", icon: c.unread ? "read" : "unread",
      run: () => { c.unread = !c.unread; saveChats(); renderList(); } },
    { label: c.pinned ? "Desafixar" : "Fixar", icon: c.pinned ? "pin-off" : "pin",
      run: () => { c.pinned = !c.pinned; if (c.pinned) c.archived = false; saveChats(); renderList(); } },
    { label: "Mudar o nome", icon: "rename", run: () => renameChat(c) },
    { sep: true },
    { label: "Adicionar ao projeto", icon: "folder", sub: [
      ...(projects.length ? projects : [{ title: "Nenhuma pasta ainda" }]),
      { sep: true },
      { label: "Nova pasta…", icon: "folder-plus", run: () => createGroup("project", c) },
      inProj && { label: "Tirar do projeto", icon: "x", run: () => placeChat(c, "none") },
    ] },
    { label: "Mover para seção", icon: "group", sub: [
      { label: "Bate-papos (sem seção)", icon: !inProj && !inSec ? "check" : "chat", run: () => placeChat(c, "none") },
      ...sections,
      { sep: true },
      { label: "Novo grupo…", icon: "group-plus", run: () => createGroup("section", c) },
    ] },
    { sep: true },
    c.archived
      ? { label: "Desarquivar", icon: "unarchive", run: () => { c.archived = false; saveChats(); renderList(); toast("Conversa desarquivada"); } }
      : { label: "Arquivar", icon: "archive", run: () => { c.archived = true; c.pinned = false; saveChats(); renderList(); toast("Conversa arquivada · veja em Arquivadas"); } },
    { label: "Apagar", icon: "trash", danger: true, run: () => deleteChat(c) },
  ];
}
function groupMenu(kind, id) {
  const g = findGroup(kind, id), l = listOf(kind), i = l.indexOf(g);
  const nome = kind === "project" ? "pasta" : "grupo";
  return [
    { title: g.name },
    { label: kind === "project" ? "Nova conversa nesta pasta" : "Nova conversa neste grupo", icon: "edit",
      run: () => { newChat(); place = kind === "project" ? { project: id } : { section: id }; toast(`A próxima conversa vai para "${g.name}"`); } },
    { label: `Renomear ${nome}`, icon: "rename", run: () => renameGroup(kind, id) },
    { label: g.open === false ? "Expandir" : "Recolher", icon: g.open === false ? "chev" : "up",
      run: () => { g.open = g.open === false; saveGroups(); renderList(); } },
    i > 0 && { label: "Mover para cima", icon: "up", run: () => moveGroup(kind, id, -1) },
    i < l.length - 1 && { label: "Mover para baixo", icon: "down", run: () => moveGroup(kind, id, 1) },
    { sep: true },
    { label: `Apagar ${nome} (manter conversas)`, icon: "trash", danger: true, run: () => deleteGroup(kind, id, false) },
    { label: `Apagar ${nome} e conversas`, icon: "trash", danger: true, run: () => deleteGroup(kind, id, true) },
  ];
}
const blankMenu = () => [
  { label: "Novo bate-papo", icon: "edit", run: newChat },
  { label: "Nova pasta de projeto", icon: "folder-plus", run: () => createGroup("project") },
  { label: "Novo grupo (seção)", icon: "group-plus", run: () => createGroup("section") },
];

function menuFor(target) {
  const it = target.closest(".chat-item");
  if (it) { const c = getChat(it.dataset.id); return c && { items: chatMenu(c), el: it }; }
  const row = target.closest(".grp-row");
  if (row) return { items: groupMenu(row.dataset.kind, row.dataset.gid), el: row };
  return { items: blankMenu(), el: null };
}
sbList.addEventListener("contextmenu", (e) => {
  if (e.target.closest("input")) return;
  e.preventDefault();
  const m = menuFor(e.target); if (!m) return;
  m.el?.classList.add("menu-on"); openMenu(m.items, e.clientX, e.clientY);
});
sbList.addEventListener("click", (e) => {
  const more = e.target.closest('[data-act="more"], .grp-more');
  if (more) {
    e.stopPropagation();
    const m = menuFor(more); const r = more.getBoundingClientRect();
    m.el?.classList.add("menu-on"); openMenu(m.items, r.left, r.bottom + 4); return;
  }
  const it = e.target.closest(".chat-item");
  if (it) { openChat(it.dataset.id); return; }
  const gOpen = e.target.closest(".grp-open");
  if (gOpen) {
    const row = gOpen.closest(".grp-row"), g = findGroup(row.dataset.kind, row.dataset.gid);
    if (g) { g.open = g.open === false; saveGroups(); renderList(); } return;
  }
  if (e.target.closest(".arch-toggle")) { ui.arch = !ui.arch; saveUi(); renderList(); }
});

// ---------- arrastar e soltar
sbList.addEventListener("dragstart", (e) => {
  const it = e.target.closest(".chat-item"); if (!it) return;
  dragId = it.dataset.id; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", dragId);
  closeMenu(); requestAnimationFrame(() => it.classList.add("dragging"));
});
sbList.addEventListener("dragend", () => { dragId = null; sbList.querySelectorAll(".dragging, .drop-on").forEach((x) => x.classList.remove("dragging", "drop-on")); });
sbList.addEventListener("dragover", (e) => {
  const z = dragId && e.target.closest("[data-drop]"); if (!z) return;
  e.preventDefault(); e.dataTransfer.dropEffect = "move";
  sbList.querySelectorAll(".drop-on").forEach((x) => x !== z && x.classList.remove("drop-on"));
  z.classList.add("drop-on");
});
sbList.addEventListener("dragleave", (e) => { const z = e.target.closest("[data-drop]"); if (z && !z.contains(e.relatedTarget)) z.classList.remove("drop-on"); });
sbList.addEventListener("drop", (e) => {
  const z = e.target.closest("[data-drop]"), c = dragId && getChat(dragId); if (!z || !c || c.ram) return;
  e.preventDefault();
  if (z.dataset.drop === "pin" && c.pinned) return;
  placeChat(c, z.dataset.drop, z.dataset.gid);
});

function newChat() {
  const before = targetId();
  current = null; editIndex = null; attachments = []; place = null; nextPc = null; renderAttachments();
  saveChats(); renderList(); renderThread(); $("#input").focus();
  if (targetId() !== before) onTargetChange();
}
$("#new-chat").onclick = newChat;
$("#new-chat-2").onclick = newChat;

// ------------------------------------------------------------------ conversa só na RAM (neste mesmo chat)
// A conversa mora só na memória desta aba (nunca no localStorage, que fica no disco); o servidor do chat só repassa o
// texto, sem gravar nem registrar, e o modelo apaga a vaga dele depois de cada resposta (app/so_ram.py).
// Nunca pela internet. Fechar ou recarregar a aba apaga.
const ramInfo = new Map();      // PC -> {d: o que vale com ele (GET /api/ram/estado), t: quando, busy: pedido em andamento}
let ramOpen = false, ramLim = false;   // detalhes abertos numa conversa que já tem mensagens · limites do navegador abertos
class RamBlock extends Error {}
// começa no PC da conversa aberta se ele for desta casa; um PC da internet não serve (o túnel é de outra empresa)
function ramPc() {
  const cur = targetId();
  const casa = (p) => !!p && (p.lan || /^(127\.|localhost\b|\[::1\])/i.test(p.host || ""));
  if (cur === "local" || casa(pcById(cur))) return cur;
  if (ENGINE?.local_available) return "local";
  return ENGINE?.pcs.find(casa)?.id || cur;
}
function newRamChat() {
  const before = targetId(), pc = ramPc();
  let c = chats.find((x) => x.ram && !x.messages.length && !gens.has(x.id));   // reaproveita uma vazia
  if (c) c.pc = pc;
  else { c = { id: uid(), title: "Conversa só na RAM", messages: [], ram: true, pinned: false, updated: Date.now(), pc }; chats.push(c); }
  current = c.id; editIndex = null; attachments = []; place = null; nextPc = null; ramOpen = false; renderAttachments();
  saveChats(); renderList(); renderThread(); $("#input").focus();
  if (targetId() !== before) onTargetChange();
  loadRam(pc, true);
  if (window.innerWidth <= 760) { ui.sb = false; applyLayout(); }
}
$("#new-ram").onclick = newRamChat;
$("#new-ram-2").onclick = newRamChat;

function loadRam(pc, force) {
  const have = ramInfo.get(pc);
  if (have?.busy) return have.busy;
  if (have?.d && !force && Date.now() - have.t < 120_000) return Promise.resolve(have.d);
  const busy = (async () => {
    let d;
    try {
      const r = await fetch(`/api/ram/estado?pc=${encodeURIComponent(pc)}`);
      d = r.status === 404 ? { erro: "Feche e abra o chat de novo (start_chat.bat) para ativar a conversa só na RAM." } : await r.json();
    } catch { d = { erro: "O chat não respondeu: a janela preta do start_chat.bat ainda está aberta?" }; }
    d = { ok: false, garantias: [], avisos: [], limites: [], ...d };
    ramInfo.set(pc, { d, t: Date.now() });
    renderRamBox();
    return d;
  })();
  ramInfo.set(pc, { ...have, busy });
  renderRamBox();
  return busy;
}
// o que já se sabe do PC (ou o teste em andamento); só pergunta ao servidor se ainda não perguntou
function ramReady(pc) { const i = ramInfo.get(pc); return i?.busy || (i?.d ? Promise.resolve(i.d) : loadRam(pc)); }

// caixa no topo da conversa: o que é garantido com o PC dela, os avisos e o que o navegador não deixa garantir
function renderRamBox() {
  const box = $("#ram-box"), c = getChat();
  if (!c?.ram) { box.hidden = true; box.innerHTML = ""; return; }
  const pc = chatPc(c), info = ramInfo.get(pc);
  if (!info || (!info.busy && Date.now() - info.t > 120_000)) { loadRam(pc); return; }   // loadRam redesenha
  const d = info.d, nome = pc === "local" ? "Este PC" : pcById(pc)?.name || "?";
  const spin = info.busy ? '<i class="spin"></i>' : "";
  const li = (ic, t) => `<li>${icon(ic)}<span>${esc(t)}</span></li>`;
  const err = d?.erro ? `<div class="rb-err">${icon("alert")}<span>${esc(d.erro)}</span>
    ${d.permanente ? "" : '<button type="button" class="btn sm" data-ram="retry">Tentar de novo</button>'}
    ${/internet|rede de casa/.test(d.erro) ? '<button type="button" class="btn sm" data-ram="pc">Escolher o PC</button>' : ""}</div>` : "";
  box.hidden = false;
  if (c.messages.length && !ramOpen) {        // conversa em andamento: uma linha só
    const av = d?.avisos?.length ? ` · ${d.avisos.length} aviso${d.avisos.length > 1 ? "s" : ""}` : "";
    box.className = "line";
    box.innerHTML = d?.erro ? err.replace("</div>", '<button type="button" class="btn sm" data-ram="open">Detalhes</button></div>')
      : `<div class="rb-line">${icon("lock")}<span>Só na RAM · ${esc(nome)} · some ao fechar a aba${av}</span>${spin}
        <button type="button" data-ram="open">detalhes</button></div>`;
    return;
  }
  box.className = c.messages.length ? "" : "vazia";
  if (!d) {
    box.innerHTML = `<div class="rb-head">${icon("lock")}<b>Conversa só na RAM</b>${spin}</div>
      <div class="rb-note">Conferindo o que dá para garantir com ${esc(nome)}…</div>`;
    return;
  }
  const lim = d.limites || [];
  box.innerHTML = `<div class="rb-head">${icon("lock")}<b>Conversa só na RAM</b><small>roda em ${esc(nome)}</small>${spin}
      ${c.messages.length ? '<button type="button" data-ram="close">ocultar</button>' : ""}</div>
    ${err}
    <ul class="rb-list">${(d.garantias || []).map((t) => li("check", t)).join("")}${(d.avisos || []).map((t) => li("alert", t)).join("")}</ul>
    ${lim.length ? `<button type="button" class="rb-lim" data-ram="lim">${icon(ramLim ? "chev" : "chev-right")}<span>O que o navegador não deixa garantir (${lim.length})</span></button>
      ${ramLim ? `<ul class="rb-list dim">${lim.map((t) => li("dot", t)).join("")}</ul>` : ""}` : ""}`;
}
$("#ram-box").addEventListener("click", (e) => {
  const b = e.target.closest("[data-ram]"); if (!b) return;
  const c = getChat(); if (!c?.ram) return;
  const a = b.dataset.ram;
  if (a === "retry") loadRam(chatPc(c), true);
  else if (a === "open" || a === "close") { ramOpen = a === "open"; renderRamBox(); }
  else if (a === "lim") { ramLim = !ramLim; renderRamBox(); }
  else if (a === "pc") {                       // abre a escolha do PC (botão do modo → aba Modelo)
    e.stopPropagation();
    pmTab = "modelo"; $("#preset-menu").hidden = false; renderPresetMenu(); loadModels();
  }
});
// Na conversa só na RAM: corretor do navegador desligado (o corretor avançado do Chrome/Edge manda o texto para a
// nuvem), sem tradução automática e com o pedido que extensões de escrita (Grammarly, LanguageTool) respeitam.
function ramMode(on) {
  app.classList.toggle("ram-on", on);
  const inp = $("#input");
  inp.spellcheck = !on;
  for (const k of ["data-gramm", "data-gramm_editor", "data-enable-grammarly", "data-lt-active"]) {
    if (on) inp.setAttribute(k, "false"); else inp.removeAttribute(k);
  }
  if (on) $("#main").setAttribute("translate", "no"); else $("#main").removeAttribute("translate");
  $("#main").classList.toggle("notranslate", on);
  $("#foot-txt").textContent = on ? "Só na RAM · nada desta conversa é salvo · fechar ou recarregar a aba apaga tudo"
    : "Local e privado · as conversas ficam salvas só neste navegador";
  setPlaceholder();
}
// fechar ou recarregar a aba apaga as conversas só na RAM: o navegador pergunta antes, se alguma tem mensagens
window.addEventListener("beforeunload", (e) => {
  if (chats.some((c) => c.ram && c.messages.length)) { e.preventDefault(); e.returnValue = ""; }
});

// ------------------------------------------------------------------ conversa
const thread = $("#thread"), scroller = $("#scroller");
let stick = true;
scroller.addEventListener("scroll", () => {
  stick = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 80;
});
const toBottom = (force) => { if (force || stick) scroller.scrollTop = scroller.scrollHeight; };

function statsText(m) {
  if (!S._stats || !m.stats) return "";
  const t = m.stats.timings || {}, out = [];
  if (t.predicted_per_second) out.push(`${t.predicted_per_second.toFixed(1)} tok/s`);
  if (t.predicted_n != null) out.push(`${t.predicted_n} tokens`);
  if (m.stats.elapsed != null) out.push(`${m.stats.elapsed.toFixed(1)} s`);
  return out.join(" · ");
}
function userHtml(m) {
  const atts = (m.files || []).map((f) => `<span class="att">${icon("file")}${esc(f)}</span>`).join("");
  return `${atts ? atts + "<br>" : ""}${esc(m.display ?? m.content)}`;
}
function msgHtml(m, i) {
  if (m.role === "user") {
    return `<div class="msg user" data-i="${i}"><div class="bubble">${userHtml(m)}</div>
      <div class="actions"><button data-a="copy" title="Copiar">${icon("copy")}</button>
      <button data-a="edit" title="Editar">${icon("edit")}</button></div></div>`;
  }
  const last = i === getChat().messages.length - 1;
  return `<div class="msg bot${m.error ? " error" : ""}" data-i="${i}"><div class="md">${m.error ? esc(m.content) : md(m.content)}</div>
    <div class="actions"><button data-a="copy" title="Copiar">${icon("copy")}</button>
    ${last ? `<button data-a="regen" title="Gerar de novo">${icon("regen")}</button>` : ""}
    <span class="stats">${esc(statsText(m))}</span></div></div>`;
}
function renderThread() {
  const c = getChat(), ram = !!c?.ram;
  $("#empty").hidden = !!(c && c.messages.length) || ram;
  $("#chat-title").textContent = c ? c.title : "";
  thread.innerHTML = c ? c.messages.map(msgHtml).join("") : "";
  $("#edit-bar").hidden = editIndex == null;
  ramMode(ram); renderRamBox();
  updateSend(); toBottom(true);
}
thread.addEventListener("click", async (e) => {
  const cp = e.target.closest("[data-copy]");
  if (cp) { await copyText(cp.closest(".code").querySelector("code").innerText); flash(cp); return; }
  const b = e.target.closest("[data-a]"); if (!b) return;
  const i = +b.closest(".msg").dataset.i, c = getChat(), m = c.messages[i];
  if (b.dataset.a === "copy") { await copyText(m.content); flash(b); }
  if (b.dataset.a === "regen" && !gens.has(c.id)) { c.messages.splice(i, 1); saveChats(); renderThread(); generate(c); }
  if (b.dataset.a === "edit" && !gens.has(c.id)) {
    editIndex = i; const inp = $("#input");
    inp.value = m.display ?? m.content; autosize(); inp.focus();
    $("#edit-bar").hidden = false; updateSend();
  }
});
$("#edit-cancel").onclick = () => { editIndex = null; $("#input").value = ""; autosize(); $("#edit-bar").hidden = true; updateSend(); };
async function copyText(t) {
  try { await navigator.clipboard.writeText(t); }
  catch { const a = document.createElement("textarea"); a.value = t; document.body.append(a); a.select(); document.execCommand("copy"); a.remove(); }
}
function flash(btn) {
  const old = btn.innerHTML; btn.innerHTML = icon("check") + (btn.querySelector("span") ? "<span>Copiado</span>" : "");
  setTimeout(() => (btn.innerHTML = old), 1200);
}

// ------------------------------------------------------------------ envio e streaming
const input = $("#input"), sendBtn = $("#send-btn");
function autosize() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 260) + "px"; updateSend(); }
function updateSend() {
  const generating = !!current && gens.has(current);
  sendBtn.classList.toggle("stop", generating);
  sendBtn.innerHTML = icon(generating ? "stop" : "arrow-up");
  sendBtn.title = generating ? "Parar (Esc)" : "Enviar";
  sendBtn.disabled = !generating && (localLoading() || (!input.value.trim() && !attachments.length));
}
// o modelo deste PC está carregando: só trava as conversas que usam "Este PC"
const localLoading = () => modelLoading && targetId() === "local";
input.addEventListener("input", autosize);
input.addEventListener("keydown", (e) => {
  if (e.key !== "Enter" || e.isComposing) return;
  const ctrlMode = S._enter === "ctrl";
  if ((ctrlMode && (e.ctrlKey || e.metaKey)) || (!ctrlMode && !e.shiftKey && !e.ctrlKey)) {
    e.preventDefault(); send();
  }
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && current && gens.has(current)) gens.get(current).abort(); });

// Envia sem o evento "submit" do formulário: no envio de um formulário o Edge guarda o texto digitado no banco de
// preenchimento automático dele (arquivo "Web Data" do perfil, no disco), mesmo com autocomplete="off".
// Sem submit, o texto não vai para lá (vale para todas as conversas; essencial na só na RAM).
$("#composer").addEventListener("submit", (e) => e.preventDefault());
sendBtn.addEventListener("click", send);
function send() {
  if (current && gens.has(current)) { gens.get(current).abort(); return; }
  if (localLoading()) { toast("Espere o modelo deste PC terminar de carregar"); return; }
  const text = input.value.trim();
  if (!text && !attachments.length) return;
  let c = getChat();
  if (!c) {
    c = { id: uid(), title: (text || attachments[0].name).replace(/\s+/g, " ").slice(0, 60), messages: [], pinned: false,
      updated: Date.now(), pc: targetId(), ...(place || {}) };
    chats.push(c); current = c.id; place = null; nextPc = null;
  } else if (c.ram && !c.messages.length) {
    c.title = (text || attachments[0].name).replace(/\s+/g, " ").slice(0, 60);   // fica só na memória, como a conversa
  }
  if (editIndex != null) { c.messages.splice(editIndex); editIndex = null; }
  const files = attachments.map((a) => a.name);
  const content = attachments.map((a) => `Arquivo anexado: ${a.name}\n\`\`\`\n${a.text}\n\`\`\``).join("\n\n") +
    (attachments.length && text ? "\n\n" : "") + text;
  c.messages.push({ role: "user", content, display: text, files });
  c.updated = Date.now();
  input.value = ""; attachments = []; renderAttachments(); autosize();
  saveChats(); renderList(); renderThread(); generate(c);
}

async function generate(c) {
  const msg = { role: "assistant", content: "" };
  c.messages.push(msg);
  const idx = c.messages.length - 1;
  const ctrl = new AbortController();
  const pc = chatPc(c);
  gens.set(c.id, ctrl); renderList();
  if (current === c.id) { renderThread(); }
  const node = () => (current === c.id ? thread.querySelector(`.msg[data-i="${idx}"]`) : null);
  const mdEl = () => node()?.querySelector(".md");
  if (mdEl()) mdEl().innerHTML = '<div class="typing"><i></i><i></i><i></i></div>';
  updateSend();

  let raf = 0;
  const paint = () => {
    raf = 0; const el = mdEl(); if (!el) return;
    el.innerHTML = md(msg.content); el.classList.add("cursor-host");
    const lastBlock = el.lastElementChild; if (lastBlock) lastBlock.classList.add("cursor");
    toBottom();
  };
  const history = c.messages.slice(0, idx).map(({ role, content }) => ({ role, content }));
  try {
    const st = c.ram ? await ramReady(pc) : null;      // só na RAM: com erro permanente (internet, log) nem envia
    if (st && !st.ok && st.permanente) throw new RamBlock(st.erro);
    const r = await fetch("/api/chat", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: history, settings: S, pc, ram: !!c.ram }), signal: ctrl.signal,
    });
    const reader = r.body.getReader(), dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let nl;
      while ((nl = buf.indexOf("\n")) >= 0) {
        const line = buf.slice(0, nl).trim(); buf = buf.slice(nl + 1);
        if (!line) continue;
        const ev = JSON.parse(line);
        if (ev.t === "delta") { msg.content += ev.c; if (!raf) raf = requestAnimationFrame(paint); }
        else if (ev.t === "done") msg.stats = { timings: ev.timings, elapsed: ev.elapsed };
        else if (ev.t === "error") { msg.error = true; msg.content = ev.msg; }
      }
    }
  } catch (err) {
    if (err instanceof RamBlock) { msg.error = true; msg.content = err.message; }
    else if (err.name !== "AbortError") { msg.error = true; msg.content = `Falha na conexão com o chat local: ${err.message}`; }
  }
  if (raf) cancelAnimationFrame(raf);
  if (!msg.content.trim() && !msg.error) { msg.error = true; msg.content = "Geração interrompida antes de qualquer texto."; }
  c.updated = Date.now();
  if (current !== c.id) c.unread = true;   // terminou enquanto você estava em outra conversa
  gens.delete(c.id);
  saveChats(); renderList();
  if (current === c.id) renderThread(); else updateSend();
  if (c.ram && !ramInfo.get(pc)?.d?.ok) loadRam(pc, true);   // ex.: o modelo terminou de carregar: atualiza a caixa
}

// ------------------------------------------------------------------ anexos
$("#attach-btn").onclick = () => $("#file-input").click();
$("#file-input").onchange = async (e) => {
  for (const f of e.target.files) {
    if (f.size > 400_000) { toast(`${f.name}: grande demais (máx. 400 KB)`); continue; }
    const text = await f.text();
    if (/\u0000/.test(text.slice(0, 2000))) { toast(`${f.name}: não parece ser um arquivo de texto`); continue; }
    attachments.push({ name: f.name, text });
  }
  e.target.value = ""; renderAttachments(); updateSend(); input.focus();
};
function renderAttachments() {
  $("#attachments").innerHTML = attachments.map((a, i) =>
    `<span class="chip">${icon("file")}${esc(a.name)}<button type="button" data-rm="${i}" title="Remover">${icon("x")}</button></span>`).join("");
}
$("#attachments").onclick = (e) => {
  const b = e.target.closest("[data-rm]"); if (!b) return;
  attachments.splice(+b.dataset.rm, 1); renderAttachments(); updateSend();
};
// colar/arrastar arquivo também funciona
document.addEventListener("dragover", (e) => e.preventDefault());
document.addEventListener("drop", (e) => {
  e.preventDefault(); if (!e.dataTransfer.files.length) return;
  const dt = new DataTransfer(); [...e.dataTransfer.files].forEach((f) => dt.items.add(f));
  $("#file-input").files = dt.files; $("#file-input").onchange({ target: $("#file-input") });
});

// ------------------------------------------------------------------ presets (botão na caixa de mensagem)
function activePreset() {
  for (const [name, vals] of Object.entries(CONF.presets)) {
    if (Object.entries(vals).every(([k, v]) => Number(S[k]) === Number(v))) return name;
  }
  return null;
}
let pmTab = localStorage.getItem("dolphin.pmtab.v1") || "modo";
function renderPresetUi() {
  const cur = activePreset();
  $("#preset-name").textContent = cur || "Personalizado";
  document.querySelectorAll(".presets button").forEach((b) => b.classList.toggle("on", b.dataset.p === cur));
  renderPresetMenu();
}
function renderPresetMenu() {
  const menu = $("#preset-menu"); if (!menu) return;
  const cur = activePreset();
  const tabs = `<div class="pm-tabs">${[["modo", "Modo"], ["modelo", "Modelo"]].map(([k, l]) =>
    `<button type="button" data-tab="${k}" class="${pmTab === k ? "on" : ""}">${l}</button>`).join("")}</div>`;
  let body;
  if (pmTab === "modo") {
    body = Object.keys(CONF.presets).map((n) =>
      `<button type="button" class="pm-item${n === cur ? " on" : ""}" data-p="${esc(n)}"><div><b>${esc(n)}</b><small>${esc(CONF.preset_info[n] || "")}</small></div>${icon("check")}</button>`
    ).join("") + `<div class="pm-sep"></div><button type="button" class="pm-item" data-p=""><div><b>Ajustar tudo…</b><small>Abrir o painel de configurações</small></div>${icon("check")}</button>`;
  } else if (!MODELS) {
    body = `<div class="pm-note">Carregando a lista de modelos…</div>`;
  } else {
    const vram = MODELS.vram_mib ? MODELS.vram_mib / 1024 : null;
    const st = modelStatusHtml();
    const here = targetId();
    const list = MODELS.models.map((m) => {
      const { name, quant } = prettyModel(m.name);
      const fit = vram == null ? "" : m.gb + 1.5 <= vram ? " · cabe na placa" : " · maior que a placa (lento)";
      const on = m.active && here === "local" && localOn();
      return `<button type="button" class="pm-item${on ? " on" : ""}" data-m="${esc(m.path)}"${modelLoading || !MODELS.managed ? " disabled" : ""}>
        <div><b>${esc(name)}</b><small>${esc([quant, `${m.gb.toLocaleString("pt-BR")} GB`].filter(Boolean).join(" · "))}${fit}${m.default ? " · padrão" : ""}${m.active && localOn() && here !== "local" ? " · ligado" : ""}</small></div>${icon("check")}</button>`;
    }).join("") || `<div class="pm-note">Nenhum .gguf na pasta models.</div>`;
    const e = ENGINE || { pcs: [] };
    const pcItems = e.pcs.map((p) => `<button type="button" class="pm-item${here === p.id ? " on" : ""}" data-pc="${esc(p.id)}"${engBusy ? " disabled" : ""}>
        <div><b>${esc(p.name)}</b><small>${esc([p.model || "modelo de lá", p.host].join(" · "))}${here === p.id ? " · nesta conversa" : ""}</small></div>${icon("check")}</button>`).join("");
    const addItem = `<button type="button" class="pm-item" data-p="" data-llm="add"><div><b>${e.pcs.length ? "Adicionar outro PC…" : "Usar outro PC…"}</b><small>O modelo roda em outro computador da rede</small></div>${icon("plus")}</button>`;
    const pcsHead = `<div class="pm-note">Esta conversa roda em:</div>`;
    const localHead = `<div class="pm-note">Este PC:</div>`;
    const stopItem = localOn() && !modelLoading
      ? `<button type="button" class="pm-item" data-stoplocal="1"><div><b>Parar o modelo deste PC</b><small>Fecha o modelo e limpa a VRAM e a RAM daqui</small></div>${icon("stop")}</button>` : "";
    body = `${st}<div class="pm-list">${pcsHead}${pcItems}${addItem}<div class="pm-sep"></div>${e.local_available === false ? `<div class="pm-note">Este PC não tem modelo instalado.</div>` : localHead + list + stopItem}</div>
      ${MODELS.managed ? "" : `<div class="pm-note">Para trocar, abra o chat pelo start_chat.bat.</div>`}
      <div class="pm-sep"></div><button type="button" class="pm-item" data-p="" data-llm="1"><div><b>Gerenciar modelos…</b><small>Outra pasta, abrir a pasta models</small></div>${icon("check")}</button>`;
  }
  menu.innerHTML = tabs + `<div class="pm-body">${body}</div>`;
}
$("#preset-btn").onclick = (e) => {
  e.stopPropagation(); const m = $("#preset-menu"); m.hidden = !m.hidden;
  if (!m.hidden) { renderPresetMenu(); if (pmTab === "modelo" && !modelLoading) loadModels(); }
};
document.addEventListener("click", (e) => {   // clique dentro do menu redesenha o conteúdo: o alvo pode já ter saído da página
  if (e.target.isConnected && !e.target.closest(".preset-wrap")) $("#preset-menu").hidden = true;
});
$("#preset-menu").onclick = (e) => {
  const t = e.target.closest("[data-tab]");
  if (t) { pmTab = t.dataset.tab; localStorage.setItem("dolphin.pmtab.v1", pmTab); renderPresetMenu(); if (pmTab === "modelo") loadModels(); return; }
  const m = e.target.closest("[data-m]");
  if (m) { if (!m.disabled && !m.classList.contains("on")) switchModel(m.dataset.m, false); return; }
  if (e.target.closest("[data-stoplocal]")) { $("#preset-menu").hidden = true; engineStopLocal(); return; }
  const pcb = e.target.closest("[data-pc]");
  if (pcb) { if (!pcb.disabled && targetId() !== pcb.dataset.pc) usePc(pcb.dataset.pc); return; }
  const b = e.target.closest("[data-p]"); if (!b) return;
  $("#preset-menu").hidden = true;
  if (!b.dataset.p) {
    ui.pn = true; applyLayout(); saveUi();
    if (b.dataset.llm === "add") { engForm = newForm(); engMsg = null; }
    if (b.dataset.llm) { openSecs.add("LLM"); renderPanel(); $('details[data-sec="LLM"]')?.scrollIntoView({ block: "start" }); }
    return;
  }
  applyPreset(b.dataset.p);
};
function applyPreset(name) {
  Object.assign(S, CONF.presets[name]); persist(); renderPanel(); toast(`Modo ${name}`);
}

// ------------------------------------------------------------------ painel de configurações
const SECTIONS = ["Modelo", "Amostragem", "Penalidades", "Formato", "Sistema"];
const SEC_NOTE = {
  Modelo: "o essencial", Amostragem: "como as palavras são escolhidas", Penalidades: "contra repetição",
  Formato: "parada, JSON, gramática", Sistema: "desempenho e interface",
};
const openSecs = new Set(JSON.parse(localStorage.getItem("dolphin.secs.v1") || '["Modo","Modelo"]'));
if (!localStorage.getItem("dolphin.llmsec.v1")) { openSecs.add("LLM"); localStorage.setItem("dolphin.llmsec.v1", "1"); }

function fmtNum(v, step) {
  const d = String(step).includes(".") ? String(step).split(".")[1].length : 0;
  return Number(v).toFixed(d);
}
function fieldHtml(f) {
  const v = S[f.key], mod = JSON.stringify(v) !== JSON.stringify(f.default);
  const q = f.help ? `<button type="button" class="help" aria-label="O que é isto?">${icon("help")}</button>` : "";
  const head = (extra = "") => `<div class="lab"><span>${esc(f.label)}${q}${mod ? '<i class="modified" title="Alterado"></i>' : ""}</span>${extra}</div>` +
    (f.info ? `<div class="info">${esc(f.info)}</div>` : "");
  switch (f.kind) {
    case "slider": {
      const p = ((v - f.min) / (f.max - f.min)) * 100;
      return `<div class="field" data-k="${f.key}">${head(`<input class="num" type="number" step="${f.step}" min="${f.min}" max="${f.max}" value="${fmtNum(v, f.step)}">`)}
        <input type="range" min="${f.min}" max="${f.max}" step="${f.step}" value="${v}" style="--p:${p}%"></div>`;
    }
    case "number":
      return `<div class="field" data-k="${f.key}">${head()}<input class="num wide" type="number" step="1" value="${esc(v)}"></div>`;
    case "check":
      return `<div class="field" data-k="${f.key}"><label class="switch"><input type="checkbox"${v ? " checked" : ""}><span class="tg"></span>
        <span class="txt"><span>${esc(f.label)}${q}</span>${f.info ? `<div class="info">${esc(f.info)}</div>` : ""}</span></label></div>`;
    case "select":
      return `<div class="field" data-k="${f.key}">${head()}<select>${f.choices.map(([l, val]) =>
        `<option value="${esc(JSON.stringify(val))}"${JSON.stringify(val) === JSON.stringify(v) ? " selected" : ""}>${esc(l)}</option>`).join("")}</select></div>`;
    case "order": {
      const on = (v || []).filter((x) => f.choices.includes(x));
      const off = f.choices.filter((x) => !on.includes(x));
      const row = (x, enabled, i) => `<div class="it${enabled ? "" : " off"}" data-s="${x}">
        <label><input type="checkbox"${enabled ? " checked" : ""}>${enabled ? `${i + 1}. ` : ""}${x}</label>
        ${enabled ? `<button type="button" data-mv="-1" title="Subir">${icon("up")}</button><button type="button" data-mv="1" title="Descer">${icon("down")}</button>` : ""}</div>`;
      return `<div class="field" data-k="${f.key}">${head()}<div class="order">${on.map((x, i) => row(x, true, i)).join("")}${off.map((x) => row(x, false)).join("")}</div></div>`;
    }
    default:
      return `<div class="field" data-k="${f.key}">${head()}<textarea rows="${f.rows || 2}" class="${f.mono ? "mono" : ""}" spellcheck="false">${esc(v)}</textarea></div>`;
  }
}
function renderPanel() {
  const body = $("#panel-body"), scroll = body.scrollTop;
  const sec = (name, note, inner) => `<details class="sec" data-sec="${name}"${openSecs.has(name) ? " open" : ""}>
    <summary><span>${name}<small>${note}</small></span>${icon("chev")}</summary><div class="sec-body">${inner}</div></details>`;
  let h = sec("LLM", "modelo e onde ele roda", `<div id="models-box"><div class="note">carregando…</div></div>`);
  h += sec("Modo", "receitas prontas", `<div class="presets">${Object.keys(CONF.presets).map((n) =>
    `<button type="button" data-p="${esc(n)}"><b>${esc(n)}</b><small>${esc(CONF.preset_info[n] || "")}</small></button>`).join("")}</div>`);
  for (const s of SECTIONS) {
    h += sec(s, SEC_NOTE[s], CONF.spec.filter((f) => f.section === s).map(fieldHtml).join(""));
  }
  h += sec("Servidor", "informações", `<table class="kv" id="srv"><tr><td>carregando…</td><td></td></tr></table>
    <div class="note">Contexto, camadas na GPU, threads e flash attention são opções de inicialização: mude em
    <code>config.json</code> (<code>ctx_size</code>, <code>n_gpu_layers</code>, <code>threads</code>, <code>flash_attn</code>,
    <code>extra_server_args</code>) e reabra o <code>start_chat.bat</code>.</div>`);
  h += sec("Backup", "importar e exportar", `<div class="note">Guarde ou compartilhe suas configurações e conversas em arquivos JSON.</div>
    <div class="btn-row"><button type="button" class="btn" id="exp-set">Exportar configurações</button>
    <button type="button" class="btn" id="imp-set">Importar configurações</button></div>
    <div class="btn-row"><button type="button" class="btn" id="exp-chats">Exportar conversas</button>
    <button type="button" class="btn" id="imp-chats">Importar conversas</button>
    <button type="button" class="btn" id="del-chats">Apagar todas</button></div>
    <input type="file" id="imp-file" accept=".json,application/json" hidden>`);
  body.innerHTML = h; body.scrollTop = scroll;
  if (openSecs.has("Servidor")) loadServer();
  renderModels();
  renderPresetUi();
}
const panel = $("#panel-body");

// ---------- explicação do "?" (balão flutuante, não é cortado pela rolagem do painel)
const tip = document.createElement("div"); tip.id = "tip"; tip.hidden = true; tip.setAttribute("role", "tooltip");
document.body.append(tip);
let tipFor = null;
function showTip(btn) {
  const f = btn.dataset.help ? { label: btn.dataset.title || "", help: btn.dataset.help }
    : specOf(btn.closest(".field")?.dataset.k || "");
  if (!f?.help) return;
  tipFor = btn;
  tip.innerHTML = `${f.label ? `<b>${esc(f.label)}</b>` : ""}<p>${esc(f.help)}</p>`; tip.hidden = false;
  const r = btn.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
  const left = Math.max(10, Math.min(r.left + r.width / 2 - w / 2, innerWidth - w - 10));
  const below = r.bottom + 8 + h < innerHeight;
  tip.style.left = left + "px"; tip.style.top = (below ? r.bottom + 8 : r.top - h - 8) + "px";
}
function hideTip() { tip.hidden = true; tipFor = null; }
panel.addEventListener("mouseover", (e) => { const b = e.target.closest(".help"); if (b && b !== tipFor) showTip(b); });
panel.addEventListener("mouseout", (e) => { const b = e.target.closest(".help"); if (b && !b.contains(e.relatedTarget)) hideTip(); });
panel.addEventListener("focusin", (e) => { const b = e.target.closest(".help"); if (b) showTip(b); });
panel.addEventListener("focusout", (e) => { if (e.target.closest(".help")) hideTip(); });
panel.addEventListener("click", (e) => {           // toque no celular abre; tocar fora fecha. Não liga/desliga o interruptor
  const b = e.target.closest(".help"); if (!b) return;
  e.preventDefault(); e.stopPropagation(); showTip(b);
}, true);
document.addEventListener("pointerdown", (e) => { if (!tip.hidden && !e.target.closest(".help")) hideTip(); });
panel.addEventListener("scroll", hideTip, true);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !tip.hidden) hideTip(); });
panel.addEventListener("toggle", (e) => {
  const d = e.target.closest?.("details.sec"); if (!d) return;
  d.open ? openSecs.add(d.dataset.sec) : openSecs.delete(d.dataset.sec);
  localStorage.setItem("dolphin.secs.v1", JSON.stringify([...openSecs]));
  if (d.open && d.dataset.sec === "Servidor") loadServer();
}, true);
const specOf = (k) => CONF.spec.find((f) => f.key === k);
function setVal(k, v, rerender) {
  S[k] = v; persist();
  if (k.startsWith("_")) applyUiSettings();
  if (k === "_stats" && getChat()) renderThread();
  const field = panel.querySelector(`.field[data-k="${k}"] .lab span`);
  if (field && !field.querySelector(".modified") && JSON.stringify(v) !== JSON.stringify(specOf(k).default)) {
    field.insertAdjacentHTML("beforeend", '<i class="modified" title="Alterado"></i>');
  }
  if (rerender) renderPanel(); else renderPresetUi();
}
panel.addEventListener("input", (e) => {
  const fEl = e.target.closest(".field[data-k]"); if (!fEl) return;
  const f = specOf(fEl.dataset.k), t = e.target; if (!f) return;
  if (f.kind === "slider") {
    let v = Number(t.value); if (Number.isNaN(v)) return;
    if (t.type === "range") { fEl.querySelector(".num").value = fmtNum(v, f.step); }
    else { v = Math.min(f.max, Math.max(f.min, v)); fEl.querySelector("input[type=range]").value = v; }
    const rg = fEl.querySelector("input[type=range]");
    rg.style.setProperty("--p", ((v - f.min) / (f.max - f.min)) * 100 + "%");
    setVal(f.key, v);
  } else if (f.kind === "number") setVal(f.key, t.value === "" ? f.default : Number(t.value));
  else if (f.kind === "text") setVal(f.key, t.value);
});
panel.addEventListener("change", (e) => {
  const fEl = e.target.closest(".field[data-k]");
  if (!fEl) return;
  const f = specOf(fEl.dataset.k), t = e.target; if (!f) return;
  if (f.kind === "check") setVal(f.key, t.checked);
  else if (f.kind === "select") setVal(f.key, JSON.parse(t.value));
  else if (f.kind === "order") {
    const it = t.closest(".it"), name = it.dataset.s;
    let list = [...(S.samplers || [])];
    list = t.checked ? [...list, name] : list.filter((x) => x !== name);
    if (!list.length) { toast("Deixe pelo menos um sampler ligado."); t.checked = true; return; }
    setVal(f.key, list, true);
  } else if (f.kind === "slider" && t.classList.contains("num")) {
    t.value = fmtNum(S[f.key], f.step);
  }
});
panel.addEventListener("click", (e) => {
  const pb = e.target.closest(".presets [data-p]"); if (pb) { applyPreset(pb.dataset.p); return; }
  const mv = e.target.closest("[data-mv]");
  if (mv) {
    const name = mv.closest(".it").dataset.s, list = [...S.samplers], i = list.indexOf(name), j = i + Number(mv.dataset.mv);
    if (j < 0 || j >= list.length) return;
    [list[i], list[j]] = [list[j], list[i]]; setVal("samplers", list, true); return;
  }
  const id = e.target.closest("button")?.id;
  if (id === "exp-set") download("dolphin-configuracoes.json", S);
  if (id === "exp-chats") download("dolphin-conversas.json", { chats: diskChats(), groups });   // as só na RAM ficam fora
  if (id === "imp-set" || id === "imp-chats") { importKind = id; $("#imp-file").click(); }
  if (id === "del-chats" && confirm("Apagar TODAS as conversas deste navegador?")) {
    gens.forEach((ctrl) => ctrl.abort());
    chats = []; current = null; saveChats(); renderList(); renderThread(); toast("Conversas apagadas");
  }
});
let importKind = null;
panel.addEventListener("change", async (e) => {
  if (e.target.id !== "imp-file" || !e.target.files[0]) return;
  try {
    const data = JSON.parse(await e.target.files[0].text());
    if (importKind === "imp-set") {
      if (typeof data !== "object" || Array.isArray(data)) throw new Error();
      let n = 0; for (const k of Object.keys(CONF.defaults)) if (k in data) { S[k] = data[k]; n++; }
      persist(); applyUiSettings(); renderPanel(); toast(`${n} configurações importadas`);
    } else {
      const list = Array.isArray(data) ? data : data?.chats;
      if (!Array.isArray(list)) throw new Error();
      for (const kind of ["projects", "sections"]) {
        const have = new Set(groups[kind].map((g) => g.id));
        for (const g of data?.groups?.[kind] || []) if (g?.id && g.name && !have.has(g.id)) groups[kind].push(g);
      }
      saveGroups();
      const ids = new Set(chats.map((c) => c.id)); let n = 0;
      for (const c of list) if (c && c.id && Array.isArray(c.messages) && !ids.has(c.id)) { delete c.ram; chats.push(c); n++; }
      saveChats(); renderList(); toast(`${n} conversas importadas`);
    }
  } catch { toast("Arquivo JSON inválido"); }
  e.target.value = "";
});
function download(name, obj) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(obj, null, 2)], { type: "application/json" }));
  a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
$("#reset-btn").onclick = () => {
  if (!confirm("Restaurar todas as configurações para o padrão?")) return;
  S = structuredClone(CONF.defaults); persist(); applyUiSettings(); renderPanel(); toast("Padrões restaurados");
};
async function loadServer() {
  const t = $("#srv"); if (!t) return;
  try {
    const r = await fetch(`/api/server?pc=${encodeURIComponent(targetId())}`); const d = await r.json();
    t.innerHTML = d.error ? `<tr><td colspan="2">${esc(d.error)}</td></tr>`
      : Object.entries(d).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join("");
  } catch { t.innerHTML = '<tr><td colspan="2">Servidor indisponível.</td></tr>'; }
}

let saveT;
function persist() {
  clearTimeout(saveT);
  saveT = setTimeout(async () => {
    try {
      await fetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(S) });
      const h = $("#saved-hint"); h.classList.add("show"); setTimeout(() => h.classList.remove("show"), 1200);
    } catch { /* offline: tenta de novo na próxima mudança */ }
  }, 500);
}

// ------------------------------------------------------------------ status do servidor
async function pollStatus() {
  const el = $("#status"), want = targetId();
  try {
    const d = await (await fetch(`/api/status?pc=${encodeURIComponent(want)}`)).json();
    if (want !== targetId() || (modelLoading && want === "local")) return;   // trocou de conversa no meio
    el.className = d.state === "auth" || d.state === "cert" ? "off" : d.state;
    const n = d.name;
    el.querySelector("span").textContent = d.remote
      ? { on: `online · ${n}`, load: `${n} carregando…`, off: `${n} offline`, auth: `${n}: chave recusada`,
          cert: `${n}: certificado diferente do salvo` }[d.state]
      : { on: "online · este PC", load: "carregando o modelo…",
          off: ENGINE?.local_available && !localOn() ? "modelo deste PC desligado" : "offline" }[d.state];
    el.title = d.remote ? `Esta conversa usa o modelo do PC "${n}" (${d.base})` : "Esta conversa usa o modelo deste PC";
    const p = d.remote && pcById(d.pc);
    if (p && d.model && p.model !== d.model) { p.model = d.model; setModelNames(); }
  } catch {
    el.className = "off"; el.querySelector("span").textContent = "chat desligado";
  }
}

// ------------------------------------------------------------------ trocar o modelo (LLM)
let MODELS = null, modelLoading = false, modelTimer = null;
const LS_MSAVE = "dolphin.modelsave.v1";
function prettyModel(file) {
  let n = String(file || "").replace(/\.gguf$/i, "");
  if (/^[a-z0-9.]+_[A-Za-z]/.test(n) && n.includes("-")) n = n.replace(/^[a-z0-9.]+_/, "");   // tira o prefixo da organização
  const m = n.match(/[-._](I?Q\d[\w]*|F16|BF16|F32|MXFP4)$/i);
  const quant = m ? m[1].toUpperCase() : "";
  if (m) n = n.slice(0, m.index);
  return { name: n.replace(/[-_]+/g, " ").trim() || file, quant };
}
let localFile = "";
function setModelNames(file) {
  if (file) localFile = file;
  const pc = targetPc();
  if (pc) {
    const { name, quant } = prettyModel(pc.model || "modelo");
    $("#model-name").textContent = name.split(" ").slice(0, 4).join(" ");
    $("#model-name").title = `${pc.model || "?"} · no PC "${pc.name}" (${pc.host})`;
    $("#empty-model").textContent = `${name} · roda no PC "${pc.name}"`;
    $("#preset-model").textContent = [name.split(" ")[0], quant, "· " + pc.name].filter(Boolean).join(" ");
    $("#preset-model").title = `Esta conversa usa ${pc.model || "o modelo"} do PC "${pc.name}" (${pc.host})`;
    return;
  }
  const { name, quant } = prettyModel(localFile);
  $("#model-name").textContent = name.split(" ").slice(0, 4).join(" ");
  $("#model-name").title = localFile;
  $("#empty-model").textContent = `${name} · roda 100% no seu PC`;
  $("#preset-model").textContent = [name.split(" ")[0], quant].filter(Boolean).join(" ");
  $("#preset-model").title = `Modelo em uso: ${name}${quant ? " " + quant : ""}`;
}
const qHelp = (title, text) => `<button type="button" class="help" data-title="${esc(title)}" data-help="${esc(text)}" aria-label="O que é isto?">${icon("help")}</button>`;
async function loadModels() {
  try { MODELS = await (await fetch("/api/models")).json(); } catch { MODELS = null; }
  if (MODELS) { setEngine(MODELS.engine); setModelNames(MODELS.current); }
  renderModels(); if (!$("#preset-menu").hidden) renderPresetMenu();
  if (MODELS?.status?.state === "loading" && !modelLoading) watchModel();
}
function modelStatusHtml() {
  const st = MODELS?.status || {};
  if (modelLoading && st.state === "stopping") {
    return `<div class="mdl-status"><div class="steps"><div class="now"><i class="spin"></i><span>Parando ${esc(prettyModel(st.model || "o modelo").name)} e limpando a VRAM e a RAM… ${st.elapsed ?? 0} s</span></div></div></div>`;
  }
  if (modelLoading) {
    const nm = esc(prettyModel(st.model).name);
    const freed = st.freed_mib ? ` · ${(st.freed_mib / 1024).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} GB de VRAM liberados` : "";
    const steps = [
      ["free", "Limpando a VRAM e a RAM do modelo anterior"],
      ["load", `Carregando ${nm}${freed}`],
      ["context", `Lendo a conversa atual${st.ctxMsgs ? ` (${st.ctxMsgs} mensagens)` : ""}`],
    ];
    const at = steps.findIndex(([k]) => k === (st.phase || "load"));
    return `<div class="mdl-status"><div class="steps">${steps.map(([k, l], i) =>
      `<div class="${i < at ? "done" : i === at ? "now" : "todo"}">${i < at ? icon("check") : i === at ? '<i class="spin"></i>' : "<i></i>"}<span>${l}${i === at ? `… ${st.elapsed ?? 0} s` : ""}</span></div>`).join("")}
      ${st.msg ? `<small>${esc(st.msg)}</small>` : ""}</div></div>`;
  }
  if (st.state === "error") return `<div class="mdl-status err"><span><b>Não deu para trocar o modelo.</b><br><small>${esc(st.msg)}</small></span></div>`;
  return "";
}
// ------------------------------------------------------------------ onde o modelo roda: este PC ou um dos PCs salvos
// Cada conversa guarda o PC dela (c.pc). Conversas em PCs diferentes respondem ao mesmo tempo.
let ENGINE = null;                        // {default, pcs: [{id, name, url, host, has_key, key_hint, kind, model, tls, pinned, fingerprint, lan}], local_*}
let engForm = null;                       // formulário aberto: {id|null, name, url, key, free} (sobrevive aos redesenhos)
let engBusy = false, engMsg = null;       // engMsg = {ok, text}
const pcById = (id) => ENGINE?.pcs.find((p) => p.id === id) || null;
const validPc = (id) => (id && (id === "local" || pcById(id)) ? id : null);
const defaultPc = () => validPc(ENGINE?.default) || "local";
function chatPc(c) { return validPc(c?.pc) || defaultPc(); }
function targetId() { const c = getChat(); return c ? chatPc(c) : validPc(nextPc) || defaultPc(); }
const targetPc = () => pcById(targetId());
const isRemote = () => targetId() !== "local";
const localOn = () => !!ENGINE?.local_running;
const hostOf = (u) => { try { return new URL(/^\w+:\/\//.test(u) ? u : "http://" + u).host; } catch { return u; } };
const newForm = () => ({ id: null, name: "", url: "", key: "", free: false });
function setEngine(e) { if (e) ENGINE = e; }
const post = (path, body) => fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });

// a conversa aberta mudou de PC (ou você abriu uma conversa de outro PC): atualiza tudo o que depende disso
function onTargetChange() {
  setModelNames(); updateSend(); pollStatus(); pollSystem(true); refreshModelUi();
  if (openSecs.has("Servidor")) loadServer();
  renderRamBox();                         // conversa só na RAM: o que vale com o PC novo
}
// escolhe onde ESTA conversa roda (e onde as próximas começam)
async function usePc(id, opts = {}) {
  const c = getChat();
  if (c) { c.pc = id; saveChats(); renderList(); } else nextPc = id;
  if (ENGINE) ENGINE.default = id;
  post("/api/engine/default", { pc: id }).catch(() => {});
  onTargetChange();
  if (id === "local") {
    if (ENGINE?.local_available && !localOn() && !modelLoading) { await engineLocal(); return; }
    if (!opts.quiet) toast("Esta conversa usa o modelo deste PC");
    return;
  }
  const p = pcById(id); let extra = "";
  const msgs = (c?.messages || []).filter((m) => !m.error && (m.content || "").trim()).map(({ role, content }) => ({ role, content }));
  if (msgs.length && p?.kind === "llama" && !c?.ram) {   // outro chat (--server-only): já deixa a conversa lida lá (nunca a só na RAM)
    try {
      const w = await (await post("/api/warmup", { messages: msgs, settings: S, pc: id })).json();
      if (w.tokens) extra = ` · leu a conversa (${w.tokens} tokens)`;
    } catch { /* vai junto na próxima mensagem */ }
  }
  if (!opts.quiet) toast(`Esta conversa usa o PC "${p?.name || "?"}"${extra}`);
}

function pcCard(p) {
  const on = targetId() === p.id;
  const kind = p.kind === "llama" ? "outro chat (llama-server)" : p.kind === "openai" ? "servidor da API" : "não testado ainda";
  // https com o certificado fixado = conversa criptografada até aquele PC; http na rede = texto aberto no cabo/Wi-Fi
  const cifra = p.tls ? `<span class="lk" title="${esc(p.pinned ? `Criptografada (https). Certificado fixado: ${p.fingerprint}…` : "Criptografada (https)")}">${icon("lock")} criptografada</span>`
    : p.lan ? '<span class="lk aberta" title="A conversa com este PC passa sem criptografia pela rede. Clique no cadeado ao lado para tentar ligar o https.">sem criptografia</span>' : "";
  const tlsBtn = p.lan ? `<button type="button" data-tlspc="${esc(p.id)}" title="${p.tls ? "Conferir o certificado deste PC (https)" : "Criptografar a conversa com este PC (https)"}"${engBusy ? " disabled" : ""}>${icon("lock")}</button>` : "";
  return `<div class="mdl pc${on ? " on" : ""}" title="${esc(p.url)}">
    <span class="mdl-ic">${icon(on ? "check" : "chat")}</span>
    <div class="mdl-txt"><b>${esc(p.name)}</b><small>${esc([p.model, p.host].filter(Boolean).join(" · "))} · ${esc(kind)}${cifra ? " · " + cifra : ""}</small></div>
    ${on ? '<span class="tag">nesta conversa</span>' : `<button type="button" class="btn sm" data-usepc="${esc(p.id)}"${engBusy ? " disabled" : ""}>Usar</button>`}
    <span class="pc-acts">${tlsBtn}<button type="button" data-editpc="${esc(p.id)}" title="Mudar nome, endereço ou chave">${icon("rename")}</button>
    <button type="button" data-delpc="${esc(p.id)}" title="Remover este PC">${icon("trash")}</button></span></div>`;
}
function localCard() {
  const on = targetId() === "local";
  const st = !ENGINE.local_available ? "sem modelo instalado" : modelLoading ? "carregando…"
    : localOn() ? `${prettyModel(ENGINE.local_model).name} · ligado` : "desligado (não ocupa a placa)";
  const btn = on ? (ENGINE.local_available && !localOn() && !modelLoading
      ? `<button type="button" class="btn sm" data-usepc="local" title="Carrega o modelo padrão deste PC"${engBusy ? " disabled" : ""}>Ligar</button>`
      : '<span class="tag">nesta conversa</span>')
    : ENGINE.local_available ? `<button type="button" class="btn sm" data-usepc="local"${engBusy || modelLoading ? " disabled" : ""}>Usar</button>` : "";
  const off = localOn() && !modelLoading ? `<button type="button" class="btn sm" data-stoplocal="1" title="Fecha o modelo deste PC e limpa a VRAM e a RAM daqui">Parar</button>` : "";
  return `<div class="mdl pc${on ? " on" : ""}"><span class="mdl-ic">${icon(on ? "check" : "file")}</span>
    <div class="mdl-txt"><b>Este PC</b><small>${esc(st)}</small></div>${btn}${off}</div>`;
}
function engineHtml() {
  if (!ENGINE) return "";
  const msg = engMsg ? `<div class="eng-msg ${engMsg.ok ? "ok" : "err"}">${esc(engMsg.text)}</div>` : "";
  const head = `<div class="lab"><span>Onde esta conversa roda${qHelp("Onde o modelo roda", "Cada conversa escolhe o seu computador.\nEste PC: o modelo roda na placa de vídeo deste computador.\nOs outros PCs: o chat abre aqui, mas quem responde é o modelo daquele computador da sua rede (ou da internet).\nDá para ter conversas em PCs diferentes respondendo ao mesmo tempo: abra uma conversa, escolha o PC dela e mande a mensagem; depois abra outra e escolha outro PC.")}</span></div>`;
  return `<div class="field eng">${head}<div class="mdl-list">${localCard()}${ENGINE.pcs.map(pcCard).join("")}</div>
    <div class="btn-row"><button type="button" class="btn" id="eng-add"${engBusy ? " disabled" : ""}>${icon("plus")}<span>Adicionar PC</span></button></div>
    ${ENGINE.pcs.length ? `<div class="note eng-note">Conversas novas começam em <b>${esc(defaultPc() === "local" ? "Este PC" : pcById(defaultPc()).name)}</b> (o último escolhido). O PC de cada conversa aparece ao lado do nome dela, na lista.</div>` : ""}
    ${targetPc()?.kind === "openai" ? `<div class="note">No servidor da API valem: temperatura, top-k, top-p, min-p, penalidades, seed, paradas, JSON e tamanho da resposta; os outros ajustes são ignorados lá. Para trocar o modelo de lá, use o painel daquele PC.</div>` : ""}
    ${msg}</div>`;
}
function formHtml() {
  const d = engForm, editing = d.id && pcById(d.id);
  const keyPh = editing?.has_key ? `chave salva (${editing.key_hint}) · vazio = manter` : "cole a chave da aba 🌐 Acesso do painel daquele PC";
  const msg = engMsg ? `<div class="eng-msg ${engMsg.ok ? "ok" : "err"}">${esc(engMsg.text)}</div>` : "";
  return `<div class="field eng"><div class="lab"><span>${editing ? `Editar "${esc(editing.name)}"` : "Adicionar um PC"}</span></div></div>
    <div class="field"><div class="lab"><span>Nome${qHelp("Nome do PC", "Um nome para você reconhecer este computador, por exemplo \"PC da 3090\", \"Escritório\" ou \"Notebook\".\nAparece no topo, na lista de conversas e no botão do modo.")}</span></div>
      <input type="text" id="eng-name" class="wide" maxlength="40" placeholder="Ex.: PC da 3090" spellcheck="false" value="${esc(d.name)}"></div>
    <div class="field"><div class="lab"><span>Endereço${qHelp("Endereço do PC", "O endereço do PC que roda o modelo.\nSe for o servidor (start.bat): abra o painel dele, aba 🌐 Acesso, e copie a \"Base URL (rede local)\", algo como http://192.168.0.50:8790/v1.\nFora de casa, use o endereço da internet (https://….ngrok-free.dev/v1).\nSe for outro chat aberto com start_chat.bat --server-only: http://IP-DELE:8080")}</span></div>
      <input type="text" id="eng-url" class="wide" placeholder="http://192.168.0.50:8790/v1" spellcheck="false" value="${esc(d.url)}"></div>
    <div class="field"><div class="lab"><span>Chave da API${qHelp("Chave da API", "A senha que o servidor pede. Está na aba 🌐 Acesso do painel daquele PC (clique nela para copiar), ou na linha API_KEY= do worker.env de lá.\nFica salva só neste PC, na pasta local_data, e não aparece de novo aqui.\nOutro chat aberto com --server-only não usa chave: deixe em branco.")}</span></div>
      <input type="password" id="eng-key" class="wide" placeholder="${esc(keyPh)}" autocomplete="off" spellcheck="false" value="${esc(d.key)}"></div>
    ${localOn() ? `<div class="field"><label class="switch"><input type="checkbox" id="eng-free"${d.free ? " checked" : ""}><span class="tg"></span>
      <span class="txt"><span>Desligar o modelo deste PC${qHelp("Desligar o modelo deste PC", "Ligado: ao salvar, o modelo que está carregado aqui é desligado e a placa de vídeo deste PC fica livre.\nAs conversas que usam \"Este PC\" voltam a carregar o modelo quando você escolher Este PC de novo.")}</span><div class="info">libera a VRAM e a RAM daqui</div></span></label></div>` : ""}
    <div class="btn-row"><button type="button" class="btn" id="eng-test"${engBusy ? " disabled" : ""}>Testar</button>
      <button type="button" class="btn primary" id="eng-save"${engBusy ? " disabled" : ""}>${editing ? "Salvar" : "Salvar e usar nesta conversa"}</button>
      <button type="button" class="btn" id="eng-cancel"${engBusy ? " disabled" : ""}>Cancelar</button></div>${msg}`;
}
async function engineCall(path, body) {
  engBusy = true; engMsg = null; refreshModelUi();
  try {
    const r = await post(path, body);
    const d = await r.json().catch(() => ({}));
    return r.ok && d.ok !== false ? d : { error: d.error || `erro ${r.status}` };
  } catch { return { error: "O chat não respondeu." }; }
  finally { engBusy = false; }
}
async function engineTest() {
  const d = await engineCall("/api/engine/test", { url: engForm.url, key: engForm.key, id: engForm.id });
  const cifra = d.fingerprint ? ` Conversa criptografada (https), certificado ${d.fingerprint.split(":").slice(0, 8).join(":")}…: confira com a aba Acesso do painel de lá.` : "";
  engMsg = d.error ? { ok: false, text: d.error } : { ok: true, text: `Funcionou: ${d.model} respondeu em ${d.ms} ms (${d.kind === "llama" ? "llama-server" : "servidor da API"}).${cifra}` };
  refreshModelUi();
}
async function engineSave() {
  const editing = !!engForm.id;
  const d = await engineCall("/api/engine/pc", { id: engForm.id, name: engForm.name, url: engForm.url, key: engForm.key, free_local: !!engForm.free });
  if (d.error) { engMsg = { ok: false, text: d.error }; refreshModelUi(); return; }
  engForm = null; engMsg = null; setEngine(d.engine);
  if (d.freeing_local) setTimeout(() => loadModels(), 2500);
  if (editing) { renderList(); onTargetChange(); toast(`PC "${d.pc.name}" salvo`); return; }
  await usePc(d.pc.id, { quiet: true });
  toast(`Esta conversa usa o PC "${d.pc.name}": ${d.info?.model || "?"}${d.pc.tls ? " · criptografada" : ""}${d.freeing_local ? " · liberando a placa deste PC" : ""}`);
}
// cadeado do card: liga o https com o certificado daquele PC fixado (ou aceita um certificado novo, depois de conferir)
async function engineTls(id, confiar) {
  const p = pcById(id); if (!p) return;
  engBusy = true; engMsg = null; refreshModelUi();
  let r = null, d = {};
  try { r = await post("/api/engine/pc/tls", { id, ...(confiar ? { confiar } : {}) }); d = await r.json().catch(() => ({})); }
  catch { d = { error: "O chat não respondeu." }; }
  finally { engBusy = false; }
  if (r?.status === 409 && d.confirmar) {
    refreshModelUi();
    const ok = confirm(`O PC "${p.name}" apresentou um certificado DIFERENTE do que foi salvo.\n\nSalvo:  ${d.antes}…\nAgora: ${d.fingerprint}…\n\nSó aceite se o certificado foi recriado lá (worker reinstalado ou pasta local_data/tls apagada). Antes, abra o painel daquele PC, aba Acesso, e confira se a impressão digital começa com ${d.fingerprint}.\n\nAceitar o certificado novo?`);
    if (ok) return engineTls(id, d.fingerprint_full);
    return;
  }
  if (d.error) { toast(d.error); refreshModelUi(); return; }
  setEngine(d.engine); refreshModelUi(); pollStatus();
  toast(`PC "${p.name}": conversa criptografada (https) · certificado ${d.fingerprint}…`);
}
async function engineDelete(id) {
  const p = pcById(id); if (!p) return;
  const n = chats.filter((c) => c.pc === id).length;
  if (!confirm(`Remover o PC "${p.name}"?${n ? `\n\n${n} conversa(s) usam esse PC e vão passar para o padrão.` : ""}`)) return;
  const d = await engineCall("/api/engine/pc/delete", { id });
  if (d.error) { toast(d.error); refreshModelUi(); return; }
  setEngine(d.engine);
  if (nextPc === id) nextPc = null;
  renderList(); onTargetChange(); toast(`PC "${p.name}" removido`);
}
async function engineStopLocal() {
  const local = chats.filter((c) => gens.has(c.id) && chatPc(c) === "local");
  if (local.length && !confirm("Uma conversa está respondendo com o modelo deste PC. Desligar mesmo assim?")) return;
  local.forEach((c) => gens.get(c.id)?.abort());
  const d = await engineCall("/api/engine/local/stop", {});
  if (d.error) { toast(d.error); refreshModelUi(); return; }
  if (!d.stopping) { await loadModels(); toast("O modelo deste PC já estava parado"); return; }
  // acompanha a parada: fecha o llama-server e espera a VRAM e a RAM voltarem
  modelLoading = true; updateSend();
  if (MODELS) MODELS.status = { state: "stopping", elapsed: 0 };
  refreshModelUi();
  const el = $("#status");
  if (targetId() === "local") { el.className = "load"; el.querySelector("span").textContent = "parando o modelo deste PC…"; }
  clearInterval(modelTimer);
  let done = false;
  const tick = async () => {
    if (done) return;
    let st; try { st = await (await fetch("/api/model/status")).json(); } catch { return; }
    if (MODELS) MODELS.status = st;
    if (st.state === "stopping") { refreshModelUi(); return; }
    done = true; clearInterval(modelTimer);
    modelLoading = false; updateSend();
    if (st.state === "stopped" && targetId() === "local") { el.className = "off"; el.querySelector("span").textContent = "modelo deste PC desligado"; }
    await loadModels(); pollStatus(); pollSystem(); refreshModelUi();
    const gbs = (mib) => (mib / 1024).toLocaleString("pt-BR", { maximumFractionDigits: 1 });
    const freed = [st.freed_mib ? `${gbs(st.freed_mib)} GB de VRAM` : "", st.freed_ram_mib > 256 ? `${gbs(st.freed_ram_mib)} GB de RAM` : ""].filter(Boolean);
    toast(st.state === "stopped" ? `Modelo parado${freed.length ? " · liberou " + freed.join(" e ") : " · VRAM e RAM limpas"}` : (st.msg || "Não deu para parar o modelo"));
  };
  tick(); modelTimer = setInterval(tick, 700);
}
async function engineLocal(path) {
  chats.forEach((c) => { if (chatPc(c) === "local" && path) gens.get(c.id)?.abort(); });
  const d = await engineCall("/api/engine", { mode: "local", ...(path ? { path } : {}) });
  if (d.error) { engMsg = { ok: false, text: d.error }; toast(d.error); await loadModels(); pollStatus(); return; }
  setEngine(d.engine);
  if (d.loading) watchModel(); else { await loadModels(); pollStatus(); toast("Esta conversa usa o modelo deste PC"); }
}

function renderModels() {
  const box = $("#models-box"); if (!box) return;
  if (!MODELS) { box.innerHTML = `<div class="note">Não foi possível ler a lista de modelos.</div>`; return; }
  if (engForm) { box.innerHTML = formHtml(); paintIcons(box); return; }
  if (ENGINE && !ENGINE.local_available) { box.innerHTML = engineHtml() + modelStatusHtml(); paintIcons(box); return; }
  const vram = MODELS.vram_mib ? MODELS.vram_mib / 1024 : null;
  const card = (m) => {
    const { name, quant } = prettyModel(m.name);
    const fit = vram == null ? "" : m.gb + 1.5 <= vram ? " · cabe na placa de vídeo" : " · maior que a placa: parte roda na RAM (mais lento)";
    const act = m.active && (localOn() || !MODELS.managed);
    const tags = (act ? '<span class="tag">ligado</span>' : "") + (m.default && !act ? '<span class="tag dim">padrão</span>' : "");
    return `<div class="mdl${act ? " on" : ""}" title="${esc(m.path)}">
      <span class="mdl-ic">${icon(act ? "check" : "file")}</span>
      <div class="mdl-txt"><b>${esc(name)}</b><small>${esc([quant, `${m.gb.toLocaleString("pt-BR")} GB`].filter(Boolean).join(" · "))}${fit}${m.external ? " · fora da pasta models" : ""}</small></div>
      ${tags}${act ? (MODELS.managed && !modelLoading ? `<button type="button" class="btn sm" data-stoplocal="1" title="Fecha este modelo e limpa a VRAM e a RAM deste PC">Parar</button>` : "")
        : !MODELS.managed ? "" : `<button type="button" class="btn sm" data-use="${esc(m.path)}"${modelLoading ? " disabled" : ""}>Usar</button>`}
    </div>`;
  };
  const status = modelStatusHtml();
  const save = localStorage.getItem(LS_MSAVE) !== "0";
  box.innerHTML = `${engineHtml()}${status}
    <div class="field"><div class="lab"><span>Modelos deste PC${qHelp("Modelos", "Cada arquivo .gguf é um \"cérebro\" diferente para o chat. Clique em Usar para trocar.\nO que está \"em uso\" é o que responde agora. Modelos maiores costumam ser mais inteligentes, mas são mais lentos e precisam de mais memória da placa de vídeo.")}</span></div>
      <div class="mdl-list">${MODELS.models.map(card).join("") || `<div class="note">Nenhum arquivo .gguf na pasta models.</div>`}</div></div>
    ${MODELS.managed ? `
    <div class="field"><label class="switch"><input type="checkbox" id="mdl-save"${save ? " checked" : ""}><span class="tg"></span>
      <span class="txt"><span>Abrir sempre com o modelo escolhido${qHelp("Abrir sempre com o modelo escolhido", "Ligado: o modelo que você escolher aqui fica salvo e é o que abre da próxima vez que usar o start_chat.bat.\nDesligado: a troca vale só até fechar o chat.")}</span></span></label></div>
    <div class="field"><div class="lab"><span>Usar um arquivo de outra pasta${qHelp("Arquivo de outra pasta", "Se o modelo está em outro lugar do PC, cole aqui o caminho completo do arquivo .gguf.\nDica: no Explorador, segure Shift, clique com o botão direito no arquivo e escolha \"Copiar como caminho\".")}</span></div>
      <div class="mdl-path"><input type="text" id="mdl-path" placeholder="C:\\pasta\\modelo.gguf" spellcheck="false"><button type="button" class="btn sm" id="mdl-path-go"${modelLoading ? " disabled" : ""}>Carregar</button></div></div>
    ` : `<div class="note">Para trocar de modelo, abra o chat pelo <code>start_chat.bat</code>.</div>`}
    <div class="btn-row"><button type="button" class="btn" id="mdl-folder">Abrir a pasta models</button><button type="button" class="btn" id="mdl-refresh">Atualizar lista</button></div>
    <div class="note">Dica: também dá para trocar pelo botão do modo, ao lado de enviar, na aba <b>Modelo</b>. A conversa aberta é lida pelo novo modelo.</div>
    <div class="note">Para adicionar outro modelo: baixe um arquivo <b>.gguf</b> (no Hugging Face, procure o nome do modelo + "GGUF"), coloque na pasta <b>models</b> e clique em <b>Atualizar lista</b>.${vram ? ` Sua placa tem ${Math.round(vram)} GB: arquivos até uns ${Math.max(1, Math.round(vram - 2))} GB rodam rápido.` : ""}</div>`;
  paintIcons(box);
}
async function switchModel(path, ask = true) {
  const m = MODELS?.models.find((x) => x.path === path);
  const label = m ? prettyModel(m.name).name : path;
  if (isRemote()) {   // a conversa estava em outro PC: passa para este PC já com o modelo escolhido
    const p = targetPc();
    if (m?.active && localOn()) { usePc("local"); return; }     // já está ligado aqui: só muda a conversa
    if (ask && !confirm(`Esta conversa usa o PC "${p?.name}". Passar para este PC e carregar "${label}" aqui?`)) return;
    const c = getChat(); if (c) { c.pc = "local"; saveChats(); renderList(); } else nextPc = "local";
    if (ENGINE) ENGINE.default = "local";
    post("/api/engine/default", { pc: "local" }).catch(() => {});
    onTargetChange();
    await engineLocal(path); return;
  }
  const running = chats.filter((c) => gens.has(c.id) && chatPc(c) === "local");
  if (ask && !confirm(`Trocar o modelo deste PC para "${label}"?\n\nO modelo atual será desligado e o novo leva de alguns segundos a alguns minutos para carregar.${running.length ? " Respostas em andamento neste PC serão interrompidas." : ""} Conversas em outros PCs não são afetadas.`)) return;
  running.forEach((c) => gens.get(c.id)?.abort());
  const save = localStorage.getItem(LS_MSAVE) !== "0";
  let r;
  try { r = await fetch("/api/model", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path, save }) }); }
  catch { toast("O chat não respondeu"); return; }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) { toast(d.error || "Não deu para trocar o modelo"); return; }
  watchModel();
}
function refreshModelUi() { renderModels(); if (!$("#preset-menu").hidden) renderPresetMenu(); }
function watchModel() {
  modelLoading = true; updateSend(); clearInterval(modelTimer);
  const el = $("#status");
  if (targetId() === "local") { el.className = "load"; el.querySelector("span").textContent = "carregando o modelo deste PC…"; }
  let finishing = false;
  const tick = async () => {
    if (finishing) return;
    let st; try { st = await (await fetch("/api/model/status")).json(); } catch { return; }
    if (MODELS) MODELS.status = st;
    if (st.state === "loading") { refreshModelUi(); return; }
    finishing = true; clearInterval(modelTimer);
    let extra = "";
    if (st.state === "ok" && targetId() === "local") {
      const c = getChat();   // a conversa só na RAM não é lida antes: ficaria no cache do modelo
      const msgs = (c && !c.ram ? c.messages : []).filter((m) => !m.error && (m.content || "").trim()).map(({ role, content }) => ({ role, content }));
      if (msgs.length) {
        const t0 = Date.now();
        if (MODELS) MODELS.status = { ...st, state: "loading", phase: "context", ctxMsgs: msgs.length, elapsed: 0 };
        const timer = setInterval(() => { if (MODELS?.status) MODELS.status.elapsed = Math.round((Date.now() - t0) / 1000); refreshModelUi(); }, 1000);
        refreshModelUi();
        try {
          const r = await post("/api/warmup", { messages: msgs, settings: S, pc: "local" });
          const d = await r.json();
          extra = r.ok ? ` · leu a conversa (${d.tokens} tokens em ${String(d.seconds).replace(".", ",")} s)` : ` · ${d.error}`;
        } catch { extra = " · não deu para ler a conversa agora (ela vai junto na próxima mensagem)"; }
        clearInterval(timer);
        if (MODELS) MODELS.status = st;
      }
    }
    modelLoading = false; updateSend();
    await loadModels(); pollStatus(); refreshModelUi();
    const freed = st.freed_mib ? ` · liberou ${(st.freed_mib / 1024).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} GB` : "";
    toast(st.state === "ok" ? `Pronto: ${prettyModel(st.current).name}${freed}${extra}` : "Não deu para trocar o modelo");
  };
  tick(); modelTimer = setInterval(tick, 1000);
}
panel.addEventListener("click", (e) => {
  const use = e.target.closest("[data-use]"); if (use) { switchModel(use.dataset.use); return; }
  const up = e.target.closest("[data-usepc]");
  if (up) { if (!up.disabled) usePc(up.dataset.usepc); return; }
  const ed = e.target.closest("[data-editpc]");
  if (ed) { const p = pcById(ed.dataset.editpc); if (p) { engForm = { id: p.id, name: p.name, url: p.url, key: "", free: false }; engMsg = null; refreshModelUi(); } return; }
  const dl = e.target.closest("[data-delpc]");
  if (dl) { engineDelete(dl.dataset.delpc); return; }
  const tp = e.target.closest("[data-tlspc]");
  if (tp) { if (!tp.disabled) engineTls(tp.dataset.tlspc); return; }
  const id = e.target.closest("button")?.id;
  if (id === "eng-add") { engForm = newForm(); engMsg = null; refreshModelUi(); $("#eng-name")?.focus(); return; }
  if (id === "eng-cancel") { engForm = null; engMsg = null; refreshModelUi(); return; }
  if (id === "eng-test") { engineTest(); return; }
  if (id === "eng-save") { engineSave(); return; }
  if (e.target.closest("[data-stoplocal]")) { engineStopLocal(); return; }
  if (id === "mdl-refresh") loadModels().then(() => toast("Lista atualizada"));
  if (id === "mdl-folder") fetch("/api/models/open-folder", { method: "POST" });
  if (id === "mdl-path-go") { const v = $("#mdl-path").value.trim(); if (v) switchModel(v); else toast("Cole o caminho do arquivo .gguf"); }
});
panel.addEventListener("change", (e) => {
  if (e.target.id === "mdl-save") localStorage.setItem(LS_MSAVE, e.target.checked ? "1" : "0");
  if (e.target.id === "eng-free" && engForm) engForm.free = e.target.checked;
});
panel.addEventListener("input", (e) => {
  if (!engForm) return;
  if (e.target.id === "eng-name") engForm.name = e.target.value;
  if (e.target.id === "eng-url") engForm.url = e.target.value.trim();
  if (e.target.id === "eng-key") engForm.key = e.target.value.trim();
});
panel.addEventListener("keydown", (e) => {
  if (e.target.id === "mdl-path" && e.key === "Enter") { e.preventDefault(); $("#mdl-path-go").click(); }
  if (/^eng-(name|url|key)$/.test(e.target.id) && e.key === "Enter") { e.preventDefault(); engineSave(); }
});

// ------------------------------------------------------------------ uso do PC (barra do topo)
let sysTimer = null, sysRate = 0;
function startSysbar() {
  const bar = $("#sysbar");
  const rate = S._sysbar ? (parseInt(S._sysrate, 10) || 2) * 1000 : 0;
  if (rate === sysRate) return;
  sysRate = rate; clearInterval(sysTimer); sysTimer = null;
  if (!rate) { bar.hidden = true; return; }
  pollSystem(); sysTimer = setInterval(pollSystem, rate);
}
const gb = (mib) => (mib / 1024).toLocaleString("pt-BR", { maximumFractionDigits: mib >= 10240 ? 0 : 1 });
function metric(label, pct, value, temp, tip, hotAt = 90) {
  const p = Math.max(0, Math.min(100, pct ?? 0));
  const hot = (pct ?? 0) >= hotAt || (temp ?? 0) >= 80;
  const t = temp == null ? "" : `<small class="${temp >= 80 ? "hot" : ""}">${Math.round(temp)}°C</small>`;
  return `<div class="m${hot ? " hot" : ""}" title="${esc(tip)}"><span class="k">${label}</span>` +
    `<span class="bar"><i style="width:${p}%"></i></span><b>${value}</b>${t}</div>`;
}
let sysSeq = 0;
async function pollSystem(clear) {
  if (document.hidden || !S._sysbar) return;
  const bar = $("#sysbar"), want = targetId(), seq = ++sysSeq;
  const pcName = want === "local" ? "Este PC" : pcById(want)?.name || "?";
  const who = `<div class="m who" title="Números do computador onde esta conversa roda"><span class="k">${esc(pcName)}</span></div>`;
  if (clear) { bar.innerHTML = who + '<div class="m wait"><span class="k">lendo…</span></div>'; bar.hidden = false; }
  let d;
  try { d = await (await fetch(`/api/system?pc=${encodeURIComponent(want)}`)).json(); } catch { bar.hidden = true; return; }
  if (seq !== sysSeq || want !== targetId()) return;            // a conversa mudou de PC enquanto lia
  if (!S._sysbar) return;
  if (d.unavailable) {
    bar.innerHTML = who + `<div class="m wait" title="${esc(d.unavailable)}"><span class="k">sem dados</span><small>${esc(d.unavailable)}</small></div>`;
    bar.hidden = false; return;
  }
  const out = [who];
  for (const g of d.gpus || []) {
    const vp = g.mem_total ? (100 * g.mem_used) / g.mem_total : 0;
    out.push(metric("GPU", g.util, `${Math.round(g.util ?? 0)}%`, g.temp,
      `${g.name}: uso ${g.util ?? "?"}% · ${g.temp ?? "?"}°C · ${g.power != null ? Math.round(g.power) + " W" : "? W"}`));
    out.push(metric("VRAM", vp, `${gb(g.mem_used)}/${gb(g.mem_total)} GB`, null,
      `Memória de vídeo (${g.name}): ${Math.round(g.mem_used)} de ${Math.round(g.mem_total)} MiB (${Math.round(vp)}%)`, 95));
  }
  const c = d.cpu || {};
  if (c.util != null) {
    out.push(metric("CPU", c.util, `${Math.round(c.util)}%`, c.temp,
      `${c.name}: uso ${c.util}%` + (c.temp == null
        ? " · temperatura indisponível (abra o LibreHardwareMonitor com o servidor web ligado na porta 8085)"
        : ` · ${c.temp}°C`)));
  }
  const r = d.ram || {};
  if (r.total) {
    const rp = (100 * r.used) / r.total;
    out.push(metric("RAM", rp, `${gb(r.used)}/${gb(r.total)} GB`, null,
      `Memória RAM: ${gb(r.used)} de ${gb(r.total)} GB (${Math.round(rp)}%)`, 95));
  }
  bar.innerHTML = out.join("");
  bar.hidden = out.length < 2;
}
document.addEventListener("visibilitychange", () => { if (!document.hidden && sysRate) pollSystem(); });

// ------------------------------------------------------------------ início
async function init() {
  paintIcons(); applyLayout();
  CONF = await (await fetch("/api/config")).json();
  S = Object.assign(structuredClone(CONF.defaults), CONF.settings);
  setEngine(CONF.engine);
  applyUiSettings(); renderPanel(); renderList(); renderThread(); autosize();
  pollStatus(); setInterval(() => { if (!localLoading()) pollStatus(); }, 10000);
  setModelNames(CONF.model); loadModels();
  input.focus();
}
init().catch((e) => { document.body.insertAdjacentHTML("beforeend", `<pre style="color:#ececec;padding:20px">Erro ao iniciar: ${esc(e.message)}</pre>`); });
})();
