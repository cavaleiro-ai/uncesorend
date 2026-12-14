'use strict';
/**
 * Laço de conversa: manda o histórico, recebe o texto em streaming e, no modo agente, executa as ferramentas
 * pedidas pelo modelo e continua até ele responder sem ferramenta. Sem dependência do VS Code.
 */

const CHARS_PER_TOKEN = 3.2; // estimativa conservadora para código e português

// Modelos menores às vezes anunciam a ação ("Vou corrigir...") e param sem chamar a ferramenta.
const ANNOUNCE = /\b(vou|irei|vamos|deixe-me|deixa eu|agora (vou|irei)|let me|i will|i'll)\s+\S+/i;
const NUDGE = 'Continue: execute agora a ação que você anunciou, chamando a ferramenta (não descreva, faça). ' +
  'Se já terminou, responda com o resumo final.';

function announcedWithoutActing(text) {
  const tail = String(text || '').trim().split('\n').slice(-3).join(' ');
  return ANNOUNCE.test(tail) && !/\?\s*$/.test(tail);
}

function estimateTokens(messages) {
  let chars = 0;
  for (const m of messages) {
    chars += 12 + String(m.content || '').length;
    for (const tc of m.tool_calls || []) chars += 40 + String(tc.function?.arguments || '').length;
  }
  return Math.ceil(chars / CHARS_PER_TOKEN);
}

/** Só os campos que a API entende (o histórico guarda marcas internas como `hidden`). */
function clean(m) {
  const o = { role: m.role, content: m.content ?? '' };
  if (m.tool_calls) o.tool_calls = m.tool_calls;
  if (m.tool_call_id) o.tool_call_id = m.tool_call_id;
  return o;
}

/**
 * Cabe no contexto? Mantém o system e as mensagens mais recentes; corta resultados de ferramenta antigos
 * e, se ainda não couber, descarta as mensagens mais antigas (sem deixar um "tool" órfão no começo).
 */
function fitMessages(system, history, budgetTokens) {
  const msgs = history.map(clean);
  const total = () => estimateTokens([system, ...msgs]);
  // 1) encurta resultados de ferramenta antigos (os 4 últimos ficam inteiros)
  for (let i = 0; i < msgs.length - 4 && total() > budgetTokens; i++) {
    if (msgs[i].role === 'tool' && String(msgs[i].content).length > 600) {
      msgs[i].content = String(msgs[i].content).slice(0, 500) + '\n…(resultado antigo encurtado)';
    }
  }
  // 2) descarta do começo
  while (msgs.length > 1 && total() > budgetTokens) {
    msgs.shift();
    while (msgs.length > 1 && (msgs[0].role === 'tool' || msgs[0].role === 'assistant')) msgs.shift();
  }
  // 3) última mensagem ainda grande demais: corta o texto dela
  if (total() > budgetTokens && msgs.length) {
    const last = msgs[msgs.length - 1];
    const over = (total() - budgetTokens) * CHARS_PER_TOKEN;
    const s = String(last.content || '');
    last.content = s.slice(0, Math.max(1000, s.length - over - 200)) + '\n…(texto cortado: não coube no contexto)';
  }
  return [system, ...msgs];
}

function parseArgs(raw) {
  if (!raw) return {};
  if (typeof raw === 'object') return raw;
  try { return JSON.parse(raw); } catch { return { _raw: String(raw) }; }
}

/**
 * Roda uma vez a partir do histórico atual (a mensagem do usuário já deve estar em `history`).
 * Muta `history` acrescentando as mensagens do assistente e das ferramentas.
 * events: onStart(step), onDelta(text), onAssistant(content, r), onNudge()
 * executeTool({id, name, args}) -> Promise<string>  (ausente = modo chat, sem ferramentas)
 */
async function runTurn({ client, system, history, tools, executeTool, events = {}, signal, maxSteps = 15,
  contextTokens = 16384, maxTokens = 4096 }) {
  const budget = Math.max(2048, contextTokens - maxTokens - 600);
  let nudged = 0;
  for (let step = 0; step < maxSteps; step++) {
    if (signal?.aborted) throw new Error('cancelado');
    events.onStart?.(step);
    const messages = fitMessages(system, history, budget);
    const r = await client.stream(messages, { tools, signal, onDelta: events.onDelta, maxTokens });
    const assistant = { role: 'assistant', content: r.content || '' };
    if (r.toolCalls.length) {
      assistant.tool_calls = r.toolCalls.map((c) => ({ id: c.id, type: 'function', function: { name: c.name, arguments: c.arguments || '{}' } }));
    }
    history.push(assistant);
    events.onAssistant?.(assistant.content, r);
    if (!r.toolCalls.length && executeTool && nudged < 2 && announcedWithoutActing(assistant.content)) {
      nudged++;
      history.push({ role: 'user', content: NUDGE, hidden: true });
      events.onNudge?.();
      continue;
    }
    if (!r.toolCalls.length || !executeTool) return { steps: step + 1, finishReason: r.finishReason, usage: r.usage };
    for (const c of r.toolCalls) {
      let result;
      try {
        result = await executeTool({ id: c.id, name: c.name, args: parseArgs(c.arguments) });
      } catch (e) {
        result = `ERRO: ${e.message || e}`;
      }
      history.push({ role: 'tool', tool_call_id: c.id, content: String(result) });
    }
  }
  return { steps: maxSteps, finishReason: 'max_steps' };
}

module.exports = { runTurn, fitMessages, estimateTokens, parseArgs, announcedWithoutActing };
