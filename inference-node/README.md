# Nó de inferência: Dolphin Mistral 24B em VPS Ubuntu com 2× RTX 3090

Este é o **servidor 2** da sua arquitetura: recebe jobs de prompt do seu servidor 1 por API,
gera a resposta com o modelo nas duas GPUs e devolve o resultado ao servidor 1 por callback
assinado. Para escalar, instale este mesmo pacote em outro VPS e cadastre a URL/chave do novo
nó no servidor 1: ele passa a distribuir entre os nós e a usar outro quando um responde "ocupado".

```
 usuário ─▶ seu frontend ─▶ SERVIDOR 1 (fila, usuários, créditos)
                                 │   POST /v1/jobs  (escolhe o nó menos carregado; 503 = tenta outro)
                                 ▼
                    ┌─────────── NÓ 1 (este pacote) ───────────┐     ┌── NÓ 2 (mesmo pacote) ──┐
                    │ Caddy (TLS) ─▶ gateway (fila/admissão)   │     │            …            │
                    │                 └─▶ vLLM (2× RTX 3090)   │     └─────────────────────────┘
                    └──────────────────────────────────────────┘
                                 │   POST callback_url (HMAC)  → servidor 1 identifica o usuário,
                                 ▼                               debita créditos, entrega ao frontend
```

| Componente | Função | Tecnologia |
|---|---|---|
| **motor** (perfil `llamacpp`, padrão) | `llama-server` com o GGUF **Q6_K** dividido nas 2 GPUs (split de camadas), 8 conversas em paralelo (slots), KV cache q8_0 | `ghcr.io/ggml-org/llama.cpp:server-cuda` |
| **motor** (perfil `vllm`, opcional) | vLLM com o modelo FP8 em tensor parallel; maior throughput para dezenas de usuários simultâneos | `vllm/vllm-openai:v0.29.0` |
| **gateway** | API que o servidor 1 chama: jobs com prioridade, fila com limite, `503 busy` quando lota, callbacks assinados com retentativa, streaming, métricas | FastAPI (Python 3.12) |
| **Caddy** | HTTPS automático (Let's Encrypt) e proxy para o gateway | `caddy:2` |
| **client/** | biblioteca de referência para o servidor 1 (escolha de nó, failover, verificação de callback) + exemplo funcional | Python/httpx |

Modelo padrão: **`cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q6_K.gguf`** (bartowski,
18 GiB, ~9 GiB por GPU), servido pelo llama.cpp. É o mesmo arquivo do chat local, então o comportamento
é idêntico. Para trocar de quantização basta mudar `GGUF_FILE` no `.env` e rodar
`scripts/download_model.sh`. O perfil `vllm` (FP8 oficial, 24 GB) fica disponível para quando a
demanda simultânea justificar: troque `COMPOSE_PROFILES`, `ENGINE_KIND` e `ENGINE_URL` no `.env`.

---

> 📘 Guias completos: **[docs/INSTALACAO_VPS.md](docs/INSTALACAO_VPS.md)** (instalação passo a passo no VPS),
> **[docs/GUIA_SERVIDOR1.md](docs/GUIA_SERVIDOR1.md)** (como o servidor 1 usa as APIs, fila de usuários, créditos)
> **[docs/WINDOWS_NODE.md](docs/WINDOWS_NODE.md)** (rodar o nó no seu PC Windows, sem Docker, e expor para o VPS)
> **[docs/RELATORIO_CUSTOS.md](docs/RELATORIO_CUSTOS.md)** (capacidade medida, custo por token, lucro por máquina; `scripts/cost_model.py`)
> **[docs/RELATORIO_Q6K.md](docs/RELATORIO_Q6K.md)** (as mesmas contas só com a Q6_K)
> e **[docs/COMPARATIVO_API_VS_VPS.md](docs/COMPARATIVO_API_VS_VPS.md)** (pagar a API por token × alugar VPS: ponto de equilíbrio por volume).

## 1. Instalar em um VPS (Ubuntu 22.04/24.04, 2× RTX 3090)

```bash
# no VPS, como root
git clone <seu repositório> inference-node   # ou copie esta pasta via scp
cd inference-node
sudo bash install.sh
```

O `install.sh` é idempotente e faz: pacotes básicos → driver NVIDIA (se faltar; pede reboot) →
Docker → NVIDIA Container Toolkit (testa a GPU dentro de um container) → firewall `ufw` (22/80/443)
→ cria `.env` com uma `WORKER_API_KEY` aleatória → `docker compose up -d` → espera o modelo carregar
→ imprime a URL e a chave para cadastrar no servidor 1.

Primeira subida: o instalador baixa o GGUF Q6_K (19 GB) para `models/` e o `llama-server` carrega
em 1 a 3 min. Se já tiver o arquivo (é o mesmo de `uncesorend\models\` no seu PC), pode copiá-lo com
`scp` para `inference-node/models/` e o download é pulado. No perfil `vllm`, o modelo FP8 (24 GB)
vai para o volume `hf_cache`.

**TLS:** aponte um DNS (ex.: `node1.seudominio.com`) para o IP do VPS e, no `.env`, defina
`NODE_DOMAIN=node1.seudominio.com` e `ACME_EMAIL=voce@dominio.com`; `docker compose up -d` reinicia o Caddy
com certificado automático. Sem domínio, `NODE_DOMAIN=:80` serve HTTP puro: use só dentro de VPN
ou rede privada, e restrinja com `ALLOWED_IPS=<ip do servidor 1>`.

Teste de ponta a ponta no próprio VPS:

```bash
bash scripts/smoke_test.sh                 # ou: bash scripts/smoke_test.sh https://node1.seudominio.com CHAVE
python3 scripts/benchmark.py --url http://127.0.0.1 --key CHAVE --jobs 16
```

## 2. Integrar o servidor 1

Contrato completo em [docs/API.md](docs/API.md). Em resumo:

| Chamada | Uso |
|---|---|
| `GET /v1/health` | a cada ~5 s por nó: `status` e `capacity.load/accepting` para escolher o nó |
| `POST /v1/jobs` | envia `{job_id, user_id, messages, params, callback_url, priority, metadata}`; `202` aceito, `503` ocupado |
| callback | o nó faz `POST callback_url` com o resultado (`usage` para débito), assinado com HMAC |
| `GET /v1/jobs/{id}` | polling ou recuperação se o callback falhar |
| `DELETE /v1/jobs/{id}` | cancelar |
| `POST /v1/chat/completions` | streaming token a token (OpenAI-compatível) |

Se o servidor 1 é em Python, copie `client/worker_pool_client.py` e use `WorkerPool`:

```python
pool = WorkerPool([NodeConfig("https://node1…", "chave1"), NodeConfig("https://node2…", "chave2")],
                  callback_secret="segredo")
await pool.start()
res = await pool.submit_job({...})          # escolhe o menos carregado; failover automático em 503/timeout
WorkerPool.verify_callback(secret, body, headers)   # no endpoint de callback
```

Em outra linguagem, implemente os mesmos passos (seção "Escolha de nó e failover" do API.md).
`client/example_server1.py` é um servidor 1 mínimo e funcional que mostra o fluxo inteiro,
inclusive o débito de créditos por tokens.

## 3. Escalar: adicionar um VPS

1. Instale este pacote no novo VPS (`sudo bash install.sh`). Defina `NODE_ID=node-2` no `.env`.
2. Cadastre a URL e a `WORKER_API_KEY` do novo nó no servidor 1 (lista de nós do `WorkerPool`).
3. Pronto: o servidor 1 passa a escolher pelo `load` e a usar o outro nó quando um responder `503`.

Não há estado compartilhado entre nós: cada um tem sua fila. O estado de verdade (usuários, créditos,
fila de pedidos) fica no servidor 1, que é quem sabe para qual nó mandou cada `job_id`.

## 4. Configuração (`.env`)

| Variável | Padrão | Efeito |
|---|---|---|
| `COMPOSE_PROFILES` / `ENGINE_KIND` / `ENGINE_URL` | `llamacpp` | qual motor sobe e como o gateway fala com ele |
| `GGUF_REPO` / `GGUF_FILE` | bartowski / Q6_K | arquivo GGUF servido (perfil `llamacpp`) |
| `LLAMACPP_PARALLEL` | `8` | conversas simultâneas (slots) no llama-server |
| `LLAMACPP_CTX_TOTAL` | `131072` | contexto total = slots × contexto por conversa (8 × 16k) |
| `LLAMACPP_KV_TYPE` | `q8_0` | KV cache quantizado (metade da VRAM do f16) |
| `LLAMACPP_SPLIT_MODE` | `layer` | como dividir o modelo entre as GPUs (`row` pode ser mais rápido) |
| `MODEL_ID` / `TENSOR_PARALLEL` / `MAX_MODEL_LEN` / `MAX_NUM_SEQS` | FP8 / 2 / 16384 / 16 | parâmetros do perfil `vllm` |
| `MAX_ACTIVE` | `8` | gerações simultâneas enviadas ao motor (= `LLAMACPP_PARALLEL` ou `MAX_NUM_SEQS`) |
| `MAX_QUEUE` | `32` | jobs em espera; acima disso `503 busy` |
| `MAX_TOKENS_LIMIT` / `DEFAULT_MAX_TOKENS` | `4096` / `1024` | teto e padrão de tokens por resposta |
| `DEFAULT_TEMPERATURE` | `0.15` | recomendado pelo autor do modelo |
| `DEFAULT_SYSTEM_PROMPT` | vazio | aplicado quando o job não traz `system` |
| `JOB_TTL_S` | `3600` | por quanto tempo o resultado fica em `GET /v1/jobs/{id}` |
| `ALLOWED_IPS` | vazio | restringe quem pode chamar (CSV de IPs/CIDRs) |
| `CALLBACK_SECRET` | = API key | segredo HMAC dos callbacks |

Após editar: `docker compose up -d` (recria só o que mudou).

### Capacidade em 2× RTX 3090 (48 GB)

| | llama.cpp Q6_K (padrão) | vLLM FP8 |
|---|---|---|
| Pesos por GPU | ~9 GB | ~12 GB |
| KV cache configurado | 131k tokens (q8_0) ≈ 10 GB | ~16 GB ≈ 100k tokens (f16) |
| Conversas simultâneas | 8 slots de 16k (ajustável) | 16 sequências |
| Velocidade por conversa | ~30 tok/s sozinha; cai com mais slots ativos | menor por conversa, maior no agregado |
| Qualidade | Q6_K (quase sem perda) | ≈ Q8 |

Com split de camadas, cada token passa por uma GPU de cada vez, então a velocidade de uma conversa
isolada é a de uma 3090 (~30 tok/s para Q6_K); os 8 slots são processados em lote, dando um
throughput agregado bem maior. Meça com `scripts/benchmark.py` e ajuste `LLAMACPP_PARALLEL` /
`LLAMACPP_CTX_TOTAL` / `MAX_ACTIVE` para o ponto que equilibra latência por usuário e throughput.
Quando a concorrência passar de ~10 usuários simultâneos com frequência, o perfil `vllm` rende mais.

### Uma única RTX 3090

O pacote funciona igual com uma GPU só: o `llama-server` usa as GPUs que enxergar, e o `-ngl` em
`auto` coloca na GPU o que couber. O que muda é o espaço para KV cache, ou seja, quantas conversas
de que tamanho ficam ativas ao mesmo tempo. Presets prontos (comentados) no `.env.example`:

| Modelo | VRAM dos pesos | Preset para 1 GPU | Conversas simultâneas |
|---|---|---|---|
| Q6_K (padrão) | ~18 GiB | `LLAMACPP_PARALLEL=4`, `LLAMACPP_CTX_TOTAL=32768`, `MAX_ACTIVE=4` | 4 de 8k tokens (ou 2 de 16k) |
| Q4_K_M | ~13 GiB | `GGUF_FILE=…Q4_K_M.gguf`, `LLAMACPP_PARALLEL=8`, `LLAMACPP_CTX_TOTAL=65536`, `MAX_ACTIVE=8` | 8 de 8k tokens |
| vLLM | FP8 não cabe | `MODEL_ID=…-AWQ`, `TENSOR_PARALLEL=1`, `MAX_NUM_SEQS=8` | ~8 |

Se o contexto configurado não couber, o llama.cpp manda parte das camadas para a CPU e continua
funcionando, mas bem mais lento (foi o que aconteceu no seu PC com a Q8_0). Confira com
`docker compose logs llamacpp | grep offloaded`: o ideal é `41/41 layers to GPU`.

## 5. Operação

```bash
docker compose ps                      # estado dos 3 serviços
docker compose logs -f llamacpp        # carga do modelo, erros de GPU (perfil vllm: logs -f vllm)
docker compose logs -f gateway         # jobs aceitos/concluídos/falhos, callbacks
docker compose restart gateway         # após mudar variáveis do gateway
docker compose pull && docker compose up -d   # atualizar imagens
curl -H "Authorization: Bearer $KEY" http://127.0.0.1/metrics   # Prometheus
```

- Os containers reiniciam sozinhos (`restart: unless-stopped`), inclusive após reboot.
- Se o motor reiniciar, os jobs em andamento falham com `retryable: true` (callback `job.failed`)
  e os que ainda estão no gateway continuam; o servidor 1 deve reenviar os que falharam.
- Se o gateway reiniciar, a fila em memória se perde: o servidor 1 detecta por timeout/404 e
  reenvia (mesmo `job_id`).
- O motor só é acessível pelo gateway (rede Docker interna). Só 22/80/443 abertos no firewall.

## 6. Desenvolvimento e testes

```bash
cd inference-node
python -m venv .venv && .venv/Scripts/pip install -r gateway/requirements.txt pytest pytest-asyncio
cd gateway && ../.venv/Scripts/python -m pytest        # 17 testes com motor falso
```

Teste de integração com um motor real (qualquer servidor OpenAI-compatível, ex. llama-server):
`ENGINE_KIND=llamacpp ENGINE_URL=http://127.0.0.1:8080/v1 …` (ver `gateway/tests/integration_local.py`).

## 7. Estrutura

```
inference-node/
├─ docker-compose.yml     motor (llama.cpp GGUF | vLLM) + gateway + Caddy
├─ models/                GGUF servido pelo perfil llamacpp
├─ .env.example           todas as variáveis com comentários
├─ Caddyfile              TLS automático + proxy
├─ install.sh             instalação completa no Ubuntu
├─ gateway/               API (FastAPI): app/{main,jobs,engine,callbacks,auth,models,config,metrics}.py, tests/
├─ client/                worker_pool_client.py (para o servidor 1) + example_server1.py
├─ scripts/               smoke_test.sh, benchmark.py, download_model.sh
├─ windows/               nó no Windows sem Docker: setup_node.bat, start_node.bat, node.env
├─ docs/API.md            contrato da API
├─ docs/INSTALACAO_VPS.md guia passo a passo de instalação no VPS
├─ docs/GUIA_SERVIDOR1.md guia de integração para quem programa o servidor 1
└─ CHECKLIST.md           passos executados e o que falta fazer no VPS
```
