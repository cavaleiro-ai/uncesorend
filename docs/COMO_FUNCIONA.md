# Como funciona: Dolphin Mistral 24B Venice Edition rodando local

Este documento explica o que cada peça do projeto faz, o caminho que uma mensagem percorre
do navegador até a GPU e de volta, e quanta memória (VRAM, RAM e disco) o modelo exige.
Os números de memória e velocidade foram **medidos nesta máquina** (RTX 3090 24 GB, Ryzen 7 5700X,
128 GB RAM, Windows 10) em 12/09/2026; onde é estimativa, está indicado.

Índice

1. [Visão geral](#1-visão-geral)
2. [O caminho de uma mensagem](#2-o-caminho-de-uma-mensagem)
3. [Componentes](#3-componentes)
4. [Requisitos de memória](#4-requisitos-de-memória)
5. [config.json](#5-configjson)
6. [Operação no dia a dia](#6-operação-no-dia-a-dia)
7. [Problemas comuns](#7-problemas-comuns)
8. [Referências](#8-referências)

---

## 1. Visão geral

São três processos, todos dentro da pasta do projeto, nada instalado no Windows:

```
 navegador                    app\frontend.py                       llama.cpp\llama-server.exe
┌────────────┐  http://127.0.0.1:7860  ┌──────────────────┐  http://127.0.0.1:8080  ┌──────────────────────┐
│ página web │ ◀────────────────────▶ │ FastAPI + httpx  │ ◀────────────────────▶ │ llama.cpp + CUDA 12.4│
│ (chat)     │   fetch /api/chat       │ (Python no .venv)│  POST /v1/chat/completions│ (API OpenAI-compat.) │
└────────────┘                         └────────▲─────────┘   resposta em streaming  └──────────┬───────────┘
                                                │ sobe, monitora e derruba                      │ mmap + cópia p/ GPU
                                        app\launcher.py  ────────────────────────────────────────┤
                                        (iniciado por start_chat.bat)                            ▼
                                                                                 models\*.gguf (13,35 GiB)
                                                                                 RTX 3090: pesos + KV cache
```

| Peça | O que é | Onde vive |
|---|---|---|
| **llama-server** | Motor de inferência do projeto llama.cpp, versão pré-compilada para Windows com CUDA. Carrega o GGUF, faz a inferência na GPU e expõe uma API HTTP compatível com a da OpenAI. | `llama.cpp\` (exe + DLLs) |
| **Modelo GGUF** | Os pesos do Dolphin Mistral 24B, quantizados em Q4_K_M (≈4,86 bits por peso). | `models\` |
| **Frontend** | Página de chat própria (HTML/CSS/JS) servida por FastAPI. O processo Python monta o pedido, chama o servidor e repassa a resposta token a token. | `app\frontend.py` + `app\web\` |
| **Launcher** | Orquestra: checa VRAM, sobe o servidor, espera ficar pronto, sobe o frontend, derruba tudo ao sair. | `app\launcher.py` |
| **Venv** | Python 3.12 isolado com `fastapi`, `uvicorn`, `huggingface_hub` e `httpx`. | `.venv\` |

---

## 2. O caminho de uma mensagem

1. **Você digita e envia.** A página faz `POST /api/chat` ao processo do frontend com o histórico
   da conversa (a última mensagem é a sua) e todas as configurações do painel.

2. **O frontend monta a conversa inteira.** `build_payload()` / `build_messages()` cria a lista no formato OpenAI:
   `[system, user, assistant, user, assistant, ..., user]`. O modelo **não tem memória entre
   requisições**: toda mensagem reenvia o histórico completo. Por isso o contexto (16 384 tokens)
   é o limite do tamanho da conversa.

3. **Requisição HTTP em streaming.** O frontend faz `POST http://127.0.0.1:8080/v1/chat/completions`
   com `"stream": true` usando `httpx`.

4. **O servidor aplica o template de chat.** Com `--jinja`, o llama-server usa o template
   embutido no GGUF (formato Mistral V7-Tekken) e transforma a lista em um texto único:

   ```
   <s>[SYSTEM_PROMPT]…system prompt…[/SYSTEM_PROMPT][INST]…mensagem 1…[/INST]…resposta 1…</s>[INST]…mensagem 2…[/INST]
   ```

5. **Tokenização e reaproveitamento de cache.** O texto vira tokens (tokenizer Tekken,
   131 072 símbolos). Se o começo do prompt é igual ao da requisição anterior do mesmo slot
   (o que acontece numa conversa contínua), o servidor reaproveita o KV cache e só processa os
   tokens novos.

6. **Prefill (leitura do prompt).** Os tokens novos passam pelas 40 camadas em lotes de até
   512 tokens (`n_ubatch`), tudo na GPU. Medido: ~235 tok/s em prompt curto; prompts longos
   ficam bem mais rápidos por token.

7. **Decodificação (geração).** Um token por passada: a GPU calcula a distribuição sobre os
   131 072 tokens possíveis, o amostrador aplica temperature/top-p/repeat penalty e escolhe um.
   Medido: **43 a 47 tokens/s**. O token escolhido volta à entrada e o ciclo repete até o modelo
   emitir fim-de-sequência (`</s>`) ou atingir o limite de tokens.

8. **Streaming de volta.** Cada token sai como um evento Server-Sent Events
   (`data: {"choices":[{"delta":{"content":"…"}}]}`). O frontend repassa cada pedaço à página
   (uma linha JSON por evento), que redesenha a resposta em markdown. O último evento traz
   `timings`, que vira a linha "X tok/s · N tokens · T s" embaixo da resposta.

9. **Histórico.** Fica só no navegador (`localStorage`); dá para exportar/importar em
   Configurações → Backup. O servidor não grava conversas; o log em `logs\llama-server.log` registra apenas
   metadados das requisições (tempos, contagem de tokens). O llama-server sobe com `--cache-ram 0`, então
   também não guarda cópias das conversas num cache de prompts na RAM. Para conversar **sem gravar nada**
   (nem no navegador), use o botão **Conversa só na RAM**: o próprio chat passa para esse modo, a conversa fica
   só na memória da aba e o pedido vai com `ram: true` (abaixo). Para memória travada e janela fora de prints,
   o cofre (`start_cofre.bat`, [COFRE.md](COFRE.md)).

   **Conversa só na RAM (`app\so_ram.py`).** Com `ram: true`, o `/api/chat` nunca manda para um PC da internet
   (só este PC ou a rede de casa) nem para um motor com log detalhado (`-v`, `-lv 4`). Para um `llama-server`
   (este PC ou outro chat `--server-only`): reserva uma vaga ociosa (`GET /slots`), manda `cache_prompt: false`
   com `id_slot` e, no `finally` do gerador, numa thread, troca o conteúdo da vaga por um espaço
   (`POST /completion` com `n_predict: 0`); o `finally` roda também quando a aba fecha no meio, porque o
   Starlette cancela o gerador. Para o worker de outro PC: cabeçalho `X-Volatil: 1`, e a resposta só passa se
   voltar com `X-Volatil: 1`. `GET /api/ram/estado?pc=` diz o que vale com cada PC (garantias, teste do cache
   com texto aleatório, avisos deste PC e do de lá). No navegador a conversa tem `c.ram = true` e fica fora do
   `localStorage`, do Exportar e do título da aba.

---

## 3. Componentes

### 3.1 llama-server (llama.cpp)

**O que é.** llama.cpp é um motor de inferência em C/C++ para modelos no formato **GGUF**, um
container que guarda pesos quantizados, tokenizer, template de chat e metadados num único
arquivo. Aqui usamos a release **b10930** (12/09/2026), binário oficial para Windows x64 com
**CUDA 12.4** (`llama-b10930-bin-win-cuda-12.4-x64.zip` + `cudart-llama-bin-win-cuda-12.4-x64.zip`).
Os DLLs de CUDA (`cudart64_12.dll`, `cublas64_12.dll`, `cublasLt64_12.dll`) vêm no zip, então
não é preciso instalar o CUDA Toolkit; basta o driver NVIDIA (≥ 550).

**Por que binário pré-compilado e não `llama-cpp-python`.** Compilar o backend CUDA no Windows
exige Visual Studio + CUDA Toolkit e leva dezenas de minutos; os wheels prontos do pacote Python
costumam atrasar em relação ao llama.cpp. O binário oficial é atualizado diariamente e testado.

**Flags usadas pelo launcher** (montadas em `build_server_args()`):

| Flag | Valor | Efeito |
|---|---|---|
| `-m` | `models\…Q4_K_M.gguf` | arquivo do modelo |
| `--host` / `--port` | `127.0.0.1` / `8080` | escuta só na máquina local |
| `-c` | `16384` | tamanho do contexto (tokens) reservado no KV cache |
| `-t` | `8` | threads de CPU (só importam para a parte que não vai à GPU) |
| `-fa` | `auto` | Flash Attention: liga se o backend suportar (na 3090, liga) |
| `--jinja` | | usa o template de chat embutido no GGUF |
| `--alias` | `dolphin` | nome do modelo na API (`"model": "dolphin"`) |
| `--log-file` | `logs\llama-server.log` | log da execução (recriado a cada start) |
| `-ngl` | *(omitido = auto)* | ver "fit" abaixo |

**`--fit` (ligado por padrão).** Antes de carregar de verdade, o servidor faz uma passada seca:
projeta quanta memória o modelo + KV cache + buffers vão usar e compara com a VRAM livre.
Na medição: *"projected to use 16098 MiB vs. 23335 MiB of free device memory, will leave 7236 ≥
1024 MiB free, no changes needed"*. Se não coubesse, ele reduziria automaticamente o número de
camadas na GPU (`-ngl`) até caber, mandando o resto para a CPU. Colocar um número fixo em
`n_gpu_layers` no `config.json` desliga esse ajuste.

**Slots.** `n_parallel` fica em auto, o que deu **4 slots com KV cache unificado**: até 4
requisições simultâneas dividem os mesmos 16 384 tokens de contexto. Para um único usuário
isso não muda nada; se quiser garantir os 16k para uma só conversa, use `"-np","1"` em
`extra_server_args`.

**O que o servidor expõe em `http://127.0.0.1:8080`:**

| Rota | Uso |
|---|---|
| `/` | Web UI nativa do llama.cpp (alternativa ao chat) |
| `/health` | `200` pronto, `503` ainda carregando |
| `/v1/models` | metadados do modelo carregado |
| `/v1/chat/completions` | chat (formato OpenAI), com ou sem streaming |
| `/v1/completions`, `/completion` | texto puro, sem template |
| `/props` | parâmetros padrão de geração e do servidor |

### 3.2 O modelo

| Item | Valor |
|---|---|
| Nome | dphn/Dolphin-Mistral-24B-Venice-Edition (Apache 2.0) |
| Base | mistralai/Mistral-Small-24B-Instruct-2501, com fine-tune da Dolphin em parceria com a Venice.ai |
| Parâmetros | 23,57 bilhões |
| Arquitetura | 40 camadas, 32 cabeças de atenção, **8 cabeças de KV** (GQA), `head_dim` 128, `hidden` 5120, FFN 32 768 |
| Vocabulário | 131 072 tokens (tokenizer Tekken) |
| Contexto treinado | 32 768 tokens segundo o GGUF (`n_ctx_train`); o `config.json` do Hugging Face anuncia 131 072, mas acima de 32k a qualidade cai |
| Quantização usada | **Q4_K_M** do repositório `bartowski/cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-GGUF`, 13,35 GiB, 4,86 bits/peso, gerada com imatrix |
| Template | Mistral V7-Tekken (`[SYSTEM_PROMPT]…[/SYSTEM_PROMPT][INST]…[/INST]`) |
| Temperatura recomendada | 0,15 (autor do modelo) |

**Quantização, em uma frase:** os pesos originais são bf16 (16 bits cada, 43,9 GiB); Q4_K_M
guarda a maioria em ~4 bits com fatores de escala por bloco, o que reduz o arquivo para 13,35 GiB
com perda de qualidade pequena. É o ponto de equilíbrio padrão para caber em 24 GB com contexto.

**System prompt.** O autor diz que este modelo é "dirigido pelo system prompt": personalidade,
regras e tom vêm dele; sem system prompt o modelo responde de forma genérica. O campo em
Configurações → Modelo vale para a conversa inteira.

### 3.3 Frontend (`app\frontend.py`)

Página própria em `app\web\` (HTML, CSS e JS puros; markdown com `marked`, sem internet)
servida por FastAPI + uvicorn. Tema escuro monocromático:

| Área | Função |
|---|---|
| Topo | uso do PC ao vivo: GPU (uso e temperatura), VRAM, CPU e RAM. Passe o mouse para ver detalhes (modelo da placa, watts). A temperatura da CPU só aparece com o LibreHardwareMonitor aberto e o servidor web dele ligado (porta 8085) |
| Barra lateral | Novo bate-papo, busca, lista em Fixados · Projetos · grupos · Bate-papos · Arquivadas, Configurações, status do servidor. Botão direito (ou `…`) numa conversa: marcar como não lida, fixar, mudar o nome, adicionar ao projeto, mover para seção, arquivar, apagar. Botão direito numa pasta/grupo: nova conversa ali, renomear, recolher, mover, apagar. Botão direito num espaço vazio da lista: nova pasta de projeto ou novo grupo. Dá para arrastar conversas para pastas e grupos. Pastas e grupos ficam no navegador (`dolphin.groups.v1`) e vão junto no backup de conversas |
| Conversa | sua mensagem em balão à direita; resposta em markdown com blocos de código copiáveis; embaixo: copiar, gerar de novo e "tok/s · tokens · tempo". Passe o mouse na sua mensagem para copiar ou editar |
| Caixa de mensagem | `+` anexa arquivos de texto (ou arraste), seletor de **modo** (presets) e enviar, que vira **parar** durante a geração (Esc também para) |
| Painel à direita | **LLM** (trocar o modelo `.gguf` sem fechar o chat) e todas as configurações, salvas sozinhas em `local_data\chat_settings.json`. Cada campo tem um ícone **?**: passe o mouse (ou toque) para ler uma explicação simples do que ele faz (textos em `HELP`, no `app\frontend.py`) |

Seções do painel: **Modo** (Preciso, Equilibrado, Código, Criativo, Histórias, Mirostat),
**Modelo** (system prompt, temperature, máx. de tokens, seed, memória da conversa), **Amostragem**
(top-k, top-p, min-p, typical-p, top-nσ, min keep, temperatura dinâmica, XTC, Mirostat, ordem
dos samplers), **Penalidades** (repeat, presence, frequency, DRY), **Formato** (paradas, JSON,
JSON Schema, gramática GBNF, logit bias, ignorar EOS), **Sistema** (cache do prompt, n_keep,
tempo máximo, timeout, tamanho do texto, largura, tecla de envio, mostrar tok/s, barra de uso do PC e intervalo de atualização), **Servidor**
(informações do `/props`) e **Backup** (exportar/importar configurações e conversas).

Rotas do processo Python: `/api/config`, `/api/settings`, `/api/status`, `/api/server`,
`/api/system` (uso do PC, lido por `app\sysmon.py` com `nvidia-smi` e chamadas do Windows),
`/api/ram/estado` (o que a conversa só na RAM garante com cada PC) e
`/api/chat` (devolve NDJSON: `delta`, `done` com `timings`, `error`; com `ram: true`, o modo só na RAM). O
navegador nunca fala direto com o llama-server; parar a geração fecha a conexão, e o servidor para de gerar. A
página e os arquivos dela vão com `Cache-Control: no-cache` (o navegador confere a cada carga e pega a versão nova).
O envio da mensagem não usa o evento `submit` do formulário: no envio de formulário o Edge guarda o texto digitado
no banco de preenchimento automático do perfil (arquivo `Web Data`), mesmo com `autocomplete="off"`.

**Onde o modelo roda (este PC ou um dos PCs salvos).** O frontend guarda em `local_data\chat_engine.json`
(`{"default": "local"|id, "pcs": [{"id", "name", "url", "key"}]}`, fora do Git) os PCs com nome; o formato antigo
(`{"mode", "url", "key"}`) é convertido num PC "Outro PC" pelo `common.load_engine()`. **Cada conversa** guarda no
navegador o id do seu PC (`c.pc`) e cada pedido (`/api/chat`, `/api/warmup`, `/api/status?pc=`, `/api/system?pc=`,
`/api/server?pc=`) leva esse id. A função `pick(pc)` devolve o destino: `local` = o `llama-server` deste PC; um id =
o endereço salvo, com `Authorization: Bearer <chave>` e `ngrok-skip-browser-warning: 1`; id apagado = o padrão. Como
cada pedido é independente, conversas em PCs diferentes geram ao mesmo tempo (no navegador, `gens` guarda um
`AbortController` por conversa). A função `probe()` descobre o tipo do outro lado e guarda em `PC_INFO[id]`: se
`GET /props` responde com `default_generation_settings`, é um **llama-server** (outro chat em `--server-only`) e tudo
funciona igual ao local, inclusive o warmup; senão `GET /v1/models` com a chave identifica o **worker** (API
compatível com a OpenAI). Nesse caso o `/api/chat` manda só os campos que o worker repassa ao motor
(`OPENAI_FIELDS`), pede `stream_options.include_usage` e calcula tok/s com `usage.completion_tokens` e o tempo desde
o primeiro token. O `/api/system?pc=` lê o `sysmon` daqui ou repassa o `GET /v1/system` do worker de lá (a barra do
topo mostra o PC da conversa aberta; llama-server sozinho, PC fora do ar ou worker antigo = "sem dados"). 401, 403,
429/503 e falha de conexão viram mensagens simples, com o nome do PC. Rotas dos PCs: `GET /api/engine` (lista; da
chave só vão os 4 últimos caracteres), `POST /api/engine/test {url, key, id?}`, `POST /api/engine/pc
{id?, name, url, key, free_local}` (testa, salva ou cria e, se pedido, fecha o llama-server daqui em outra thread),
`POST /api/engine/pc/delete {id}`, `POST /api/engine/default {pc}` (onde as conversas novas começam e o que o
`start_chat.bat` abre), `POST /api/engine/local/stop` e `POST /api/engine {mode: "local", path?}` (liga o modelo
deste PC pelo `ServerManager.switch`). Chave em branco reaproveita a salva do mesmo PC ou endereço.

**https com os PCs da rede (`app\tls_pc.py`).** O worker atualizado fala https e http **na mesma porta**: ele olha o
1º byte de cada conexão (`0x16` = começo de um handshake TLS) e, se for TLS, cifra a conexão com um certificado
próprio (EC P-256, criado em `local_data\tls\` na primeira vez). Não existe autoridade certificadora no meio: o chat
**fixa** o certificado de cada PC (campo `cert` do PC no `chat_engine.json`). Na abertura (`_subir_para_https()`,
numa thread) e ao testar/salvar, um PC da rede salvo com `http://` que oferece https é testado com o certificado que
apresentou e passa para `https://`; daí em diante `pick()` devolve um `ssl.SSLContext` que só confia naquele
certificado (`verify=` do httpx), e qualquer outro é recusado no handshake. Certificado diferente do salvo vira o
estado `cert` (o chat para de enviar) e só é trocado por `POST /api/engine/pc/tls {id, confiar}`, o cadeado do
cartão, depois que o usuário confirma a impressão digital nova (resposta 409 com a salva e a nova). Endereço
`https://` público (o túnel) é conferido com as autoridades conhecidas (pacote certifi), como qualquer site. A troca de chaves é sempre
efêmera (ECDHE): gravar o tráfego hoje e roubar a chave do certificado depois não decifra nada.

### 3.4 Launcher (`app\launcher.py`)

Sequência ao rodar `start_chat.bat` (o `start.bat` da pasta raiz abre o worker da API, não o chat):

1. Lê `config.json`; confere se `llama-server.exe` e o `.gguf` existem.
2. **Checa as portas**: se a 8080 (servidor) ou a 7860 (chat) estiverem ocupadas por outro programa
   (por exemplo um servidor de desenvolvimento web), usa a próxima porta livre nesta execução e avisa
   quem estava ocupando. O chat passa a apontar para a porta efetiva automaticamente.
3. **Checa a VRAM** com `nvidia-smi` e estima a necessidade (pesos + KV cache + 1 GB). Se a
   VRAM livre estiver abaixo disso, imprime um aviso (o servidor sobe assim mesmo; ver §4.6).
   **Mede a velocidade do disco** lendo um trecho do modelo e estima o tempo de carga; em HD ou USB
   (abaixo de ~400 MB/s) avisa que a carga vai levar minutos e sugere mover `models\` para um SSD.
4. Cria um **Job Object** do Windows com `KILL_ON_JOB_CLOSE` e coloca o `llama-server` nele:
   se o launcher morrer por qualquer motivo, o Windows mata o servidor junto.
5. Sobe o `llama-server` **preso à mesma janela do `start_chat.bat`** (sem console próprio). O
   stderr dele, com logs e erros de CUDA (por exemplo falta de VRAM), vai inteiro para
   `logs\llama-server.log`, recriado a cada start. Fechar a janela no X encerra todos os processos
   ligados a ela, servidor incluído: é a garantia principal contra processo fantasma segurando VRAM;
   o Job Object é a segunda. Se ainda assim sobrar algo (PC travou, processo morto à força),
   `limpar_vram.bat` encerra qualquer `llama-server`/launcher/frontend do projeto.
   Tudo isso fica na classe `ServerManager`, que o chat recebe em `frontend.MANAGER`: a seção
   **LLM** do painel chama `POST /api/model`, que para o servidor, sobe o novo `.gguf` com os mesmos
   parâmetros e, se falhar, explica o motivo (lido do log) e volta ao modelo anterior. Rotas:
   `GET /api/models` (lista da pasta `models`), `POST /api/model`, `GET /api/model/status` e
   `POST /api/models/open-folder`. A troca tem fases em `status.phase`: `free` (servidor fechado,
   espera a VRAM baixar no `nvidia-smi` e guarda `freed_mib`) e `load`. Depois disso o navegador chama
   `POST /api/warmup` com a conversa aberta: o chat aplica o template do modelo (`/apply-template`) e
   manda `/completion` com `n_predict: 0` e `cache_prompt`, só para preencher o cache; a próxima
   mensagem reaproveita esses tokens (medido: depois de ler 2100 tokens, a mensagem seguinte processou só
   14 novos). Se a conversa não couber no contexto do modelo novo, o aviso diz isso e a próxima mensagem
   usa as mais recentes. O mesmo seletor fica na aba **Modelo** do botão de modo. Com "Abrir sempre com
   o modelo escolhido" ligado, `_save_default` troca só a linha `model_file` do `config.json`.
6. Espera `/health` responder `{"status":"ok"}` (até 15 min), mostrando o tempo decorrido e a última
   linha do log a cada 10 s. Se o servidor morrer nesse meio-tempo, mostra o fim do log e a causa
   provável; se ele disser que está escutando mas `/health` não responder como esperado (outro
   programa na mesma porta), para com uma mensagem clara em vez de esperar sem fim.
7. Importa o `frontend` só agora e chama
   `launch()`, que abre o navegador em `http://127.0.0.1:7860` e bloqueia até Ctrl+C.
8. No `finally`, envia `terminate()` ao servidor e espera até 15 s.

Opções: `start_chat.bat --no-browser` (não abre o navegador), `start_chat.bat --server-only`
(só o backend: útil para usar a API de outros programas, a Web UI nativa ou o chat de outro PC),
`--remoto URL` (usa o PC salvo com esse endereço, ou cria um com o IP como nome, e o torna o padrão) e `--local`
(o padrão volta a ser este PC).

**Padrão em outro PC e PC sem modelo.** Se o padrão do `chat_engine.json` é um PC salvo, ou se este PC não tem o
`llama-server.exe` ou o `.gguf` (instalação com `instalar.bat --so-chat`), o `main()` chama `_run_chat_only()`: pula
as checagens de VRAM e disco e não sobe o `llama-server`. Cria o `ServerManager` parado (só se o exe existir), para
o botão **Este PC** poder carregar o modelo depois, e abre o chat. Com o padrão em outro PC a janela mostra o nome,
o endereço e se aquele PC respondeu.

### 3.5 Instalação (`instalar.bat` → `instalar.ps1`) e isolamento

Um instalador só, para o chat e o servidor. O `instalar.ps1` é idempotente: cada passo é pulado se já estiver feito, e
os downloads retomam de onde pararam.

Antes de mudar qualquer coisa no PC, ele mostra o resumo dos Termos de Uso (`TERMOS_DE_USO.md`) e da Licença
(`LICENSE`) e só continua com o aceite (`S` + Enter; `L` abre os dois no Bloco de Notas; `N` sai com código 1). O
aceite vai para `local_data\termos_aceitos.txt` com a versão dos termos (`$TermosVersao`), e o instalador só pergunta
de novo quando essa versão muda. Em instalação automática, `--aceito-termos` ou `UNCESOREND_ACEITO_TERMOS=1` aceitam
sem perguntar; sem teclado (entrada redirecionada ou `-NonInteractive`) e sem essa opção, ele cancela.

1. **Confere o PC:** Windows 64 bits, placa NVIDIA e VRAM (`nvidia-smi --query-gpu=name,memory.total,driver_version`),
   driver (avisa abaixo do 550) e espaço no disco (tamanho do modelo + 2 GB). Sem placa NVIDIA, instala só o chat.
2. **Escolhe o modelo:** o de `--modelo`; senão o que já estiver baixado (`GGUF_FILE` do servidor ou `model_file` do
   chat); senão pela VRAM: 23 000 MiB ou mais → `Q6_K` (18 GB), menos → `Q4_K_M` (13,4 GB).
3. **Python 3.12:** usa o `py -3.12` ou um Python 3.12 instalado; se faltar, baixa o instalador oficial do python.org
   e instala só para o usuário, em silêncio (`InstallAllUsers=0`, sem pedir administrador).
4. **Dois `.venv`:** o do chat (`.venv\`, com o `requirements.txt`: fastapi 0.141.1, uvicorn 0.52.4, huggingface_hub
   1.31.0 com hf_xet, httpx 0.28.1) e o do servidor (`firebase-worker\.venv\`). Um `.venv` copiado de outro PC é
   recriado.
5. **Motor:** procura o `llama-server.exe` em `LLAMACPP_DIR`, no `llama_cpp_dir` do `config.json`, em `llama.cpp\` e
   na pasta antiga `firebase-worker\llama.cpp\`. Se não achar, baixa os dois zips da release `llama_cpp_release` com
   o `curl.exe` do Windows (retomável) e extrai com o `tar.exe` do Windows em `llama.cpp\`.
6. **Modelo:** roda `app\download_model.py --dir models` com `HF_XET_HIGH_PERFORMANCE=1` (várias partes ao mesmo
   tempo). Consulta o tamanho no Hugging Face: se o `.gguf` local já tem o tamanho certo, pula.
7. **Configurações:** cria o `firebase-worker\worker.env` a partir do exemplo, com `GGUF_FILE` = o modelo escolhido
   (e, em placas com menos de 23 000 MiB, os valores do perfil **Placa de 16 GB**), e grava no `config.json` o
   `model_file`, o `models_dir` e o `llama_cpp_dir`, trocando só esses valores, sem reformatar o arquivo. Assim o chat
   e o servidor usam o mesmo motor e o mesmo `.gguf`.

O `instalar-web.ps1` é a versão de um passo (`irm … | iex`): baixa o ZIP do GitHub, copia para `C:\uncesorend` com o
`robocopy` (numa instalação existente, só sobrescreve os arquivos do projeto) e chama o `instalar.ps1`. Numa pasta sem
aceite registrado (e sem `UNCESOREND_ACEITO_TERMOS=1`), ele pede o aceite dos termos (`S`; `L` abre os textos no
navegador) **antes de baixar**; com o aceite, grava o `local_data\termos_aceitos.txt` com a versão lida do
`instalar.ps1` baixado, e o `instalar.ps1` não pergunta de novo. O arquivo é só ASCII (o `irm | iex` não aceita BOM):
os textos com acento da tela vêm como códigos `\uXXXX`, convertidos na hora pelo `[regex]::Unescape`.

**O que fica onde:** Python e pacotes em `.venv\` e `firebase-worker\.venv\`; binários e DLLs em `llama.cpp\`; modelo
em `models\`; logs em `logs\`. Nada vai para o registro, `%APPDATA%` ou `Program Files`. Fora da pasta só ficam o
Python 3.12, se o instalador precisou instalar (em `%LOCALAPPDATA%\Programs\Python`, removível em **Configurações →
Aplicativos**), e o cache do `huggingface_hub` em `%USERPROFILE%\.cache\huggingface` (metadados pequenos; o GGUF em
si é gravado direto em `models\`). Para desinstalar, apague a pasta.

---

## 4. Requisitos de memória

### 4.1 VRAM medida nesta máquina (Q4_K_M, contexto 16 384)

Valores do log detalhado do `llama-server` (`--verbose`) e do `nvidia-smi`:

| Alocação na GPU | MiB | Observação |
|---|---:|---|
| Pesos do modelo (`CUDA0 model buffer`) | 13 302 | 41 de 41 camadas na GPU; 360 MiB de embeddings ficam mapeados na RAM |
| KV cache (`CUDA0 KV buffer`, f16) | 2 560 | exatamente 160 KiB × 16 384 tokens |
| Buffer de computação (`CUDA0 compute buffer`) | 236 | ativações e logits do lote de 512 tokens |
| Contexto CUDA + sobra do driver | ~260 | não aparece no log; vem da diferença do `nvidia-smi` |
| **Total observado** | **≈ 16 360 MiB (16,0 GiB)** | `nvidia-smi`: 4 325 → 20 686 MiB usados |

A projeção interna do `--fit` foi 16 098 MiB, coerente com a medição. Sobram ~7 GiB numa
3090 de 24 GiB; com 32k de contexto ainda cabe (≈ 18,6 GiB).

### 4.2 A fórmula do KV cache

O KV cache é a memória que cresce com o contexto. Por token:

```
2 (K e V) × 40 camadas × 8 cabeças KV × 128 dims × 2 bytes (f16) = 163 840 bytes = 160 KiB
```

Ou seja, **160 MiB a cada 1 024 tokens** de contexto (f16). Com KV cache quantizado em q8_0
(`"extra_server_args": ["-ctk","q8_0","-ctv","q8_0"]`, exige Flash Attention) cai pela metade
com perda de qualidade desprezível.

| Contexto | KV f16 | KV q8_0 |
|---:|---:|---:|
| 4 096 | 640 MiB | 320 MiB |
| 8 192 | 1 280 MiB | 640 MiB |
| 16 384 (padrão) | 2 560 MiB | 1 280 MiB |
| 32 768 (máximo treinado) | 5 120 MiB | 2 560 MiB |

### 4.3 VRAM por quantização (para escolher outro GGUF)

VRAM ≈ pesos na GPU (arquivo − 0,35 GiB de embeddings) + KV cache + ~0,5 GiB de buffers/driver.
Reserve ainda 0,5 a 1 GiB para o Windows e o monitor.

| Quantização | Arquivo | VRAM @ 8k | VRAM @ 16k | VRAM @ 32k | Cabe em |
|---|---:|---:|---:|---:|---|
| IQ2_M | 7,56 GiB | 8,9 | 10,2 | 12,7 | 12 GB (qualidade bem menor) |
| Q3_K_M | 10,69 GiB | 12,1 | 13,3 | 15,8 | 16 GB |
| IQ4_XS | 11,88 GiB | 13,3 | 14,5 | 17,0 | 16 GB @ 8k, 24 GB |
| **Q4_K_M (usado)** | **13,35 GiB** | **14,8** | **16,0 (medido)** | **18,5** | **24 GB** |
| Q5_K_M | 15,61 GiB | 17,0 | 18,3 | 20,8 | 24 GB |
| Q6_K | 18,02 GiB | 19,4 | 20,7 | 23,2 (use KV q8_0) | 24 GB, contexto ≤ 16k |
| Q8_0 | 23,33 GiB | 24,7 | 26,0 | 28,5 | não cabe em 24 GB; parte vai para a CPU |
| bf16 (original) | 43,92 GiB | ~46 | ~47 | ~50 | 2× 24 GB ou GPU de 48 GB+ |

Valores em GiB; os da linha Q4_K_M @ 16k são medidos, os demais são calculados pela fórmula.

**Q6_K medida (12/09/2026, 16k, KV q8_0):** 41 de 41 camadas na GPU; pesos 17 917 MiB, KV cache
1 360 MiB, buffer de computação 236 MiB; projeção do `--fit`: **19,5 GiB** (19 513 MiB), sobrando
3,8 GiB. Cabe também com 32k de contexto em KV q8_0. Velocidade ainda não medida (teste interrompido).

**Rodando a Q8_0 nesta placa.** Os pesos sozinhos ocupam ~23,0 GiB, mais do que sobra numa 3090
depois do Windows e do monitor. O `--fit` vai deixar algumas camadas na CPU em qualquer configuração,
e cada camada na CPU custa caro (a geração espera por ela a cada token). Para minimizar o
transbordo, use contexto pequeno e KV cache q8_0 no `config.json`:

```json
"model_file": "cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q8_0.gguf",
"ctx_size": 8192,
"extra_server_args": ["-ctk", "q8_0", "-ctv", "q8_0"]
```

Projeção do `llama-fit-params` nesta máquina: **35 de 41 camadas na GPU** com 16k (36 com 8k),
ou seja, 6 camadas (~3,5 GiB de pesos) ficam na RAM.

**Medido em 12/09/2026** (Q8_0, 16k, KV q8_0, ComfyUI aberto ocupando ~4 GB de VRAM):

| Item | Valor |
|---|---|
| Carga | 10 s (arquivo em cache) |
| Geração | **4,5 tok/s** (contra 45 tok/s da Q4_K_M inteira na GPU) |
| Prompt | 40 tok/s |
| VRAM | 23,9 de 24,5 GiB (cheia) |
| RAM do llama-server | 25,6 GB de working set, 22,4 GB de commit |

A geração é 10× mais lenta porque cada token tem de atravessar as camadas na CPU (limitadas
pela banda da memória DDR4) e, com a VRAM lotada e o ComfyUI residente, o driver ainda pagina
memória de vídeo para a RAM. Com o ComfyUI fechado a expectativa é de 8 a 10 tok/s (não medido).
Confira as camadas efetivas rodando `llama.cpp\llama-fit-params.exe -m models\…Q8_0.gguf -c 16384 -ctk q8_0 -ctv q8_0 -fa on`.
Se a diferença de qualidade para a Q6_K (que cabe inteira e deve render ~35 tok/s) não for
perceptível no seu uso, a Q6_K é a escolha mais rápida.

**Resposta curta para esta máquina (RTX 3090, 24 GiB): o modelo como está configurado precisa
de ~16 GiB de VRAM, e 18,5 GiB se subir o contexto para 32k.**

### 4.4 RAM

| Situação | Medido / estimado |
|---|---|
| Processo `llama-server` com tudo na GPU | **13,7 GB de working set** e **16,9 GB de commit** (medido). O working set é quase todo o arquivo GGUF mapeado em memória (`mmap`): são páginas de cache de arquivo que o Windows pode descartar; o commit inclui a reserva que o driver WDDM mantém para poder despejar VRAM para a RAM |
| Frontend (Python) | 0,15 GB de working set, 0,6 GB de commit (medido) |
| Launcher | desprezível |
| **Recomendação prática** | **≥ 32 GB de RAM** no sistema para rodar confortável ao lado de navegador e outros programas; o mínimo funcional é ~20 GB livres (commit). Nesta máquina há 128 GB, com 57 GB livres mesmo com o ComfyUI aberto |
| Sem GPU (só CPU) | o modelo inteiro precisa estar na RAM: ~17 GiB (pesos 13,35 + KV 2,5 + buffers) para 16k de contexto. Velocidade estimada em DDR4 dual channel: 2 a 4 tokens/s (não medido) |
| Offload parcial | a fração das camadas que ficar na CPU sai da VRAM e entra na RAM na mesma proporção; a velocidade cai para perto da CPU pura, porque cada token espera as camadas lentas |

### 4.5 Disco

| Item | Tamanho |
|---|---:|
| `models\` (Q4_K_M) | 13,35 GiB |
| `llama.cpp\` (binários + DLLs CUDA) | 1,1 GiB |
| `.venv\` | 0,3 GiB |
| **Total** | **≈ 15 GiB** (mais 13 a 18 GiB por quantização extra que baixar) |

### 4.6 E quando não cabe?

1. O `--fit` reduz as camadas na GPU até sobrar 1 GiB; as restantes rodam na CPU. Funciona, mas
   a velocidade despenca (cada token passa pelas camadas lentas).
2. No Windows (WDDM) a VRAM é virtualizada: se outro programa, como o ComfyUI, estiver com VRAM
   alocada mas ociosa, o driver **pagina essa memória para a RAM** e o `llama-server` consegue
   a VRAM inteira. Foi o que aconteceu na medição: o ComfyUI aparecia com 19,5 GB e mesmo assim o
   modelo rodou 100 % na GPU a 47 tok/s. O problema é quando os dois trabalham ao mesmo tempo:
   ficam se despejando mutuamente e ambos ficam lentos.
3. Se aparecer `CUDA out of memory`, diminua `ctx_size`, ative KV q8_0 ou troque para um GGUF menor.

---

## 5. config.json

| Chave | Padrão | Descrição |
|---|---|---|
| `model_repo` | bartowski/… | repositório Hugging Face de onde `download_model.py` baixa |
| `model_file` | …Q4_K_M.gguf | nome do arquivo em `models_dir`. O instalador grava a versão escolhida pela placa; para outra: `instalar.bat --modelo Q5_K_M` |
| `models_dir`, `llama_cpp_dir` | `models`, `llama.cpp` | pastas relativas à raiz |
| `llama_cpp_release` | `b10930` | tag da release do llama.cpp que o `instalar.ps1` baixa |
| `server_host`, `server_port` | `127.0.0.1`, `8080` | endereço do llama-server. Use `0.0.0.0` para expor na rede local (sem autenticação!) |
| `ctx_size` | `16384` | contexto em tokens; cada 1k custa 160 MiB de VRAM (f16) |
| `n_gpu_layers` | `"auto"` | `"auto"` deixa o `--fit` decidir; um número (ex. `99`) força e desliga o ajuste |
| `threads` | `8` | threads de CPU |
| `flash_attn` | `"auto"` | `"on"`, `"off"` ou `"auto"` |
| `extra_server_args` | `[]` | qualquer flag extra do `llama-server`, ex. `["-ctk","q8_0","-ctv","q8_0"]` ou `["-np","1"]` |
| `frontend_host`, `frontend_port` | `127.0.0.1`, `7860` | endereço do chat |
| `open_browser` | `true` | abrir o navegador ao subir |

---

## 6. Operação no dia a dia

- **Iniciar o chat:** `start_chat.bat` (o `start.bat` abre o worker da API). Primeira carga do dia demora o tempo de ler o modelo do disco; depois o
  Windows mantém o arquivo em cache e o servidor fica pronto em ~10 s (medido).
- **Parar:** Ctrl+C na janela do launcher, ou simplesmente fechar a janela. O servidor morre junto.
- **Ver o que o servidor está fazendo:** janela do `llama-server` ou `logs\llama-server.log`
  (tempos por requisição, tokens/s, avisos). Para log completo, adicione `"--verbose"` em
  `extra_server_args`.
- **Usar a API de outro programa** (enquanto o `start_chat.bat` está aberto): qualquer cliente
  compatível com OpenAI funciona com `base_url = http://127.0.0.1:8080/v1` e qualquer `api_key`.

  ```bash
  curl http://127.0.0.1:8080/v1/chat/completions -H "Content-Type: application/json" -d "{\"model\":\"dolphin\",\"messages\":[{\"role\":\"user\",\"content\":\"Oi\"}],\"temperature\":0.15}"
  ```

- **Web UI nativa do llama.cpp:** `http://127.0.0.1:8080` (funciona em paralelo ao chat).
- **Trocar de modelo já baixado:** com o chat aberto, botão do modo → aba **Modelo** (ou Configurações → LLM).
  O chat libera a VRAM, carrega o novo e faz ele ler a conversa aberta, sem fechar a janela.
- **Baixar outra quantização:** liste as opções com `.venv\Scripts\python app\download_model.py --list`,
  edite `model_file` em `config.json` e rode `.venv\Scripts\python app\download_model.py`. Depois
  escolha o arquivo na aba **Modelo** (ou reabra o `start_chat.bat`).
- **Conversas:** ficam só no navegador; exporte em Configurações → Backup para guardar ou levar a outro PC.
  O que não pode ficar gravado vai na **Conversa só na RAM** (no próprio chat, some ao fechar a aba) ou no cofre
  (`start_cofre.bat`, janela própria com memória travada).
- **Usar o modelo de outros PCs:** Configurações → LLM → **Adicionar PC**, nome, endereço (`http://IP:8790/v1` do
  worker, ou `http://IP:8080` de outro chat em `--server-only`) e chave → **Testar** → **Salvar e usar nesta
  conversa**. Cada conversa escolhe o seu PC (botão do modo → aba **Modelo**) e várias respondem ao mesmo tempo.
  Com o worker atualizado, o endereço vira `https://` sozinho e a conversa vai criptografada pela rede (cartão do PC
  com 🔒 **criptografada**; confira a impressão digital com a aba 🌐 Acesso do painel de lá). Num PC sem placa,
  instale só o chat com `instalar.bat --so-chat`. Detalhes em
  [CHAT_LOCAL.md](CHAT_LOCAL.md#usar-o-modelo-de-outros-pcs).
- **Atualizar o llama.cpp:** mude `llama_cpp_release` em `config.json`, apague a pasta
  `llama.cpp\` e rode `instalar.bat` (o servidor usa o mesmo motor: feche-o antes).

---

## 7. Problemas comuns

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Chat mostra "Servidor offline" | o launcher não está rodando, ou o servidor ainda está carregando | rode `start_chat.bat`; clique em "Atualizar status" após alguns segundos |
| Launcher fica minutos em "aguardando /health" | modelo em disco lento (HD externo/USB: 18 GB levam 3-4 min) ou outro programa na porta 8080 respondendo no lugar do servidor | veja o aviso de velocidade do disco; mova `models\` para um SSD ou aponte `models_dir` para ele; a porta ocupada agora é desviada automaticamente |
| Servidor encerra logo após carregar | falta de VRAM (outro programa na GPU) | o launcher mostra o fim de `logs\llama-server.log`; libere a VRAM (`limpar_vram.bat comfy`) ou reduza `ctx_size` |
| Aviso de VRAM insuficiente no launcher | outro programa (ComfyUI, jogo, navegador com aceleração) ocupa a GPU | feche/descarregue o outro programa para velocidade total (§4.6) |
| Geração muito lenta (< 10 tok/s) | parte das camadas foi para a CPU, ou disputa de VRAM com outro programa | veja `offloaded X/41 layers` no log com `--verbose`; libere VRAM ou reduza `ctx_size` |
| `CUDA out of memory` / servidor fecha na carga | `n_gpu_layers` fixo alto demais ou contexto grande demais | volte `n_gpu_layers` para `"auto"`, reduza `ctx_size` ou use KV q8_0 |
| Resposta cortada no meio | atingiu "Máx. de tokens" ou o contexto encheu | aumente o slider; para conversas longas, limpe o histórico ou suba `ctx_size` |
| Porta em uso | outro serviço em 8080 ou 7860 | o launcher usa a próxima porta livre sozinho e avisa; para fixar, mude `server_port` / `frontend_port` |
| Erro de DLL ao abrir o `llama-server` | driver NVIDIA antigo (< 550) ou zip do cudart não extraído | atualize o driver; apague `llama.cpp\` e rode `instalar.bat` |
| O instalador para no download do modelo | queda de conexão | rode o `instalar.bat` de novo; o download retoma de onde parou |
| "certificado diferente do salvo" num PC da rede | o worker de lá recriou o certificado (reinstalado, pasta `local_data\tls` apagada) ou outro aparelho está se passando por ele | confira a impressão digital na aba 🌐 Acesso do painel de lá e clique no cadeado do cartão do PC; se nada mudou lá, não aceite |

---

## 8. Referências

- Modelo: https://huggingface.co/dphn/Dolphin-Mistral-24B-Venice-Edition
- GGUFs (bartowski): https://huggingface.co/bartowski/cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-GGUF
- Base Mistral Small 24B 2501: https://huggingface.co/mistralai/Mistral-Small-24B-Instruct-2501
- llama.cpp: https://github.com/ggml-org/llama.cpp (releases: https://github.com/ggml-org/llama.cpp/releases)
- Documentação do `llama-server`: https://github.com/ggml-org/llama.cpp/tree/master/tools/server
- Formato GGUF: https://github.com/ggml-org/ggml/blob/master/docs/gguf.md
