# Guia de integração do servidor 1 com os nós de inferência

Este documento é para quem vai programar o **servidor 1**: o serviço que recebe os pedidos do
frontend, mantém a fila dos usuários, controla créditos e conversa com os **nós de inferência**
(o programa da pasta `inference-node`, um por VPS). Ele contém tudo o que é preciso para
implementar a integração em qualquer linguagem: contrato das APIs, modelo de dados, regras da
fila, escolha de nó, failover, callbacks assinados, débito de créditos e um checklist.

## 1. Visão geral

```
frontend ──▶ servidor 1 ──POST /v1/jobs──▶ nó A (llama.cpp/vLLM nas GPUs)
                 │  ▲                       nó B …
                 │  └──POST callback_url◀── nó (resultado assinado com HMAC)
                 ▼
          identifica o usuário pelo job_id, debita créditos, entrega ao frontend, próximo da fila
```

Divisão de responsabilidades:

| Servidor 1 (você implementa) | Nó de inferência (já pronto) |
|---|---|
| usuários, créditos, histórico de conversas | gerar texto a partir de `messages` |
| fila global de pedidos e ordem de atendimento | fila interna curta com prioridade e limite |
| escolher o nó e reenviar quando um está ocupado ou cai | dizer se está aceitando (`capacity`) e responder `503` quando lotado |
| receber o callback, verificar a assinatura, debitar, notificar o frontend | entregar o callback com retentativas e manter o resultado por 1 h |
| detectar jobs "perdidos" e reenviar | expor `GET /v1/jobs/{id}` para consulta |

Princípio: **o servidor 1 é a fonte de verdade**. O nó não guarda usuários nem conversas; se ele
reiniciar, o servidor 1 reenvia o que ficou pendente. Cada job é uma requisição de chat completa
(o histórico inteiro vai em `messages`).

## 2. Contrato da API do nó

Base: `https://<url-do-nó>`. Toda rota `/v1/*` exige o header `Authorization: Bearer <API_KEY>`.
Corpos em JSON. Erros de validação voltam `422` com detalhe.

### 2.1 `GET /v1/health` — saúde e capacidade (chame a cada ~5 s por nó)

```json
{
  "status": "ok",                       // "ok" | "starting" (modelo carregando) | "degraded" (motor fora)
  "node_id": "node-1", "model": "dolphin", "version": "1.0.0", "uptime_s": 8641,
  "engine": {"reachable": true, "model_loaded": true, "latency_ms": 3},
  "capacity": {
    "max_active": 8, "active": 3, "queued": 1, "max_queue": 32,
    "available_slots": 5,
    "accepting": true,                  // false = não envie jobs para este nó agora
    "load": 0.1                         // (active+queued)/(max_active+max_queue), 0..1
  }
}
```

`GET /v1/capacity` devolve só `capacity` (mais leve). `GET /healthz` não exige chave (monitoramento).

### 2.2 `POST /v1/jobs` — enviar um pedido

```json
{
  "job_id": "req_01J8…",                // gerado por VOCÊ, único; reenviar o mesmo id é idempotente
  "user_id": "u42",                     // volta no callback; use para achar o usuário
  "messages": [
    {"role": "system", "content": "Você é …"},
    {"role": "user", "content": "…"},
    {"role": "assistant", "content": "…"},
    {"role": "user", "content": "última mensagem"}
  ],
  "params": {"temperature": 0.15, "top_p": 0.95, "max_tokens": 1024,
             "repetition_penalty": 1.05, "stop": [], "seed": null},   // todos opcionais
  "callback_url": "https://servidor1.com/callbacks/inference",        // opcional mas recomendado
  "priority": 0,                        // -10..10; maior passa na frente na fila do nó
  "metadata": {"conversation_id": "c9", "anything": "volta igual"}
}
```

| Resposta | Significado | O que o servidor 1 faz |
|---|---|---|
| `202 {"job_id","status":"queued","position":0,"node_id","created":true}` | aceito | salva `node_id`, marca o pedido como `dispatched` |
| `200 … "created": false` | esse `job_id` já existia no nó | trate como aceito (reenvio duplicado) |
| `503 {"error":"busy","capacity":{…}}` + `Retry-After: 5` | nó lotado | tenta o próximo nó; se nenhum aceitar, o pedido fica na sua fila |
| `422` | corpo inválido | não reenvie; marque como falha de programação |
| `401` / `403` | chave errada / IP bloqueado | erro de configuração |
| timeout / conexão recusada | nó fora do ar | marca o nó como indisponível, tenta o próximo |

### 2.3 Callback — `POST callback_url` (nó → servidor 1)

Headers: `Content-Type: application/json`, `X-Node-Id`, `X-Job-Id`, `X-Event`,
`X-Timestamp` (epoch em segundos), `X-Signature: sha256=<hex>`.

```json
{
  "event": "job.completed",             // "job.completed" | "job.failed" | "job.cancelled"
  "node_id": "node-1",
  "sent_at": "2026-09-14T12:00:01Z",
  "job": {
    "job_id": "req_01J8…", "user_id": "u42", "status": "completed", "node_id": "node-1",
    "created_at": "…", "started_at": "…", "finished_at": "…",
    "result": {
      "content": "texto da resposta",
      "finish_reason": "stop",          // "length" = cortou em max_tokens
      "usage": {"prompt_tokens": 310, "completion_tokens": 122, "total_tokens": 432, "estimated": false},
      "timings": {"queued_ms": 4, "generation_ms": 3900, "tokens_per_second": 31.3},
      "model": "dolphin"
    },
    "error": null,                      // {"code","message","retryable"} em failed/cancelled
    "metadata": {"conversation_id": "c9"}
  }
}
```

Assinatura: `HMAC_SHA256(CALLBACK_SECRET, X-Timestamp + "." + corpo_bruto_em_bytes)`, em hexadecimal,
prefixado por `sha256=`. Compare em tempo constante e rejeite se `|agora − X-Timestamp| > 300 s`.
**Responda `200` em menos de 15 s** (salve e processe depois se precisar). Sem `2xx`, o nó tenta de
novo até 6 vezes (1, 2, 4, 8, 16 s). Portanto: o mesmo callback **pode chegar mais de uma vez**;
deduplique por `job_id`.

### 2.4 `GET /v1/jobs/{job_id}` — consultar

Devolve o objeto `job` acima (com `"position"` quando `queued`). `404` = não existe ou expirou
(1 h após terminar). Use para reconciliação (seção 7) ou como alternativa ao callback (polling).

### 2.5 `DELETE /v1/jobs/{job_id}` — cancelar

`200` com o estado; `409` se já terminou; `404` se não existe. Gera callback `job.cancelled`.

### 2.6 `POST /v1/chat/completions` — streaming token a token (opcional)

Formato idêntico ao da OpenAI (`messages`, `stream: true`, `max_tokens`, `temperature`…).
Resposta SSE: linhas `data: {"choices":[{"delta":{"content":"…"}}]}` … `data: [DONE]`; o último
chunk traz `usage`. Consome um slot: se não houver slot livre responde `503` na hora (não entra na
fila). Bom para mostrar a resposta aparecendo em tempo real; a contabilidade é igual (use `usage`).

## 3. Modelo de dados sugerido no servidor 1

```
nodes
  id            text   ("node-1")
  url           text   ("https://node1.seudominio.com")
  api_key       text
  enabled       bool
  healthy       bool   (atualizado pelo health loop)
  accepting     bool
  load          real
  last_seen_at  timestamp
  failures      int    (consecutivas)

requests   (um por pedido do usuário)
  id              text  (= job_id enviado ao nó; use ULID/UUID)
  user_id         text
  conversation_id text
  messages        json  (o que foi enviado)
  params          json
  status          text  pending | dispatched | completed | failed | cancelled
  node_id         text  (nulo até ser aceito)
  attempts        int   (quantas vezes foi enviado a algum nó)
  priority        int
  created_at, dispatched_at, finished_at  timestamp
  result_text     text
  usage           json  (prompt_tokens, completion_tokens, total_tokens)
  cost            numeric
  error           json

users
  id, credits (numeric), reserved (numeric, opcional), plan/priority
```

Índices úteis: `requests(status, created_at)`, `requests(user_id, status)`, `requests(node_id, status)`.

## 4. Fila de usuários (regras)

1. **Entrada**: ao receber um pedido do frontend, valide o usuário e os créditos
   (`credits > 0`; ou reserve `estimativa = max_tokens × preço` e liquide no fim). Salve o pedido com
   `status = pending` e responda ao frontend na hora com o `request_id` (a resposta chega depois).
2. **Ordem**: FIFO por `created_at`. Prioridade opcional por plano (`priority` maior primeiro);
   passe o mesmo valor em `priority` para o nó.
3. **Justiça**: no máximo `N_POR_USUARIO` pedidos `dispatched` ao mesmo tempo por usuário (1 ou 2).
   Assim um usuário que envia 20 mensagens não bloqueia os outros.
4. **Capacidade**: só despache enquanto algum nó estiver `accepting`. Quando nenhum aceitar, o pedido
   continua `pending` e você tenta de novo no próximo ciclo (1 a 3 s). Mostre a posição ao usuário:
   `posição = quantos pending foram criados antes deste`.
5. **Conclusão**: no callback, marque `completed`, debite, entregue ao frontend e o dispatcher
   naturalmente pega o próximo.

Pseudocódigo do dispatcher (um processo/worker; rode a cada 1 s ou acorde ao chegar pedido/callback):

```
loop:
  refresh_nodes_if_stale()                       # health de cada nó a cada ~5 s
  for req in pending ordered by (priority desc, created_at asc):
      if inflight_count(req.user_id) >= N_POR_USUARIO: continue
      node = pick_node()                         # seção 5
      if node is None: break                     # todos ocupados: espera o próximo ciclo
      outcome = submit(node, req)                # POST /v1/jobs com failover (seção 5)
      if outcome == ACCEPTED:
          req.status = dispatched; req.node_id = node.id; req.attempts += 1; req.dispatched_at = now
      elif outcome == NO_CAPACITY:
          break                                  # deixa pending
      elif outcome == INVALID:                   # 422
          req.status = failed; notify_user(req, "pedido inválido")
  sleep(1)
```

## 5. Escolha de nó e failover

```
pick_node():
  candidatos = nós com enabled e healthy e accepting
  ordenar por load crescente (desempate: available_slots decrescente)
  return primeiro (ou None)

submit(node_inicial, req):
  for node in [node_inicial] + demais candidatos:
      resp = POST node.url/v1/jobs (timeout 10 s)
      if resp is timeout/conexão recusada/5xx: node.failures += 1; if failures >= 2: node.healthy = False; continue
      if resp.status in (200, 202): node.failures = 0; return ACCEPTED
      if resp.status == 503: node.accepting = False; atualize node.load com resp.body.capacity; continue
      if resp.status == 422: return INVALID
      if resp.status in (401, 403): alerta de configuração; continue
  return NO_CAPACITY
```

O health loop (a cada 5 s, em paralelo para todos os nós) atualiza `healthy`, `accepting`, `load`.
Um nó volta a ser usado assim que o health responder `status: ok`.

## 6. Recebendo o callback

Passos, nesta ordem:

1. Ler o **corpo bruto** (bytes) antes de qualquer parser JSON; a assinatura é sobre os bytes.
2. Verificar `X-Timestamp` (≤ 300 s de diferença) e `X-Signature` (HMAC, comparação em tempo constante).
   Se inválido: responder `401` e registrar.
3. Localizar `requests` por `job.job_id`. Se não existir: responder `200` (evita retentativas) e registrar.
4. **Idempotência**: se o pedido já está `completed/failed/cancelled`, responder `200` e não fazer nada.
5. Conforme `event`:
   - `job.completed`: `cost = usage.total_tokens / 1000 × PRECO_POR_1K` (ou só `completion_tokens`);
     em **uma transação**: `users.credits -= cost`, `requests.status = completed`, salvar texto/usage/cost.
     Entregar ao frontend (websocket, SSE, push ou o frontend faz polling em `GET /requests/{id}`).
   - `job.failed` com `error.retryable = true` e `attempts < 3`: voltar para `pending` (será reenviado,
     possivelmente a outro nó). Caso contrário: `failed`, sem cobrança, avisar o usuário.
   - `job.cancelled`: `cancelled`, sem cobrança.
6. Responder `200 {"ok": true}` rapidamente.

Verificação da assinatura em Node.js (Express):

```js
import crypto from "node:crypto";

// registre a rota com o corpo bruto: app.post("/callbacks/inference", express.raw({ type: "*/*", limit: "2mb" }), handler)
export function verifyCallback(secret, rawBody, headers) {
  const ts = headers["x-timestamp"];
  const sig = headers["x-signature"] || "";
  if (!ts || Math.abs(Date.now() / 1000 - Number(ts)) > 300) return false;
  const mac = crypto.createHmac("sha256", secret).update(`${ts}.`).update(rawBody).digest("hex");
  const expected = Buffer.from(`sha256=${mac}`);
  const given = Buffer.from(sig);
  return expected.length === given.length && crypto.timingSafeEqual(expected, given);
}

async function handler(req, res) {
  if (!verifyCallback(process.env.CALLBACK_SECRET, req.body, req.headers)) return res.status(401).end();
  const payload = JSON.parse(req.body.toString("utf8"));
  res.status(200).json({ ok: true });          // responde já; processa em seguida
  await processCallback(payload);              // passos 3 a 5
}
```

Em Python (FastAPI) a função pronta é `WorkerPool.verify_callback(secret, body, headers)` em
`client/worker_pool_client.py`; o arquivo `client/example_server1.py` mostra o fluxo inteiro funcionando.

Envio de job com failover em Node.js:

```js
async function submitJob(nodes, job) {
  const ranked = nodes.filter(n => n.enabled && n.healthy && n.accepting).sort((a, b) => a.load - b.load);
  for (const node of ranked) {
    let r;
    try {
      r = await fetch(`${node.url}/v1/jobs`, {
        method: "POST",
        headers: { "Authorization": `Bearer ${node.apiKey}`, "Content-Type": "application/json" },
        body: JSON.stringify(job),
        signal: AbortSignal.timeout(10_000),
      });
    } catch (err) {                       // timeout, DNS, conexão recusada
      node.failures += 1; if (node.failures >= 2) node.healthy = false;
      continue;
    }
    if (r.status === 202 || r.status === 200) { node.failures = 0; return { node, accepted: await r.json() }; }
    if (r.status === 503) { node.accepting = false; continue; }
    if (r.status === 422) throw new Error(`pedido inválido: ${await r.text()}`);
    continue;                             // 5xx, 401/403: tenta o próximo e registra
  }
  return null;                            // ninguém aceitou: manter na fila do servidor 1
}
```

## 7. Reconciliação (jobs perdidos) e cancelamento

A cada 30 s, para cada pedido `dispatched` há mais de `TIMEOUT_MIN` (ex.: 10 min, maior que a
geração mais longa esperada) sem callback:

```
status = GET node.url/v1/jobs/{id}
  200 completed/failed/cancelled  -> processe como se fosse o callback (seção 6)
  200 queued/running              -> espere mais um ciclo
  404 (nó reiniciou/expirou)      -> req.status = pending (reenvio, mesmo job_id, qualquer nó)
  nó inacessível                  -> req.status = pending
```

Cancelamento pelo usuário: se `pending`, marque `cancelled` localmente; se `dispatched`,
`DELETE node.url/v1/jobs/{id}` e aguarde o callback `job.cancelled` (ou marque na hora).

## 8. Streaming em tempo real (opcional)

Para o usuário ver a resposta aparecendo, o servidor 1 pode chamar `POST /v1/chat/completions`
com `stream: true` no nó escolhido (mesma escolha de nó da seção 5; em `503` tente outro) e repassar
os `delta.content` ao frontend por SSE/websocket. Ao terminar, use `usage` do último chunk para
debitar. Regras da fila continuam valendo (o pedido só é iniciado quando houver slot). Vantagem:
latência percebida menor; desvantagem: uma conexão aberta por resposta e sem retentativa automática.
Uma estratégia comum: streaming para o chat interativo e jobs com callback para tarefas em lote.

## 9. Configuração do servidor 1

```
NODES='[{"id":"node-1","url":"https://node1.seudominio.com","api_key":"…"},
        {"id":"node-2","url":"https://node2.seudominio.com","api_key":"…"}]'
CALLBACK_SECRET=…            # igual ao CALLBACK_SECRET (ou WORKER_API_KEY) do .env dos nós
PUBLIC_URL=https://servidor1.com          # base da callback_url; deve ser alcançável pelos VPS
PRECO_POR_1K_TOKENS=1                     # créditos por 1000 tokens
N_POR_USUARIO=2                           # pedidos simultâneos por usuário
HEALTH_INTERVAL_S=5
RECONCILE_TIMEOUT_MIN=10
DEFAULT_MAX_TOKENS=1024                   # o nó limita a MAX_TOKENS_LIMIT (4096)
```

Adicionar um VPS = acrescentar uma entrada em `NODES`. Nada mais muda.

## 10. Ambiente de desenvolvimento sem VPS

Dá para desenvolver e testar o servidor 1 contra um nó rodando neste PC (o gateway é o mesmo do VPS;
o motor é o llama-server local com o modelo Q6_K):

```powershell
# 1) motor: abre o chat local, que sobe o llama-server na porta 8080 (ou use start.bat --server-only)
C:\uncesorend\start.bat --server-only

# 2) gateway local na porta 8090
cd C:\uncesorend\inference-node\gateway
$env:WORKER_API_KEY="chave-de-teste-local-0123456789"; $env:ENGINE_KIND="llamacpp"
$env:ENGINE_URL="http://127.0.0.1:8080/v1"; $env:MAX_ACTIVE="2"; $env:MAX_QUEUE="2"; $env:TRUST_PROXY="false"
..\.venv\Scripts\python -m uvicorn app.main:create_app --factory --port 8090
```

Cadastre `http://127.0.0.1:8090` com essa chave no servidor 1 em desenvolvimento e use
`http://127.0.0.1:<porta-do-servidor-1>/callbacks/...` como `callback_url`. Com `MAX_ACTIVE=2` e
`MAX_QUEUE=2`, o 5º pedido simultâneo recebe `503`: ótimo para testar a fila e o failover.
O arquivo `gateway/tests/integration_local.py` é um roteiro pronto desses testes.

Cenários que valem teste automatizado no servidor 1:

1. Pedido normal → callback → créditos debitados → frontend recebe.
2. Nó responde `503` → pedido fica `pending` → é despachado quando o nó libera.
3. Dois nós, um fora do ar → tudo vai para o outro; o nó volta e passa a receber.
4. Callback com assinatura inválida → `401`, nada muda.
5. Callback duplicado → segunda entrega não debita de novo.
6. Nó reiniciou (`404` na reconciliação) → pedido reenviado com o mesmo `job_id`.
7. `job.failed` retryable → reenviado; não retryable → usuário avisado, sem cobrança.
8. Usuário com 20 pedidos → no máximo `N_POR_USUARIO` em andamento; outros usuários não esperam por ele.

## 11. Checklist de implementação

- [ ] Tabelas `nodes`, `requests`, campo de créditos em `users`.
- [ ] Health loop (5 s) atualizando `healthy/accepting/load` de cada nó.
- [ ] Endpoint do frontend que cria o pedido (`pending`) após validar créditos e responde o `request_id`.
- [ ] Dispatcher com FIFO + prioridade + limite por usuário + escolha de nó + failover.
- [ ] Endpoint de callback: corpo bruto, HMAC, idempotência, transação de débito, notificação ao frontend.
- [ ] Reconciliação a cada 30 s (`GET /v1/jobs/{id}`, `404` → reenviar).
- [ ] Cancelamento (`DELETE`).
- [ ] Endpoint para o frontend consultar estado/posição/resultado (ou push).
- [ ] Configuração `NODES`, `CALLBACK_SECRET`, `PUBLIC_URL`, preços.
- [ ] Logs por `job_id` e métricas: pedidos por status, tempo na fila, latência, erros por nó.
- [ ] Testes dos 8 cenários acima contra o nó local.

## 12. Erros comuns

| Erro | Causa | Correção |
|---|---|---|
| Assinatura sempre inválida | verificou sobre o JSON re-serializado, não sobre os bytes originais | use o corpo bruto |
| Callback chega mas o nó reenvia | servidor 1 demorou > 15 s ou respondeu != 2xx | responda `200` antes de processar |
| Débito em dobro | sem idempotência por `job_id` | verifique o status antes de debitar; transação |
| Tudo vai para um nó só | `load` não atualizado / não lê `capacity` do `503` | atualize a partir do health e do corpo do `503` |
| Pedidos presos em `dispatched` | sem reconciliação | seção 7 |
| `422` no `POST /v1/jobs` | `messages` vazio, `job_id` com caracteres fora de `[A-Za-z0-9_\-:.]`, `max_tokens` inválido | valide antes de enviar |
| Respostas cortadas | `finish_reason: "length"` | aumente `max_tokens` (limite do nó: 4096) |
