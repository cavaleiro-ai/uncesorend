'use strict';
/**
 * Cliente da API compatível com a OpenAI (o worker do PC da 3090).
 * Sem dependência do VS Code: testável com `node test/live.js`.
 */

class ApiError extends Error {
  constructor(message, status, code) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function headers(apiKey) {
  return {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${apiKey}`,
    'ngrok-skip-browser-warning': '1', // o ngrok grátis não mostra a página de aviso
  };
}

async function readError(res) {
  const text = await res.text().catch(() => '');
  let msg = text.slice(0, 400);
  let code;
  try {
    const j = JSON.parse(text);
    const e = j.error || {};
    msg = (typeof e === 'string' ? e : e.message) || j.detail || msg;
    code = typeof e === 'object' ? e.code : undefined;
  } catch { /* texto puro */ }
  return new ApiError(explain(res.status, msg, text), res.status, code);
}

function explain(status, msg, raw) {
  if (status === 401) return 'Chave da API recusada (401). Use "Dolphin: Configurar chave da API".';
  if (status === 404 && /ERR_NGROK_3200|offline/i.test(raw)) return 'O túnel do ngrok está desligado ou o PC da 3090 está desligado.';
  if (status === 502 || status === 504) return `O servidor não respondeu (${status}). O worker pode estar parado: abra o painel no PC da 3090.`;
  if (status === 429) return 'Servidor ocupado (429): as vagas estão em uso. Tente de novo em alguns segundos.';
  return `Erro ${status}: ${msg}`;
}

class Client {
  constructor({ baseUrl, apiKey, model, temperature, maxTokens }) {
    this.baseUrl = String(baseUrl || '').replace(/\/+$/, '');
    this.apiKey = apiKey;
    this.model = model || 'dolphin';
    this.temperature = temperature;
    this.maxTokens = maxTokens;
  }

  async models(signal) {
    const res = await fetch(`${this.baseUrl}/models`, { headers: headers(this.apiKey), signal });
    if (!res.ok) throw await readError(res);
    const j = await res.json();
    return (j.data || []).map((m) => m.id);
  }

  /**
   * Chat em streaming. onDelta(texto) recebe o texto aos pedaços.
   * Retorna { content, toolCalls: [{id, name, arguments}], finishReason, usage }.
   */
  async stream(messages, { tools, signal, onDelta, maxTokens } = {}) {
    const body = {
      model: this.model,
      messages,
      stream: true,
      stream_options: { include_usage: true },
      max_tokens: maxTokens || this.maxTokens,
    };
    if (this.temperature !== undefined && this.temperature !== null) body.temperature = this.temperature;
    if (tools && tools.length) body.tools = tools;

    let res;
    for (let attempt = 0; ; attempt++) {
      res = await fetch(`${this.baseUrl}/chat/completions`, {
        method: 'POST', headers: headers(this.apiKey), body: JSON.stringify(body), signal,
      });
      if (res.status === 429 && attempt < 3) {
        const wait = Math.min(15, Number(res.headers.get('retry-after')) || 3);
        await res.text().catch(() => '');
        await sleep(wait * 1000, signal);
        continue;
      }
      break;
    }
    if (!res.ok) throw await readError(res);

    let content = '';
    let finishReason = null;
    let usage = null;
    const calls = new Map();
    const decoder = new TextDecoder();
    const reader = res.body.getReader();
    let buf = '';

    const handle = (line) => {
      if (!line.startsWith('data:')) return false; // ": ping" e linhas vazias
      const data = line.slice(5).trim();
      if (data === '[DONE]') return true;
      let j;
      try { j = JSON.parse(data); } catch { return false; }
      if (j.error) throw new ApiError(j.error.message || 'erro no streaming', 500, j.error.code);
      if (j.usage) usage = j.usage;
      for (const ch of j.choices || []) {
        const d = ch.delta || {};
        if (d.content) {
          content += d.content;
          if (onDelta) onDelta(d.content);
        }
        for (const tc of d.tool_calls || []) {
          const i = tc.index ?? 0;
          const cur = calls.get(i) || { id: '', name: '', arguments: '' };
          if (tc.id) cur.id = tc.id;
          if (tc.function?.name) cur.name += tc.function.name;
          if (tc.function?.arguments) cur.arguments += tc.function.arguments;
          calls.set(i, cur);
        }
        if (ch.finish_reason) finishReason = ch.finish_reason;
      }
      return false;
    };

    let done = false;
    while (!done) {
      const { value, done: end } = await reader.read();
      if (end) break;
      buf += decoder.decode(value, { stream: true });
      let nl;
      while ((nl = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, nl).replace(/\r$/, '');
        buf = buf.slice(nl + 1);
        if (handle(line)) { done = true; break; }
      }
    }
    if (buf.trim()) handle(buf.trim());
    try { reader.cancel(); } catch { /* já fechado */ }

    const toolCalls = [...calls.values()].filter((c) => c.name);
    toolCalls.forEach((c, i) => { if (!c.id) c.id = `call_${Date.now()}_${i}`; });
    return { content, toolCalls, finishReason, usage };
  }
}

function sleep(ms, signal) {
  return new Promise((resolve, reject) => {
    const t = setTimeout(resolve, ms);
    signal?.addEventListener('abort', () => { clearTimeout(t); reject(new Error('cancelado')); }, { once: true });
  });
}

module.exports = { Client, ApiError };
