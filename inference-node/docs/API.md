# Contrato da API do nó de inferência (servidor 1 ⇄ nó)

Base URL: `https://<NODE_DOMAIN>` (ou `http://<ip>` com `NODE_DOMAIN=:80`).
Todas as rotas `/v1/*` e `/metrics` exigem `Authorization: Bearer <WORKER_API_KEY>`
(ou `X-API-Key`). A documentação interativa (OpenAPI) fica em `/docs`.

Fluxo principal:

```
servidor 1 ──POST /v1/jobs──▶ nó (202 queued | 503 busy → tenta outro nó)
servidor 1 ◀──POST callback_url (assinado)── nó   (job.completed | job.failed | job.cancelled)
servidor 1 ──GET /v1/jobs/{id}──▶ nó            (alternativa: polling; resultado fica JOB_TTL_S)
servidor 1 ──GET /v1/health──▶ nó               (a cada poucos segundos: escolher o nó menos carregado)
```

---

## GET /v1/health

Estado do nó e capacidade. O servidor 1 usa `capacity.load` / `capacity.accepting` para escolher o nó.

```json
{
  "status": "ok",                 // ok | starting (modelo carregando) | degraded (motor fora)
  "node_id": "node-1",
  "model": "dolphin",
  "version": "1.0.0",
  "uptime_s": 8641,
  "engine": {"reachable": true, "model_loaded": true, "latency_ms": 3},
  "capacity": {
    "max_active": 16,             // gerações simultâneas no vLLM
    "active": 5,
    "queued": 2,
    "max_queue": 64,
    "available_slots": 11,
    "accepting": true,            // false = fila cheia: use outro nó
    "load": 0.088                 // (active+queued)/(max_active+max_queue)
  }
}
```

`GET /v1/capacity` devolve só o objeto `capacity` (mais barato, sem consultar o motor).
`GET /healthz` (sem autenticação) responde `{"status":"ok"}` para monitores de uptime.

---

## POST /v1/jobs — enviar um job

```json
{
  "job_id": "7f3a…",                       // gerado pelo servidor 1; único; idempotente
  "user_id": "u42",                        // devolvido no callback para identificar o usuário
  "messages": [
    {"role": "system", "content": "Você é um assistente…"},
    {"role": "user", "content": "Olá"}
  ],
  "params": {                              // todos opcionais
    "temperature": 0.15, "top_p": 0.95, "max_tokens": 1024,
    "repetition_penalty": 1.05, "presence_penalty": 0, "frequency_penalty": 0,
    "stop": ["</fim>"], "seed": 42
  },
  "callback_url": "https://servidor1/callbacks/inference",   // opcional
  "priority": 0,                           // -10..10, maior é atendido antes
  "metadata": {"conversation_id": "c9"}    // devolvido sem alteração
}
```

Respostas:

| Código | Significado |
|---|---|
| `202` | aceito: `{"job_id","status":"queued","position":0,"node_id","created":true}` |
| `200` | `job_id` já existia (reenvio): mesmo corpo com `"created": false` |
| `503` | **nó ocupado**. Corpo: `{"error":"busy","capacity":{…}}`, header `Retry-After: 5`. Envie para outro nó |
| `422` | requisição inválida (mensagens vazias, `job_id` com caracteres proibidos, prompt acima de `MAX_PROMPT_CHARS`) |
| `401`/`403` | chave inválida / IP fora da allowlist |

Regras: `max_tokens` é limitado a `MAX_TOKENS_LIMIT`; sem `system` nas mensagens, o nó injeta
`DEFAULT_SYSTEM_PROMPT` se configurado. `job_id` aceita `[A-Za-z0-9_\-:.]`, até 128 caracteres.

---

## GET /v1/jobs/{job_id} — estado / resultado

```json
{
  "job_id": "7f3a…", "user_id": "u42",
  "status": "completed",            // queued | running | completed | failed | cancelled
  "node_id": "node-1",
  "position": null,                 // só quando queued (0 = próximo)
  "created_at": "2026-09-14T12:00:00Z", "started_at": "…", "finished_at": "…",
  "result": {
    "content": "Olá! Como posso ajudar?",
    "finish_reason": "stop",        // stop | length (atingiu max_tokens)
    "usage": {"prompt_tokens": 31, "completion_tokens": 12, "total_tokens": 43, "estimated": false},
    "timings": {"queued_ms": 4, "generation_ms": 610, "tokens_per_second": 19.7},
    "model": "dolphin"
  },
  "error": null,                    // {"code","message","retryable"} quando failed/cancelled
  "metadata": {"conversation_id": "c9"},
  "callback": {"requested": true, "delivered": true, "attempts": 1, "last_error": null, "delivered_at": "…"}
}
```

`404` se o job não existe ou expirou (`JOB_TTL_S`, padrão 1 h).
`GET /v1/jobs?status=queued&limit=100` lista jobs (depuração).

## DELETE /v1/jobs/{job_id} — cancelar

Cancela um job na fila ou em geração (a geração é abortada no vLLM imediatamente).
`200` com o estado; `409` se já terminou; `404` se não existe. Dispara callback `job.cancelled`.

---

## Callback (nó → servidor 1)

`POST <callback_url>` com JSON:

```json
{
  "event": "job.completed",          // job.completed | job.failed | job.cancelled
  "node_id": "node-1",
  "sent_at": "2026-09-14T12:00:01Z",
  "job": { …mesmo objeto de GET /v1/jobs/{id}… }
}
```

Headers: `X-Node-Id`, `X-Job-Id`, `X-Event`, `X-Timestamp` (epoch em segundos),
`X-Signature: sha256=<hex>`.

Assinatura: `HMAC_SHA256(CALLBACK_SECRET, "<X-Timestamp>." + corpo_bruto)`. Verifique
comparando em tempo constante e rejeite timestamps com mais de 5 min de diferença.
Referência: `WorkerPool.verify_callback()` em `client/worker_pool_client.py`.

Entrega: o nó tenta até `CALLBACK_RETRIES + 1` vezes (1, 2, 4, 8, 16 s entre tentativas) enquanto
o servidor 1 não responder 2xx. **Responda 200 rápido** (processe depois). Erros 4xx (exceto 408/425/429)
interrompem as tentativas. Se todas falharem, o resultado continua disponível em `GET /v1/jobs/{id}`
até expirar: trate callbacks como "pode chegar mais de uma vez" e use `job_id` para deduplicar.

Débito de créditos: use `job.result.usage.total_tokens` (ou `completion_tokens`). Quando
`usage.estimated` for `true` (motor sem contagem), o valor é aproximado.

---

## POST /v1/chat/completions — passthrough OpenAI (síncrono ou streaming)

Mesmo formato da API da OpenAI; `stream: true` devolve SSE (`data: {...}` … `data: [DONE]`).
Serve para o servidor 1 mostrar tokens em tempo real ao usuário. Consome um slot de geração:
se `available_slots == 0` responde `503 busy` na hora (não entra na fila). O usage vem no último
chunk (`stream_options.include_usage` é enviado ao motor automaticamente). Campos aceitos:
`messages`, `stream`, `temperature`, `top_p`, `max_tokens`, `repetition_penalty`,
`presence_penalty`, `frequency_penalty`, `stop`, `seed`, `user`.

## GET /v1/models

Lista o modelo servido (`dolphin`).

## GET /metrics

Métricas Prometheus: `node_jobs_total{status}`, `node_generations_active`, `node_jobs_queued`,
`node_job_queue_wait_seconds`, `node_job_generation_seconds`, `node_prompt_tokens_total`,
`node_completion_tokens_total`, `node_callbacks_total{result}`, `node_passthrough_requests_total{result}`.

---

## Escolha de nó e failover (o que o servidor 1 deve fazer)

1. Manter a lista de nós (`url`, `api_key`) em configuração ou banco.
2. A cada ~5 s, `GET /v1/health` em todos; guardar `status` e `capacity`.
3. Ao enfileirar um pedido: ordenar nós com `status == ok` e `accepting == true` por `load`
   crescente; `POST /v1/jobs` no primeiro; se vier `503`, timeout ou erro de conexão, tentar o
   próximo. Se nenhum aceitar, manter o pedido na fila do servidor 1 e tentar de novo em alguns
   segundos.
4. Guardar `(job_id → user_id, node)`. Ao receber o callback, verificar a assinatura, localizar o
   usuário, debitar `usage.total_tokens`, entregar `result.content` ao frontend e seguir para o
   próximo pedido.
5. Se um callback não chegar em `X` minutos, consultar `GET /v1/jobs/{id}` no nó; se `404`
   (nó reiniciou), reenviar o job (mesmo `job_id`) para qualquer nó.

Tudo isso já está implementado em `client/worker_pool_client.py` (`WorkerPool`).
