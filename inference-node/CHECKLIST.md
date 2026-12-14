# Checklist do sistema de inferência (servidor 2 + escala horizontal)

Legenda: ✅ feito e verificado nesta máquina · 🔲 para você executar no VPS (comando indicado)

## A. Arquitetura e decisões

- ✅ Definir o papel do nó: recebe jobs do servidor 1, gera e devolve por callback; sem estado de usuários/créditos (ficam no servidor 1).
- ✅ Modelo (a seu pedido): **`cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q6_K.gguf`**, servido pelo `llama-server` (imagem CUDA oficial do llama.cpp) com as 2× RTX 3090 em split de camadas, 8 slots paralelos, KV q8_0. Perfil padrão `llamacpp` no `.env`.
- ✅ Motor alternativo: vLLM v0.29.0 com o FP8 oficial em tensor parallel (perfil `vllm`), para quando a concorrência crescer.
- ✅ Escala: mesmo pacote em N VPS; servidor 1 escolhe pelo `capacity.load` e faz failover em `503 busy` (a "escala vertical" que você descreveu é, tecnicamente, horizontal: mais máquinas iguais).
- ✅ Segurança: chave de API por nó, allowlist de IP opcional, callbacks assinados (HMAC-SHA256 com timestamp), motor só na rede interna do Docker, firewall 22/80/443, TLS automático.

## B. Código do nó (gateway)

- ✅ `POST /v1/jobs` com fila por prioridade, idempotência por `job_id`, limites `MAX_ACTIVE`/`MAX_QUEUE`, `503 busy` + `Retry-After` quando lota.
- ✅ Execução no motor com streaming interno (cancelamento imediato), usage real do motor, timings (fila, geração, tok/s).
- ✅ Callback assinado ao servidor 1 com até 6 tentativas e backoff; resultado também disponível em `GET /v1/jobs/{id}` por `JOB_TTL_S`.
- ✅ `GET /v1/health` / `GET /v1/capacity` com `accepting`, `load`, `available_slots` para o servidor 1 escolher o nó.
- ✅ `DELETE /v1/jobs/{id}` (cancela na fila ou aborta a geração).
- ✅ `POST /v1/chat/completions` passthrough OpenAI (síncrono e SSE) para streaming ao usuário.
- ✅ `GET /metrics` Prometheus.
- ✅ Padrões e limites de geração (`max_tokens`, temperatura 0,15, system prompt padrão) e mapeamento `repetition_penalty`/`repeat_penalty` por tipo de motor.
- ✅ 17 testes automatizados (`gateway/tests/test_gateway.py`) com motor falso: **17/17 passando**.
- ✅ Teste de integração com motor real (llama-server local, modelo Q6_K): **7 blocos, todos OK** (`gateway/tests/integration_local.py`).

## C. Cliente para o servidor 1

- ✅ `client/worker_pool_client.py`: checagem periódica de saúde, ranking por carga, failover em 503/timeout/erro de rede, polling, cancelamento, streaming, verificação de assinatura.
- ✅ `client/example_server1.py`: servidor 1 mínimo funcional (fila → nó → callback → identifica usuário → debita créditos por tokens → resultado para o frontend). Verificado no teste de integração, inclusive com um nó inexistente na lista (failover pulou para o nó bom).
- ✅ `docs/API.md`: contrato completo para portar a outra linguagem.

## D. Infraestrutura

- ✅ `docker-compose.yml` (motor por perfil `llamacpp`/`vllm` + gateway + Caddy) validado com `docker compose config` nos dois perfis.
- ✅ `scripts/download_model.sh` baixa o GGUF com retomada e confere o tamanho (ou aceita o arquivo copiado via `scp`).
- ✅ `Dockerfile` do gateway (python 3.12-slim, usuário sem privilégio, healthcheck).
- ✅ `Caddyfile` (TLS automático, streaming sem buffer, timeout de 900 s).
- ✅ `.env.example` com todas as variáveis comentadas.
- ✅ `install.sh` idempotente (driver → Docker → NVIDIA toolkit → ufw → .env com chave aleatória → up → espera o modelo).
- ✅ `scripts/smoke_test.sh`, `scripts/benchmark.py`, `scripts/download_model.sh`.
- ✅ `README.md` (instalação, integração, escala, configuração, capacidade, operação).
- ✅ Modo **nó no Windows** sem Docker (`windows/setup_node.bat`, `start_node.bat`, `node.env`): mesmo gateway + llama-server CUDA local. **Testado neste PC: os 7 blocos de integração passaram** contra o nó Windows. Guia de exposição para o VPS (Tailscale, Cloudflare Tunnel, port-forward) em `docs/WINDOWS_NODE.md`.
- ✅ `setup_node.bat` autossuficiente para **outro computador**: instala Python 3.12 (winget), recria venv copiado, baixa binários do llama.cpp e o modelo se faltarem, gera `node.env`. **Testado em uma cópia limpa** (sem binários, sem modelo, sem venv): download completo e segunda execução idempotente OK.

## E. Para você executar no VPS (não é possível daqui)

Passo a passo detalhado: [docs/INSTALACAO_VPS.md](docs/INSTALACAO_VPS.md). Integração do servidor 1: [docs/GUIA_SERVIDOR1.md](docs/GUIA_SERVIDOR1.md).
Alternativa sem VPS de GPU: rodar o nó no seu PC Windows e expor para o VPS, [docs/WINDOWS_NODE.md](docs/WINDOWS_NODE.md).

1. 🔲 Provisionar o VPS Ubuntu 22.04/24.04 com 2× RTX 3090 e acesso root/SSH.
2. 🔲 Copiar esta pasta para o VPS: `scp -r inference-node root@IP:/opt/` (ou `git clone`).
3. 🔲 (Opcional, poupa o download) copiar o GGUF que já está no seu PC: `scp "C:\uncesorend\models\cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q6_K.gguf" root@IP:/opt/inference-node/models/`
4. 🔲 `cd /opt/inference-node && sudo bash install.sh` (se instalar driver, faz `reboot` e roda de novo).
5. 🔲 (Recomendado) DNS `node1.seudominio.com` → IP; no `.env`: `NODE_DOMAIN`, `ACME_EMAIL`, `ALLOWED_IPS=<IP do servidor 1>`; `docker compose up -d`.
6. 🔲 `bash scripts/smoke_test.sh` e `python3 scripts/benchmark.py --url http://127.0.0.1 --key CHAVE --jobs 16` para medir a capacidade real.
7. 🔲 No servidor 1: cadastrar URL + `WORKER_API_KEY` do nó; implementar/portar o `WorkerPool` (ou usar o arquivo Python); criar o endpoint de callback com verificação de assinatura; mapear `job_id → usuário`; debitar `usage.total_tokens`.
8. 🔲 Ajustar `LLAMACPP_PARALLEL`/`LLAMACPP_CTX_TOTAL`/`MAX_ACTIVE` conforme o benchmark e o tamanho típico das conversas (ou migrar para o perfil `vllm` se a concorrência crescer).
9. 🔲 Para escalar: repetir os passos 1 a 6 em outro VPS com `NODE_ID=node-2` e cadastrar no servidor 1.
10. 🔲 Opcional: Prometheus/Grafana apontando para `/metrics`; alerta quando `status != ok`.

## F. Observações de projeto

- O nó não persiste a fila em disco (o servidor 1 é a fonte de verdade e reenvia em caso de timeout/404), o que mantém o nó simples e sem banco.
- Um job = uma requisição de chat completa (todo o histórico vai nas `messages`); o nó não guarda conversas.
- Se preferir latência menor para o usuário, use o passthrough streaming para a resposta e o job apenas como registro.
