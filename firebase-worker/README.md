# Worker LLM: API para o seu cliente, compatível com a OpenAI, com memória e agente

Programa que roda em quantos computadores com GPU você quiser. Cada instância se identifica com um número
único de 18 dígitos (`worker_llm`), responde com a LLM local (Dolphin Mistral 24B) usando a **memória do
chat** (trocas recentes + trechos antigos relevantes + resumo) e atende tudo por **HTTP**, direto neste PC
ou pela internet via túnel:

| Rota | Para quê | Memória do chat |
|---|---|---|
| `POST /v1/chat {codigo_chat, prompt}` | o seu cliente pergunta e recebe a resposta na hora (ou em streaming SSE) | em disco: `local_data\storage\rag\<codigo_chat>.json` |
| `POST /v1/chat/completions` | formato da OpenAI, para Cline, Continue, Cursor, SDKs | a conversa vem no próprio pedido |
| `POST /v1/agent` | o modelo executa tarefas com ferramentas no PC | a mesma memória por `codigo_chat` |

## API direta (`POST /v1/chat`)

```
 seu cliente ──POST http://<pc>:8790/v1/chat {codigo_chat, prompt}──▶ worker ─▶ memória em disco + LLM local
 seu cliente ◀──────────── 200 {"resposta": "...", "timings": {...}} ─────────┘   (ou SSE: start/delta/done)
```

- `start.bat` → painel → **Iniciar worker**. O log mostra `API direta no ar: POST http://127.0.0.1:8790/v1/chat`.
  Na primeira vez o worker **gera a `API_KEY`** (64 caracteres) e grava no `worker.env`; o cliente envia
  `Authorization: Bearer <chave>`.
- Rotas: `POST /v1/chat` (síncrono ou `"stream": true`), `GET`/`DELETE /v1/memory/<codigo_chat>`,
  `GET /v1/health`, `GET /v1/capacity`, `GET /v1/system` (GPU, VRAM, CPU e RAM deste PC), `GET /v1/volatil`
  (modo volátil, abaixo), `GET /healthz` (sem chave).
- Mensagens do mesmo `codigo_chat` são respondidas uma por vez; chats diferentes em paralelo até os slots do
  motor. Lotou: `503 busy` + `Retry-After`. Configuração na aba **API direta** do painel
  (`API_HOST`, `API_PORT`, `API_KEY`, `API_ALLOWED_IPS`, `API_MAX_QUEUE`, `API_QUEUE_TIMEOUT_S`, `LOCAL_DATA_DIR`).
- Cliente em outra máquina: `firewall_api.bat` como administrador + Tailscale / Cloudflare Tunnel / port-forward.
- **HTTPS na rede local, na mesma porta**: `https://<pc>:8790/v1` funciona junto com `http://` (o worker olha o 1º
  byte de cada conexão). O certificado é próprio, criado em `local_data\tls\` na primeira vez; a impressão digital
  (SHA-256) aparece no painel, aba 🌐 Acesso, para o cliente fixar e conferir. O chat e o cofre de outros PCs passam
  para https sozinhos. `API_TLS=false` desliga; `API_LAN_REQUIRE_TLS=true` faz `http://` vindo de outro PC receber
  `403 tls_required` (o túnel e este PC continuam com http). Guia: `docs/GUIA_API_DIRETA.md#7-https-na-rede-local`.
- **Compatível com a OpenAI**: `GET /v1/models` e `POST /v1/chat/completions` (streaming e tools) com a mesma chave;
  o worker vira um provedor de modelo para Cline, Continue, Cursor, SDK `openai`, Open WebUI etc. De qualquer lugar pelo
  túnel ngrok (`PUBLIC_URL`). Guia passo a passo: `docs/GUIA_API_OPENAI.md`.
- **Modo volátil** (a conversa só na RAM do chat e o cofre): `POST /v1/chat/completions` com o cabeçalho
  `X-Volatil: 1`. O motor recebe `cache_prompt: false` e um slot fixo, que é limpo logo depois da resposta
  (também se o cliente cair). Nada vai para disco nem para o log, e a resposta confirma com `X-Volatil: 1`.
  `GET /v1/volatil` testa se o motor guarda cópias das conversas e lista os avisos do sistema (paginação,
  hibernação, VM). O motor sobe com `--cache-ram 0`; com log detalhado (`-v`, `-lv 4`) o modo é recusado (409).
  Detalhes: `../docs/COFRE.md`.
- **MCP** (Cursor, Claude Desktop): `POST /mcp` na mesma porta e chave; ferramentas `agente_executar`, `dolphin_perguntar`,
  `agente_memoria`, `agente_esquecer`, `agente_status`. Guia: `docs/GUIA_MCP_CURSOR.md`.
- Teste sem escrever código: `.venv\Scripts\python scripts\chat_api.py --chat 1001 "Olá"` (`--stream`, `--memory`, `--forget`, `--health`).

> 📘 Contrato completo, exemplos em curl/Node/Python, fila, vários workers e exposição do PC:
> **[docs/GUIA_API_DIRETA.md](docs/GUIA_API_DIRETA.md)**.

## Agente: tarefas executadas com ferramentas (`POST /v1/agent`)

Na mesma API, o modelo pode **executar tarefas** em vez de só responder: recebe a tarefa, planeja, chama ferramentas
em passos, lê cada resultado, se autoverifica e entrega o resultado. As ferramentas rodam no PC do worker:

| Ferramenta | Faz |
|---|---|
| `shell` · `python` | comandos PowerShell e scripts Python completos (saída e exit code voltam ao modelo) |
| `read_file` · `write_file` · `edit_file` · `list_dir` · `search_files` | arquivos na pasta de trabalho: ler, gravar, substituir trechos, listar e procurar texto (`AGENT_WORKSPACE`; `AGENT_ALLOW_ANY_PATH` libera o disco todo) |
| `http_request` · `web_search` · `fetch_page` | chamar APIs/sites, pesquisar no DuckDuckGo e ler páginas como texto |
| `remember` | anotações duráveis na memória do chat, que voltam em todas as tarefas seguintes |

- Protocolo `<tool_call>{"name","arguments"}</tool_call>` em texto (funciona com qualquer GGUF), geração parada no fim do
  bloco, erros devolvidos ao modelo com orientação, detecção de repetição e de resposta cortada, passos restantes
  informados, compressão do transcrito, autoverificação (podendo conferir com ferramenta), limite de passos com resumo,
  ações de cada tarefa gravadas na memória do chat e freio para comandos catastróficos no `shell` (`AGENT_BLOCKED_COMMANDS`). **Ferramentas do cliente**: declare as suas em `tools`; o worker pausa (`needs_tool`), você executa no
  seu PC e devolve em `/v1/agent/<run_id>/continue`.
- Streaming SSE (`step`, `text`, `tool_call`, `tool_result`, `verify`, `done`) ou JSON com o trace completo (`steps`).
- Teste: `.venv\Scripts\python scripts\chat_api.py --agent --chat 2001 "Crie notas.txt com 3 ideias e me mostre o conteúdo"`.
- Segurança: `shell`/`python` têm os poderes do usuário do Windows. Chave + `API_ALLOWED_IPS`, `AGENT_TOOLS` (tire o que
  não precisa), pasta de trabalho dedicada, `allowed_tools` por pedido. Configuração na aba **Agente** do painel.

> 📘 Endpoints, eventos, ferramentas, segurança, como escrever tarefas e exemplos (curl, Python, Node com ferramenta do
> cliente): **[docs/GUIA_AGENTE.md](docs/GUIA_AGENTE.md)**.

## Como a memória (RAG) funciona

Um arquivo JSON por chat em `local_data\storage\rag\<codigo_chat>.json`:

```json
{"codigo_chat": 1001, "summary": "resumo do que já foi conversado…",
 "turns": [{"doc_id": "abc", "prompt": "…", "resposta": "…", "ts": "…"}], "summarized_upto": 12}
```

Ao responder: as **últimas `RECENT_TURNS` trocas** vão inteiras para a LLM; das mais antigas, até
`RETRIEVE_TOP_K` trechos **relevantes para a pergunta atual** (sobreposição de palavras) entram como
contexto; o **resumo** cobre tudo o que envelheceu. Quando acumulam `SUMMARY_TRIGGER_TURNS` trocas
fora da janela recente, a própria LLM atualiza o resumo. Tudo respeita `MAX_CONTEXT_CHARS`.
`GET /v1/memory/<codigo_chat>` mostra a memória e `DELETE` apaga.

## Instalar (em cada computador)

O servidor é instalado junto com o chat, pelo **`instalar.bat` da pasta principal** (um nível acima desta). Ele
confere a placa, instala o Python 3.12 se faltar, cria o venv desta pasta (`firebase-worker\.venv`), **baixa os
binários CUDA do llama.cpp (0,6 GB) para `llama.cpp\` e o modelo GGUF (13,4 a 18 GB, a versão escolhida pela VRAM)
para `models\` da pasta principal**, usados também pelo chat, e cria o `worker.env` com esse modelo (download
retomável: rodar de novo continua de onde parou). Passo a passo no
[README principal, Passo 2](../README.md#passo-2--instalar-uma-vez). Outra versão do modelo:
`instalar.bat --modelo Q4_K_M` (ou `Q5_K_M`, `Q6_K`, `Q8_0`). O `setup_worker.bat` desta pasta é o nome antigo e só
chama o `instalar.bat`.

Para outro PC, copie a pasta `uncesorend` **inteira** (com `llama.cpp\` e `models\`, para não baixar de novo; as
pastas `.venv` podem ficar de fora) e rode o `instalar.bat` lá: ele recria o que faltar. Instalações antigas, com
`llama.cpp\` e `models\` dentro desta pasta, continuam funcionando: com `LLAMACPP_DIR` e `MODELS_DIR` vazios, o worker
procura primeiro aqui e depois na pasta principal. A identificação `worker_id.txt` é criada no primeiro início.

1. `start_worker.bat` (chamado pelo `start.bat` da pasta principal) abre o **painel local** no navegador (`http://127.0.0.1:8765`), organizado em abas
   (Estado, 🌐 Acesso, Modelo, Configuração por categoria, Perfis, Documentação, Log). Cada campo tem um ícone ⓘ
   que abre a documentação completa: o que faz, valores ideais por tarefa, valor atual e padrão. Nele você:
   - vê o **estado atual**: GPU (VRAM usada/livre), motor pronto ou carregando, worker rodando ou parado,
     modelo padrão e a **configuração efetiva do modelo** (arquivo, slots, contexto, KV,
     temperatura, penalidades, system prompt);
   - **troca o modelo**: a lista traz todos os `.gguf` das pastas em `MODELS_DIR` com tamanho e se
     cabem na VRAM; selecione e clique em **Iniciar worker** (usa o selecionado) ou **Tornar padrão**;
   - **configura tudo** (motor, amostragem, memória/RAG, API, agente, fila) e **Salva** no `worker.env`,
     preservando comentários; vale no próximo início do worker;
   - **Limpar VRAM/RAM**: encerra worker e `llama-server` das pastas do projeto (inclusive órfãos) e, se marcar a opção,
     manda o ComfyUI descarregar os modelos dele; mostra a VRAM antes e depois;
   - acompanha o **log ao vivo** do worker e do motor;
   - na aba **🌐 Acesso**, vê os endereços (internet, rede local e rede local cifrada `https://`), a chave, o modelo
     e a impressão digital do certificado prontos para copiar, testa cada endereço, liga/desliga o túnel
     (`TUNNEL_COMMAND`) e segue o passo a passo do Cline, Continue, Cursor e SDKs;
   - aplica **perfis prontos** por tarefa (atendimento, criativo, preciso/técnico, máxima concorrência,
     placa de 16 GB, memória longa): preenchem o formulário para você revisar e salvar.

   Fechar a janela do `start_worker.bat` encerra painel, worker e motor. Com `AUTO_START_WORKER=true` (o padrão
   numa instalação nova) o start já inicia o worker com o modelo padrão, sem clicar; antes, encerra sobras de outra
   sessão e o `llama-server` do chat deste PC (só os das pastas do projeto: o de outro programa fica);
   com `TUNNEL_COMMAND` preenchido, o painel também liga o túnel público. Passo a passo completo para usar de qualquer
   lugar: `docs/GUIA_API_OPENAI.md`.
   Modo console antigo (menu no terminal): `start_worker.bat --cli` (`--model N`, `--no-menu`).
   Para ter mais modelos na lista, coloque outros `.gguf` em `models\` da pasta principal ou aponte `MODELS_DIR`
   para **várias pastas separadas por `;`** (ex.: `MODELS_DIR=C:/uncesorend/models;D:/meus-ggufs`; caminhos
   relativos partem desta pasta).

Requisitos do PC: Windows 10/11 64 bits, GPU NVIDIA com driver atual (24 GB de VRAM para a Q6_K; com 16 GB o
instalador já escolhe a Q4_K_M e o perfil **Placa de 16 GB**), 32 GB de RAM, 25 GB livres em disco.

Para usar uma LLM que já esteja rodando em outro lugar (qualquer servidor com API compatível com
OpenAI) em vez de subir a própria: `START_ENGINE=false` e `ENGINE_URL=http://host:porta/v1`
(+ `ENGINE_API_KEY` se ela exigir).

## Testar

```
.venv\Scripts\python -m pytest tests            # 110 testes: agente, API (auth, memória, SSE, fila), OpenAI, MCP, modo volátil, HTTPS, painel e documentação
.venv\Scripts\python scripts\chat_api.py --chat 1001 "Olá, quem é você?"          # fala com o worker em execução
.venv\Scripts\python scripts\chat_api.py --chat 1001 --stream "Repita minha primeira pergunta"
.venv\Scripts\python scripts\chat_api.py --agent --tools                                          # ferramentas do agente
.venv\Scripts\python scripts\chat_api.py --agent --chat 2001 "Liste os .txt da pasta de trabalho e some os tamanhos"
```

O `chat_api.py` é um cliente da API (síncrono, streaming, memória, health, agente).

## Paralelismo

Chats diferentes são respondidos ao mesmo tempo até o número de slots do motor (`LLAMACPP_PARALLEL`); o
`llama-server` atende esses pedidos em lote. Mensagens do mesmo `codigo_chat` esperam a anterior terminar
(trava por chat), para a memória não ficar inconsistente. Os pedidos a mais esperam numa fila
(`API_MAX_QUEUE`, `API_QUEUE_TIMEOUT_S`); lotou, a resposta é `503 busy` com `Retry-After`. Para mais
capacidade, aumente os slots (se a VRAM permitir) ou rode o worker em mais PCs.

## Modelo maior que a VRAM

O llama.cpp não recusa um modelo que não cabe na placa: coloca na GPU as camadas que couberem e deixa
o resto na RAM, processado pela CPU (o worker sobe o motor com `-ngl` automático). O arquivo inteiro
fica mapeado em memória, então a RAM precisa comportar o modelo mais o que sobrou da GPU. O custo é
velocidade: cada camada na CPU custa ~10 ms por token, porque os pesos dela são relidos a cada token.

| Situação (RTX 3090, 24 GB) | Onde fica | Velocidade medida |
|---|---|---|
| Q6_K (18 GiB) com a GPU livre | 41 de 41 camadas na GPU | ~36 tok/s |
| Q8_0 (23 GiB) | 35 na GPU, 6 na RAM | 4,5 tok/s |
| Modelo de ~40 GB (ex.: 70B Q4) | metade na RAM | 1 a 2 tok/s (estimativa) |

Funciona, mas para atender fila de usuários é lento demais. Regras práticas: escolha a quantização
que cabe inteira (a aba Modelo do painel mostra "cabe" ou "pode faltar VRAM" com o contexto e slots
configurados), libere a GPU de outros programas antes de iniciar (Limpar VRAM), e confira no log do
motor a linha `offloaded N/41 layers to GPU`: menos de 41 significa camadas na RAM.

**`GPU_OVERFLOW`** (painel → Motor) escolhe o destino do excedente:

| Modo | O que acontece | Velocidade medida (Q8_0 em 24 GB) |
|---|---|---|
| `cpu` (padrão) | camadas excedentes ficam na RAM e são calculadas pela CPU (`-ngl` automático) | 4,5 tok/s |
| `ram` | todas as camadas na GPU (`-ngl 999`); o driver NVIDIA usa a RAM como extensão da VRAM pela PCIe (sysmem fallback) | ~1 tok/s |

O modo `ram` exige, no Painel de Controle NVIDIA → Gerenciar configurações 3D → **CUDA - Sysmem
Fallback Policy = Prefer Sysmem Fallback**; com "No Fallback" a carga falha por falta de memória. Ele
existe para experimentar; a PCIe é mais lenta que a memória da CPU, então na prática o modo `cpu`
rende mais. Nos dois modos a RAM precisa comportar o arquivo inteiro.

## Comportamento em falhas

- Fila cheia ou espera longa demais: `503 busy` com `Retry-After: 5`; o cliente tenta de novo (os SDKs da OpenAI fazem isso sozinhos).
- Motor (LLM) indisponível ou erro durante a geração: `502` com o motivo; no streaming, um evento `error` com o texto
  parcial e `retryable` dizendo se vale tentar de novo.
- Memória ilegível em disco: começa uma nova para o chat e registra aviso no log.
- Motor que caiu: no painel, **Parar** e **Iniciar** o worker sobem o motor de novo (o log mostra o motivo da queda).

## Estrutura

```
firebase-worker/
├─ worker/
│  ├─ main.py            ponto de entrada: sobe o motor e a API
│  ├─ config.py          worker.env + variáveis de ambiente
│  ├─ identity.py        id de 18 dígitos em worker_id.txt
│  ├─ rag.py             memória por chat: carregar, contexto, resumo, recuperação, gravar
│  ├─ llm.py             cliente OpenAI-compatível (resposta completa ou streaming)
│  ├─ api_server.py      API: POST /v1/chat e /v1/agent, memória em disco, SSE, fila e trava por chat
│  ├─ openai_compat.py   GET /v1/models e POST /v1/chat/completions (formato da OpenAI)
│  ├─ mcp_server.py      POST /mcp (ferramentas para Cursor e Claude Desktop)
│  ├─ tls.py             HTTPS na mesma porta: certificado próprio, 1º byte decide TLS ou HTTP
│  ├─ volatil.py         modo volátil (X-Volatil): slot fixo limpo após a resposta, GET /v1/volatil
│  ├─ verificacoes_sistema.py  avisos do Windows para o modo volátil (paginação, hibernação, VM)
│  ├─ sysinfo.py         GPU, VRAM, CPU e RAM deste PC (GET /v1/system)
│  ├─ agent.py           agente: laço pensar → ferramenta → observar → responder, autoverificação, ferramentas do cliente
│  ├─ agent_tools.py     ferramentas do agente (shell, python, arquivos, http_request, web_search, fetch_page)
│  ├─ engine_boot.py     sobe o llama-server local
│  ├─ panel.py           painel local (API JSON + página) · panel_static/index.html (abas, gaveta de documentação)
│  ├─ envfile.py         leitura/escrita do worker.env, esquema dos campos com documentação e perfis por tarefa
│  ├─ model_menu.py      menu de modelo do modo console
│  └─ backends/          disk_storage.py (memória em disco), local_backend.py (testes)
├─ tests/                test_agent.py, test_api.py, test_openai.py, test_mcp.py, test_volatil.py, test_tls.py, test_worker.py, test_panel.py (pytest), integration_local.py (LLM real + backend local)
├─ scripts/              chat_api.py (cliente da API)
├─ docs/GUIA_API_DIRETA.md          como o cliente chama a API direta: endpoints, streaming, exemplos, fila, exposição do PC
├─ docs/GUIA_AGENTE.md              agente: POST /v1/agent, eventos, ferramentas, ferramentas do cliente, segurança, exemplos
├─ docs/GUIA_API_OPENAI.md          usar como provedor OpenAI (Cline, Continue, Cursor, SDKs) e de qualquer lugar (ngrok)
├─ docs/GUIA_MCP_CURSOR.md          MCP para Cursor e Claude Desktop
├─ docs/INTEGRAR_API_AGENTE.md      integrar a API em outro programa ou agente
├─ local_data/           memória por chat (storage\rag\<codigo_chat>.json) e certificado HTTPS (tls\), criados no 1º uso
├─ agent_workspace/      pasta de trabalho do agente (arquivos que ele cria/lê), criada no 1º uso
├─ start_worker.bat · limpar_vram.bat · firewall_api.bat (libera a porta da API)
├─ setup_worker.bat      nome antigo: chama o instalar.bat da pasta principal
└─ worker.env.example · requirements.txt
   (o motor e o modelo ficam em ..\llama.cpp e ..\models, os mesmos do chat; numa instalação antiga, aqui dentro)
```