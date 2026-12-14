'use strict';
/**
 * Teste real contra o servidor (sem VS Code): chat em streaming e modo agente com ferramentas simuladas.
 *   node test/live.js [baseUrl]
 * A chave é lida do worker.env (DOLPHIN_ENV ou o firebase-worker/worker.env deste projeto); nunca é impressa.
 */
const fs = require('fs');
const path = require('path');
const { Client } = require('../lib/api');
const { runTurn, fitMessages, estimateTokens } = require('../lib/agent');
const { TOOLS, chatSystem, agentSystem } = require('../lib/prompts');

const envFile = process.env.DOLPHIN_ENV || path.join(__dirname, '..', '..', 'firebase-worker', 'worker.env');
const key = (fs.readFileSync(envFile, 'utf8').match(/^API_KEY=(.*)$/m) || [])[1]?.trim();
const baseUrl = process.argv[2] || 'http://127.0.0.1:8790/v1';
const client = new Client({ baseUrl, apiKey: key, model: 'dolphin', temperature: 0.3, maxTokens: 1024 });

function assert(cond, msg) { if (!cond) { console.error('FALHOU:', msg); process.exitCode = 1; } else console.log('ok -', msg); }

(async () => {
  // 0) unidade: corte de contexto
  const big = [{ role: 'user', content: 'x'.repeat(200000) }];
  const fitted = fitMessages({ role: 'system', content: 's' }, big, 4000);
  assert(estimateTokens(fitted) <= 4400, 'fitMessages corta mensagem enorme');
  const hist = [];
  for (let i = 0; i < 40; i++) hist.push({ role: i % 2 ? 'assistant' : 'user', content: 'y'.repeat(2000) });
  const f2 = fitMessages({ role: 'system', content: 's' }, hist, 5000);
  assert(f2[1].role === 'user' && estimateTokens(f2) <= 5000, 'fitMessages descarta as mais antigas e começa por user');

  // 1) modelos
  const models = await client.models();
  assert(models.includes('dolphin'), `modelos: ${models}`);

  // 2) chat em streaming
  let pieces = 0;
  const h1 = [{ role: 'user', content: 'Em uma frase: o que é recursão?' }];
  const t0 = Date.now();
  await runTurn({ client, system: { role: 'system', content: chatSystem() }, history: h1, events: { onDelta: () => pieces++ } });
  const ans = h1[h1.length - 1].content;
  assert(ans.length > 20 && pieces > 1, `chat em streaming (${pieces} pedaços, ${Date.now() - t0} ms): ${ans.slice(0, 120)}`);

  // 3) agente com ferramentas simuladas
  const files = { 'src/app.py': 'def soma(a, b):\n    return a - b\n', 'README.md': '# Projeto\n' };
  const calls = [];
  const exec = async ({ name, args }) => {
    calls.push(name + ' ' + JSON.stringify(args));
    if (name === 'list_files') return Object.keys(files).join('\n');
    if (name === 'read_file') return (files[args.path] || 'ERRO: arquivo não existe').split('\n').map((l, i) => `${i + 1}: ${l}`).join('\n');
    if (name === 'search_text') return 'src/app.py:2:     return a - b';
    if (name === 'edit_file') {
      const cur = files[args.path];
      if (!cur || !cur.includes(args.old_text)) return 'ERRO: old_text não encontrado';
      files[args.path] = cur.replace(args.old_text, args.new_text);
      return 'arquivo alterado';
    }
    if (name === 'write_file') { files[args.path] = args.content; return 'arquivo gravado'; }
    if (name === 'run_command') return 'saída: 1 passed';
    return 'ERRO: ferramenta desconhecida';
  };
  const h2 = [{ role: 'user', content: 'A função soma em src/app.py está com bug. Corrija.' }];
  const t1 = Date.now();
  const r = await runTurn({
    client, system: { role: 'system', content: agentSystem({ root: 'C:/projeto', os: 'Windows' }) }, history: h2,
    tools: TOOLS, executeTool: exec, maxSteps: 8,
  });
  console.log('   chamadas:', calls);
  console.log('   resposta final:', h2[h2.length - 1].content.slice(0, 200));
  assert(files['src/app.py'].includes('a + b'), `agente corrigiu o arquivo em ${r.steps} passos (${Date.now() - t1} ms)`);
})().catch((e) => { console.error('ERRO', e.status || '', e.message); process.exitCode = 1; });
