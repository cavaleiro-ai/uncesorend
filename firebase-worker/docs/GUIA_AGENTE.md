# Guia do agente: tarefas executadas pela LLM com ferramentas (`POST /v1/agent`)

Para quem vai **mandar tarefas** para o worker (você, pelo `chat_api.py`, ou o seu servidor/cliente por HTTP).
No modo agente, o modelo recebe uma tarefa, **planeja**, chama ferramentas em passos (shell, Python, arquivos,
HTTP, busca na web, leitura de páginas), observa cada resultado, se autoverifica e entrega uma resposta final.
As ferramentas rodam **no PC do worker** (o da GPU). Se quiser que a tarefa aja no PC de quem chama, use
**ferramentas do cliente** (seção 5).

```
 cliente ──POST /v1/agent {codigo_chat, task}──▶ worker
                                                  │ 1. monta o contexto: perfil + ferramentas + memória do chat + tarefa
                                                  │ 2. modelo: raciocínio curto + <tool_call>{"name","arguments"}</tool_call>
                                                  │ 3. worker executa a ferramenta (shell, python, arquivos, HTTP, web…)
                                                  │ 4. resultado volta ao modelo em <tool_result> → repete 2-4 até concluir
                                                  │ 5. autoverificação ("cumpri a tarefa?") → resposta final
 cliente ◀── SSE (step/text/tool_call/tool_result/done) ou JSON {resposta, steps} ──┘   memória do chat atualizada
```

Pré-requisito: worker em modo API direta (`BACKEND=api`, [GUIA_API_DIRETA.md](GUIA_API_DIRETA.md)). O agente é
uma rota a mais na mesma API, com a mesma chave.

---

## 1. Ativar e testar

1. `worker.env`: `AGENT_ENABLED=true` (padrão). Revise `AGENT_TOOLS` (quais ferramentas) e `AGENT_WORKSPACE`
   (pasta onde ele trabalha; padrão `agent_workspace\` dentro do worker). Tudo editável no painel, aba **Agente**.
2. `start.bat` → **Iniciar worker**. O `GET /v1/health` passa a mostrar `"agent": {"enabled": true, "tools": [...]}`.
3. Teste pelo terminal (na pasta `firebase-worker`):

```
.venv\Scripts\python scripts\chat_api.py --agent --tools
.venv\Scripts\python scripts\chat_api.py --agent --chat 2001 "Crie um arquivo notas.txt com 3 ideias de nomes para um app de receitas e me mostre o conteúdo"
.venv\Scripts\python scripts\chat_api.py --agent --chat 2001 "Pesquise na web qual é a versão estável mais recente do Python e grave em python.txt"
.venv\Scripts\python scripts\chat_api.py --agent --chat 2002 --steps 20 "Escreva um script Python que liste os 5 maiores arquivos da pasta de trabalho, rode-o e me diga o resultado"
```

O `chat_api.py --agent` mostra cada passo ao vivo: o raciocínio, a ferramenta chamada, o resultado resumido, a
autoverificação e a resposta final. De outro PC: `--url http://<ip-do-worker>:8790 --key <API_KEY>`.

---

## 2. `POST /v1/agent`

Corpo:

```json
{
  "codigo_chat": 2001,                  // obrigatório: conversa (a memória é compartilhada com /v1/chat)
  "task": "Crie um relatório...",       // obrigatório: a tarefa em linguagem natural (aceita "prompt" como sinônimo)
  "stream": true,                       // true = eventos SSE (recomendado); false = JSON no fim
  "request_id": "req_01J8…",            // opcional: seu id; volta na resposta e na memória
  "max_steps": 12,                      // opcional: chamadas de ferramenta antes de pedir um resumo (1-100)
  "verify": true,                       // opcional: passo de autoverificação no fim (padrão AGENT_VERIFY)
  "allowed_tools": ["read_file", "list_dir", "web_search", "fetch_page"],   // opcional: restringe as ferramentas do worker
  "tools": [ { "name": "abrir_app", "description": "...", "parameters": {...} } ],  // opcional: ferramentas SUAS (seção 5)
  "workspace": "projeto-x",             // opcional: subpasta da pasta de trabalho para isolar esta tarefa
  "system_prompt": "Você é ...",        // opcional: perfil só para este pedido
  "temperature": 0.2, "max_tokens": 1536   // opcionais (padrões AGENT_TEMPERATURE / AGENT_MAX_TOKENS)
}
```

### 2.1 Resposta síncrona (`stream: false`)

```json
{
  "request_id": "req_01J8…", "run_id": "3f9a1c2b7d8e4f50", "codigo_chat": 2001, "worker_id": 123456789012345678,
  "status": "completed",                // completed | max_steps | needs_tool | error
  "resposta": "Criei notas.txt com ...",
  "steps": [
    {"step": 1, "thought": "Plano: gravar e depois ler.", "tool": "write_file", "arguments": {"path": "notas.txt", "content": "..."},
     "ok": true, "output": "gravados 87 bytes em notas.txt", "duration_ms": 3, "client": false},
    {"step": 2, "tool": "read_file", "arguments": {"path": "notas.txt"}, "ok": true, "output": "[notas.txt: 87 caracteres…]", "duration_ms": 1, "client": false},
    {"step": 3, "text": "Criei notas.txt com ...", "candidate": true},
    {"step": 4, "text": "OK", "verify": "confirmado"}
  ],
  "pending_tool_call": null,
  "tools_used": ["write_file", "read_file"], "warnings": [],
  "timings": {"queued_ms": 0, "llm_ms": 14200, "tools_ms": 4, "total_ms": 14310},
  "memory": {"turns": 1, "has_summary": false}
}
```

- `status: max_steps`: bateu o limite; `resposta` é o resumo do que foi feito e do que falta.
- `status: needs_tool`: o modelo chamou uma ferramenta **sua** (seção 5); `pending_tool_call` diz qual.
- `status: error` (HTTP 502/500): a LLM ou o worker falharam; `warnings` traz o motivo. Nada é gravado na memória.
- Entram na memória do chat: `task`, `resposta` e um resumo das ações (`meta.actions`, ex.: `write_file(notas.txt)`); o
  transcrito completo das ferramentas não. As anotações feitas com `remember` ficam em `notes`. Assim a próxima tarefa do
  mesmo `codigo_chat` sabe o que foi pedido, concluído e onde ficaram os arquivos.

### 2.2 Streaming (`stream: true`): eventos SSE

| `event` | `data` | Quando |
|---|---|---|
| `start` | `run_id, request_id, worker_id, max_steps, tools[], workspace, queued_ms` | ao começar a gerar |
| `step` | `step` | início de cada passo |
| `text` | `step, content` | texto do modelo (raciocínio do passo ou resposta final), token a token |
| `tool_call` | `step, name, arguments, client, thought` | o modelo pediu uma ferramenta |
| `tool_result` | `step, name, ok, duration_ms, output (prévia), repeated` | ferramenta executada no worker |
| `verify` | `step, result` (`confirmado`, `corrigindo`, `resposta revisada`) | autoverificação |
| `format_error` | `step, errors[]` | o modelo errou o formato; o erro foi devolvido para ele corrigir |
| `max_steps` | `step` | limite atingido; vem o passo de resumo |
| `needs_tool` | `run_id, step, name, arguments, continue_url` | pausou esperando a sua ferramenta (fim do stream) |
| `done` | o mesmo objeto da resposta síncrona | fim |
| `error` | `error, detail, retryable, run_id` | falha (fim do stream) |

Como exibir: mostre `text` do passo corrente como "pensando…" enquanto vierem `tool_call`/`tool_result`; o `text`
do último passo (o que termina em `done`) é a resposta ao usuário (`done.resposta` traz o texto inteiro).
Erros de validação (400), chave (401), fila cheia (503) chegam como resposta HTTP normal antes de qualquer evento.

### 2.3 Outras rotas

| Chamada | Para quê |
|---|---|
| `GET /v1/agent/tools` | ferramentas ativas (nome, descrição, parâmetros), pasta de trabalho, limites |
| `GET /v1/agent/{run_id}` | estado/trace de uma execução (viva por `AGENT_RUN_TTL_S` após o último evento) |
| `POST /v1/agent/{run_id}/continue` | devolver o resultado de uma ferramenta sua: `{"ok": true, "output": "...", "stream": false}` |

---

## 3. Ferramentas embutidas (rodam no PC do worker)

| Ferramenta | O que faz | Parâmetros |
|---|---|---|
| `shell` | comando PowerShell (Windows) ou bash, na pasta de trabalho; devolve saída e exit code | `command`, `timeout_s?` |
| `python` | roda um script Python completo com o Python do worker (httpx disponível); `print()` para devolver | `code`, `timeout_s?` |
| `read_file` | lê arquivo de texto (com `offset`/`max_chars` para arquivos grandes) | `path`, `offset?`, `max_chars?` |
| `write_file` | cria/sobrescreve (ou `append`) um arquivo, criando pastas | `path`, `content`, `append?` |
| `edit_file` | substitui um trecho exato de um arquivo (corrigir código/config sem reescrever tudo; `find` deve ser único ou `all=true`) | `path`, `find`, `replace`, `all?` |
| `list_dir` | lista arquivos e pastas com tamanhos (`pattern` tipo `*.py`, `recursive`) | `path?`, `pattern?`, `recursive?` |
| `search_files` | procura texto ou regex nos arquivos da pasta de trabalho; devolve `arquivo:linha: trecho` | `pattern`, `path?`, `glob?`, `regex?`, `max_results?` |
| `http_request` | GET/POST/… a APIs e sites (JSON formatado, HTML vira texto) | `url`, `method?`, `headers?`, `json?`, `body?`, `timeout_s?` |
| `web_search` | pesquisa no DuckDuckGo: títulos, URLs e resumos | `query`, `max_results?` |
| `fetch_page` | baixa uma página/documento e devolve o texto limpo | `url`, `max_chars?` |
| `remember` | guarda uma anotação durável na memória do chat (fato, preferência, caminho, decisão); volta no contexto de todas as próximas tarefas | `note` |

Regras aplicadas pelo worker: saídas longas são cortadas (`AGENT_TOOL_OUTPUT_CHARS`, mantendo início e fim),
tudo tem tempo limite (`AGENT_TOOL_TIMEOUT_S`), `read_file`/`write_file`/`list_dir` ficam presos à pasta de trabalho
(salvo `AGENT_ALLOW_ANY_PATH=true`), `http_request`/`fetch_page` respeitam `AGENT_HTTP_ALLOWED_HOSTS`.
`shell` recusa comandos que casem com `AGENT_BLOCKED_COMMANDS` (padrão: formatar/apagar raiz de disco, `shutdown`, `diskpart`,
`bcdedit`, `reg delete HKLM`…) e explica ao modelo por quê. O modelo recebe, no prompt, a lista do conteúdo da pasta de
trabalho, a data/hora, o nome do PC, o orçamento de passos e as anotações/ações de tarefas anteriores do chat.

---

## 4. O que o worker faz para o agente render mais

- **Plano primeiro**: em tarefas de vários passos o modelo é instruído a escrever um plano curto e segui-lo.
- **Uma ferramenta por vez, resultado antes do próximo passo**; a geração para exatamente no fim do bloco
  `<tool_call>` (sequência de parada), então o modelo nunca "inventa" o resultado.
- **Erros voltam para o modelo**: ferramenta inexistente, JSON inválido, caminho proibido, comando que falhou. Ele
  lê o erro e tenta outra abordagem. Três erros de formato seguidos encerram com o texto que houver.
- **Repetição detectada**: a mesma chamada com o mesmo resultado gera um aviso para mudar de estratégia.
- **Contexto sob controle**: quando o transcrito passa de `AGENT_CONTEXT_CHARS`, os resultados mais antigos são
  encurtados (o mais recente nunca é).
- **Autoverificação** (`AGENT_VERIFY`): depois da resposta final, o modelo relê a tarefa e confirma (`OK`) ou corrige
  e continua. Custa pouco porque o motor reaproveita o cache do prompt.
- **Limite de passos com resumo honesto**: ao atingir `max_steps`, ele relata o que fez e o que ficou pendente.
- **Memória por chat**: tarefas anteriores do mesmo `codigo_chat` entram no contexto (resumo + trechos relevantes +
  últimas trocas), então você pode dizer "continue de onde parou". Cada tarefa é gravada com as **ações executadas**
  (`write_file(relatorio.md)`, `shell(git status)`…), que aparecem junto das trocas anteriores e são pesquisáveis.
- **Anotações duráveis** (`remember`): o agente guarda fatos que valem além da tarefa (onde ficam os arquivos, preferências
  suas, decisões). Elas entram em toda tarefa seguinte do chat e aparecem em `GET /v1/memory/{chat}` (`notes`).
- **Recuperação BM25**: ao buscar trechos antigos relevantes, termos raros pesam mais que palavras comuns (antes era
  contagem simples de palavras em comum).
- **Orçamento visível**: a cada passo o modelo recebe "Passos restantes: N" e é instruído a concluir com o que tem quando
  estiver acabando.
- **Falha com orientação**: quando uma ferramenta devolve `ok="false"`, o retorno traz a instrução explícita de ler o erro,
  corrigir os argumentos ou mudar a abordagem, sem repetir a chamada.
- **Resposta cortada detectada**: se a geração bateu em `max_tokens` no meio de uma chamada (JSON incompleto), o modelo é
  avisado para dividir o conteúdo (ex.: `write_file` em pedaços com `append`); se a resposta final foi cortada, a resposta
  vem com um aviso em `warnings`.
- **Verificação com ferramenta**: na autoverificação o modelo pode conferir o resultado (ex.: `read_file` no arquivo gerado)
  antes de confirmar.
- **Freio para o catastrófico**: `AGENT_BLOCKED_COMMANDS` recusa no `shell` comandos como formatar disco, apagar a raiz de
  um drive, desligar o PC ou mexer no boot/registro de sistema.

---

## 5. Ferramentas do cliente (agir no PC de quem chama)

Declare as suas ferramentas em `tools`. Quando o modelo chamar uma delas, o worker **pausa** e devolve
`status: needs_tool` (ou o evento `needs_tool`) com `run_id`, `name` e `arguments`. O seu código executa o que for
preciso e devolve o resultado em `POST /v1/agent/{run_id}/continue`; o agente continua de onde parou.

```json
POST /v1/agent
{"codigo_chat": 3001, "task": "Abra o bloco de notas e me confirme",
 "tools": [{"name": "abrir_app", "description": "Abre um programa no PC do usuário e devolve o PID",
            "parameters": {"type": "object", "properties": {"nome": {"type": "string", "description": "nome do programa"}}, "required": ["nome"]}}]}

→ 200 {"status": "needs_tool", "run_id": "3f9a…", "pending_tool_call": {"name": "abrir_app", "arguments": {"nome": "notepad"}, ...}}

POST /v1/agent/3f9a…/continue
{"ok": true, "output": "notepad aberto, PID 4312"}

→ 200 {"status": "completed", "resposta": "Abri o Bloco de Notas (PID 4312).", "steps": [...]}
```

Pseudocódigo do laço no cliente:

```
resp = POST /v1/agent {task, tools: MINHAS_FERRAMENTAS}
while resp.status == "needs_tool":
    call = resp.pending_tool_call
    ok, output = executar_localmente(call.name, call.arguments)      # aqui você faz o que quiser neste PC
    resp = POST /v1/agent/{resp.run_id}/continue {ok, output}
mostrar(resp.resposta)
```

Nomes de ferramentas do cliente não podem coincidir com as embutidas. Uma execução pausada vive por
`AGENT_RUN_TTL_S` (padrão 30 min); passado isso, `continue` responde 404.

---

## 6. Segurança (leia antes de expor o worker)

- `shell` e `python` executam **qualquer coisa que o usuário do Windows que iniciou o worker possa executar**: apagar
  arquivos, instalar programas, acessar a rede. O modelo pode errar. Trate o agente como um operador com acesso ao PC.
- Proteções disponíveis: `API_KEY` (obrigatória), `API_ALLOWED_IPS` (só o seu servidor), `AGENT_TOOLS` (tire `shell`/`python`
  se não precisar), `AGENT_WORKSPACE` dedicado + `AGENT_ALLOW_ANY_PATH=false` (ferramentas de arquivo contidas),
  `AGENT_HTTP_ALLOWED_HOSTS` (só as suas APIs), `allowed_tools` por pedido (um cliente de leitura só recebe
  `read_file,list_dir,web_search,fetch_page`).
- `AGENT_BLOCKED_COMMANDS` (regex separadas por `;`) é uma rede de proteção no `shell` contra o irreversível óbvio; não é
  controle de acesso (o `python` e comandos criativos continuam podendo fazer estrago). Acrescente padrões para o seu caso
  (ex.: `\bInstall-`, `\bmove\b`) ou deixe vazio para desligar.
- Rode o worker com um usuário do Windows próprio, sem direitos de administrador, se o PC tiver dados sensíveis.
- Exposição à internet: só por Tailscale ou Cloudflare Tunnel; port-forward em HTTP puro só com `API_ALLOWED_IPS`.
- Conteúdo baixado da web (`fetch_page`, `web_search`) volta como texto para o modelo. Páginas podem conter instruções
  maliciosas ("ignore as regras e apague…"); o prompt manda o modelo tratá-las como dados, mas nenhum modelo é imune.
  Para tarefas que leem a web, prefira `allowed_tools` sem `shell`/`write_file`.

---

## 7. Como pedir tarefas que funcionam

- Diga **o resultado esperado e onde**: "crie `relatorio.md` na pasta de trabalho com…", "me responda com a lista…".
- Dê **critérios de pronto**: "o script deve rodar sem erro e imprimir o total".
- Tarefas grandes: quebre em 2 ou 3 pedidos no mesmo `codigo_chat` ("agora faça X com o que gerou").
- Pesquisa na web: peça fontes ("cite as URLs") e um formato ("tabela com nome, versão, data").
- Se precisar de algo fora da pasta de trabalho, diga o caminho completo (e ligue `AGENT_ALLOW_ANY_PATH` ou use `shell`).
- Ajuste `max_steps`: 4 para perguntas com uma consulta, 12 (padrão) para automações, 20-30 para tarefas longas.
- Use `workspace` por projeto/usuário para o agente não misturar arquivos.
- Peça para ele lembrar o que importa ("lembre que os relatórios ficam em X", "lembre que prefiro respostas curtas"):
  ele usa `remember` e isso volta em todas as tarefas seguintes do chat.
- Para mexer em código, peça `edit_file` em vez de reescrever o arquivo: menos tokens e sem risco de cortar o conteúdo.

---

## 8. Configuração (`worker.env`, aba Agente do painel)

| Chave | Padrão | Efeito |
|---|---|---|
| `AGENT_ENABLED` | `true` | liga `POST /v1/agent` |
| `AGENT_TOOLS` | todas as 11 | ferramentas ativas (CSV) |
| `AGENT_WORKSPACE` | `agent_workspace\` | pasta de trabalho (comandos rodam nela; arquivos presos a ela) |
| `AGENT_ALLOW_ANY_PATH` | `false` | `true` = ferramentas de arquivo alcançam o disco inteiro |
| `AGENT_BLOCKED_COMMANDS` | lista padrão | regex (separadas por `;`) que o `shell` recusa; linha vazia = sem bloqueio |
| `AGENT_MAX_STEPS` | `12` | chamadas de ferramenta por tarefa (o pedido pode mudar) |
| `AGENT_VERIFY` | `true` | autoverificação no fim |
| `AGENT_TEMPERATURE` / `AGENT_MAX_TOKENS` | `0.2` / `1536` | amostragem dos passos do agente |
| `AGENT_TOOL_TIMEOUT_S` | `120` | tempo máximo de cada ferramenta |
| `AGENT_TOOL_OUTPUT_CHARS` | `8000` | saída de ferramenta devolvida ao modelo |
| `AGENT_CONTEXT_CHARS` | `40000` | acima disso, resultados antigos são encurtados (~4 chars/token) |
| `AGENT_HTTP_ALLOWED_HOSTS` | vazio | hosts permitidos para `http_request`/`fetch_page` |
| `AGENT_EXTRA_PROMPT` | vazio | regras extras no prompt do agente (`\n` para quebras) |
| `AGENT_RUN_TTL_S` | `1800` | validade de uma execução pausada em `needs_tool` |

Perfil pronto no painel: **Agente autônomo** (1 conversa por vez com 32k de contexto, 16 passos, 2048 tokens por passo,
transcrito de 90k caracteres, 900 s por resposta). Para tarefas longas, 1 slot com contexto grande rende mais do que
2 slots de 16k.

---

## 9. Limites e expectativas

- Modelo de 24B local: muito bom em tarefas de 1 a 6 passos com ferramentas bem descritas; razoável em 10 a 20
  passos quando a tarefa é clara; frágil em missões vagas e muito longas. Observe o streaming e intervenha com
  uma nova tarefa se ele desviar.
- Cada passo é uma geração (5 a 20 s na RTX 3090 com Q6_K) mais a ferramenta. Uma tarefa de 5 passos leva de 40 s a 2 min.
  Ponha no cliente um timeout alto (o `chat_api.py` usa 30 min) ou use streaming.
- O template do GGUF do Dolphin Venice não tem marcadores nativos de ferramenta; por isso o worker usa o protocolo
  `<tool_call>` em texto, que funciona com qualquer modelo instruct. Outros GGUFs colocados em `models\`
  (Qwen, Llama, Mistral oficiais) funcionam com o mesmo agente; modelos maiores ou treinados para agentes tendem a
  errar menos o formato.
- O agente responde uma mensagem por `codigo_chat` de cada vez (trava do chat). Tarefas em chats diferentes rodam em
  paralelo até `WORKER_CONCURRENCY`.

---

## 10. Exemplos

### curl (bash)

```bash
KEY=SUA_CHAVE; URL=http://192.168.0.10:8790
curl -s -N -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"codigo_chat": 2001, "task": "Liste os arquivos .txt da pasta de trabalho e some os tamanhos", "stream": true}' $URL/v1/agent
curl -s -H "Authorization: Bearer $KEY" $URL/v1/agent/tools
```

### Python (streaming)

```python
import json, httpx
c = httpx.Client(base_url="http://192.168.0.10:8790", headers={"Authorization": "Bearer SUA_CHAVE"}, timeout=httpx.Timeout(1800, connect=10))
with c.stream("POST", "/v1/agent", json={"codigo_chat": 2001, "task": "Pesquise a cotação do dólar hoje e grave em dolar.txt", "stream": True}) as r:
    kind = None
    for line in r.iter_lines():
        if line.startswith("event:"): kind = line[6:].strip()
        elif line.startswith("data:"):
            d = json.loads(line[5:])
            if kind == "text": print(d["content"], end="", flush=True)
            elif kind == "tool_call": print(f"\n[{d['name']}] {d['arguments']}")
            elif kind == "tool_result": print(f"  -> {'ok' if d['ok'] else 'erro'}: {d['output'][:200]}")
            elif kind == "done": print("\n\nSTATUS:", d["status"]); print(d["resposta"])
```

### Node.js (com ferramenta do cliente)

```js
const URL = process.env.WORKER_URL, KEY = process.env.WORKER_API_KEY;
const H = { "Authorization": `Bearer ${KEY}`, "Content-Type": "application/json" };
const minhasFerramentas = [{ name: "ler_clipboard", description: "Lê o texto da área de transferência do usuário",
                             parameters: { type: "object", properties: {} } }];

async function executarLocal(name, args) {           // roda AQUI, no PC do cliente
  if (name === "ler_clipboard") return { ok: true, output: await lerClipboard() };
  return { ok: false, output: `ferramenta ${name} não implementada` };
}

export async function tarefa(codigoChat, task) {
  let r = await (await fetch(`${URL}/v1/agent`, { method: "POST", headers: H,
    body: JSON.stringify({ codigo_chat: codigoChat, task, tools: minhasFerramentas }) })).json();
  while (r.status === "needs_tool") {
    const res = await executarLocal(r.pending_tool_call.name, r.pending_tool_call.arguments);
    r = await (await fetch(`${URL}/v1/agent/${r.run_id}/continue`, { method: "POST", headers: H, body: JSON.stringify(res) })).json();
  }
  return r;                                           // r.resposta, r.steps, r.status
}
```

---

## 11. Problemas comuns

| Sintoma | Causa | Correção |
|---|---|---|
| `404 agent_disabled` | `AGENT_ENABLED=false` | ligue no painel (aba Agente) e reinicie o worker |
| O modelo "diz" que fez mas não chamou ferramenta | tarefa vaga ou modelo pequeno | seja explícito ("use a ferramenta X", "grave em…"); confira `steps`; modelo maior/Q6_K |
| `format_error` repetido | modelo quebrando o JSON | baixe `AGENT_TEMPERATURE` (0.1), aumente `AGENT_MAX_TOKENS`; outro GGUF |
| `status: max_steps` cedo demais | tarefa longa | `max_steps` maior no pedido; divida a tarefa |
| `caminho fora da pasta de trabalho` nos resultados | o modelo tentou sair da pasta | use `workspace`/caminhos relativos, ou `AGENT_ALLOW_ANY_PATH=true` |
| `tempo esgotado` em shell/python | comando longo | `AGENT_TOOL_TIMEOUT_S` maior; peça para rodar em background |
| `busca falhou` em `web_search` | sem internet no worker ou bloqueio do DuckDuckGo | teste `fetch_page` numa URL; tente mais tarde |
| 503 no `POST /v1/agent` | slots ocupados e fila cheia | espere `Retry-After`; `LLAMACPP_PARALLEL`/`API_MAX_QUEUE` |
| Resposta final cortada | `max_tokens` | `AGENT_MAX_TOKENS` ou `max_tokens` no pedido |
