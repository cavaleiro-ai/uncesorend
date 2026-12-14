# Checklist do worker LLM

Histórico do que foi feito e verificado no worker (API direta, agente, MCP e API compatível com a OpenAI).
Legenda: ✅ feito e verificado · ⬜ depende de você

## Base

- ✅ **Identificação única de 18 dígitos** (`worker_llm`): gerada com `secrets` na primeira execução, gravada em `worker_id.txt` e reutilizada nas próximas (cada PC tem a sua).
- ✅ **Responder com a LLM local** (llama-server subido pelo próprio worker, ou `ENGINE_URL` de um nó/VPS).
- ✅ **Memória por chat (RAG)**: trocas recentes + trechos antigos relevantes + resumo automático, com limite de contexto (`test_summary_and_retrieval`).
- ✅ **Menu de modelo na inicialização** (23/09/2026): `start_worker.bat --cli` lista os `.gguf` de `models\` (tamanho, se cabe na VRAM livre, qual é o padrão).
- ✅ **Painel local** (23/09/2026): `http://127.0.0.1:8765` com estado (GPU, motor, worker, configuração efetiva), lista de modelos com VRAM, formulário completo do `worker.env` com documentação em cada campo, perfis por tarefa, limpar VRAM/RAM e log ao vivo.
- ✅ `llama-server` preso à janela do worker (fecha junto) + Job Object; `limpar_vram.bat` (nesta pasta) para órfãos.
- ✅ Pasta **autossuficiente**: binários do llama.cpp em `llama.cpp\`, modelo em `models\`, venv, logs e configuração.

## F. API direta (09/11/2026)

A pedido: o cliente fala com o worker **direto por HTTP**. `BACKEND=api` é o padrão do `worker.env` e do
`worker.env.example`.

- ✅ `worker/api_server.py`: `POST /v1/chat` (síncrono ou SSE `start/delta/done/error`), `GET`/`DELETE /v1/memory/<chat>`,
  `GET /v1/health`, `GET /v1/capacity`, `GET /healthz`. Chave `Authorization: Bearer <API_KEY>` (gerada e gravada no
  `worker.env` no 1º início), `API_ALLOWED_IPS`, fila com `API_MAX_QUEUE`/`API_QUEUE_TIMEOUT_S` → `503 busy` + `Retry-After`,
  trava por `codigo_chat` (mesmo chat um por vez; chats diferentes em paralelo até os slots). Só biblioteca padrão + httpx.
- ✅ Memória por chat em disco (`worker/backends/disk_storage.py`: `local_data\storage\rag\<chat>.json`), com o
  RAG (trocas recentes + trechos antigos + resumo).
- ✅ `worker/llm.py` ganhou `chat_stream()` (SSE do llama-server) para o streaming da API.
- ✅ Painel: opção `api` em BACKEND, aba **API direta** (7 campos com documentação), perfil "API direta",
  estado da API (URL, respondendo/fora do ar, ativos/fila/respondidos) na aba Estado.
- ✅ `scripts/chat_api.py` (cliente de linha de comando: síncrono, `--stream`, `--memory`, `--forget`, `--health`),
  `firewall_api.bat` (libera a porta), `docs/GUIA_API_DIRETA.md` (contrato, exemplos curl/Node/Python, fila, vários
  workers, exposição do PC), READMEs atualizados.
- ✅ 18 testes novos em `tests/test_api.py`: **45/45 passando** no total (auth e IP, chat + memória + delete, resumo
  automático, system_prompt por pedido, validação, SSE, erro da LLM no SSE e no síncrono, fila cheia → 503, mesmo chat
  serializado × chats paralelos, timeout da fila, delete com chat ocupado, Settings, geração da chave, caminhos vazios).
- ✅ Teste real neste PC (modelo pequeno SmolLM2, GPU com 22 GB ocupados por outro programa): API no ar em 6 s; chat
  síncrono em 1,1 s; streaming; memória com 2 trocas lida na 2ª mensagem; 401/400/404 corretos; `API_KEY` de 64
  caracteres gravada no `worker.env`; worker encerrado sem processo órfão, portas 8790/8182 liberadas.
- ✅ `worker.env` migrado: `BACKEND=api`, seção API acrescentada, e os caminhos antigos do Desktop em
  `MODELS_DIR` corrigidos para a pasta nova do projeto (backup em `worker.env.bak-2026-11-09`).
- ✅ Correção de tabela: linha vazia em `LOCAL_DATA_DIR=` / `LLAMACPP_DIR=` / `MODELS_DIR=` agora vale como padrão
  (antes virava a pasta atual do processo).

### Para você fazer

1. 🔲 `start.bat` → **Iniciar worker**; copiar a `API_KEY` do `worker.env` (painel → Configuração → API direta) para o seu servidor.
2. 🔲 Cliente em outra máquina: `firewall_api.bat` como administrador e um caminho de rede até o PC (Tailscale,
   Cloudflare Tunnel ou port-forward); preencher `API_ALLOWED_IPS`.
3. 🔲 Chamar `POST /v1/chat` no seu servidor (exemplos em `docs/GUIA_API_DIRETA.md`).

## G. Agente: tarefas executadas com ferramentas (09/11/2026)

A pedido ("implemente para funcionar como agente, com o máximo de inteligência"): `POST /v1/agent` na API direta.
O modelo recebe uma tarefa, planeja, chama ferramentas em laço, observa os resultados, se autoverifica e responde.

- ✅ `worker/agent.py`: laço ReAct com protocolo `<tool_call>{"name","arguments"}</tool_call>` em texto (independe do
  template do GGUF; o do Dolphin Venice não tem marcadores nativos de ferramenta), geração parada no fim do bloco
  (`stop`), parser tolerante (sem fechamento, cercas ```, JSON bruto, formato OpenAI, arguments em string), erros de
  formato e ferramenta desconhecida devolvidos ao modelo (3 seguidos encerram), detecção de chamada repetida,
  compressão dos resultados antigos quando o transcrito passa de `AGENT_CONTEXT_CHARS`, **autoverificação** no fim
  (confirma com OK ou corrige/continua, uma vez por tarefa), limite de passos com resumo honesto (`status max_steps`),
  **ferramentas do cliente** (pausa em `needs_tool`, retoma em `/v1/agent/<run_id>/continue`, TTL), memória por chat
  (tarefa + resposta final entram no RAG), eventos para streaming e trace completo (`steps`).
- ✅ `worker/agent_tools.py`: `shell` (PowerShell UTF-8), `python` (script completo, PYTHONPATH na pasta de trabalho),
  `read_file`/`write_file`/`list_dir` (presos a `AGENT_WORKSPACE`, salvo `AGENT_ALLOW_ANY_PATH`), `http_request`
  (JSON formatado, HTML→texto, allowlist de hosts), `web_search` (DuckDuckGo HTML + lite, links decodificados),
  `fetch_page` (HTML→texto sem dependências). Tempo limite, truncamento início+fim e erros legíveis em todas.
- ✅ API: `POST /v1/agent` (síncrono ou SSE: `start, step, text, tool_call, tool_result, verify, format_error,
  max_steps, needs_tool, done, error`), `GET /v1/agent/tools`, `GET /v1/agent/<run_id>`, `POST /v1/agent/<run_id>/continue`;
  campos `max_steps`, `verify`, `allowed_tools`, `tools` (do cliente), `workspace`, `system_prompt`, `temperature`,
  `max_tokens`. `GET /v1/health` mostra o agente. Correção de tabela: o SSE do chat agora transmite de verdade
  (antes acumulava tudo antes de enviar).
- ✅ Painel: aba **Agente** (14 campos documentados), perfil "Agente autônomo", linha do agente na aba Estado.
  `worker.env` e `worker.env.example` com a seção `AGENT_*`. `scripts/chat_api.py --agent` (passos ao vivo,
  `--tools`, `--continue`). `docs/GUIA_AGENTE.md` (endpoints, eventos, ferramentas, segurança, como escrever tarefas,
  exemplos em curl/Python/Node com ferramenta do cliente).
- ✅ 16 testes novos em `tests/test_agent.py`: **61/61 passando** no total (parser, laço com LLM roteirizada, verificação
  que corrige, erros de formato/ferramenta/repetição, limite de passos, compressão de contexto e subpasta, filtro de
  ferramentas, ferramentas reais de arquivo/python/shell/HTTP contra servidor local, parser do DuckDuckGo, API HTTP
  síncrona e SSE, ferramenta do cliente com pausa e continuação, agente desligado, erro da LLM, Settings).
- ✅ **Teste real com o Dolphin Mistral 24B (Q4_K_M) rodando só em CPU** neste PC (GPU estava ocupada por outro programa;
  motor com `-ngl 0`, 1 slot, 8k de contexto; carga do modelo em 155 s pelo disco D: a 128 MB/s):
  - Tarefa "crie teste.txt com 'olá agente' e diga quantos arquivos há na pasta": plano em texto → `write_file` → `list_dir`
    → resposta correta → autoverificação "OK". 2 chamadas de ferramenta, 77 s no total (4 gerações em CPU).
  - Tarefa "use python para contar os caracteres de teste.txt": `python` (abriu o arquivo e imprimiu `len`) → "10" (correto:
    'olá agente' tem 10 caracteres em 11 bytes) → "OK". 51 s.
  - Tarefa "use o shell para criar a pasta relatorios com data.txt contendo a data de hoje e confirme": `shell` com PowerShell
    (`New-Item` + `Get-Date` + `Set-Content`) → `list_dir` → resposta detalhada → "OK". Arquivo criado com `09/11/2026`. 149 s.
  - A primeira versão do parser rejeitou código Python com escapes inválidos no JSON (`\'`, `\d`), como o modelo costuma
    escrever; corrigido com decodificação tolerante (quebras de linha reais, escapes inválidos, cercas ```), dica de formato
    no prompt e teste automatizado. Depois disso, 3 de 3 tarefas concluídas sem erro de formato.
  - Worker encerrado sem processo órfão, portas liberadas. `web_search` e `fetch_page` testados contra a internet real
    (DuckDuckGo devolveu resultados corretos; example.com virou texto limpo).
  - Na GPU do outro PC (RTX 24 GB) cada passo leva de 3 a 10 s em vez de 15 a 40 s; a lógica é a mesma.

### Para você fazer

1. 🔲 No outro PC: copiar a pasta `uncesorend` inteira, `instalar.bat`, `start.bat` (o worker inicia sozinho); `scripts\chat_api.py --agent --tools` para conferir.
2. 🔲 Decidir `AGENT_TOOLS` e `AGENT_WORKSPACE` (aba Agente do painel): com `shell`/`python` o agente faz tudo o que o seu
   usuário do Windows faz. Mantenha a chave fora do frontend e, se expuser à internet, use Tailscale + `API_ALLOWED_IPS`.
3. 🔲 Primeiras tarefas pelo `chat_api.py --agent --url http://<ip-do-outro-pc>:8790 --key <API_KEY> ...` deste PC; depois
   integrar no seu cliente seguindo `docs/GUIA_AGENTE.md` (e `tools` do cliente se quiser que ele aja neste PC).

## H. Inteligência extra do agente e memória (RAG) atualizada (09/11/2026)

Revisão pedida ("verifique se tem mais alguma coisa para acrescentar na inteligência do agente; depois atualize as
documentações e o RAG"). Acrescentado e testado:

- ✅ **Ferramentas novas**: `edit_file` (substituição exata de trecho; `find` único ou `all=true`; erros orientam a usar
  `read_file`), `search_files` (texto/regex em arquivos da pasta de trabalho, `arquivo:linha: trecho`, ignora binários,
  `.git`, `.venv`, `node_modules`) e `remember` (anotação durável na memória do chat, executada pelo próprio agente).
- ✅ **Memória (RAG)**: `Turn.meta` com as ações de cada tarefa do agente (`write_file(a.txt)`, `shell(...)`), mostradas junto
  das trocas anteriores e incluídas no resumo; `notes` (anotações do `remember`, até 50, sem duplicar) injetadas em todo
  contexto; recuperação de trechos antigos por **BM25** (termos raros pesam mais) em vez de contagem simples de palavras;
  leitura compatível com arquivos antigos (sem `meta`/`notes`). `GET /v1/memory/<chat>` já devolve os campos novos.
- ✅ **Laço**: "Passos restantes: N" em cada retorno e regra de orçamento no prompt; dica explícita quando uma ferramenta
  falha; detecção de geração cortada por `max_tokens` (`finish_reason=length`) com orientação para dividir o conteúdo e
  aviso em `warnings` quando a resposta final foi cortada; autoverificação pode usar ferramenta para conferir.
- ✅ **Freio para o catastrófico**: `AGENT_BLOCKED_COMMANDS` (regex separadas por `;`, padrão cobre `format`, `diskpart`,
  `shutdown`, `Stop/Restart-Computer`, `bcdedit`, `reg delete HKLM/HKCR/HKU`, `vssadmin delete`, `cipher /w` e apagar a
  raiz de um disco com `Remove-Item/rm/rmdir/rd/del`); o `shell` recusa e explica ao modelo. Teste garante que comandos
  normais (`rm -r build`, `del *.tmp`, `Remove-Item relatorios\velho.txt`) continuam passando.
- ✅ Painel: campo `AGENT_BLOCKED_COMMANDS` documentado na aba Agente; `AGENT_TOOLS` com as 11 ferramentas no padrão,
  no `worker.env`, no `worker.env.example` e no perfil "Agente autônomo".
- ✅ 5 testes novos: **66/66 passando** (edit_file/search_files/bloqueio, padrões catastróficos × normais, remember + ações
  na memória + dicas de passos/falha + anotações no contexto da tarefa seguinte, geração cortada, BM25 + notas + compatibilidade).
- ✅ Docs: `docs/GUIA_AGENTE.md` (ferramentas, inteligência, segurança, dicas, configuração), `docs/GUIA_API_DIRETA.md`
  (formato da memória com `notes`/`meta`), `README.md`.
- ✅ **Teste real (Dolphin 24B Q4_K_M em CPU, 09/11/2026)** das novidades: tarefa "troque porta=8080 por 9090 em config.ini com
  edit_file, confirme lendo e anote com remember" → `edit_file` (1 ocorrência) → `read_file` → `remember` → resposta → "OK",
  98 s; arquivo alterado corretamente e anotação gravada em `notes`. Tarefa seguinte do mesmo chat, sem ferramentas
  ("qual é a porta padrão segundo suas anotações?") → "A porta padrão do projeto é 9090." em 12 s: a anotação voltou pelo
  contexto. A memória mostra `meta.actions` = `edit_file(config.ini); read_file(config.ini); remember(...)`.

## I. Servidor no PC da 3090 e MCP para o Cursor (25–26/11/2026)

- ✅ Worker instalado em `C:\uncesorend\firebase-worker` no PC servidor (RTX 3090, 64 GB), 70 testes OK lá.
- ✅ `POST /mcp` (worker/mcp_server.py) com 5 ferramentas, progresso em SSE e ping; 4 testes em tests/test_mcp.py.
- ✅ Teste real com o SDK oficial `mcp` 2.3 deste PC para o da 3090: tarefa do agente com 3 ferramentas em 5,5 s.
- ✅ `%USERPROFILE%\.cursor\mcp.json` deste PC aponta para o `/mcp` do PC servidor.
- ⬜ Início automático do worker com o Windows e desligar a suspensão no PC da 3090 (feitos pelo usuário).

## J. API compatível com a OpenAI (26/11/2026)

- ✅ `GET /v1/models` e `POST /v1/chat/completions` (worker/openai_compat.py): streaming, tools com ida e volta, erros no formato
  OpenAI, ping no silêncio para proxies; agente e MCP recusam pedidos vindos de túnel (`API_PUBLIC_AGENT=false`). 9 testes.
- ✅ PC da 3090: `LLAMACPP_CTX_TOTAL=65536` (2 slots de 32k), 19,5 GB de VRAM. Teste real com o SDK `openai` pela rede:
  chat 1,0 s, streaming 0,4 s, tool call `get_weather` + resposta com o resultado, tool call em streaming.
- ✅ Endereço público via ngrok: `https://SEU-DOMINIO.ngrok-free.dev/v1` (config em `C:\uncesorend\ngrok\ngrok.yml`
  no PC da 3090). Teste com o SDK pela internet ok; sem chave 401; agente 403.
- ✅ Painel: aba 🌐 Acesso (endereços, chave, modelo, teste público, ligar/desligar túnel, passo a passo dos clientes),
  chip "internet" no cabeçalho, `PUBLIC_URL` e `TUNNEL_COMMAND`; o painel liga o túnel ao abrir e, com
  `AUTO_START_WORKER`, encerra sobras (painel/worker/llama-server antigos) antes de iniciar. 3 testes novos.
- ✅ PC da 3090: `start.bat` → navegador com o painel, worker e túnel sobem sozinhos. Testado pela internet.
- ✅ Cursor grátis recusa modelo próprio no Agent/Edit: documentado o Cline (OpenAI Compatible) como alternativa.
- ✅ Skill `dolphin-api` do Claude Code (~/.claude/skills) com o passo a passo de conexão e manutenção.
- ⬜ Atalho do `start.bat` em `shell:startup` e suspensão em "Nunca" no PC da 3090 (feito pelo usuário).

## K. Modo volátil para o cofre do chat (08/12/2026)

- ✅ `X-Volatil: 1` em `POST /v1/chat/completions` (worker/volatil.py): slot fixo, `cache_prompt: false`, slot limpo
  logo depois da resposta (também se o cliente cair), nada em disco nem no log; `GET /v1/volatil` com garantias,
  limites e avisos do Windows (worker/verificacoes_sistema.py); motor com `--cache-ram 0`; log detalhado = 409.
  17 testes em tests/test_volatil.py.
- ✅ PC da 3090: instalado e testado ao vivo com o cofre deste PC pela rede de casa.
- ✅ Desde 08/12/2026 o botão "Conversa só na RAM" do chat usa este mesmo modo no próprio navegador (app/so_ram.py);
  o cofre abre só pelo `start_cofre.bat`. Nada mudou no worker.

## L. HTTPS na rede local (08/12/2026)

- ✅ worker/tls.py: `https://` na mesma porta 8790 (o 1º byte decide TLS ou HTTP), certificado próprio EC P-256 criado em
  `local_data\tls\` na 1ª vez, TLS 1.2/1.3 com ECDHE, `close_notify` no fim, OpenSSL apaga o texto decifrado dos
  buffers. `API_TLS` (padrão true) e `API_LAN_REQUIRE_TLS` (padrão false: com true, http de outro PC = 403
  `tls_required`). `GET /v1/health` traz `tls`. Painel → 🌐 Acesso: endereço https, impressão digital e teste.
  12 testes em tests/test_tls.py (110 no total).
- ✅ Chat (app/tls_pc.py): PCs da rede passam para https sozinhos com o certificado fixado; cadeado no cartão; outro
  certificado bloqueia a conversa até o usuário conferir e aceitar. Cofre: só manda a conversa depois de conferir o
  certificado fixado; 8 testes novos (48 no total).
- ✅ PC da 3090 (backup em `_backup_antes_tls`): 37 testes OK lá; certificado criado (impressão digital
  conferida na aba 🌐 Acesso). Deste PC: conversa sem rastro por https em 1,0 s, streaming, http na mesma porta,
  outro certificado recusado; cofre real por https com o certificado fixado ok; painel testa os três endereços.
- ⬜ Reabrir o `start_chat.bat` deste PC (feito pelo usuário): o PC salvo passa para https sozinho.
