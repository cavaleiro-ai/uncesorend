# Cliente para o servidor 1

- `worker_pool_client.py`: classe `WorkerPool` (asyncio + httpx). Mantém a lista de nós, checa
  `/v1/health` periodicamente, escolhe o nó menos carregado, faz failover em `503`/timeout,
  consulta/cancela jobs, faz streaming e verifica a assinatura dos callbacks. Sem outras dependências.
- `example_server1.py`: servidor 1 mínimo (FastAPI) mostrando o fluxo completo: `/ask` enfileira no
  nó, `/callbacks/inference` recebe o resultado assinado, identifica o usuário, debita créditos por
  tokens e guarda a resposta para o frontend (`/result/{job_id}`); `/stream` mostra tokens em tempo real.

Rodar o exemplo (com um nó em `http://127.0.0.1:8090`):

```bash
NODE_URLS=http://127.0.0.1:8090 NODE_API_KEYS=CHAVE CALLBACK_SECRET=CHAVE PUBLIC_URL=http://127.0.0.1:9000 \
  python -m uvicorn client.example_server1:app --port 9000
curl -X POST localhost:9000/ask -H 'Content-Type: application/json' -d '{"user_id":"alice","message":"Olá"}'
```

Se o servidor 1 não for em Python, use `docs/API.md` como contrato; a lógica de escolha de nó cabe
em poucas dezenas de linhas em qualquer linguagem.
