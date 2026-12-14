# Guia da API direta: o seu cliente fala com o worker por HTTP

Este documento é para quem programa o **cliente**: o servidor do site, um bot, um script, qualquer programa
que precise de respostas da LLM. No modo `BACKEND=api` o worker abre uma API HTTP no PC com a GPU. O cliente
envia `codigo_chat` + `prompt` e recebe a resposta **na mesma chamada** (ou em streaming, token a token).
O worker guarda a memória de cada chat em disco e monta o contexto sozinho. Nada sai do PC do worker.

```
 seu cliente ──POST /v1/chat {codigo_chat, prompt}──▶ worker (PC com GPU)
                                                        ├─ lê a memória do chat em disco (local_data\storage\rag\<codigo_chat>.json)
                                                        ├─ monta o contexto (system prompt + resumo + trechos antigos + últimas trocas + prompt)
                                                        ├─ LLM local gera a resposta
                                                        └─ grava a troca na memória
 seu cliente ◀──200 {"resposta": "...", "timings": {...}}── worker
```

---

## 1. Ligar o modo API (no PC do worker)

1. Em `worker.env`: `BACKEND=api` (já é o padrão do `worker.env.example`). Confira `API_PORT` (padrão 8790).
2. `start.bat` → painel → **Iniciar worker**. O log mostra:
   `API direta no ar: POST http://127.0.0.1:8790/v1/chat (chave: a1b2c3…)`.
   Se `API_KEY` estava vazia, o worker **gerou uma chave de 64 caracteres e gravou no `worker.env`**
   (aba Configuração → API direta mostra o valor; é ela que o cliente usa).
3. Cliente em **outra máquina**: rode `firewall_api.bat` como administrador (libera a porta no Firewall do
   Windows) e veja a seção 6 para o caminho de rede (Tailscale, Cloudflare Tunnel ou port-forward).
4. Teste no próprio PC:

```powershell
curl.exe -s http://127.0.0.1:8790/healthz
curl.exe -s -H "Authorization: Bearer SUA_CHAVE" http://127.0.0.1:8790/v1/health
curl.exe -s -H "Authorization: Bearer SUA_CHAVE" -H "Content-Type: application/json" -d "{\"codigo_chat\":1001,\"prompt\":\"Olá, quem é você?\"}" http://127.0.0.1:8790/v1/chat
```

Ou, sem escrever JSON à mão: `.venv\Scripts\python scripts\chat_api.py --chat 1001 "Olá, quem é você?"`
(`--stream` mostra a resposta aparecendo; `--memory` e `--forget` mexem na memória; `--health` mostra o estado).

---

## 2. Autenticação e formato

- Base: `http://<ip-do-pc>:8790`, `https://<ip-do-pc>:8790` (mesma porta, criptografado; seção 7) ou a URL do
  túnel/domínio que você configurar.
- Toda rota `/v1/*` exige `Authorization: Bearer <API_KEY>` (ou o header `X-API-Key`). Sem isso: `401`.
- Se `API_ALLOWED_IPS` estiver preenchido, IPs fora da lista recebem `403` mesmo com a chave. Com
  `API_LAN_REQUIRE_TLS=true`, `http://` vindo de outro PC recebe `403 tls_required`.
- Corpos e respostas em JSON UTF-8. A resposta sempre tem `Content-Length` (exceto streaming).
- A chave é uma senha: fica no **seu servidor**, nunca no frontend do site.

---

## 3. Endpoints

| Chamada | Para quê |
|---|---|
| `POST /v1/chat` | enviar uma mensagem de um chat e receber a resposta (síncrono ou streaming) |
| `POST /v1/agent` | mandar uma **tarefa** para o agente executar com ferramentas (shell, Python, arquivos, HTTP, web): [GUIA_AGENTE.md](GUIA_AGENTE.md) |
| `GET /v1/memory/{codigo_chat}` | ver a memória gravada do chat (trocas + resumo) |
| `DELETE /v1/memory/{codigo_chat}` | apagar a memória do chat (começar do zero) |
| `GET /v1/health` | estado do worker, motor, modelo e capacidade |
| `GET /v1/capacity` | só a capacidade (barato; para escolher entre vários workers) |
| `GET /v1/system` | uso do PC do servidor: GPU, VRAM, CPU e RAM (com temperaturas). O chat do projeto mostra no topo |
| `GET /v1/volatil` | modo volátil (usado pela conversa só na RAM do chat e pelo cofre): se o motor guarda cópias das conversas, se o modo é aceito e os avisos do sistema deste PC. Os pedidos voláteis vão em `POST /v1/chat/completions` com `X-Volatil: 1` ([../../docs/COFRE.md](../../docs/COFRE.md)) |
| `GET /healthz` | `{"status":"ok"}` sem chave, para monitores de uptime |

### 3.1 `POST /v1/chat`

Corpo:

```json
{
  "codigo_chat": 1001,                 // obrigatório: inteiro > 0 que identifica a conversa (aceita string numérica)
  "prompt": "Qual é o meu nome?",      // obrigatório: só a mensagem nova (o worker já tem o histórico)
  "stream": false,                     // true = resposta em SSE (seção 3.2)
  "request_id": "req_01J8…",           // opcional: id seu; volta na resposta e fica gravado na memória (doc_id)
  "max_tokens": 1024,                  // opcional: limite da resposta (padrão MAX_TOKENS do worker)
  "temperature": 0.3,                  // opcional (padrão TEMPERATURE do worker)
  "system_prompt": "Você é …"          // opcional: substitui o SYSTEM_PROMPT do worker só nesta mensagem
}
```

Resposta `200`:

```json
{
  "request_id": "req_01J8…",
  "codigo_chat": 1001,
  "worker_id": 123456789012345678,      // id de 18 dígitos do worker que respondeu
  "resposta": "Seu nome é Rafael e você mora em Curitiba.",
  "model": "dolphin",
  "memory": {"turns": 2, "has_summary": false, "file": "file://rag/1001.json"},
  "timings": {"queued_ms": 3, "generation_ms": 6120, "total_ms": 6123}
}
```

Erros:

| Código | Corpo | O que fazer |
|---|---|---|
| `400` | `{"error":"bad_request","detail":"…"}` | corrija o corpo (`codigo_chat` inteiro > 0, `prompt` não vazio, `max_tokens` > 0…) |
| `401` / `403` | `unauthorized` / `forbidden` | chave errada / IP fora de `API_ALLOWED_IPS` |
| `502` | `{"error":"llm","detail":"…","retryable":true}` | a LLM falhou; se `retryable`, reenvie em alguns segundos |
| `503` | `{"error":"busy","detail":"…","capacity":{…}}` + `Retry-After: 5` | worker lotado ou espera esgotada (seção 5); reenvie depois ou mande para outro worker |
| `500` | `{"error":"internal","detail":"…"}` | erro inesperado; veja `logs\worker.log` no PC |

Regras:

- **Uma mensagem = uma chamada.** Não envie o histórico: o worker monta o contexto com a memória do chat.
- **Mensagens do mesmo `codigo_chat` são respondidas uma por vez**, na ordem em que o worker as recebe. Se o
  cliente mandar a segunda antes da primeira terminar, ela espera (até `API_QUEUE_TIMEOUT_S`, padrão 120 s) e
  então é respondida já com a primeira na memória. Para controlar a ordem com precisão, espere a resposta
  antes de mandar a próxima do mesmo chat (chats diferentes podem ir em paralelo à vontade).
- `codigo_chat` novo = memória nova, criada na primeira resposta. Para "apagar a memória", use `DELETE /v1/memory/{codigo_chat}`
  ou comece outro `codigo_chat`.
- O tempo total é limitado por `ENGINE_TIMEOUT_S` do worker (padrão 600 s); ponha no seu cliente um timeout
  maior que isso para chamadas síncronas (ou use streaming).

### 3.2 Streaming (`"stream": true`)

Resposta `200` com `Content-Type: text/event-stream`. Eventos Server-Sent Events, cada um com `event:` e
`data:` (JSON), separados por linha em branco:

```
event: start
data: {"request_id":"req_01J8…","codigo_chat":1001,"worker_id":123456789012345678,"queued_ms":3}

event: delta
data: {"content":"Seu nome"}

event: delta
data: {"content":" é Rafael"}

event: done
data: {"request_id":"…","codigo_chat":1001,"resposta":"Seu nome é Rafael…","memory":{…},"timings":{…}}
```

- `start` chega quando a geração começa (depois da fila). `delta` traz cada trecho; concatene-os para
  montar o texto. `done` traz o mesmo objeto da resposta síncrona (use `resposta` como texto final).
- Se a LLM falhar no meio: `event: error` com `{"error":"llm","detail":"…","retryable":true,"partial":"texto até aqui"}`
  e a troca **não** é gravada na memória.
- `401`/`403`/`400`/`503` continuam vindo como respostas HTTP normais, antes de qualquer evento.
- Se o cliente fechar a conexão no meio, o worker aborta a geração no motor e a troca não é gravada.

### 3.3 `GET /v1/memory/{codigo_chat}` e `DELETE`

`GET` devolve o arquivo da memória (`404` se o chat nunca falou):

```json
{"codigo_chat": 1001, "summary": "resumo do que envelheceu…", "summarized_upto": 0, "updated_at": "…", "version": 2,
 "notes": ["Relatórios ficam na pasta relatorios/"],
 "turns": [{"doc_id": "req_01J8…", "prompt": "Meu nome é Rafael", "resposta": "Prazer, Rafael!", "ts": "2026-11-09T…", "meta": {}},
           {"doc_id": "a1", "prompt": "crie o relatório", "resposta": "Criei relatorios/r.md…", "ts": "…",
            "meta": {"kind": "agent", "status": "completed", "steps": 3, "actions": ["write_file(relatorios/r.md)"]}}]}
```

Use `turns` para mostrar o histórico ao usuário (`doc_id` é o `request_id` que você enviou; `meta` traz as ações do agente
quando a troca veio de `POST /v1/agent`; `notes` são as anotações feitas com a ferramenta `remember`). `DELETE`
devolve `{"ok": true, "codigo_chat": 1001, "deleted": true}` (`deleted: false` se não havia memória; `503`
se esse chat está sendo respondido neste exato momento: tente de novo em seguida).

### 3.4 `GET /v1/health` e `GET /v1/capacity`

```json
{
  "status": "ok",                       // ok | degraded (motor fora)
  "mode": "api", "worker_id": 123456789012345678, "model": "dolphin",
  "model_file": "cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q6_K.gguf",
  "uptime_s": 3600, "engine": {"url": "http://127.0.0.1:8182/v1", "reachable": true},
  "capacity": {"max_active": 2, "active": 1, "queued": 0, "max_queue": 16, "available_slots": 1, "accepting": true},
  "processed": 128, "failed": 0, "memory_dir": "D:\\…\\firebase-worker\\local_data\\storage",
  "tls": {"enabled": true, "fingerprint": "AB:CD:…", "lan_require_tls": false}
}
```

`accepting: false` significa que a próxima chamada vai receber `503`. `tls` diz se o https da rede local está ligado e
traz a impressão digital do certificado (seção 7).

---

## 4. Exemplos de cliente

### curl (bash)

```bash
KEY=SUA_CHAVE; URL=http://192.168.0.10:8790
curl -s -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
     -d '{"codigo_chat": 1001, "prompt": "Meu nome é Rafael e moro em Curitiba."}' $URL/v1/chat
curl -s -N -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
     -d '{"codigo_chat": 1001, "prompt": "Onde eu moro?", "stream": true}' $URL/v1/chat
curl -s -H "Authorization: Bearer $KEY" $URL/v1/memory/1001
curl -s -X DELETE -H "Authorization: Bearer $KEY" $URL/v1/memory/1001
```

### Node.js (fetch, síncrono)

```js
const URL = process.env.WORKER_URL;        // ex.: http://100.101.102.103:8790 (IP Tailscale do PC)
const KEY = process.env.WORKER_API_KEY;

export async function perguntar(codigoChat, mensagem, requestId) {
  const r = await fetch(`${URL}/v1/chat`, {
    method: "POST",
    headers: { "Authorization": `Bearer ${KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify({ codigo_chat: codigoChat, prompt: mensagem, request_id: requestId }),
    signal: AbortSignal.timeout(10 * 60 * 1000),
  });
  if (r.status === 503) { const d = await r.json(); throw Object.assign(new Error("worker ocupado"), { busy: true, capacity: d.capacity }); }
  if (!r.ok) throw new Error(`worker HTTP ${r.status}: ${await r.text()}`);
  const d = await r.json();
  return d.resposta;                       // d.timings, d.memory, d.worker_id também disponíveis
}
```

### Node.js (streaming SSE, repassando ao frontend)

```js
export async function perguntarStream(codigoChat, mensagem, onDelta) {
  const r = await fetch(`${URL}/v1/chat`, {
    method: "POST",
    headers: { "Authorization": `Bearer ${KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify({ codigo_chat: codigoChat, prompt: mensagem, stream: true }),
  });
  if (!r.ok) throw new Error(`worker HTTP ${r.status}: ${await r.text()}`);
  const reader = r.body.getReader(); const dec = new TextDecoder();
  let buf = "", event = null, done = null;
  for (;;) {
    const { value, done: fim } = await reader.read(); if (fim) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const bloco = buf.slice(0, i); buf = buf.slice(i + 2);
      for (const linha of bloco.split("\n")) {
        if (linha.startsWith("event:")) event = linha.slice(6).trim();
        else if (linha.startsWith("data:")) {
          const data = JSON.parse(linha.slice(5));
          if (event === "delta") onDelta(data.content);           // mande ao frontend (websocket/SSE)
          else if (event === "done") done = data;
          else if (event === "error") throw new Error(`LLM: ${data.detail}`);
        }
      }
    }
  }
  return done;                                                   // done.resposta = texto completo
}
```

### Python (httpx)

```python
import httpx
c = httpx.Client(base_url="http://192.168.0.10:8790", headers={"Authorization": "Bearer SUA_CHAVE"}, timeout=httpx.Timeout(600, connect=10))

r = c.post("/v1/chat", json={"codigo_chat": 1001, "prompt": "Meu nome é Rafael."})
r.raise_for_status(); print(r.json()["resposta"])

with c.stream("POST", "/v1/chat", json={"codigo_chat": 1001, "prompt": "Qual é o meu nome?", "stream": True}) as r:
    kind = None
    for line in r.iter_lines():
        if line.startswith("event:"): kind = line[6:].strip()
        elif line.startswith("data:") and kind == "delta": print(json.loads(line[5:])["content"], end="", flush=True)
```

O arquivo `scripts/chat_api.py` é um cliente completo em Python (síncrono, streaming, memória, health).

---

## 5. Capacidade, fila e vários workers

- O worker responde até `WORKER_CONCURRENCY` pedidos ao mesmo tempo (padrão = `LLAMACPP_PARALLEL`, os slots
  do motor: 2 a 4 numa RTX 3090 com Q6_K). Chats diferentes rodam em paralelo; o mesmo chat, um por vez.
- Pedidos além disso esperam numa fila de até `API_MAX_QUEUE` (padrão 16) por no máximo `API_QUEUE_TIMEOUT_S`
  (padrão 120 s). Fila cheia ou espera esgotada = `503 busy` com `Retry-After: 5`. Trate o `503` como "tente
  de novo em alguns segundos"; não é erro do pedido.
- **Vários PCs**: cada um roda o worker em modo api com a mesma `API_KEY`. No cliente, mantenha a lista de
  URLs, consulte `GET /v1/capacity` (a cada poucos segundos ou antes de cada pedido) e envie para o worker com
  mais `available_slots`; em `503` ou erro de conexão, tente o próximo. **A memória é local a cada worker**:
  mande sempre o mesmo `codigo_chat` para o mesmo worker (ex.: `codigo_chat % numero_de_workers`, ou guarde
  `chat → worker`), ou aponte `LOCAL_DATA_DIR` de todos para uma pasta de rede compartilhada.
- Velocidade de referência (RTX 3090, Q6_K): ~36 tok/s por conversa sozinha, ~100 tok/s agregados com 4
  conversas; resposta de 300 tokens leva 8 a 12 s.

---

## 6. Expor o PC para o cliente

O PC está atrás do roteador de casa; o cliente precisa de um caminho até a porta `API_PORT`. As opções são as
mesmas do nó de inferência, detalhadas em
[`../../inference-node/docs/WINDOWS_NODE.md`](../../inference-node/docs/WINDOWS_NODE.md) (seção 4), trocando a porta 8181 pela 8790:

| Opção | Como fica | Proteção |
|---|---|---|
| **Tailscale** (recomendada) | cliente chama `http://100.x.y.z:8790` pela rede privada do Tailscale | `API_ALLOWED_IPS=100.64.0.0/10` + chave; tráfego cifrado |
| **Cloudflare Tunnel** | `cloudflared` no PC publica `https://worker.seudominio.com` → `http://127.0.0.1:8790` | `API_HOST=127.0.0.1`; só a chave (ou Cloudflare Access) |
| **Port forwarding** | roteador encaminha a porta 8790 para o PC; DNS dinâmico | `API_ALLOWED_IPS=<IP do cliente>` obrigatório; HTTP puro, ou `https://` se o cliente fixar o certificado do worker (seção 7) |

Em todos os casos: `firewall_api.bat` como administrador (Tailscale e port-forward), PC sem suspender,
GPU livre de outros programas. Se o cliente for um site público, prefira Tailscale ou Cloudflare Tunnel:
o port-forward expõe a API em HTTP puro à internet inteira.

Cliente na **mesma rede de casa**: `https://<ip-do-pc>:8790`, criptografado e com o certificado do worker fixado
(seção 7).

---

## 7. HTTPS na rede local

A mesma porta (8790) atende `http://` e `https://`: o worker olha o 1º byte de cada conexão (`0x16` é o começo de
um handshake TLS). Quem já usa `http://` não percebe nada, o túnel continua falando HTTP com `127.0.0.1` e não
precisa de regra nova no firewall. Sem isso, a conversa passa em texto aberto pelo cabo e pelo Wi-Fi.

| | |
|---|---|
| Endereço | `https://<ip-do-pc>:8790` (mesmas rotas, mesma chave) |
| Certificado | próprio (autoassinado), criado na 1ª vez que o worker sobe: `local_data\tls\certificado.pem` (público, pode copiar) e `chave.pem` (privada, **não sai do PC**). EC P-256, válido por 10 anos, para `localhost`, o nome do PC e os IPs que ele tinha ao criar |
| Protocolo | TLS 1.2 ou 1.3, sempre com troca de chaves efêmera (ECDHE): quem gravar o tráfego hoje não decifra depois, nem roubando a `chave.pem` |
| Impressão digital | SHA-256 do certificado. Painel → 🌐 Acesso → **Impressão digital**; `GET /v1/health` → `tls.fingerprint`; log do worker ao iniciar: `HTTPS na mesma porta: https://IP:8790/v1 (certificado próprio, impressão digital AB:CD:…)` |
| Precisa de | o pacote `cryptography` (está no `requirements.txt`: depois de atualizar a pasta, rode o `instalar.bat` da pasta principal de novo). Sem ele, ou com `API_TLS=false`, o worker segue só com HTTP e avisa no log |

Não há autoridade certificadora: o cliente **fixa** este certificado (pinning) e passa a aceitar só ele. Outro
aparelho na rede não consegue se passar pelo worker nem ler a conversa. Dois jeitos de fixar:

1. **Copiar o arquivo** `firebase-worker\local_data\tls\certificado.pem` do PC do worker para o cliente (pendrive,
   pasta compartilhada). É o mais seguro.
2. **Primeiro contato**: o cliente busca o certificado pela rede, compara a impressão digital com a do painel e só
   então guarda. É o que o chat e o cofre do projeto fazem.

curl (o `curl.exe` do Windows também aceita):

```bash
curl -s --cacert certificado.pem -H "Authorization: Bearer $KEY" https://192.168.0.50:8790/v1/models
```

O curl confere também o endereço: se o PC mudou de IP depois de criar o certificado, ele recusa com
`failed to match connection hostname`. Reserve o IP do PC no roteador (reserva de DHCP) ou troque o certificado
(abaixo).

Python (httpx e SDK `openai`). O certificado fixado já identifica o servidor, então o IP não é conferido:

```python
import ssl, httpx
from openai import OpenAI

ctx = ssl.create_default_context(cafile="certificado.pem")   # só aceita este certificado
ctx.check_hostname = False
c = httpx.Client(base_url="https://192.168.0.50:8790", headers={"Authorization": "Bearer SUA_CHAVE"}, verify=ctx)
print(c.get("/v1/health").json()["tls"])   # {"enabled": true, "fingerprint": "AB:CD:…", "lan_require_tls": false}
o = OpenAI(base_url="https://192.168.0.50:8790/v1", api_key="SUA_CHAVE", http_client=httpx.Client(verify=ctx))
```

Primeiro contato em Python (buscar, conferir com o painel e só então guardar):

```python
import hashlib, ssl
pem = ssl.get_server_certificate(("192.168.0.50", 8790))     # ainda sem confiar nele
h = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest().upper()
print(":".join(h[i:i + 2] for i in range(0, 64, 2)))          # tem de ser igual ao painel → 🌐 Acesso
open("certificado.pem", "w").write(pem)                       # só depois de conferir
```

- **Navegador**: `https://IP:8790/healthz` mostra o aviso de certificado não confiável (é autoassinado). É
  esperado; o navegador não é cliente da API.
- **Programas de terceiros** (Cline, Continue, Open WebUI…) em geral não fixam um certificado próprio: na rede de
  casa use `http://` neles, ou o endereço do túnel (já é `https://`, com certificado de autoridade conhecida).

**Configuração** (painel → ⚙ Configuração → API direta; vale no próximo início do worker):

| Variável | Padrão | Efeito |
|---|---|---|
| `API_TLS` | `true` | liga o https na mesma porta (cria o certificado na 1ª vez). `false` = só HTTP |
| `API_LAN_REQUIRE_TLS` | `false` | `true` = `http://` vindo de **outro PC** recebe `403 tls_required`. Continuam com HTTP o próprio PC (`127.0.0.1` ou o IP dele) e o túnel (o ngrok fala com `127.0.0.1`) |

Resposta do `403` (nas rotas da OpenAI vem como `{"error": {"message": …, "type": "permission_error", "code": "tls_required"}}`):

```json
{"error": "tls_required", "detail": "este worker só aceita https:// da rede local (API_LAN_REQUIRE_TLS=true)"}
```

**Trocar o certificado** (vazou a `chave.pem`, o IP mudou e o curl reclama, ou outro motivo): pare o worker, apague
a pasta `local_data\tls` e inicie de novo. Os clientes que fixaram o antigo passam a recusar o servidor (é a
proteção funcionando): copie o certificado novo para eles. No chat do projeto, clique no cadeado do cartão do PC e
confirme a impressão digital nova.

---

## 8. Erros comuns

| Sintoma | Causa | Correção |
|---|---|---|
| Conexão recusada / timeout de outra máquina | firewall do Windows, porta não encaminhada, Tailscale desligado, `API_HOST=127.0.0.1` | `firewall_api.bat` como admin; teste local em `127.0.0.1:8790`; `API_HOST=0.0.0.0` |
| `401` | chave errada ou header ausente | `Authorization: Bearer <API_KEY>` com a chave do `worker.env` |
| `403` | IP do cliente fora de `API_ALLOWED_IPS` | ajuste (com Tailscale é o IP 100.x.y.z) |
| `403 tls_required` | `API_LAN_REQUIRE_TLS=true` e o cliente veio de outro PC por `http://` | use `https://` com o certificado fixado (seção 7) |
| curl `(60)` com `https://` | sem `--cacert certificado.pem`, certificado diferente do fixado, ou IP do PC mudou | seção 7 (conferir a impressão digital; trocar o certificado) |
| `https://` não conecta, `http://` conecta | worker antigo, `API_TLS=false` ou falta o pacote `cryptography` (o log avisa) | atualize a pasta e rode o `instalar.bat` da pasta principal; `API_TLS=true` |
| `503` em todo pedido | motor ainda carregando, ou todos os slots ocupados e fila cheia | veja `/v1/health`; aumente `LLAMACPP_PARALLEL` (se a VRAM permitir) ou `API_MAX_QUEUE` |
| Resposta não lembra da conversa | `codigo_chat` diferente a cada chamada, ou memória apagada | use o mesmo inteiro para a mesma conversa; veja `GET /v1/memory/{chat}` |
| Resposta cortada | atingiu `max_tokens` | aumente `max_tokens` no pedido ou `MAX_TOKENS` no worker |
| "porta em uso" no log do worker | outro programa na 8790 | mude `API_PORT` (e o firewall e a URL do cliente) |
| Chamada síncrona dá timeout no cliente | resposta longa | timeout do cliente ≥ `ENGINE_TIMEOUT_S` (600 s) ou use streaming |

---

## 9. Checklist do cliente

- [ ] Guardar `WORKER_URL` e `WORKER_API_KEY` na configuração do servidor (nunca no frontend).
- [ ] Um `codigo_chat` inteiro e único por conversa (o id da conversa no seu banco serve).
- [ ] `POST /v1/chat` com só a mensagem nova; esperar a resposta antes de enviar a próxima do mesmo chat.
- [ ] Tratar `503` (reenviar após `Retry-After` ou outro worker) e `502 retryable` (reenviar).
- [ ] Timeout do cliente maior que `ENGINE_TIMEOUT_S`, ou streaming para mostrar a resposta aparecendo.
- [ ] Opcional: `DELETE /v1/memory/{chat}` quando o usuário apagar a conversa; `GET` para exibir o histórico.
- [ ] Vários workers: lista de URLs, escolha por `/v1/capacity`, mesmo `codigo_chat` sempre no mesmo worker.
- [ ] Rota de rede até o PC (Tailscale/Tunnel/port-forward) + `firewall_api.bat` + `API_ALLOWED_IPS`.
- [ ] Na rede de casa: `https://` com o `certificado.pem` do worker fixado (seção 7).
