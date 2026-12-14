# Cofre: conversa e notas só na RAM

Há três jeitos de conversar com o modelo:

| | **Novo bate-papo** (no HD) | **Conversa só na RAM** (no chat) | **Cofre** (`start_cofre.bat`) |
|---|---|---|---|
| Onde fica | no navegador (`localStorage`), gravado no disco deste PC | só na memória da aba do chat | só na memória RAM do processo do cofre, em páginas travadas |
| Depois de fechar | continua lá | perdida para sempre (também ao recarregar a aba) | perdida para sempre, sem como recuperar |
| Memória | – | da aba: o Windows pode copiá-la para o arquivo de paginação | travada (não vai para a paginação) e zerada ao apagar e ao fechar |
| Prints e gravações de tela | aparece | aparece | a janela fica de fora |
| Copiar | área de transferência normal | área de transferência normal | fora do histórico (Win+V) e da nuvem, some em 30 s |
| Notas e imagens | não tem | não tem | sim, durante a sessão |
| Salvar, exportar, abrir arquivo | sim | não (fica fora do **Exportar**) | não existem |
| Onde o modelo roda | este PC ou outro PC (rede de casa ou internet) | este PC ou outro PC **da rede local** (nunca pela internet) | este PC ou outro PC **da rede local** (nunca pela internet) |
| Pela rede | `https://` quando o worker de lá oferece (o chat troca sozinho) | igual ao chat; o worker de lá confirma o modo volátil | `https://` com o certificado conferido antes de enviar; `http://` só com aviso |

A **Conversa só na RAM** é o botão da barra lateral do chat: o próprio chat passa para esse modo, na mesma aba
(detalhes em [CHAT_LOCAL.md](CHAT_LOCAL.md#conversa-no-hd-ou-só-na-ram)). As duas usam o mesmo modo volátil do
servidor ([Do lado do servidor](#do-lado-do-servidor)).

O **cofre** é um programa à parte, isolado do resto (pasta [`cofre/`](../cofre/)), numa janela própria. Ele não roda
no navegador porque o navegador não deixa travar a memória, bloquear a captura da tela nem marcar a área de
transferência. Use quando esses três pontos importam, ou para notas de texto e imagens.

---

## Abrir

Dois cliques em **`start_cofre.bat`** na pasta principal (não precisa do chat aberto). Para já começar num PC salvo
no chat: `start_cofre.bat --pc ID` (`local` = este PC).

Só existe uma janela do cofre por vez: abrir de novo traz para a frente a que já está aberta.

> Depois de atualizar o projeto, **feche e abra o chat** (`start_chat.bat`) uma vez. É isso que religa o modelo
> deste PC sem o cache de prompts (veja [Do lado do servidor](#do-lado-do-servidor)).

## A janela

![Cofre na aba Conversa](img/cofre-conversa.png)

![Cofre na aba Notas](img/cofre-notas.png)

> Os números amarelos dos prints são explicados no [README, 10.9](../README.md#109-cofre-janela-só-na-ram). Os prints
> foram tirados num modo de teste: no uso normal a janela fica preta em capturas de tela.

- **Faixa amarela:** *"Tudo aqui existe só na memória RAM deste programa. Ao fechar a janela, reiniciar ou desligar o
  computador, as notas e a conversa são perdidas para sempre. Não existe salvar, exportar nem recuperar."*
- **Proteções** (✓ ou ✕, passe o mouse para ver os detalhes): memória travada na RAM, captura de tela bloqueada, sem
  dumps de falha, cópia fora do histórico, notas sem rede. Ao lado fica **Apagar tudo se o PC suspender ou
  hibernar**, que vem ligado.
- **Avisos do sistema:** paginação sem criptografia, hibernação, máquina virtual, dumps de falha de outros programas.
  Eles não bloqueiam o uso.
- **Aba Conversa:** escolha o PC (*Modelo:*). Depois de conferir o servidor, aparece *pronto* com o que ele garante.
  **Enter** envia, **Shift+Enter** quebra a linha. Os botões são **Enviar**, **Parar** e **Nova conversa** (esta
  apaga a atual).
- **Aba Notas:**
  - **Nova nota** e **Colar imagem** (ou Ctrl+V);
  - **Copiar (some em 30 s)**;
  - **Apagar nota**.

  A nota é editada ali mesmo, sem salvar.
- **Apagar tudo agora** (vermelho): zera notas, imagens, conversa e área de transferência na hora.
- **Fechar a janela:** se houver conteúdo, pede confirmação. Depois zera tudo e encerra.

Se a memória não puder ser travada, a faixa fica vermelha e o cofre **não aceita conteúdo**. Ele avisa e não
continua em silêncio.

---

## Usar com outros PCs da rede

O cofre conversa com o worker de qualquer PC da rede que ofereça a API (o PC da placa de vídeo, por exemplo), usando
o endereço e a chave salvos no chat.

1. Em cada PC servidor, **atualize a pasta `firebase-worker`** com a versão que tem `worker/volatil.py`.
2. **Reinicie o worker.** No painel daquele PC: **■ Parar** e depois **▶ Iniciar**. O motor volta com
   `--cache-ram 0`.
3. No cofre, escolha o PC. Deve aparecer *pronto · o servidor confirma o modo volátil…*.

O cofre só aceita endereços da rede local:

| Aceita | Recusa |
|---|---|
| `127.x`, `192.168.x`, `10.x`, `172.16–31.x`, `169.254.x`, `100.64–127.x` (Tailscale), por `https://` com o certificado fixado pelo chat ou por `http://` | domínio do ngrok, qualquer IP da internet, `https://` sem certificado fixado |

### Conversa criptografada até o outro PC

O worker atualizado atende `https://` na mesma porta 8790, com um certificado próprio (ver
[README, 6.5](../README.md#65-conversa-criptografada-na-rede-de-casa-https)). O chat troca o endereço do PC para
`https://` sozinho e guarda o certificado dele em `local_data/chat_engine.json`. O cofre lê esse arquivo e:

1. faz o handshake TLS aceitando **só** esse certificado (fixação exata: nem um certificado novo com a mesma chave
   passa);
2. antes do primeiro byte do pedido, confere de novo a impressão digital SHA-256 do certificado recebido;
3. se algo não bater, **não envia nada** e mostra *"esse PC apresentou um certificado diferente…"*.

TLS 1.2 ou 1.3, com troca de chaves efêmera (quem gravar o tráfego não decifra depois, nem com a chave do servidor). O
texto continua indo direto do buffer travado para o OpenSSL e voltando direto para outro buffer travado; o OpenSSL
cifra e decifra no lugar e, com `SSL_OP_CLEANSE_PLAINTEXT` (ligado no cofre e no worker), apaga dos buffers dele o
texto decifrado logo depois de entregá-lo.

Na tela do cofre:
- `https://` com certificado conferido: *pronto · … · conexão criptografada (https) com o certificado fixado no chat,
  conferido antes de enviar*;
- `http://` para outro PC: funciona, com o aviso *a conversa vai sem criptografia pela rede (http)*;
- este PC (`127.0.0.1`): sem aviso, a conversa não sai do computador.

| Mensagem no cofre | O que fazer |
|---|---|
| *esse PC não oferece o modo volátil (atualize o worker dele)* | passos 1 e 2 acima |
| *chave recusada por esse PC* | conferir a chave do PC no chat (Configurações → LLM) |
| *esse PC recusou o modo volátil: o motor dele está com log detalhado* | tirar `-v` / `-lv 4` (ou mais) de `LLAMACPP_EXTRA_ARGS` naquele PC e reiniciar o worker |
| aviso *o motor desse PC guarda cópias das conversas na RAM dele* | o worker de lá ainda não foi reiniciado com a versão nova |
| *esse PC está ocupado agora* | todas as vagas do modelo estão em uso; tentar de novo |
| aviso *a conversa vai sem criptografia pela rede (http)* | atualizar o worker daquele PC, reiniciar e clicar no **cadeado** do card do PC no chat; depois fechar e abrir o cofre |
| *esse PC apresentou um certificado diferente do que o chat fixou* | se o worker de lá foi reinstalado (ou `local_data/tls` apagada): **cadeado** do card no chat, conferir a impressão digital com a aba 🌐 Acesso de lá. Se não: não use, alguém pode estar se passando pelo PC |
| *https só com o certificado que o chat fixou…* | o PC foi salvo com `https://` à mão: clicar no **cadeado** do card no chat |
| *esse PC só aceita conversa criptografada (https)* | o worker de lá está com `API_LAN_REQUIRE_TLS=true`: **cadeado** do card no chat |

### Do lado do servidor

Um pedido com o cabeçalho **`X-Volatil: 1`** em `POST /v1/chat/completions` faz o worker:

1. mandar `cache_prompt: false` ao motor, que não reaproveita nada de pedidos anteriores;
2. prender o pedido a um slot ocioso (`id_slot`);
3. assim que a resposta termina, dá erro ou o cliente desconecta, abortar a geração e **trocar o conteúdo desse slot
   por um espaço**. Assim a conversa não fica no motor esperando o próximo pedido;
4. não gravar nada. A rota OpenAI não tem memória em disco, e os erros e logs desse pedido não levam o texto do
   modelo nem do motor, só o tipo do erro;
5. responder com **`X-Volatil: 1`**. Sem essa confirmação o cofre descarta a resposta.

O motor que o worker abre (e o do chat neste PC) sobe com **`--cache-ram 0`**. Por padrão o llama-server guarda até
8 GB de cópias das conversas num cache de prompts na RAM. Os testes mostraram que, sem desligar esse cache, uma
conversa limpa do slot **voltava** dele. Cada slot continua reaproveitando a própria conversa. Só fica mais lento
quem alterna mais conversas do que o número de slots. Para religar o cache, coloque `--cache-ram 8192` em
`LLAMACPP_EXTRA_ARGS` (worker) ou em `extra_server_args` (chat). O cofre passa a avisar.

Se o motor estiver com log detalhado, o worker **recusa** o modo volátil (HTTP 409). Isso vale para `-v` e para
`-lv 4` ou mais, e nesses níveis o `llama-server.log` gravaria os pedidos. No chat deste PC, a mesma regra vale para
`extra_server_args` do `config.json`.

O worker e o motor também sobem com os **dumps de falha desligados**. O llama-server herda esse modo: se travar, a
memória dele não vira um arquivo `.dmp`.

`GET /v1/volatil` (com a chave) é o que o cofre consulta antes de conversar:

```json
{
  "volatil": true, "versao": 1, "cabecalho": "X-Volatil", "aceita": true,
  "motor": {"cache_ram": "desligado", "limpeza_de_slots": true, "testado_em": 1765200000, "log_detalhado": false},
  "sistema": {"avisos": [{"chave": "pagefile", "titulo": "Arquivo de paginação ativo e sem criptografia", "...": "..."}]},
  "garantias": ["não grava a conversa em disco nem em log", "...", "esta conexão é criptografada (TLS)"],
  "limites": ["o texto passa pela RAM do worker e do llama-server: é liberado, não sobrescrito"],
  "tls": {"disponivel": true, "nesta_conexao": true}
}
```

`tls.nesta_conexao` diz se o pedido que perguntou chegou por `https://`. Por `http://`, a garantia de TLS sai e entra
o limite *"esta conexão vai sem criptografia (HTTP); use https:// neste mesmo endereço"*.

`motor.cache_ram` vem de um **teste real**, feito uma vez:

1. manda um texto aleatório P, limpa os slots e manda outro texto Q;
2. manda P de novo. Se o motor responder que reaproveitou P, ele guarda cópias.

O teste nunca usa conversa de ninguém. Para um `llama-server` sem worker (o deste PC, ou outro chat aberto com
`--server-only`), o próprio cofre faz o mesmo teste, manda `cache_prompt: false` e limpa os slots depois de cada
resposta.

---

## Como cada requisito é atendido

| # | Requisito | Como | Onde |
|---|---|---|---|
| 1 | Nenhuma escrita em disco | Não há salvar, exportar nem abrir arquivo. O cofre só **lê** o `config.json` e o `local_data/chat_engine.json`. Ele roda com `python -B` (sem `__pycache__`) e não tem arquivo de log, autosave, banco de dados ou telemetria. O teste mede as escritas do processo pelo sistema (abaixo) | `cofre/__main__.py`, `cofre/conversa.py` (`_ler_json`) |
| 2 | Travar as páginas | Cada nota e mensagem vive num `BufferSeguro`, memória alocada fora do Python com `VirtualAlloc` + **`VirtualLock`** (Linux/macOS: `mmap` + **`mlock`**, `MADV_DONTDUMP`, `MADV_WIPEONFORK`). O processo inteiro ganha um mínimo **rígido** de memória residente de 256 MB (`SetProcessWorkingSetSizeEx` com `QUOTA_LIMITS_HARDWS_MIN_ENABLE`; Linux: `mlockall` se o limite permitir). A janela confere o travamento ao abrir (`QueryWorkingSetEx`, bit *Locked*). Se falhar: faixa vermelha, campos bloqueados e nada é guardado | `cofre/memoria.py` (`BufferSeguro`, `proteger_processo`, `teste_de_travamento`), `cofre/interface.py` (`_bloquear_uso`) |
| 3 | Buffers mutáveis zerados | O conteúdo fica em buffers de bytes, nunca em `str`. Ao apagar e ao encerrar, eles são sobrescritos com **`RtlZeroMemory`** (Windows), **`explicit_bzero`** (Linux) ou **`memset_s`** (macOS). Por serem chamadas a uma biblioteca do sistema, o compilador não pode removê-las. Depois o cofre confere que ficou tudo zero antes de devolver a memória. O corpo do pedido é montado direto num buffer travado, a resposta chega por `recv_into` em outro, e os bytes temporários são zerados | `cofre/memoria.py` (`_zerar`, `zerar_bytes`, `apagar`), `cofre/jsonbuf.py`, `cofre/rede.py` |
| 4 | Sem dumps de falha | **Windows:** `SetErrorMode` (sem caixa de falha e sem relatório), `WerSetFlags(NOHEAP)`, cada buffer em `WerRegisterExcludedMemoryBlock` e `faulthandler` desligado. **Linux:** `RLIMIT_CORE=0`, `PR_SET_DUMPABLE=0`, `MADV_DONTDUMP`. **macOS:** `RLIMIT_CORE=0` | `cofre/protecao.py` (`desligar_dumps`) |
| 5 | Zerar em qualquer saída | `atexit`, `SIGINT`, `SIGTERM`, `SIGBREAK`, exceção não tratada (também em threads) e fechamento do console. Também logoff ou desligamento (`WM_ENDSESSION`) e suspensão (`PBT_APMSUSPEND`). A mensagem da exceção nunca é mostrada, porque poderia conter conteúdo | `cofre/protecao.py` (`Encerramento`, `MonitorDeEnergia`) |
| 6 | Área de transferência | Ao copiar, entram junto os formatos `ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory = 0` e `CanUploadToCloudClipboard = 0`. Depois de 30 s ela é esvaziada, **só se** ainda tiver o que o cofre copiou (o número de sequência confere). Ctrl+C e Ctrl+X dentro do cofre passam pelo mesmo caminho | `cofre/area_transferencia.py` |
| 7 | Bloquear captura de tela | `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`; em Windows antigo, `WDA_MONITOR` (fica preta). É aplicado **antes** de qualquer conteúdo aparecer | `cofre/tela.py` |
| 8 | Erros e logs sem conteúdo | Não há arquivo de log. As mensagens trazem só o tipo, o status HTTP ou um texto fixo. No servidor, o worker limpa os erros do modo volátil | `cofre/protecao.py` (`excecao`), `firebase-worker/worker/openai_compat.py` (`map_error`) |
| 9 | Sem rede | As notas não importam nada de rede. A conversa só vai para endereços da rede local ou do próprio PC (https com o certificado fixado, ou http com aviso): não há telemetria, atualização nem DNS de internet | `cofre/notas.py`, `cofre/rede.py` (`resolver`, `_cifrar`) |

**Verificações na abertura** (`cofre/verificacoes.py`; o worker tem uma cópia e informa as do PC dele):

| Verificação | Como é feita |
|---|---|
| Paginação ativa e sem criptografia | `ExistingPageFiles`, BitLocker de cada unidade com pagefile e `NtfsEncryptPagingFile` |
| Hibernação | `GetPwrCapabilities` |
| Máquina virtual | identificação da BIOS |
| Dumps de falha de outros programas | chave `LocalDumps` |

No Linux e no macOS o cofre olha o swap, a hibernação e a VM.

---

## Testes

Na pasta principal:

```bat
.venv\Scripts\python -B -X utf8 -m unittest cofre.testes.test_cofre -v
```

O `-B` é obrigatório: sem ele o Python gravaria `__pycache__` e o teste de "nenhum arquivo criado" acusaria.

| Prova | Teste | Como |
|---|---|---|
| **(a)** nenhum arquivo criado ou modificado | `TesteSemDisco` | Um processo novo faz uma sessão completa: notas de texto e imagem, edição, janela Tk e conversa com um servidor falso. Um *audit hook* do Python registra qualquer abertura de arquivo para escrita, criação de pasta, registro e afins, e o contador do sistema (`GetProcessIoCounters`) precisa ficar com **0 escritas**. Antes e depois, compara a árvore do projeto, a pasta TEMP (apontada para uma pasta vazia) e `%LOCALAPPDATA%\CrashDumps` |
| **(b)** buffers zerados ao apagar | `TesteZerar` | Um espião lê a memória de cada buffer no instante antes de ela ser devolvida e confere que está toda zerada: nota apagada, versão anterior de uma nota editada, buffer antigo quando cresce, bytes temporários e "apagar tudo" |
| **(b)** buffers zerados ao encerrar | `TesteEncerramento` | Seis jeitos de sair, cada um num processo novo com buffers vivos: saída normal, `SIGINT`, `SIGTERM`, `SIGBREAK`, exceção na thread principal e numa thread. Em todos, o processo informa quantos buffers zerou e o segredo nunca aparece na saída. *CTRL_BREAK vindo de fora* só roda com um console de verdade |
| **(c)** travamento ativo | `TesteTravamento` | `QueryWorkingSetEx` confirma, página por página, os bits *Valid* e *Locked*. Também confere o mínimo rígido do processo, o teste de abertura e a falha simulada (avisa e não guarda nada) |
| dumps | `TesteDumps` | Uma falha nativa de verdade (thread no endereço 1) não grava `.dmp` |
| área de transferência | `TesteSistema` | Roda numa estação de janelas própria (`CreateWindowStation`), com área de transferência separada: **o que você copiou não é lido nem apagado**. Confere os três formatos, `CanIncludeInClipboardHistory = 0`, a limpeza pelo tempo e que o cofre não apaga o que outro programa copiou depois |
| https | `TesteHttps` | Worker falso só com https e certificados gerados na hora (pelo `.venv` do worker, numa pasta temporária). A conversa vai cifrada e chega inteira. Com outro certificado, com um certificado reemitido com a **mesma chave** ou com a impressão digital esperada diferente, o servidor **não recebe nenhum pedido**. `https://` sem certificado fixado é recusado, o 403 `tls_required` vira uma mensagem clara e o `http://` para outro PC gera o aviso |
| outros | `TesteRede`, `TesteConversa`, `TesteNotas`, `TesteJanela` | rede só local; conversa com `llama-server` e com worker falsos (incluindo recusa sem `X-Volatil`, log detalhado e ocupado); notas e imagens; janela de verdade |

Do lado do servidor, `firebase-worker/tests/test_volatil.py` (17 testes):

```bat
cd firebase-worker
.venv\Scripts\python -B -m pytest tests\test_volatil.py
```

Ele prova que:
- o motor recebe `cache_prompt: false` e um slot fixo;
- o slot é limpo no fim, também com erro e quando o cliente cai no meio (a geração é abortada);
- pedidos simultâneos usam slots diferentes;
- erros e logs não levam o texto;
- o log detalhado faz o modo ser recusado sem nada chegar ao motor;
- `/v1/volatil` detecta o cache de prompts ligado;
- o motor sobe com `--cache-ram 0`;
- os dumps ficam desligados e são herdados pelo llama-server.

E `firebase-worker/tests/test_tls.py` (12 testes) prova o https do worker: http e https na mesma porta, certificado
fixado (outro certificado recusado), TLS 1.3, cliente parado ou handshake pela metade sem travar ninguém, fim de
conexão com `close_notify`, modo volátil por https e a regra `API_LAN_REQUIRE_TLS`.

A **Conversa só na RAM do chat** tem o teste `app/testes/teste_so_ram.py` (38 provas, com um `llama-server` e um
worker falsos):

```bat
.venv\Scripts\python -B -X utf8 app\testes\teste_so_ram.py
```

Ele prova que:
- o motor recebe `cache_prompt: false` numa vaga reservada (`id_slot`), e essa vaga é apagada logo depois, também
  quando a conexão cai no meio da resposta (aba fechada);
- a conversa normal continua igual (sem vaga fixa, sem apagamento);
- o worker recebe `X-Volatil: 1`, e a resposta sem a confirmação é descartada;
- PC da internet e log detalhado (`-lv 4`, `--verbose`) bloqueiam antes de enviar qualquer coisa;
- o teste do cache do motor usa texto aleatório, e nenhum arquivo recebe o texto da conversa;
- um erro que o servidor manda depois de abrir a resposta (o worker desiste da fila em 120 s) aparece como aviso
  ("está ocupado"), e não como resposta vazia.

Também foi conferido no navegador de verdade (Edge, perfil próprio, `llama-server` real): o botão não abre outra
janela; a conversa fica fora do `localStorage`, do `sessionStorage`, do IndexedDB, do Exportar e do título da aba;
recarregar apaga; e, procurando byte a byte em todos os arquivos do perfil depois de fechar o navegador, nada das
conversas só na RAM foi achado (nem a primeira mensagem depois de abrir a página, nem rascunhos deixados ao
recarregar ou fechar). No `llama-server` real, com `cache_prompt: false` a conversa ainda ficava na vaga (135 tokens
reaproveitáveis); depois da limpeza, 0.

Resultado nesta versão: **cofre 48 testes OK** (1 pulado: o CTRL_BREAK vindo de fora, sem console), **conversa só
na RAM do chat 38 OK** e **worker 110 testes OK**. Ao vivo com o worker do PC da 3090 (https com certificado
fixado), a conversa só na RAM respondeu.

---

## Limitações (o que o código sozinho não resolve) e o que configurar

| Limitação | Por quê | Configuração recomendada |
|---|---|---|
| **Hibernação** (e suspensão híbrida) | O Windows copia a RAM inteira para o `hiberfil.sys`, inclusive a memória travada. O cofre apaga tudo quando recebe o aviso de suspensão, mas depende de o aviso chegar a tempo | Prompt como administrador: `powercfg /hibernate off` (desliga também a Inicialização Rápida). Ou BitLocker no disco do sistema |
| **Suspensão comum** | A RAM continua alimentada com o conteúdo enquanto o PC dorme. Quem tiver acesso físico pode tentar ler a memória (*cold boot*, DMA) | Deixe **Apagar tudo se o PC suspender** ligado. BitLocker com PIN e proteção de DMA do kernel (Segurança do Windows → Segurança do dispositivo) |
| **Arquivo de paginação** | As notas ficam em páginas travadas, mas o texto **exibido** e o **digitado** passa por cópias do Tk e do Python em memória comum. O mínimo rígido de 256 MB mantém o processo na RAM na prática, mas não é uma trava como o `VirtualLock` | BitLocker no disco do pagefile, **ou** `fsutil behavior set EncryptPagingFile 1` (administrador, reiniciar) |
| **Cópias internas do Tk/Python** | Para aparecer na tela, o texto vira `str` do Python e string do Tcl/Tk (imutáveis), além do cache de renderização das fontes. Essas cópias são liberadas mas não sobrescritas: ficam na RAM até serem reaproveitadas | **Feche o cofre** quando terminar. O Windows zera a memória de um processo encerrado antes de entregá-la a outro. Some isso à criptografia do pagefile e à hibernação desligada |
| **Malware ou depurador com acesso ao processo** | Um programa rodando com o seu usuário (ou como administrador) pode ler a memória do cofre, capturar o teclado ou a tela por drivers | Conta de usuário **padrão** no dia a dia, Windows e antivírus em dia, nada de programas de origem duvidosa |
| **Sugestões de texto e aprendizado do teclado** | O Windows pode guardar palavras digitadas no dicionário pessoal (teclado virtual, IME, sugestões de texto) | Configurações → Dispositivos → Digitação: desligar *Sugestões de texto* e *Insights de digitação*. Privacidade → Personalização de escrita à tinta e digitação: desligar |
| **Área de transferência** | Enquanto está copiado, o conteúdo fica na memória do sistema. Gerenciadores de área de transferência de terceiros podem ignorar os formatos de exclusão e salvar | Não use gerenciadores de terceiros. O histórico do Windows (Win+V) e a sincronização na nuvem respeitam os formatos, mas podem ser desligados em Configurações → Sistema → Área de transferência |
| **Captura de tela** | `WDA_EXCLUDEFROMCAPTURE` precisa do Windows 10 versão 2004 ou mais novo (antes disso a janela aparece preta). Nada impede uma câmera ou placa de captura apontada para a tela | Atualize o Windows e cuide da privacidade física |
| **PC salvo com `http://`** | Worker antigo, `API_TLS=false` ou outro chat com `--server-only` (o llama-server não fala https): a conversa vai aberta pela rede, e alguém com acesso ao tráfego (Wi-Fi compartilhado, ataque ARP) poderia ler. O cofre avisa | Atualize o worker daquele PC e clique no **cadeado** do card no chat. Para garantir, `API_LAN_REQUIRE_TLS=true` no worker (http da rede passa a ser recusado). Alternativa: uma VPN entre os PCs (Tailscale ou WireGuard; os endereços `100.64.x` são aceitos) |
| **Primeiro contato do https** | O chat fixa o certificado que o PC apresentar na primeira vez (como o SSH). Se alguém estivesse se passando pelo servidor **justo nesse momento**, o certificado dele seria o fixado | Confira uma vez a impressão digital: card do PC no chat (passar o mouse em *criptografada*) contra a aba 🌐 Acesso do painel do servidor |
| **Chaves do TLS na memória** | As chaves da sessão TLS e os buffers cifrados ficam na memória do OpenSSL, fora dos buffers travados do cofre. O texto decifrado é apagado pelo OpenSSL (`SSL_OP_CLEANSE_PLAINTEXT`), mas as chaves da sessão são liberadas sem garantia de zeragem | Mesmo cuidado da linha *Cópias internas do Tk/Python*: feche o cofre ao terminar; pagefile criptografado e hibernação desligada |
| **Memória do PC servidor** | No outro PC o texto passa pela RAM do worker e do llama-server e pelo cache de atenção na VRAM. O slot é sobrescrito com um espaço e a memória é liberada, mas não zerada byte a byte | Depois de conversas sensíveis, **pare o modelo** naquele PC (painel → ■ Parar). Lá também valem a hibernação desligada e o pagefile criptografado; o cofre mostra os avisos daquele PC |
| **Encerramento forçado** | *Finalizar tarefa* no Gerenciador de Tarefas, falta de energia ou travamento do Windows não dão chance de zerar. O Windows zera as páginas antes de reaproveitar, mas a RAM desligada mantém dados por segundos ou minutos (*cold boot*) | Acesso físico controlado. Sem energia, só a criptografia de disco protege pagefile e hibernação |
| **Tela azul do Windows** | Um *despejo de memória completo* gravaria toda a RAM no `MEMORY.DMP` | `sysdm.cpl` → Avançado → Inicialização e Recuperação → *Despejo de memória automático* ou *Pequeno despejo de memória*, nunca *completo* |
| **Dumps de outros programas** | Se a chave `LocalDumps` estiver configurada, outros programas que travarem podem gravar memória (por exemplo, a de quem tinha o texto colado). O cofre só controla o próprio processo | Se você não usa, apague a chave `HKLM\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps` (administrador) |
| **Máquina virtual** | O programa da VM pode gravar a memória dela em disco (instantâneo, pausa, migração) sem o cofre saber | Use o cofre direto no computador físico, ou desligue instantâneos com memória |
| **Limite de exclusões do WER** | O Windows aceita no máximo 512 blocos excluídos de relatório por processo | O modo de erro do processo já desliga o relatório. As exclusões são uma segunda camada |
| **Linux e macOS** | `mlock`, `mlockall`, `RLIMIT_CORE`, `PR_SET_DUMPABLE` e `MADV_DONTDUMP` estão implementados, mas **não foram testados** aqui. A proteção da área de transferência (só a dica `x-kde-passwordManagerHint`) e o bloqueio de captura são do Windows | Use no Windows. No Linux: swap criptografado ou zram, hibernação mascarada e `ulimit -l unlimited` para o `mlockall` |
| **Teste do CTRL_BREAK** | Precisa de um console de verdade; sem ele o teste é pulado. O caminho do sinal é o mesmo do `SIGBREAK`, que é testado | Rodar os testes num Prompt de Comando para cobrir também esse |

---

## Arquivos

```
cofre/
├─ __main__.py            ordem de proteção: dumps → memória → tratadores de saída → janela
├─ memoria.py             BufferSeguro: alocação, travamento, zeragem conferida, exclusão do WER
├─ protecao.py            dumps de falha, encerramento (sinais, exceções, logoff), aviso de suspensão
├─ notas.py               notas de texto e imagem (sem rede, sem disco)
├─ conversa.py            conversa com o worker (X-Volatil) ou com o llama-server direto
├─ rede.py                HTTP mínimo só para a rede local (https com certificado fixado), lendo direto em buffers travados
├─ jsonbuf.py             JSON montado e lido dentro dos buffers (sem passar por str)
├─ imagem.py              imagem da área de transferência (DIB) → exibição no Tk
├─ area_transferencia.py  cópia protegida e limpeza em 30 s
├─ tela.py                bloqueio de captura da janela
├─ verificacoes.py        paginação, hibernação, VM, dumps
├─ interface.py           a janela
└─ testes/                test_cofre.py (provas) e roteiro.py (processos filhos dos testes)
start_cofre.bat           abre o cofre sem o chat
firebase-worker/worker/volatil.py               lado do servidor (X-Volatil, GET /v1/volatil)
firebase-worker/worker/tls.py                   https na mesma porta do worker (certificado próprio)
app/tls_pc.py                                   o chat fixa o certificado de cada PC (o cofre usa o mesmo)
app/so_ram.py                                   a conversa só na RAM no próprio chat (mesmo modo volátil do servidor)
app/testes/teste_so_ram.py                      teste dela (llama-server e worker falsos)
firebase-worker/worker/verificacoes_sistema.py  cópia de cofre/verificacoes.py (mantenha as duas iguais)
```
