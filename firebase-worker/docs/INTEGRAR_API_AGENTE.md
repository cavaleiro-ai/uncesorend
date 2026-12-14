# Como chamar a API do Dolphin (para outro agente de código)

> **Para quem é este arquivo:** você é um agente de IA que trabalha dentro de um editor/assistente
> de código (tipo Cursor, Cline, Continue, VS Code). Siga os passos abaixo para adicionar a chamada
> deste modelo próprio no programa onde você está. A API é **compatível com a OpenAI** — se o seu
> programa já fala com a OpenAI, você só troca a Base URL, a chave e o nome do modelo.

---

## 1. Dados de conexão

| Campo | Valor |
|---|---|
| **Base URL (internet, use esta)** | `https://seu-dominio.ngrok-free.dev/v1` |
| **Base URL (só na mesma rede de casa)** | `http://IP-DO-SERVIDOR:8790/v1` (ex.: `http://192.168.0.50:8790/v1`) |
| **Nome do modelo** | `dolphin` (qualquer string funciona, o servidor só carrega um modelo) |
| **Autenticação** | `Authorization: Bearer <API_KEY>` |
| **Contexto** | 16384 tokens por pedido no padrão (o valor em uso aparece em **Contexto**, na aba 🌐 Acesso do painel; 32768 com o perfil Memória longa) |
| **Resposta padrão** | até 4096 tokens (`max_tokens`) |
| **Formato** | OpenAI Chat Completions (`/v1/chat/completions`, `/v1/models`) |

### Onde está a chave (NUNCA escreva a chave no código-fonte)

A chave fica na linha `API_KEY=` do arquivo `worker.env`. **Leia em tempo de execução**, nunca
cole a chave literal em arquivos nem a imprima em log:

- No PC servidor: `firebase-worker\worker.env`, dentro da pasta do projeto

Prefira uma variável de ambiente: `DOLPHIN_API_KEY`. Ou leia o `worker.env` no arranque.

---

## 2. Cabeçalho obrigatório para o túnel (ngrok)

Como a API é exposta por **ngrok**, inclua **sempre** este header em toda requisição, senão o ngrok
pode devolver uma página HTML de aviso em vez do JSON:

```
ngrok-skip-browser-warning: 1
```

Headers completos de cada chamada:

```
Authorization: Bearer <API_KEY>
Content-Type: application/json
ngrok-skip-browser-warning: 1
```

---

## 3. Teste rápido (confirme que está no ar antes de integrar)

```bash
curl -s -w " %{http_code}\n" \
  -H "Authorization: Bearer $DOLPHIN_API_KEY" \
  -H "ngrok-skip-browser-warning: 1" \
  https://seu-dominio.ngrok-free.dev/v1/models
```

Esperado: `200` e um JSON com `"id": "dolphin"`. Se não vier, veja a seção **Erros** no fim.

---

## 4. Chamada básica (sem streaming)

### Python — SDK oficial `openai` (jeito mais simples)

```python
import os
from openai import OpenAI

client = OpenAI(
    base_url="https://seu-dominio.ngrok-free.dev/v1",
    api_key=os.environ["DOLPHIN_API_KEY"],
    default_headers={"ngrok-skip-browser-warning": "1"},
)

resp = client.chat.completions.create(
    model="dolphin",
    messages=[
        {"role": "system", "content": "Você é um assistente de código. Responda em pt-BR."},
        {"role": "user", "content": "Escreva uma função Python que inverte uma string."},
    ],
    temperature=0.3,
    max_tokens=4096,
)
print(resp.choices[0].message.content)
```

### Node.js — SDK oficial `openai`

```js
import OpenAI from "openai";

const client = new OpenAI({
  baseURL: "https://seu-dominio.ngrok-free.dev/v1",
  apiKey: process.env.DOLPHIN_API_KEY,
  defaultHeaders: { "ngrok-skip-browser-warning": "1" },
});

const resp = await client.chat.completions.create({
  model: "dolphin",
  messages: [
    { role: "system", content: "Você é um assistente de código. Responda em pt-BR." },
    { role: "user", content: "Escreva uma função que inverte uma string." },
  ],
  temperature: 0.3,
  max_tokens: 4096,
});
console.log(resp.choices[0].message.content);
```

### HTTP puro (qualquer linguagem) — `fetch`

```js
const r = await fetch("https://seu-dominio.ngrok-free.dev/v1/chat/completions", {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.DOLPHIN_API_KEY}`,
    "Content-Type": "application/json",
    "ngrok-skip-browser-warning": "1",
  },
  body: JSON.stringify({
    model: "dolphin",
    messages: [{ role: "user", content: "oi" }],
    temperature: 0.3,
    max_tokens: 4096,
  }),
});
const data = await r.json();
console.log(data.choices[0].message.content);
```

---

## 5. Streaming (para mostrar a resposta aparecendo aos poucos, como no chat)

Mande `stream: true`. O servidor devolve **Server-Sent Events**: linhas que começam com `data: `,
cada uma com um JSON; o texto está em `choices[0].delta.content`. O fim é a linha `data: [DONE]`.

### Python

```python
stream = client.chat.completions.create(
    model="dolphin",
    messages=[{"role": "user", "content": "Explique o que é recursão."}],
    stream=True,
    temperature=0.3,
    max_tokens=4096,
)
for chunk in stream:
    piece = chunk.choices[0].delta.content or ""
    print(piece, end="", flush=True)
```

### HTTP puro — leitura do SSE

```js
const r = await fetch("https://seu-dominio.ngrok-free.dev/v1/chat/completions", {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.DOLPHIN_API_KEY}`,
    "Content-Type": "application/json",
    "ngrok-skip-browser-warning": "1",
  },
  body: JSON.stringify({ model: "dolphin", stream: true, messages: [{ role: "user", content: "oi" }] }),
});

const reader = r.body.getReader();
const dec = new TextDecoder();
let buf = "";
while (true) {
  const { value, done } = await reader.read();
  if (done) break;
  buf += dec.decode(value, { stream: true });
  const lines = buf.split("\n");
  buf = lines.pop();                       // guarda a linha incompleta
  for (const line of lines) {
    if (!line.startsWith("data: ")) continue;
    const payload = line.slice(6).trim();
    if (payload === "[DONE]") break;
    const json = JSON.parse(payload);
    process.stdout.write(json.choices[0]?.delta?.content || "");
  }
}
```

---

## 6. Ferramentas / function calling (se o seu agente edita arquivos ou roda comandos)

O servidor aceita o formato de **tools da OpenAI**. Você manda `tools` e `tool_choice`; quando o
modelo quer usar uma ferramenta, a resposta vem com `message.tool_calls` (cada um com `id`,
`function.name`, `function.arguments` em JSON string). Você executa a ferramenta no seu programa,
devolve o resultado como uma mensagem `role: "tool"` com o mesmo `tool_call_id`, e chama de novo.

```python
tools = [{
    "type": "function",
    "function": {
        "name": "read_file",
        "description": "Lê o conteúdo de um arquivo do projeto.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
}]

messages = [{"role": "user", "content": "O que tem no arquivo src/app.py?"}]
resp = client.chat.completions.create(model="dolphin", messages=messages, tools=tools)
msg = resp.choices[0].message

if msg.tool_calls:
    messages.append(msg)                                  # a decisão do modelo
    for call in msg.tool_calls:
        args = json.loads(call.function.arguments)
        resultado = open(args["path"]).read()             # VOCÊ executa a ferramenta
        messages.append({
            "role": "tool",
            "tool_call_id": call.id,
            "content": resultado,
        })
    # chama de novo com o resultado para o modelo continuar
    final = client.chat.completions.create(model="dolphin", messages=messages, tools=tools)
    print(final.choices[0].message.content)
```

**Regra de ouro do histórico:** toda mensagem `assistant` que tem `tool_calls` PRECISA ser seguida,
mais adiante no array, por uma mensagem `role: "tool"` para **cada** `tool_call_id`. Se faltar
alguma, o próximo pedido dá erro. Faça o seu agente sempre fechar cada `tool_call` antes de mandar.

> Observação: este modelo é local (24B) — o function calling é bom, mas menos consistente que o de
> modelos grandes. Mantenha as descrições das ferramentas curtas e os parâmetros simples.

---

## 7. Limites e boas práticas para o seu agente

- **Contexto (16k no padrão):** some `system + histórico + arquivos anexados + resposta` ≤ o contexto por pedido. Corte
  ou resuma o histórico antigo. Estimativa grosseira: ~1 token a cada 3,2 caracteres.
- **`max_tokens`:** 4096 é um bom padrão por resposta. Não peça respostas gigantes de uma vez.
- **`temperature`:** 0.2–0.3 para tarefas de código (mais preciso). Mais alto só para texto criativo.
- **Concorrência:** o servidor tem **2 vagas**. Se as duas estiverem ocupadas e a fila encher, vem
  `429` — basta repetir depois (os SDKs oficiais já repetem sozinhos com backoff).
- **Timeout:** respostas longas em streaming podem levar segundos; use timeout generoso (ex. 120 s)
  e prefira streaming para o usuário ver progresso.
- **Rotas públicas:** pela internet só funcionam as rotas de **modelo** (`/v1/models`,
  `/v1/chat/completions`). Rotas de agente/execução no servidor (`/v1/agent`, `/mcp`) estão
  bloqueadas de propósito e dão `403`. Toda a lógica de agente (ler/editar arquivo, rodar comando)
  roda **no seu programa**, não no servidor — o servidor só gera texto.

---

## 8. Erros e o que significam

| Resposta | Significa | O que fazer |
|---|---|---|
| **401 Unauthorized** | chave errada ou ausente | confira o header `Authorization: Bearer <chave>`, sem espaços e sem o `API_KEY=` |
| **403** em `/v1/agent` ou `/mcp` | proposital: essas rotas não são públicas | use só `/v1/chat/completions` e `/v1/models` |
| **404** | caminho errado | a URL termina em `/v1`; o endpoint é `/v1/chat/completions` |
| **429** | 2 vagas ocupadas, fila cheia | esperar e repetir (backoff) |
| **502** (do ngrok) | túnel no ar, mas o worker parado | avisar o dono para iniciar o servidor no painel |
| **ERR_NGROK_3200** / conexão recusada | túnel desligado ou PC desligado | avisar o dono para ligar o PC / o túnel |
| **página HTML em vez de JSON** | faltou o header do ngrok | adicione `ngrok-skip-browser-warning: 1` |
| **400 `context_length_exceeded`** | passou do contexto por pedido (16k no padrão) | corte o histórico / mande menos arquivos |

---

## 9. Checklist de integração (resumo para você copiar no seu código)

1. Base URL = `https://seu-dominio.ngrok-free.dev/v1`
2. Header `Authorization: Bearer <chave lida do worker.env, nunca hardcoded>`
3. Header `ngrok-skip-browser-warning: 1` em **todas** as chamadas
4. `model: "dolphin"`, `temperature: 0.3`, `max_tokens: 4096`
5. `stream: true` para a resposta aparecer aos poucos
6. Se usa ferramentas: feche cada `tool_call` com uma mensagem `role: "tool"`
7. Mantenha o total abaixo do contexto por pedido (16k no padrão)
8. Trate `429` repetindo; trate `401/403/502` mostrando mensagem clara ao usuário
