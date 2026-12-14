# Chat local no navegador

> Chat no navegador, só neste PC. Para a API, o painel e o uso de qualquer
> lugar, veja o [README principal](../README.md). Os números amarelos dos prints são explicados no
> [Passo 10 do README](../README.md#passo-10--chat-no-navegador-opcional).

Roda o modelo [dphn/Dolphin-Mistral-24B-Venice-Edition](https://huggingface.co/dphn/Dolphin-Mistral-24B-Venice-Edition)
inteiramente na sua máquina, com aceleração CUDA (RTX 3090) e um chat web próprio (barra lateral com as conversas, painel com todos os parâmetros).
**Nada é instalado fora desta pasta**: Python em `.venv\`, binários em `llama.cpp\`, modelo em `models\`.

📖 Explicação completa (arquitetura, caminho de uma mensagem, requisitos de VRAM/RAM medidos):
[docs/COMO_FUNCIONA.md](COMO_FUNCIONA.md)

🖧 Versão para servidor (VPS Ubuntu com 2× RTX 3090, API para o seu servidor 1, escala em vários VPS):
[inference-node/README.md](../inference-node/README.md)

🖥️ Sistema independente (não usa nada desta pasta): worker que atende o seu cliente **direto por API HTTP**
(`POST /v1/chat`, memória por chat em disco), **executa tarefas como agente** com ferramentas (`POST /v1/agent`:
shell, Python, arquivos, HTTP, web), com binários e modelo próprios: [firebase-worker/README.md](../firebase-worker/README.md)

## Como funciona

```
start.bat
  └─ app\launcher.py
       ├─ llama.cpp\llama-server.exe  (backend, API OpenAI-compatível em http://127.0.0.1:8080)
       └─ app\frontend.py             (chat em http://127.0.0.1:7860)
```

| Componente | Detalhe |
|---|---|
| Inferência | llama.cpp build b10930, binário CUDA 12.4 (pré-compilado, sem toolchain) |
| Modelo | `bartowski/…Venice-Edition-GGUF`, quantização escolhida pela placa: **Q6_K** (18 GB) com 24 GB de VRAM, **Q4_K_M** (13,4 GB) com menos. É o mesmo arquivo que o servidor usa |
| Contexto | 16 384 tokens (ajustável em `config.json`) |
| Frontend | Página própria (HTML/JS em `app\web\`, servida por FastAPI): streaming, conversas salvas no navegador, presets e todos os parâmetros do llama-server |

## Instalação (uma vez)

```
instalar.bat
```

Instala o chat e o servidor juntos, com **um** motor e **um** modelo usados pelos dois (passo a passo no
[README, Passo 2](../README.md#passo-2--instalar-uma-vez)). Confere a placa, instala o Python 3.12 se faltar (só para o
seu usuário, sem administrador), cria o `.venv` com o `requirements.txt`, baixa os binários do llama.cpp para
`llama.cpp\` e o modelo GGUF para `models\` (download retomável, em várias partes ao mesmo tempo) e grava no
`config.json` o modelo e as pastas. Se cair a conexão, rode de novo. A versão do modelo sai da VRAM (24 GB: Q6_K;
menos: Q4_K_M); para outra: `instalar.bat --modelo Q4_K_M`.

PC que só vai abrir o chat e usar o modelo de **outro PC** (notebook, PC sem placa NVIDIA):

```
instalar.bat --so-chat
```

Faz só o `.venv` com as bibliotecas e não baixa o llama.cpp nem o modelo (14 a 19 GB). Num PC sem placa NVIDIA, o
`instalar.bat` comum já faz isso sozinho.

## Uso

```
start.bat          -> WORKER: abre o painel, carrega a LLM e atende os pedidos pela API
start_chat.bat     -> chat no navegador (http://127.0.0.1:7860); o modelo roda neste PC ou em outro PC
start_cofre.bat    -> cofre: conversa e notas só na RAM, numa janela própria com memória travada
```

`start.bat` apenas chama `firebase-worker\start_worker.bat` (detalhes em [firebase-worker/README.md](../firebase-worker/README.md)).
Não rode os dois ao mesmo tempo: a placa não comporta o modelo carregado duas vezes (ao abrir, o `start.bat` fecha o
modelo do chat deste PC).

O chat (`start_chat.bat`):

1. Sobe o `llama-server` preso à própria janela (log em `logs\llama-server.log`; carga de 1–3 min na primeira vez).
2. Quando o backend responde, abre o navegador em **http://127.0.0.1:7860**.
3. Feche a janela (ou Ctrl+C) para encerrar tudo: o servidor morre junto e a VRAM é liberada.

Se alguma vez sobrar um processo com o modelo na GPU (ex.: o PC travou), rode **`limpar_vram.bat`**:
ele encerra qualquer `llama-server`/launcher/frontend deste projeto e mostra a VRAM depois.
`limpar_vram.bat comfy` também pede ao ComfyUI para descarregar os modelos dele.

Opções do `start_chat.bat`:

| Opção | O que faz |
|---|---|
| `--no-browser` | não abre o navegador sozinho |
| `--server-only` | sobe só o llama-server (API + Web UI nativa em http://127.0.0.1:8080), sem o chat; serve para outro PC usar este modelo |
| `--remoto URL` | abre o chat usando o modelo de outro PC (ex.: `http://192.168.0.50:8790/v1`); não carrega nada na placa daqui. Usa o PC salvo com esse endereço ou cria um (nome = IP; a chave se coloca na tela). Vira o padrão |
| `--local` | conversas novas voltam a começar neste PC (o modelo daqui carrega ao abrir) |

Se a porta 8080 ou 7860 estiver ocupada por outro programa, o launcher usa a próxima livre e avisa; se o modelo
estiver em disco lento (HD externo), avisa o tempo estimado de carga e sugere mover `models\` para um SSD.

Depois de atualizar o projeto (código novo), feche e abra o `start_chat.bat` e recarregue a página (F5). A página
vai com `Cache-Control: no-cache` e o navegador confere se ela mudou; se algum botão novo não aparecer, **Ctrl+F5**.

## Conversa no HD ou só na RAM

As conversas do chat (**Novo bate-papo**) ficam salvas no navegador (`localStorage`), no disco deste PC. O botão
**Conversa só na RAM**, logo abaixo (ou o cadeado no topo, com a barra recolhida), põe **o próprio chat** no modo
só na RAM, na mesma aba:

![Conversa só na RAM no chat](img/chat-so-ram.png)

| Onde | O que acontece | Código |
|---|---|---|
| Navegador | a conversa mora só na memória da aba (`c.ram = true`): fica fora do `localStorage`, do **Exportar** e do título da aba. Fechar ou recarregar apaga (o navegador pergunta antes, com `beforeunload`). Lista própria na lateral (**Só na RAM**), sem pastas, fixar nem arquivar | `app\web\app.js` (`newRamChat`, `saveChats`) |
| Caixa de mensagem | sem corretor do navegador (`spellcheck=false`; o corretor avançado manda o texto para a nuvem), sem tradução automática (`translate="no"`) e com o pedido que Grammarly e LanguageTool respeitam (`data-gramm`, `data-lt-active`). O envio não usa o evento `submit` do formulário: no envio de formulário o Edge guarda o texto no banco de preenchimento automático (arquivo `Web Data` do perfil), mesmo com `autocomplete="off"` | `app\web\app.js` (`ramMode`, `send`) |
| Processo do chat | o texto só passa: nada é gravado nem registrado (o uvicorn roda sem log de acesso). Respostas com `Cache-Control: no-store` | `app\frontend.py` (`/api/chat` com `ram: true`) |
| Modelo deste PC ou outro chat `--server-only` | `cache_prompt: false` numa vaga (slot) reservada para o pedido (`id_slot`). Logo depois da resposta, também se a aba fechar no meio, a vaga é trocada por um espaço (`POST /completion` com `n_predict: 0`). Sem isso a conversa continuaria na vaga: medido no llama-server real, 135 tokens reaproveitáveis antes e 0 depois | `app\so_ram.py` (`reservar_slot`, `limpar_depois`) |
| Worker de outro PC | o pedido vai com `X-Volatil: 1`; o worker não grava, não registra e limpa o motor dele, e responde com `X-Volatil: 1`. Sem a confirmação (worker antigo) a resposta é descartada antes de aparecer | `app\so_ram.py`, [COFRE.md](COFRE.md#do-lado-do-servidor) |
| Rede | nunca pela internet (o túnel passa pelos servidores de outra empresa): só este PC ou um PC da rede de casa, com `https://` quando o worker de lá oferece | `so_ram.bloqueio` |

**A caixa no topo da conversa** (`GET /api/ram/estado?pc=`) mostra o que vale com o PC escolhido: as garantias, o
teste do motor (texto aleatório, nunca conversa de ninguém: se ele guarda cópias num cache de prompts na RAM), os
avisos deste PC (arquivo de paginação sem criptografia, hibernação, dumps de falha; o mesmo teste do cofre) e os do
PC de lá, e o que o navegador não deixa garantir. Com a conversa em andamento ela vira uma linha (**detalhes** abre).
Com log detalhado (`-v`, `-lv 4` ou mais) no motor deste PC ou no worker de lá, ou com um PC da internet, o envio é
bloqueado e a caixa explica o que fazer.

**O que o navegador não deixa garantir:** ele não trava a memória (o Windows pode copiá-la para o arquivo de
paginação), a janela aparece em prints, copiar usa a área de transferência normal, extensões instaladas leem a página
e a economia de memória do navegador pode recarregar uma aba parada há muito tempo (a conversa some). Para isso
existe o **cofre** (`start_cofre.bat`): janela própria, memória travada e zerada, fora de prints, cópia fora do
histórico do Windows, notas de texto e imagens. Comparação, testes e limitações: [COFRE.md](COFRE.md).

O `llama-server` deste PC sobe com `--cache-ram 0` (sem cópias das conversas num cache de prompts na RAM). Para
religar esse cache, ponha `"--cache-ram", "8192"` em `extra_server_args`; a conversa só na RAM e o cofre passam a
avisar.

## Usar o modelo de outros PCs

O chat pode abrir **neste PC** e usar o modelo que roda **em outros PCs** da rede (ou pela internet): por exemplo,
o notebook com o chat e o PC da RTX 3090 com o modelo. Você salva quantos PCs quiser, cada um com um **nome**, e
**cada conversa escolhe o seu**. Conversas em PCs diferentes respondem ao mesmo tempo.

![Configurações → LLM → Adicionar um PC](img/chat-outro-pc.png)

1. No PC do modelo: `start.bat` (worker) e `firebase-worker\firewall_api.bat` como administrador. Na aba
   🌐 Acesso do painel, copie a **Base URL (rede local)** e a **chave**.
2. Neste PC: `start_chat.bat` → **Configurações → LLM → Adicionar PC**.
3. **Nome** (ex.: `PC da 3090`), **Endereço** (ex.: `http://192.168.0.50:8790/v1`; fora de casa, o endereço
   `https://….ngrok-free.dev/v1`) e **Chave** → **Testar** → **Salvar e usar nesta conversa**. Se o worker de lá
   oferece https, o chat troca o endereço para `https://` sozinho e a conversa vai criptografada (veja
   [Conversa criptografada](#conversa-criptografada-https-na-rede-de-casa)).

![Configurações → LLM → lista de PCs](img/chat-pcs.png)

O chat descobre sozinho o tipo de servidor do outro lado:

| Do outro lado | Endereço | Chave | O que vale |
|---|---|---|---|
| **worker** (`start.bat`) | `http://IP:8790/v1` (vira `https://` sozinho) | a `API_KEY` | temperatura, top-k, top-p, min-p, penalidades, seed, paradas, JSON e máx. de tokens; o resto do painel é ignorado. A velocidade (tok/s) é calculada pela contagem de tokens. A barra do topo mostra GPU, VRAM, CPU e RAM de lá (rota `GET /v1/system`) |
| **outro chat** em `start_chat.bat --server-only`, com `"server_host": "0.0.0.0"` | `http://IP:8080` | nenhuma | todos os ajustes; ao escolher o PC, o modelo de lá já lê a conversa aberta (prompt cache). A barra do topo fica "sem dados" |

**Cada conversa no seu PC:**

- O PC da conversa aberta aparece embaixo da lateral (**online · PC da 3090**), no botão do modo
  (**dolphin · PC da 3090**) e na barra do topo, que mostra GPU, VRAM, CPU e RAM **daquele** PC.
- Para mudar: botão do modo → aba **Modelo** → clique no PC (ou em um modelo de **Este PC**); ou
  **Configurações → LLM → Usar** no cartão do PC. A conversa continua; só as próximas mensagens vão para o novo PC.
- Na lista da esquerda, cada conversa mostra o nome do PC dela e um círculo girando enquanto responde. Pode mandar
  mensagem numa conversa, abrir outra (de outro PC) e mandar outra: as duas respondem juntas. Duas conversas no
  **mesmo** PC também andam juntas, até o número de vagas de lá (`LLAMACPP_PARALLEL` no worker).
- Conversas novas começam no último PC escolhido (o "padrão", mostrado embaixo da lista de PCs). É também o que o
  `start_chat.bat` abre: se o padrão é outro PC, nada é carregado na placa daqui.

**Gerenciar os PCs (Configurações → LLM):**

| Ação | Como |
|---|---|
| Mudar nome, endereço ou chave | lápis no cartão do PC (chave em branco = manter a salva) |
| Criptografar a conversa ou conferir o certificado | cadeado no cartão (só PCs da rede de casa) |
| Remover | lixeira no cartão; as conversas daquele PC passam para o padrão |
| Liberar a placa deste PC | **X** no cartão **Este PC**, ou **Desligar o modelo deste PC** ao adicionar um PC |
| Voltar a usar este PC | **Usar** no cartão **Este PC** (carrega o modelo padrão e lê a conversa) ou um modelo em **Modelos deste PC** |

- Tudo fica em `local_data\chat_engine.json` (fora do Git, porque guarda as chaves):
  `{"default": "local" ou id, "pcs": [{"id", "name", "url", "key", "cert"}]}` (`cert` = certificado fixado do PC,
  só nos que usam https da rede de casa). O formato antigo (um só "outro PC") é convertido sozinho num PC chamado
  "Outro PC". A chave nunca volta para o navegador: ele só recebe os 4 últimos caracteres (e do certificado, só a
  impressão digital).
- Sem o modelo instalado (`instalar.bat --so-chat`), o `start_chat.bat` avisa na janela e abre o chat assim mesmo,
  para você adicionar os PCs.
- O trocador de modelo deste chat só mexe no modelo **deste PC**, sem afetar as conversas nos outros PCs. O modelo de
  um outro PC é trocado no painel de lá.

### Conversa criptografada (https) na rede de casa

Com `http://`, o texto da conversa passa aberto pelo cabo e pelo Wi-Fi: qualquer aparelho da rede consegue ler.
O worker atualizado também aceita `https://` **na mesma porta** (8790), com um certificado próprio criado na
primeira vez que ele sobe. O chat cuida do resto:

- Ao **Testar**/**Salvar** um PC da rede e toda vez que o `start_chat.bat` abre, o chat pergunta a cada PC salvo com
  `http://` se ele oferece https. Se oferece, troca o endereço para `https://IP:8790/v1` e **fixa o certificado**
  daquele PC (guarda junto com o PC). Daí em diante só aceita aquele certificado: outro aparelho da rede não
  consegue se passar pelo PC do modelo nem ler a conversa. Os PCs que não oferecem continuam em `http://`.
- O cartão do PC mostra **🔒 criptografada** (passe o mouse para ver o começo da impressão digital) ou
  **sem criptografia**. Em **Configurações → Servidor**, a linha **Conexão** diz o mesmo da conversa aberta.
- **Conferir** (recomendado, uma vez): o aviso de "salvo" mostra o começo da impressão digital (ex. `3F:A2:…`). No
  PC do modelo, abra o painel, aba 🌐 Acesso, linha **Impressão digital**: ela tem que começar igual. É isso que
  garante que o certificado fixado no primeiro contato é mesmo o daquele PC.
- **Cadeado** no cartão: liga o https num PC que ainda está em `http://` (por exemplo, logo depois de atualizar o
  worker de lá, sem reabrir o chat) ou confere o certificado de um que já usa https.
- Se o PC passa a apresentar **outro certificado** (worker reinstalado ou pasta `local_data\tls` apagada lá), o chat
  **para de mandar** mensagens para ele e avisa: *certificado diferente do salvo*. Confira a impressão digital nova
  no painel de lá e clique no cadeado: ele mostra a salva e a nova e só troca se você confirmar. Se nada mudou lá,
  não aceite.
- O chat nunca volta sozinho para `http://`: se o PC deixar de falar https, a conversa para com um aviso em vez de
  seguir sem criptografia.
- Pela internet nada muda: o endereço do túnel (`https://….ngrok-free.dev/v1`) já é https, com certificado de uma
  autoridade conhecida. Outro chat em `--server-only` (porta 8080) não tem https e fica **sem criptografia**.
- Para o PC do modelo **recusar** `http://` vindo de outros PCs, ligue `API_LAN_REQUIRE_TLS=true` no worker de lá
  (painel → Configuração → API). Detalhes:
  [GUIA_API_DIRETA.md](../firebase-worker/docs/GUIA_API_DIRETA.md#7-https-na-rede-local).

## A tela

![Chat local](img/chat-principal.png)

| Área | O que faz |
|---|---|
| Topo | uso do PC ao vivo: GPU (uso e temperatura), VRAM, CPU e RAM. Passe o mouse para ver detalhes (placa, watts). Liga/desliga e intervalo em **Configurações → Sistema** |
| Barra lateral | **Novo bate-papo**, busca, conversas em **Fixados · Projetos · grupos · Bate-papos · Arquivadas**, Configurações e o modelo em uso |
| Conversa | resposta com markdown e blocos de código copiáveis; copiar, gerar de novo e tok/s embaixo; passe o mouse na sua mensagem para copiar ou editar |
| Caixa de mensagem | `+` anexa arquivos de texto (ou arraste), botão de **modo/modelo**, enviar (vira parar; Esc também para) |

### Organizar as conversas

![Menu do botão direito numa conversa](img/chat-menu-conversa.png)

- **Botão direito numa conversa** (ou `…`): marcar como não lida, fixar, mudar o nome, adicionar ao projeto,
  mover para seção, arquivar, apagar.
- **Botão direito num espaço vazio da lista:** novo bate-papo, nova pasta de projeto, novo grupo (seção).
- **Botão direito numa pasta/grupo:** nova conversa ali, renomear, recolher, mover para cima/baixo, apagar só a
  pasta (as conversas voltam para Bate-papos) ou apagar com as conversas.
- Arraste conversas até uma pasta ou grupo. Um ponto marca conversa não lida (respondeu enquanto você estava em outra).
- Tudo fica no navegador (`localStorage`: `dolphin.chats.v1` e `dolphin.groups.v1`). Para guardar ou levar a outro
  PC, use **Configurações → Backup → Exportar conversas**: o arquivo leva as pastas e grupos junto.

### Configurações

![Seções das configurações](img/chat-config.png)

![Ajuda de um campo aberta ao passar o mouse no ?](img/chat-ajuda.png)

Abra em **Configurações** (lateral) ou no ícone do canto superior direito. Cada campo tem um **?**: passe o mouse
(ou toque) para ler uma explicação simples. As mudanças são salvas sozinhas em `local_data\chat_settings.json`.
Seções: **LLM**, **Modo**, **Modelo**, **Amostragem**, **Penalidades**, **Formato**, **Sistema**, **Servidor** e
**Backup** (detalhes em [COMO_FUNCIONA.md §3.3](COMO_FUNCIONA.md#33-frontend-appfrontendpy)).

### System prompt

O autor do modelo diz que o comportamento é definido pelo **system prompt** — sem ele o modelo
age de forma genérica. Edite o campo em **Configurações → Modelo → System prompt**.
Temperatura recomendada pelo autor: **0,15** (o modo **Preciso** já usa um valor baixo).

### Temperatura da CPU no topo

O Windows não informa a temperatura do processador sem um programa extra. Abra o
[LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor), ligue
**Options → Remote Web Server → Run** (porta 8085) e deixe-o aberto: o chat lê a temperatura de lá. Outra porta?
Defina a variável `LHM_URL` (ex.: `http://127.0.0.1:9000/data.json`) antes do `start_chat.bat`.

## ⚠️ VRAM ocupada por outro programa

O launcher checa a VRAM antes de subir o servidor. Se outro processo (por exemplo o **ComfyUI**,
que estava usando ~19,5 GB quando este projeto foi montado) estiver segurando a memória da GPU,
o `llama-server` ainda sobe. No teste, o Windows paginou a VRAM ociosa do ComfyUI e o modelo rodou
inteiro na GPU a ~43 tok/s. Mas se os dois programas estiverem ativos ao mesmo tempo eles disputam
memória e a geração pode ficar bem mais lenta.

Para garantir velocidade total, libere a VRAM antes de iniciar (`limpar_vram.bat comfy` faz isso):
no ComfyUI, use o botão *Unload models / Free memory* ou feche-o.

Medido com tudo na GPU (Q4_K_M, contexto 16k): 13,0 GiB de pesos + 2,5 GiB de KV cache + ~0,5 GiB de
buffers ≈ **16 GiB de VRAM**; o processo usa ~14 GB de RAM (arquivo mapeado em memória).
Tabelas por quantização e contexto em [docs/COMO_FUNCIONA.md](COMO_FUNCIONA.md#4-requisitos-de-memória).

## Trocar a quantização

Com a 3090 livre cabem também **Q5_K_M** (15,6 GB) e **Q6_K** (18 GB, contexto menor).
Para ver todas as quantizações disponíveis (com tamanho e quais já estão baixadas):

```
.venv\Scripts\python app\download_model.py --list
```

![Aba Modelo do botão do modo](img/chat-modelo.png)

**Trocar de modelo pelo botão do modo (o mais rápido):** clique no botão ao lado de enviar (ex.:
"Código · Dolphin Q4_K_M") e abra a aba **Modelo**. Escolha um dos `.gguf` da pasta `models`: o chat
(1) desliga o modelo atual e espera o driver devolver a VRAM e a RAM, (2) carrega o novo e (3) faz o
novo modelo ler a conversa aberta, para a próxima resposta já sair com o contexto pronto. As três
etapas aparecem no menu, e no fim ele mostra quantos GB foram liberados e quantos tokens leu.

![Seção LLM das configurações](img/chat-llm.png)

**Trocar de modelo pelo painel:** abra **Configurações → LLM**. A lista mostra os
arquivos `.gguf` da pasta `models` (tamanho e se cabem na placa de vídeo). Clique em **Usar**: o chat
desliga o modelo atual e carrega o novo sem fechar a janela. Também dá para colar o caminho de um
`.gguf` de outra pasta. Com "Abrir sempre com o modelo escolhido" ligado, a escolha é gravada em
`model_file` no `config.json`. Se o arquivo não abrir (falta de VRAM, download incompleto, modelo
novo demais para o llama.cpp), o chat avisa em palavras simples e volta sozinho ao modelo anterior.
Qualquer modelo de conversa em GGUF funciona (Llama, Qwen, Gemma, Mistral…): o modelo de conversa
de cada arquivo é lido do próprio GGUF (`--jinja`).

Para baixar outra quantização deste mesmo modelo pelo terminal, edite `model_file` em `config.json` e rode:

```
.venv\Scripts\python app\download_model.py
```

Lista completa: https://huggingface.co/bartowski/cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-GGUF

## config.json

| Chave | Descrição |
|---|---|
| `model_file` | nome do GGUF em `models\` |
| `ctx_size` | tamanho do contexto (tokens). 32768 usa ~5,2 GB de KV cache |
| `n_gpu_layers` | `"auto"` (ajusta à VRAM livre) ou um número, ex. `99` para forçar tudo na GPU |
| `threads` | threads de CPU (8 cores físicos) |
| `flash_attn` | `"auto"`, `"on"` ou `"off"` |
| `extra_server_args` | flags extras do `llama-server`, ex. `["-ctk","q8_0","-ctv","q8_0"]` para KV cache menor. Com `-v` ou `-lv 4` (log detalhado) o log grava as conversas, e a conversa só na RAM e o cofre recusam este PC |
| `server_port` / `frontend_port` | portas (8080 / 7860) |

## Problemas comuns

- **"offline" ou "carregando o modelo…" embaixo da lateral**: veja a janela do `start_chat.bat`; geralmente ainda está carregando.
- **Botões ou menus novos não aparecem**: o navegador guardou a página antiga; aperte **Ctrl+F5**.
- **Troca de modelo falhou**: o aviso diz o motivo (pouca VRAM, arquivo incompleto, formato novo demais) e o chat volta
  ao modelo anterior. Detalhes técnicos em `logs\llama-server.log`.
- **"certificado diferente do salvo"** embaixo da lateral, ou o chat recusa mandar a mensagem: o PC do modelo
  apresentou outro certificado. Veja [Conversa criptografada](#conversa-criptografada-https-na-rede-de-casa): confira
  no painel de lá e clique no cadeado do cartão.
- **"… não fala https"**: o PC está salvo com `https://` e o worker de lá não oferece mais (desatualizado ou
  `API_TLS=false`). Atualize/religue lá, ou edite o PC e use `http://`.
- **"sem criptografia" num PC da rede**: o worker de lá é antigo ou está com `API_TLS=false`; atualize a pasta
  `firebase-worker` de lá, reinicie o worker e clique no cadeado do cartão.
- **"… está ocupado" depois de uns 2 minutos** (conversa em outro PC): o pedido esperou na fila do worker de lá
  (`API_QUEUE_TIMEOUT_S`, 120 s) e as vagas continuaram em uso o tempo todo. O chat mostra o aviso no lugar da
  resposta (antes ficava uma resposta vazia). Veja no painel de lá quem está usando. Se o modelo de lá está lento,
  abra o Gerenciador de Tarefas de lá → **Desempenho → GPU**: **Memória compartilhada da GPU** alta quer dizer que
  o modelo não coube na placa (outro programa segurando memória de vídeo); libere e reinicie o worker.
- **Conversas sumiram**: ficam no navegador; outro navegador, aba anônima ou "limpar dados de navegação" não as têm.
  Faça **Backup → Exportar** de vez em quando.
- **Porta em uso**: o launcher desvia sozinho para a próxima livre; para fixar, mude `server_port` ou `frontend_port` em `config.json`.
- **Carga demora minutos**: o modelo está em HD/USB (o launcher mede e avisa). Mova `models\` para um SSD ou aponte `models_dir` no `config.json` para uma pasta em SSD (aceita caminho absoluto).
- **Servidor encerra logo após carregar**: falta de VRAM; o launcher mostra o fim de `logs\llama-server.log`. Libere a GPU e tente de novo.
- **Sem GPU / driver antigo**: o binário CUDA 12.4 exige driver NVIDIA ≥ 550. Sem GPU, roda na CPU (lento).
- **Reinstalar do zero**: feche o chat e o servidor, apague `.venv\` e `llama.cpp\` e rode `instalar.bat` (o modelo em
  `models\` é reaproveitado; o motor novo serve aos dois).

## Estrutura

```
uncesorend\
├─ app\
│  ├─ common.py          caminhos e leitura do config.json
│  ├─ download_model.py  download do GGUF (Hugging Face, retomável)
│  ├─ frontend.py        servidor do chat (FastAPI) + ponte para o llama-server + textos de ajuda
│  ├─ so_ram.py          conversa só na RAM no próprio chat: vaga do modelo apagada, X-Volatil, nunca pela internet
│  ├─ testes\            teste_so_ram.py (a conversa só na RAM com um llama-server e um worker falsos)
│  ├─ sysmon.py          uso de GPU/VRAM/CPU/RAM para a barra do topo
│  ├─ tls_pc.py          https com os PCs da rede: certificado fixado e impressão digital
│  ├─ web\               página do chat (index.html, style.css, app.js)
│  └─ launcher.py        sobe backend + frontend; ServerManager troca o modelo
├─ cofre\               conversa e notas só na RAM (ver docs\COFRE.md)
├─ docs\
│  ├─ COFRE.md           o cofre: garantias, testes e limitações
│  ├─ COMO_FUNCIONA.md   arquitetura, fluxo, requisitos de memória
│  └─ img\               prints usados nos guias
├─ llama.cpp\            binários (llama-server.exe, DLLs CUDA), usados também pelo servidor
├─ local_data\           chat_settings.json (configurações do chat) · chat_engine.json (PCs salvos com nome e chave)
├─ logs\                 llama-server.log (recriado a cada start)
├─ models\               *.gguf (os mesmos do servidor)
├─ .venv\                ambiente virtual Python
├─ config.json
├─ requirements.txt
├─ instalar.bat          instala chat e servidor (chama o instalar.ps1); instalar-web.ps1 = o comando de um passo
├─ start.bat             inicia o WORKER (API; chama firebase-worker\start_worker.bat)
├─ start_chat.bat        chat local no navegador
├─ start_cofre.bat       cofre sem o chat
└─ limpar_vram.bat       encerra processos órfãos com o modelo na GPU
```
