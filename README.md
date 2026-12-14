# 🐬 uncesorend — o seu próprio ChatGPT, rodando no seu PC

Rode um modelo de linguagem grande (**Dolphin-Mistral-24B**) **na sua placa de vídeo**, use pelo navegador, pelo
editor de código (Cursor / VS Code) ou pelo seu próprio programa — **de qualquer lugar da internet** — com uma API
**igual à da OpenAI**. Sem mensalidade, sem limite de mensagens e sem mandar seus dados para ninguém.

> 📜 **Projeto acadêmico, gratuito e sem garantias**, criado por **Cavaleiro AI**. Ao baixar, instalar ou usar, você
> aceita os **[Termos de Uso](TERMOS_DE_USO.md)** e a **[Licença](LICENSE)**: pode usar, copiar, modificar e
> compartilhar de graça, mantendo o crédito **Siga [@cavaleiro.ai](https://www.instagram.com/cavaleiro.ai/) no
> Instagram**. Resumo em [Licença e Termos de Uso](#-licença-e-termos-de-uso).

<p align="center">
  <img src="docs/img/painel-estado.png" alt="Painel do servidor mostrando worker ativo, motor pronto e uso da GPU" width="900">
</p>

| Você ganha | Como |
|---|---|
| ⚡ **Instalação em um passo** | um comando (ou dois cliques no `instalar.bat`) confere a placa, escolhe a versão do modelo que cabe nela e instala o chat e o servidor juntos, com um modelo só |
| 🖥️ **Um servidor de IA no seu PC** | um clique no `start.bat` abre o painel e carrega o modelo na GPU |
| 🎛️ **Painel no navegador** | liga/desliga, troca de modelo, muda configurações e vê o log, sem editar arquivos |
| 🔌 **API compatível com a OpenAI** | qualquer programa que fala com o ChatGPT fala com o seu modelo (só troca endereço e chave) |
| 🌍 **Acesso de qualquer lugar** | túnel gratuito do ngrok com endereço fixo `https://…ngrok-free.dev` |
| 🧑‍💻 **Chat dentro do Cursor / VS Code** | a extensão **Dolphin Chat** (inclusa) conversa e edita arquivos, com a sua aprovação |
| 💬 **Chat no navegador** | conversas organizadas em pastas, troca de modelo com um clique e uso da placa ao vivo (`start_chat.bat`); o modelo pode rodar neste PC ou em outro da rede |
| 🗝️ **Conversa só na RAM** | no próprio chat: a conversa fica só na memória da aba, nada vai para o disco e some ao fechar. Para memória travada e janela fora de prints, o cofre (`start_cofre.bat`) |
| 🔒 **Conversa criptografada na rede de casa** | o servidor atende `https://` na mesma porta e o chat de outro PC passa a usar sozinho, conferindo a identidade do servidor |
| 🔐 **Protegido por chave** | sem a chave, ninguém usa; pela internet só as rotas de modelo ficam abertas |

> Este guia foi escrito para **qualquer pessoa**, mesmo sem experiência. Siga os passos na ordem: cada um diz o que
> clicar e o que aparece quando dá certo. Palavra estranha (porta, IP, token, Base URL…)? Veja o
> **[Glossário](#-glossário)**. No fim, **[Aprenda como funciona](#-aprenda-como-funciona)** explica os conceitos.

---

## Sumário

1. [Como tudo se conecta](#-como-tudo-se-conecta)
2. [O que você precisa](#-o-que-você-precisa)
3. [Passo 1 — Baixar o projeto](#passo-1--baixar-o-projeto)
4. [Passo 2 — Instalar (uma vez)](#passo-2--instalar-uma-vez)
5. [Passo 3 — Ligar o servidor](#passo-3--ligar-o-servidor)
6. [Passo 4 — Conhecer o painel](#passo-4--conhecer-o-painel)
7. [Passo 5 — Testar a API](#passo-5--testar-a-api)
8. [Passo 6 — Usar em outros PCs da sua casa](#passo-6--usar-em-outros-pcs-da-sua-casa)
9. [Passo 7 — Usar de qualquer lugar (internet)](#passo-7--usar-de-qualquer-lugar-internet)
10. [Passo 8 — Conectar seus programas](#passo-8--conectar-seus-programas)
11. [Passo 9 — Ligar junto com o Windows](#passo-9--ligar-junto-com-o-windows)
12. [Passo 10 — Chat no navegador (opcional)](#passo-10--chat-no-navegador-opcional)
13. [Trocar de modelo](#-trocar-de-modelo)
14. [Atualizar e desinstalar](#-atualizar-e-desinstalar)
15. [Segurança](#-segurança)
16. [Problemas comuns](#-problemas-comuns)
17. [Glossário](#-glossário)
18. [Aprenda como funciona](#-aprenda-como-funciona)
19. [Outros recursos do projeto](#-outros-recursos-do-projeto)
20. [Estrutura das pastas](#-estrutura-das-pastas)
21. [Para desenvolvedores](#-para-desenvolvedores)
22. [Licença e Termos de Uso](#-licença-e-termos-de-uso)
23. [Créditos](#créditos)

### Escolha o seu caminho

Uma instalação só serve para tudo: o chat no navegador e o servidor usam o **mesmo motor e o mesmo modelo**, baixados
uma vez ([Passo 1](#passo-1--baixar-o-projeto) e [Passo 2](#passo-2--instalar-uma-vez)). Depois:

| Você quer… | Faça |
|---|---|
| **Só conversar com o modelo neste PC**, sem chave e sem internet | no fim da instalação, aperte **1** (abre o chat). O [Passo 10](#passo-10--chat-no-navegador-opcional) mostra a tela. Os passos 3 a 9 não são necessários |
| **Usar o modelo nos seus programas** (Cursor, VS Code, seu código), **em outros PCs da casa** ou **fora de casa** | Passos 3 a 9, na ordem (o 10 é opcional) |
| **Conversar pelo notebook** com o modelo rodando no PC da placa de vídeo | no PC da placa: Passos 1 a 3 e o 6; no notebook: Passo 1 instalando **só o chat** ([10.1](#101-instalar-uma-vez)) e o [10.7](#107-abrir-o-chat-aqui-com-o-modelo-rodando-em-outro-pc) |

### 🖼️ Guia das telas

Todas as telas do projeto estão neste guia com um print. No print, cada função tem um **número amarelo**, e a tabela
logo abaixo explica o que ele faz.

| Tela | Onde está |
|---|---|
| **Painel do servidor**: cabeçalho, Estado, Acesso, Modelo, Configuração, Perfis, Documentação e Log | [Passo 4](#passo-4--conhecer-o-painel) |
| **Extensão Dolphin Chat** (Cursor / VS Code): primeira vez, modo Chat, modo Agente, comandos, conversas anteriores | [Passo 8](#-dolphin-chat--extensão-para-cursor-e-vs-code-inclusa-neste-projeto) |
| **Chat no navegador**: tela principal, menus, modo e modelo, configurações, outros PCs, conversa só na RAM | [Passo 10](#passo-10--chat-no-navegador-opcional) |
| **Cofre** (janela só na RAM): conversa e notas | [10.9](#109-cofre-janela-só-na-ram) |

> Nos prints, os dados sensíveis (chave, IP, domínio do ngrok, impressão digital do certificado e id) estão cobertos
> por uma **tarja preta**. No seu PC eles aparecem normalmente. Nos textos, `192.168.0.50` e
> `seu-dominio.ngrok-free.dev` são só exemplos: use os seus.

---

## 🧭 Como tudo se conecta

```mermaid
flowchart LR
    subgraph PC["Seu PC com a placa NVIDIA"]
        direction TB
        P["Painel<br/>127.0.0.1:8765"] -->|liga / desliga| W["Worker (API)<br/>porta 8790"]
        W -->|pede o texto| M["llama.cpp + modelo .gguf<br/>porta 8182 (só local)"]
        P -->|liga| T["ngrok"]
    end
    T <-->|"https://seu-dominio.ngrok-free.dev"| I(("Internet"))
    I <--> C1["Cursor / VS Code<br/>(Dolphin Chat, Cline, Continue)"]
    I <--> C2["Seu programa / site<br/>(SDK openai, fetch, curl)"]
    L["PCs da sua casa"] <-->|"https:// ou http://IP-DO-PC:8790"| W
```

- **Motor (llama.cpp):** é quem roda o modelo na placa de vídeo. Fica escondido, só o próprio PC acessa.
- **Worker:** a "porta da frente". Confere a chave, organiza a fila e fala o idioma da OpenAI. Na rede de casa
  atende `https://` (criptografado) e `http://` na mesma porta.
- **Painel:** a página que abre no navegador para você controlar tudo.
- **ngrok:** cria um endereço `https://` na internet que leva até o worker, sem mexer no roteador.

---

## ✅ O que você precisa

| Item | Mínimo | Recomendado |
|---|---|---|
| Sistema | Windows 10 ou 11, 64 bits | — |
| Placa de vídeo | NVIDIA com **16 GB** de VRAM | NVIDIA com **24 GB** (RTX 3090 / 4090) |
| Driver NVIDIA | versão **550 ou mais nova** | o mais recente |
| Memória RAM | 16 GB | 32 GB |
| Disco | **25 GB livres** | SSD (o modelo carrega em segundos em vez de minutos) |
| Internet | para baixar 14 a 19 GB uma vez (uns 25 min a 100 Mbit/s; menos de 10 min a 300 Mbit/s) | — |
| Conta grátis | [ngrok.com](https://ngrok.com) — só se quiser usar fora de casa | — |

**Não precisa instalar nada antes.** O instalador confere a placa, o driver e o espaço no disco, instala o Python 3.12
se faltar (só para o seu usuário, sem pedir senha de administrador) e baixa o motor e o modelo **dentro da pasta do
projeto**. Não precisa de CUDA nem de compilar nada, e nenhuma conta é necessária, a não ser a do ngrok, se quiser usar
fora de casa. (A pasta do servidor se chama `firebase-worker` por motivo histórico; o nome não importa.)

> 💡 **Não sabe qual é a sua placa?** Não precisa saber: o instalador confere e escolhe a versão do modelo que cabe
> nela ([Passo 2](#passo-2--instalar-uma-vez)). Num PC sem placa NVIDIA (um notebook comum, por exemplo), ele instala
> só o chat, para conversar com o modelo de outro PC da casa. Para ver a placa antes: `Ctrl+Shift+Esc` (Gerenciador de
> Tarefas) → **Mais detalhes** → aba **Desempenho** → **GPU**. No topo aparece o nome da placa e, embaixo, a
> **Memória dedicada da GPU** (é a VRAM).

---

## Passo 1 — Baixar o projeto

> 📜 Ao baixar, você aceita os [Termos de Uso](TERMOS_DE_USO.md) e a [Licença](LICENSE) do projeto (resumo em
> [Licença e Termos de Uso](#-licença-e-termos-de-uso)).

**Opção A — um comando (recomendada).** Baixa o projeto para `C:\uncesorend` e já começa a instalação:

1. Aperte a tecla **Windows**, digite `PowerShell` e aperte **Enter**. Abre uma janela azul (ou preta).
2. Copie a linha abaixo (passe o mouse no quadro: o botão de copiar fica no canto direito), clique dentro da janela do
   PowerShell, cole com **Ctrl+V** (ou com o botão direito do mouse) e aperte **Enter**:

   ```powershell
   irm https://raw.githubusercontent.com/cavaleiro-ai/uncesorend/main/instalar-web.ps1 | iex
   ```

3. Primeiro aparece o resumo dos **Termos de Uso**: digite **S** e aperte **Enter** para aceitar (**L** abre o texto
   completo no navegador; **N** cancela sem baixar nada). Aí a instalação começa nessa mesma janela. Siga para o
   [Passo 2](#passo-2--instalar-uma-vez).

> 🔎 O comando baixa o arquivo [`instalar-web.ps1`](instalar-web.ps1) deste projeto e o executa. Ele é curto: dá para
> ler antes o que ele faz. Quer outra pasta? Antes do comando, rode `$env:UNCESOREND_PASTA = 'D:\IA\uncesorend'`.

**Opção B — pelo ZIP, sem digitar nada:**

1. No topo desta página do GitHub, clique no botão verde **<> Code** → **Download ZIP**. Vem o arquivo
   `uncesorend-main.zip`, com poucos MB (o modelo, que é grande, vem no Passo 2).
2. Na pasta **Downloads**, clique com o botão direito no ZIP → **Extrair Tudo…** → no campo de destino, apague o que
   estiver escrito, digite `C:\` → **Extrair**.
3. Abra o disco `C:` (Explorador → **Este Computador** → `C:`): apareceu a pasta **`uncesorend-main`**. Botão direito
   nela → **Renomear** → `uncesorend` → **Enter**.
4. **Confira:** dentro de `C:\uncesorend` devem estar o `instalar.bat`, o `start.bat` e as pastas `firebase-worker` e
   `docs`. Se em vez disso houver outra pasta `uncesorend-main` lá dentro, entre nela, selecione tudo (**Ctrl+A**),
   recorte (**Ctrl+X**), volte para `C:\uncesorend` e cole (**Ctrl+V**).
5. Dê dois cliques em **`instalar.bat`** e siga para o [Passo 2](#passo-2--instalar-uma-vez). (Aparecem dois
   `instalar`? Use o do tipo **Arquivo em Lotes do Windows**; o outro é o `instalar.ps1`, que ele chama.)

> ⚠️ Não rode nada **de dentro do ZIP** (abrindo o ZIP com dois cliques): os arquivos precisam ser extraídos antes.

> 🛡️ **Apareceu "O Windows protegeu o computador"** ao abrir o `instalar.bat`? É o aviso do Windows para arquivos
> baixados da internet. Clique em **Mais informações** → **Executar assim mesmo**. O instalador tira essa marca dos
> outros `.bat` do projeto, e o aviso não volta. Os `.bat` deste projeto são textos: dá para abrir qualquer um no
> Bloco de Notas (botão direito → **Editar**) e ler o que ele faz antes de rodar.

**Opção C — com Git** (para quem já usa o Git; ele se instala em [git-scm.com](https://git-scm.com/download/win)).
No PowerShell:

```powershell
git clone https://github.com/cavaleiro-ai/uncesorend.git C:\uncesorend
C:\uncesorend\instalar.bat
```

> 💡 **Use `C:\uncesorend`.** Todos os exemplos deste guia usam esse caminho. Evite pastas dentro do OneDrive, da Área
> de Trabalho ou com caminho muito longo. Se escolher outra pasta, troque `C:\uncesorend` pelo seu caminho em todos os
> comandos (inclusive no `TUNNEL_COMMAND` do Passo 7).

---

## Passo 2 — Instalar (uma vez)

A instalação acontece numa janela que mostra o andamento: a do PowerShell (Opção A) ou a janela preta do
`instalar.bat` (Opções B e C). **Na primeira vez**, antes de mexer em qualquer coisa, ele mostra um resumo dos
**Termos de Uso**: digite **S** e aperte **Enter** para aceitar (**L** abre o texto completo no Bloco de Notas; **N**
cancela sem mudar nada no PC). Na Opção A, essa pergunta já veio antes de baixar e não se repete. Depois disso, **você
só espera**. O instalador confere o PC, escolhe a versão do modelo e instala, uma vez só, o que o chat e o servidor
usam:

| Na tela | O que acontece | Tempo |
|---|---|---|
| `TERMOS DE USO E LICENÇA` | resumo dos [Termos de Uso](TERMOS_DE_USO.md) e da [Licença](LICENSE); continua com **S** + **Enter**. Só na primeira vez (na Opção A, aparece antes de baixar): o aceite fica em `local_data\termos_aceitos.txt` | o tempo de ler |
| `[1/6] Conferindo este PC` | lê a placa de vídeo, a memória dela (VRAM), o driver e o espaço no disco, e escolhe a versão do modelo (tabela abaixo) | segundos |
| `[2/6] Python 3.12` | se faltar, instala só para o seu usuário, sem pedir senha de administrador | 1 a 2 min, só se faltar |
| `[3/6] Chat no navegador` | cria a pasta `.venv` com as bibliotecas do chat (não mexe no resto do seu PC) | menos de 1 min |
| `[4/6] Servidor (API)` | o mesmo para o servidor, em `firebase-worker\.venv` | menos de 1 min |
| `[5/6] Motor llama.cpp (CUDA)` | baixa o programa que roda o modelo na placa (0,6 GB) para `llama.cpp\` | 1 a 2 min |
| `[6/6] Modelo` | baixa o **Dolphin-Mistral-24B** (13,4 ou 18 GB) para `models\`, em várias partes ao mesmo tempo. Mostra a porcentagem e a velocidade | **a parte demorada**: uns 20 a 25 min a 100 Mbit/s |
| `Ajustando as configurações` | cria o `firebase-worker\worker.env` e aponta o chat e o servidor para o mesmo motor e o mesmo modelo | segundos |

**Deu certo quando** aparece **"Pronto! Instalação concluída em … min"**. Logo embaixo ele pergunta o que abrir:
aperte **1** para o chat no navegador ([Passo 10](#passo-10--chat-no-navegador-opcional)), **2** para o servidor
([Passo 3](#passo-3--ligar-o-servidor)) ou **0** para nada. Sem resposta em 60 segundos, abre o chat. Das próximas
vezes, use os arquivos da pasta: `start_chat.bat` (chat) e `start.bat` (servidor).

**Se a internet cair** ou aparecer **`[erro]`**, leia a mensagem e **rode de novo** (dois cliques no `instalar.bat`,
ou o comando da Opção A): ele pula o que já está pronto e o download continua de onde parou. Deixe o PC ligado e sem
suspender enquanto baixa.

**A versão do modelo** é escolhida pela memória da placa:

| Sua placa | O instalador baixa | Tamanho | Qualidade |
|---|---|---|---|
| **24 GB** ou mais (RTX 3090, 4090, 5090) | `Q6_K` | 18 GB | quase igual ao original |
| **16 GB** (RTX 4060 Ti 16 GB, 4070 Ti Super, 4080, 5080) | `Q4_K_M`, e o servidor já vem com o contexto ajustado para caber (o perfil **Placa de 16 GB** do painel: 2 conversas de 8 mil tokens) | 13,4 GB | muito boa |
| menos de 16 GB | `Q4_K_M`: roda, mas parte do modelo fica na memória do PC e as respostas ficam lentas | 13,4 GB | muito boa |
| sem placa NVIDIA (ou sem o driver dela) | só o chat, para usar o modelo de outro PC da casa ([10.7](#107-abrir-o-chat-aqui-com-o-modelo-rodando-em-outro-pc)) | — | — |

> 💡 **Quer outra versão?** Rode o instalador com `--modelo`: abra a pasta `C:\uncesorend`, clique na barra de
> endereço do Explorador, digite `cmd` e **Enter**, e na janela preta digite, por exemplo,
> **`instalar.bat --modelo Q4_K_M`** e **Enter**. Opções: `Q4_K_M` (13,4 GB), `Q5_K_M` (15,6 GB), `Q6_K` (18 GB) e
> `Q8_0` (23,3 GB, só para placas de 32 GB). Ele baixa e passa a usar essa versão no chat e no servidor; a anterior
> fica em `models\` e pode ser apagada.

| Apareceu na tela | O que fazer |
|---|---|
| `Instalação cancelada: sem aceitar os Termos de Uso e a Licença não dá para instalar` | os termos não foram aceitos (ou a janela não tinha teclado). Rode de novo e digite **S** e **Enter**. Em instalação automática, rode antes `$env:UNCESOREND_ACEITO_TERMOS = '1'` |
| `ATENÇÃO: não achei placa de vídeo NVIDIA, ou o driver dela não está instalado` | sem placa NVIDIA, o instalador põe só o chat. Se o PC tem placa NVIDIA, instale o driver em [nvidia.com/drivers](https://www.nvidia.com/drivers), reinicie e rode o instalador de novo |
| `ATENÇÃO: o driver da NVIDIA (…) é antigo` | a instalação continua, mas o motor precisa do driver 550 ou mais novo: atualize em [nvidia.com/drivers](https://www.nvidia.com/drivers) e reinicie o PC antes de ligar o modelo |
| `[erro] o disco tem … GB livres e a instalação precisa de uns … GB` | libere espaço (Lixeira, Downloads) e rode de novo |
| `[erro] … falhou` ou `[erro] o download … parou` | internet instável: rode de novo, ele continua de onde parou |
| `[erro] o instalador do Python terminou com o código …` | instale à mão: [Python 3.12.10](https://www.python.org/downloads/release/python-31210/) → **Windows installer (64-bit)** → marque **Add python.exe to PATH** → **Install Now**. Depois rode o instalador de novo |
| `'irm' não é reconhecido como um comando interno…` | o comando da Opção A foi colado no Prompt de Comando (cmd), e não no PowerShell: abra o **PowerShell** e cole de novo |
| `[erro] A pasta C:\uncesorend ja existe e nao e deste projeto` | já existe uma pasta com esse nome, de outra coisa: renomeie a pasta antiga ou escolha outra pasta (dica da Opção A) |

---

## Passo 3 — Ligar o servidor

1. Na pasta principal (`C:\uncesorend`), dê dois cliques em **`start.bat`** (ou aperte **2** no fim da instalação).
2. Abre uma **janela preta** (deixe aberta — é o servidor) e o **navegador** com o painel em
   `http://127.0.0.1:8765`. Se o navegador não abrir sozinho, abra-o e digite esse endereço.
3. O worker **inicia sozinho**, com o modelo que o instalador baixou. **Na primeira vez**, o Windows pergunta se o
   **Python** pode acessar a rede: deixe marcado **Redes privadas** e clique em **Permitir acesso**. (Clicou em
   *Cancelar*? Os outros PCs da casa ficam bloqueados; o conserto está no [6.4](#64-não-conecta-no-outro-pc).)
4. Em 10 a 60 segundos o topo mostra **worker rodando** e **motor pronto**. 🎉 (Com o modelo num HD comum, alguns
   minutos.)

Na primeira vez o worker **cria uma chave secreta** (`API_KEY`) e grava no `worker.env`. É ela que seus programas
vão usar.

> **Prefere escolher o modelo antes de ligar?** Painel → **⚙ Configuração → Painel** → desligue `AUTO_START_WORKER` →
> **💾 Salvar no worker.env**. Aí o painel abre e espera você clicar em **▶ Iniciar worker com o modelo selecionado**.

> ⚠️ **Chat e servidor, um de cada vez neste PC:** os dois carregam o modelo na placa, e duas cópias não cabem. Ao
> abrir o `start.bat`, o painel fecha o modelo do chat deste PC, se ele estiver aberto.

**Para desligar:** feche a janela preta. Tudo (painel, worker, motor e túnel) é encerrado e a memória da placa é liberada.

---

## Passo 4 — Conhecer o painel

O painel é o centro de controle do servidor. Ele abre sozinho com o `start.bat` no endereço `http://127.0.0.1:8765`
(só funciona neste PC: ninguém de fora consegue abrir). Nos prints, cada **número amarelo** é explicado na tabela
logo abaixo.

### O cabeçalho e as abas

<p align="center"><img src="docs/img/painel-cabecalho.png" alt="Cabeçalho do painel com worker rodando, motor pronto, internet online, uso da GPU, id, relógio e as sete abas" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **worker** | `rodando` quando o servidor da API está ligado; `parado` quando está desligado |
| 2 | **motor** | o programa que roda o modelo na placa (llama-server): `pronto` quando já pode responder |
| 3 | **internet** | `online` quando o túnel do ngrok está no ar ([Passo 7](#passo-7--usar-de-qualquer-lugar-internet)) |
| 4 | **GPU** | memória da placa em uso / total e quanto a placa está trabalhando agora |
| 5 | **id** | a identificação desta instalação, criada na primeira vez (aparece nos logs) |
| 6 | relógio | hora da última atualização: o painel se atualiza sozinho a cada poucos segundos |
| 7 a 13 | abas | **Estado**, **Acesso**, **Modelo**, **Configuração**, **Perfis**, **Documentação** e **Log**, explicadas abaixo |

### ◉ Estado

<p align="center"><img src="docs/img/painel-estado.png" alt="Aba Estado com os cartões Worker, Motor e GPU, a configuração efetiva do modelo e os botões Iniciar, Parar e Limpar VRAM/RAM" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **Worker** | `ativo` ou `parado`, o número do processo (PID), desde quando está ligado e o modelo em uso. Os selos mostram o modo (**API direta**), o endereço da API e quantos pedidos estão **em geração**, **na fila** e já **respondidos** |
| 2 | **Motor (LLM)** | `pronto` quando o modelo está carregado; o endereço interno do motor (só neste PC), o modelo, as vagas (**slots**) e o contexto de cada vaga |
| 3 | **GPU** | memória livre da placa, o nome dela e a barra de uso da VRAM |
| 4 | **Configuração efetiva** | como o worker está trabalhando de fato: modelo, pastas, contexto, amostragem, system prompt, endereços da API e do agente. Serve para conferir se o que você salvou na aba Configuração foi aplicado |
| 5 | **▶ Iniciar worker com o modelo selecionado** | liga o servidor com o modelo marcado na aba Modelo (10 a 60 s) |
| 6 | **■ Parar worker** | desliga o servidor e tira o modelo da placa |
| 7 | **🧹 Limpar VRAM / RAM** | desliga o worker e encerra sobras que prendem a memória da placa: workers e motores de sessões anteriores, **inclusive o do chat no navegador**, se estiver aberto |
| 8 | **descarregar o ComfyUI também** | marcado, o botão 7 também pede para o ComfyUI (se você usa) soltar a memória da placa |

### 🌐 Acesso — tudo que você precisa para conectar um programa

<p align="center"><img src="docs/img/painel-acesso.png" alt="Aba Acesso com os dados de conexão, os botões de teste e do túnel, o quadro de segurança e o passo a passo para Cline, Cursor, Continue e Python" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **Base URL (internet)** | o endereço para usar **fora de casa**; o selo **túnel online** diz que ele está no ar |
| 2 | **Base URL (rede local)** | o endereço para os **outros PCs da sua casa** |
| 3 | **Rede local cifrada** | o mesmo endereço com `https://` (selo **TLS**): a conversa vai criptografada pela rede ([6.5](#65-conversa-criptografada-na-rede-de-casa-https)) |
| 4 | **Impressão digital** | a "identidade" do certificado deste servidor. O chat e o cofre de outro PC mostram o começo dela: confira que é igual |
| 5 | **API key** | a chave secreta. **Clique para copiar** (na tela aparecem só o começo e o fim) |
| 6 | **Modelo** | o nome para pôr nos programas: `dolphin` (qualquer nome funciona; vale o modelo carregado) |
| 7 | **Contexto** | quanto texto cabe em cada pedido e o tamanho padrão da resposta. Use este número nos programas |
| 8 | **Túnel** | se o túnel do ngrok está rodando pelo painel e o comando usado |
| 9 | **Testar endereço público** | faz um pedido de verdade pela internet e mostra se respondeu e em quanto tempo |
| 10 | **Testar rede local** | o mesmo teste pelo endereço da rede de casa |
| 11 | **Testar rede local (https)** | o mesmo teste, criptografado (o resultado aparece embaixo dos botões, veja o [6.5](#65-conversa-criptografada-na-rede-de-casa-https)) |
| 12 | **▶ Ligar túnel** | liga o ngrok (fica apagado quando o túnel já está ligado) |
| 13 | **■ Desligar túnel** | desliga o ngrok: o endereço da internet para de funcionar até ligar de novo |
| 14 | **Segurança** | resumo das proteções em vigor (chave obrigatória, o que fica fechado pela internet, https na rede) |
| 15 | **Cline** | passo a passo pronto, já com os seus dados |
| 16 | **Cursor** | passo a passo para os modelos próprios do Cursor (exige o plano pago) |
| 17 | **Continue** | o arquivo de configuração pronto para copiar |
| 18 | **Python / curl** | exemplos prontos com o seu endereço |

### ▣ Modelo — trocar de modelo com dois cliques

<p align="center"><img src="docs/img/painel-modelo.png" alt="Aba Modelo listando três arquivos .gguf com tamanho, VRAM necessária e se cabem na placa, e os botões Iniciar worker com o selecionado e Tornar padrão" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | bolinha de seleção | escolhe o modelo da linha |
| 2 | **Arquivo** | o nome do `.gguf`; o selo **padrão** marca o que abre quando o worker inicia |
| 3 | **Tamanho** | quanto o arquivo ocupa |
| 4 | **VRAM necessária** | quanto de memória da placa ele precisa com o contexto e as vagas configurados: **cabe** ou **pode faltar VRAM** |
| 5 | **Pasta** | onde o arquivo está |
| 6 | **▶ Iniciar worker com o selecionado** | liga o worker já com o modelo marcado. Com o worker ligado, clique antes em **■ Parar worker** (aba Estado) |
| 7 | **★ Tornar padrão** | grava o modelo marcado como padrão para os próximos inícios |
| 8 | resumo | quantos modelos foram encontrados e quanta memória da placa está livre agora |

### ⚙ Configuração — todas as opções, explicadas

<p align="center"><img src="docs/img/painel-config.png" alt="Aba Configuração na categoria Motor, com os campos, o ícone de ajuda, a chave de cada campo e os botões Salvar e Recarregar" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | categorias | **Motor**, **Geração**, **Memória (RAG)**, **API direta**, **Agente** e **Painel**. A que tem o ícone 🔥 é de um modo antigo, com fila, que não é mais usado: pode ignorá-la |
| 2 | descrição | o que a categoria controla |
| 3 | **ⓘ** | abre a explicação completa do campo (print abaixo) |
| 4 | chave | o nome técnico do campo: é a linha correspondente no `worker.env` |
| 5 | valor | lista, número, texto ou liga/desliga |
| 6 | dica | resumo do campo em uma linha |
| 7 | **💾 Salvar no worker.env** | grava tudo. Vale no próximo início do worker (**■ Parar** e **▶ Iniciar**) |
| 8 | **↺ Recarregar do arquivo** | descarta o que você mudou e ainda não salvou |
| 9 | arquivo | onde as configurações ficam gravadas |

Clicando no **ⓘ** de um campo:

<p align="center"><img src="docs/img/painel-config-ajuda.png" alt="Explicação do campo Modelo padrão aberta na lateral, com tabela de valor ideal por tarefa, valor atual e padrão e os botões Usar valor padrão e Ver na documentação" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | título | o nome do campo, a categoria e a chave; embaixo, o que ele faz e uma tabela com o **valor ideal para cada tarefa** |
| 2 | **atual** e **padrão** | o valor em uso e o valor de fábrica |
| 3 | **Usar valor padrão** | põe o valor de fábrica no formulário (depois clique em **💾 Salvar**) |
| 4 | **Ver na documentação** | abre a aba Documentação nesse campo |
| 5 | **✕** | fecha a explicação |

**Todos os campos da Configuração** (64, por categoria; clique para abrir):

<details><summary><b>⚙ Motor</b> — Qual modelo carregar e como o llama-server usa a GPU. (16 campos)</summary>

| Campo | Chave no `worker.env` | Para que serve |
|---|---|---|
| Modelo padrão (.gguf) | `GGUF_FILE` | Arquivo carregado ao iniciar. A lista vem das pastas em MODELS_DIR. |
| Pastas de modelos | `MODELS_DIR` | Uma ou mais pastas separadas por ';'. Vazio = models\ da pasta principal (a mesma do chat). |
| Pasta dos binários llama.cpp | `LLAMACPP_DIR` | Vazio = llama.cpp\ da pasta principal (o mesmo motor do chat). |
| Conversas simultâneas (slots) | `LLAMACPP_PARALLEL` | Quantos documentos o motor atende ao mesmo tempo. |
| Documentos em paralelo no worker | `WORKER_CONCURRENCY` | 0 = igual aos slots. |
| Contexto total (tokens) | `LLAMACPP_CTX_TOTAL` | Dividido entre os slots. 2 slots × 16k = 32768. |
| Tipo do KV cache | `LLAMACPP_KV_TYPE` | q8_0 usa metade da VRAM do f16 com perda desprezível. |
| Threads de CPU | `LLAMACPP_THREADS` | Núcleos físicos do processador. |
| Modelo maior que a VRAM: excedente vai para | `GPU_OVERFLOW` | cpu = camadas excedentes na RAM calculadas pela CPU (padrão). ram = tudo na GPU, driver pagina para a RAM (mais lento). |
| Flags extras do llama-server | `LLAMACPP_EXTRA_ARGS` | Ex.: --no-mmap --mlock |
| Porta do motor | `ENGINE_PORT` | Só 127.0.0.1. Se ocupada, o worker escolhe a próxima livre. |
| Subir o llama-server junto com o worker | `START_ENGINE` | Desligue para usar uma LLM já em execução (ENGINE_URL). |
| URL de uma LLM externa | `ENGINE_URL` | Usada só com START_ENGINE desligado. Ex.: http://127.0.0.1:8080/v1 |
| Chave da LLM externa | `ENGINE_API_KEY` | Se a API exigir. |
| Nome do modelo na API | `ENGINE_MODEL` | Alias usado nas requisições. |
| Tempo máximo por resposta (s) | `ENGINE_TIMEOUT_S` | Aguardar a LLM até este limite. |

</details>

<details><summary><b>✨ Geração</b> — Como o modelo escolhe as palavras: criatividade, tamanho e anti-repetição. (7 campos)</summary>

| Campo | Chave no `worker.env` | Para que serve |
|---|---|---|
| Temperature | `TEMPERATURE` | Baixa = previsível; alta = criativa. |
| Top-p | `TOP_P` | Corta a cauda de tokens improváveis. |
| Máx. de tokens por resposta | `MAX_TOKENS` | Limite da resposta (não do contexto). |
| Repeat penalty (llama.cpp) | `REPEAT_PENALTY` | 1,0 = desligado; 1,1-1,3 evita loops; 0 = não enviar. |
| Frequency penalty | `FREQUENCY_PENALTY` | Penaliza tokens proporcionalmente à frequência. |
| Presence penalty | `PRESENCE_PENALTY` | Penaliza tokens já presentes (incentiva novos assuntos). |
| System prompt | `SYSTEM_PROMPT` | Personalidade e regras do assistente. |

</details>

<details><summary><b>🧠 Memória (RAG)</b> — Como o worker lembra cada conversa: trocas recentes, trechos antigos e resumo. (6 campos)</summary>

| Campo | Chave no `worker.env` | Para que serve |
|---|---|---|
| Prefixo no Storage | `RAG_PREFIX` | Arquivo por chat em <prefixo><codigo_chat>.json |
| Trocas recentes enviadas inteiras | `RECENT_TURNS` | Últimas perguntas/respostas incluídas por completo. |
| Trechos antigos recuperados | `RETRIEVE_TOP_K` | Quantas trocas antigas relevantes entram como contexto. |
| Resumir a cada N trocas antigas | `SUMMARY_TRIGGER_TURNS` | Acúmulo que dispara a atualização do resumo. |
| Limite do contexto (caracteres) | `MAX_CONTEXT_CHARS` | ~4 caracteres por token. |
| Máx. de trocas guardadas por chat | `MAX_TURNS_STORED` | Acima disso as mais antigas são descartadas. |

</details>

<details><summary><b>🔌 API direta</b> — o modo em uso: seus programas mandam o pedido por HTTP e recebem a resposta na hora. (14 campos)</summary>

| Campo | Chave no `worker.env` | Para que serve |
|---|---|---|
| Endereço em que a API escuta | `API_HOST` | 0.0.0.0 = aceita outras máquinas; 127.0.0.1 = só este PC. |
| Porta da API | `API_PORT` | Padrão 8790. Se estiver em uso o worker não sobe (avisa). |
| Chave da API | `API_KEY` | A senha dos seus programas. Criada sozinha na primeira vez; troque se vazar. |
| IPs permitidos (CSV) | `API_ALLOWED_IPS` | Vazio = qualquer IP com a chave. Ex.: 203.0.113.10,100.64.0.0/10 |
| Pedidos em espera (fila) | `API_MAX_QUEUE` | Além dos slots ativos. Acima disso responde 503 busy. |
| Espera máxima na fila (s) | `API_QUEUE_TIMEOUT_S` | Passou disso, o pedido recebe 503. |
| Rotas compatíveis com a OpenAI | `OPENAI_ENABLED` | GET /v1/models e POST /v1/chat/completions (Cursor, SDK openai...). |
| Nome do modelo nas rotas OpenAI | `OPENAI_MODEL_NAME` | Vazio = ENGINE_MODEL (dolphin). |
| max_tokens padrão (OpenAI) | `OPENAI_MAX_TOKENS` | Quando o cliente não informa. |
| Penalidade de repetição (OpenAI) | `OPENAI_REPEAT_PENALTY` | 1.0 = desligada; padrão 1.05. |
| Agente e MCP pela internet | `API_PUBLIC_AGENT` | false = só a rede local usa /v1/agent e /mcp. |
| HTTPS na rede local | `API_TLS` | true = a mesma porta aceita http:// e https:// (certificado próprio). |
| Exigir HTTPS da rede local | `API_LAN_REQUIRE_TLS` | true = http:// de outro PC recebe 403 (este PC e o túnel continuam). |
| Pasta da memória em disco | `LOCAL_DATA_DIR` | Memória por chat em <pasta>/storage/<RAG_PREFIX><codigo_chat>.json |

</details>

<details><summary><b>🤖 Agente</b> — POST /v1/agent: o modelo planeja e executa tarefas com ferramentas (shell, Python, arquivos, HTTP, web) NESTE PC. (15 campos)</summary>

| Campo | Chave no `worker.env` | Para que serve |
|---|---|---|
| Agente ligado | `AGENT_ENABLED` | Desligado: POST /v1/agent responde 404; só o chat funciona. |
| Ferramentas ativas (CSV) | `AGENT_TOOLS` | shell, python, read_file, write_file, edit_file, list_dir, search_files, http_request, web_search, fetch_page, remember. Remova as que não quiser. |
| Pasta de trabalho | `AGENT_WORKSPACE` | Onde o agente lê/grava arquivos. Vazio = agent_workspace\ do worker. |
| Arquivos em qualquer pasta do PC | `AGENT_ALLOW_ANY_PATH` | Ligado: read/write/list alcançam o disco inteiro. |
| Comandos que o shell recusa (regex ; separadas) | `AGENT_BLOCKED_COMMANDS` | Padrão cobre formatar/apagar disco, desligar, boot e registro. Vazio = sem bloqueio. |
| Máximo de passos por tarefa | `AGENT_MAX_STEPS` | Chamadas de ferramenta antes de pedir um resumo. O cliente pode mudar por pedido. |
| Autoverificação no fim | `AGENT_VERIFY` | Após usar ferramentas, o modelo revisa se cumpriu a tarefa antes de entregar. |
| Temperature do agente | `AGENT_TEMPERATURE` | Baixa deixa as chamadas de ferramenta mais previsíveis. |
| Máx. de tokens por passo | `AGENT_MAX_TOKENS` | Limite de cada geração do agente (raciocínio + chamada, ou resposta final). |
| Tempo máximo por ferramenta (s) | `AGENT_TOOL_TIMEOUT_S` | shell/python/HTTP são interrompidos ao passar disto. |
| Saída de ferramenta enviada ao modelo (caracteres) | `AGENT_TOOL_OUTPUT_CHARS` | Saídas maiores são cortadas (início + fim). |
| Limite do transcrito da tarefa (caracteres) | `AGENT_CONTEXT_CHARS` | Acima disso, resultados antigos são encurtados. |
| Hosts permitidos para http_request/fetch_page (CSV) | `AGENT_HTTP_ALLOWED_HOSTS` | Vazio = qualquer host. Ex.: api.meusite.com,github.com |
| Instruções extras do agente | `AGENT_EXTRA_PROMPT` | Acrescentadas ao prompt do agente (regras da sua empresa, formato de resposta…). |
| Validade de execução pausada (s) | `AGENT_RUN_TTL_S` | Tempo que uma tarefa esperando ferramenta do cliente fica viva. |

</details>

<details><summary><b>🖥 Painel</b> — Comportamento deste painel e do modo console. (6 campos)</summary>

| Campo | Chave no `worker.env` | Para que serve |
|---|---|---|
| Iniciar o worker ao abrir o painel | `AUTO_START_WORKER` | Ligado: o start já carrega o modelo padrão. |
| Endereço público (internet) | `PUBLIC_URL` | Ex.: https://nome.ngrok-free.dev — sem /v1. Vazio = só rede local. |
| Comando do túnel | `TUNNEL_COMMAND` | O painel roda isto ao abrir (se o túnel já não estiver rodando). |
| Porta do painel | `PANEL_PORT` | Se ocupada, usa a próxima livre. |
| Menu de modelo no modo console (--cli) | `MODEL_MENU` | Só afeta start_worker.bat --cli. |
| Nível de log | `LOG_LEVEL` | Detalhe do logs\worker.log. |

</details>

### ⚡ Perfis — configurações prontas

<p align="center"><img src="docs/img/painel-perfis.png" alt="Aba Perfis com oito cartões de configurações prontas: atendimento, criativo, preciso, máxima concorrência, placa de 16 GB, memória longa, API direta e agente autônomo" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | nome do perfil | para que tipo de uso ele foi feito |
| 2 | descrição | o que muda na prática (velocidade, quantas conversas ao mesmo tempo, tamanho do contexto) |
| 3 | etiquetas | cada uma é um campo e o valor que o perfil coloca nele |
| 4 | **Aplicar ao formulário** | preenche a aba Configuração com esses valores. **Nada é gravado ainda** |

| Perfil | Quando usar |
|---|---|
| **Atendimento / chat (padrão)** | uso geral: respostas objetivas, 2 conversas de 16 mil tokens ao mesmo tempo |
| **Criativo** | histórias, roleplay e brainstorm: mais variedade e respostas longas |
| **Preciso / técnico** | código, fatos e extração de dados: respostas literais e repetíveis |
| **Máxima concorrência** | muitas pessoas usando ao mesmo tempo (8 conversas de 8 mil tokens), com o modelo Q4_K_M |
| **Placa de 16 GB** | RTX 4070 Ti, 4060 Ti 16 GB e parecidas |
| **Memória longa** | documentos e conversas grandes: 32 mil tokens por pedido, uma conversa por vez |
| **API direta** | garante o modo de atendimento em uso (API direta) e os valores padrão da porta e da fila da API |
| **Agente autônomo** | liga o agente, que **executa comandos neste PC**. Só use se souber o que está fazendo ([Segurança](#-segurança)) |

Depois de **Aplicar ao formulário**:

<p align="center"><img src="docs/img/painel-perfil-aplicado.png" alt="Aba Configuração depois de aplicar um perfil, com o campo alterado destacado em amarelo e o aviso de 3 alterações não salvas" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | aba Configuração | abre sozinha |
| 2 | campo destacado | cada campo que o perfil mudou fica com a borda amarela |
| 3 | contador | quantas alterações ainda não foram salvas |
| 4 | **💾 Salvar no worker.env** | grava. Depois **■ Parar** e **▶ Iniciar** o worker. Desistiu? **↺ Recarregar do arquivo** |

### 📘 Documentação

<p align="center"><img src="docs/img/painel-docs.png" alt="Aba Documentação filtrada pela palavra contexto, mostrando a explicação completa de cada campo com tabela de valor ideal e os valores atual e padrão" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | busca | mostra só os campos com a palavra digitada (ex.: `contexto`) |
| 2 | categoria | a categoria dos campos que aparecem embaixo |
| 3 | campo | a explicação completa e a tabela **tarefa / valor ideal / por quê** |
| 4 | **atual** e **padrão** | o valor em uso e o valor de fábrica |

### ≣ Log

<p align="center"><img src="docs/img/painel-log.png" alt="Aba Log com o log do worker à esquerda e o do console e do motor à direita" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **atualizar a cada 3 s** | desmarque para ler com calma; os arquivos ficam na pasta `firebase-worker\logs` |
| 2 | **Worker** | o que o servidor fez: início, pedidos, avisos e erros |
| 3 | **Console e motor** | a janela preta e o motor. Erros de falta de memória da placa aparecem aqui |

Quando algo dá errado, o motivo quase sempre está no Log. Veja também [Problemas comuns](#-problemas-comuns).

---

## Passo 5 — Testar a API

1. Copie a chave no painel: aba **🌐 Acesso** → clique na chave.
2. Abra o **PowerShell** neste mesmo PC: tecla **Windows** → digite `PowerShell` → **Enter**. É uma janela onde se
   digitam comandos.
3. Copie o bloco abaixo, cole no PowerShell (**botão direito** do mouse cola) e troque `COLE_A_CHAVE_AQUI` pela
   chave, **mantendo as aspas**. Aperte **Enter**.

```powershell
$KEY = "COLE_A_CHAVE_AQUI"
curl.exe -s http://127.0.0.1:8790/v1/models -H "Authorization: Bearer $KEY"
```

Deve aparecer um texto com `dolphin` no meio. Agora uma pergunta de verdade (cole e aperte **Enter**):

```powershell
curl.exe -s http://127.0.0.1:8790/v1/chat/completions `
  -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" `
  -d '{\"model\":\"dolphin\",\"messages\":[{\"role\":\"user\",\"content\":\"Diga oi em uma frase\"}]}'
```

A resposta vem numa linha comprida: procure `"content":`. O texto logo depois é a resposta do modelo. Apareceu?
**Seu servidor de IA está funcionando.** ✅ Letras com acento podem aparecer trocadas por códigos estranhos: é só
a janela do PowerShell que mostra assim, a resposta está certa.

> Estes comandos são para o **Windows PowerShell**, o que já vem no Windows. No **PowerShell 7** (instalado à parte),
> tire as barras invertidas `\` que ficam antes das aspas no último comando.

---

## Passo 6 — Usar em outros PCs da sua casa

O modelo roda **só no PC com a placa de vídeo** (o servidor). Os outros PCs da casa (notebook, PC do escritório…)
**não precisam do modelo nem de placa de vídeo**: nos programas (Dolphin Chat, Cline, seu código…) eles só usam o
endereço e a chave do servidor. Para usar o **chat no navegador** num desses PCs, instale nele só o chat
([10.7](#107-abrir-o-chat-aqui-com-o-modelo-rodando-em-outro-pc)). Funciona com cabo ou Wi-Fi, desde que estejam
no **mesmo roteador**.

```
 Notebook / outro PC ──https:// (ou http://) IP-DO-SERVIDOR:8790/v1──▶ PC com a placa (worker + modelo)
```

### 6.1 No servidor (o PC com a placa), uma vez

1. Faça os Passos 1 a 3 nele e deixe o worker **rodando**.
2. Na pasta `firebase-worker`, clique com o botão direito em **`firewall_api.bat`** → **Executar como administrador**
   → **Sim**. Deve aparecer *"Porta 8790 liberada no Firewall do Windows"*.
3. Se o Windows perguntou *"Permitir que o Python acesse redes?"* quando o worker ligou, clique em **Permitir**.
   (Clicou em Cancelar? Veja "Não conecta" logo abaixo.)
4. Pegue o endereço: painel → aba **🌐 Acesso** → **Base URL (rede local)**, algo como `http://192.168.0.50:8790/v1`.
   A parte entre `http://` e `:8790` (aqui, `192.168.0.50`) é o **IP do servidor**: o "endereço" dele na rede de casa.
5. **Reserve esse IP no roteador** (recomendado). Sem isso, o IP pode mudar quando o PC ou o roteador reiniciar, e os
   outros PCs perdem a conexão. Para entrar no roteador, digite no navegador o endereço da etiqueta embaixo dele
   (costuma ser `192.168.0.1` ou `192.168.1.1`) e entre com o usuário e a senha da etiqueta. Procure **Reserva de
   DHCP**, **IP fixo** ou **Address Reservation** (no menu LAN ou DHCP) e reserve o IP para este PC. Não achou? Pode
   pular: quando o IP mudar, pegue o novo na aba 🌐 Acesso e troque nos programas.
6. Deixe a suspensão em **Nunca** (Configurações → Sistema → Energia): PC suspenso não responde.

> 💡 O **painel** (`http://127.0.0.1:8765`) só abre **no próprio servidor**, por segurança. Para ligar, parar ou trocar
> o modelo estando em outro PC, acesse o servidor à distância: a Área de Trabalho Remota do Windows só recebe conexões
> nas edições **Pro**; no Windows Home, use o AnyDesk ou parecido. Para o servidor já ligar tudo sozinho quando o PC
> liga, veja o [Passo 9](#passo-9--ligar-junto-com-o-windows).

### 6.2 No outro PC: testar

Abra o **PowerShell** no outro PC (tecla Windows → digite `PowerShell` → Enter) e rode, trocando o IP pelo do servidor:

```powershell
curl.exe -s http://192.168.0.50:8790/healthz
```

Se aparecer uma resposta com `ok`, a rede está certa. Agora com a chave (copiada da aba 🌐 Acesso):

> 🔑 **Como levar a chave para o outro PC:** copie na aba 🌐 Acesso do servidor e cole num arquivo de texto num
> pendrive (apague depois), ou digite com cuidado. Evite mandar por e-mail ou mensageiro: quem tem a chave usa o seu
> modelo.

```powershell
$KEY = "COLE_A_CHAVE_AQUI"
curl.exe -s http://192.168.0.50:8790/v1/models -H "Authorization: Bearer $KEY"
```

Apareceu `"id": "dolphin"`? Pronto: use **`http://IP-DO-SERVIDOR:8790/v1`** como Base URL nos programas do
[Passo 8](#passo-8--conectar-seus-programas), com a mesma chave.

> ⚠️ O botão **Testar rede local** do painel roda no próprio servidor, então dá certo mesmo com o firewall bloqueando
> os outros PCs. O teste que vale é este, feito **no outro PC**.

### 6.3 O que funciona pela rede de casa

| Recurso | Pela rede de casa | Pela internet (ngrok) |
|---|---|---|
| Chat / API da OpenAI (`/v1/chat/completions`) | ✅ | ✅ |
| Dolphin Chat, Cline, Continue, seu código | ✅ | ✅ |
| Agente (`/v1/agent`) e MCP do Cursor (`/mcp`) | ✅ | ❌ bloqueado por segurança |
| Modelos próprios **nativos** do Cursor (plano pago) | ❌ os pedidos saem dos servidores do Cursor | ✅ |
| Chat no navegador (Passo 10) aberto no outro PC, usando o modelo do servidor | ✅ ([10.7](#107-abrir-o-chat-aqui-com-o-modelo-rodando-em-outro-pc)) | ✅ |
| Conversa só na RAM (no chat ou no cofre) com o modelo do servidor | ✅ ([10.8](#108-conversa-só-na-ram)) | ❌ de propósito: só rede local |
| Conversa criptografada (`https://`) | ✅ automático no chat e no cofre ([6.5](#65-conversa-criptografada-na-rede-de-casa-https)) | ✅ sempre (o endereço do ngrok é https) |

> 🔒 **Quer que só alguns PCs possam usar?** Painel → **⚙ Configuração → API direta** → `API_ALLOWED_IPS` = os IPs
> permitidos separados por vírgula (ex.: `192.168.0.20,192.168.0.21`) → **Salvar** → **Parar** e **Iniciar**.
> Vazio = qualquer PC que tenha a chave.

### 6.4 Não conecta? (no outro PC)

| O que aparece | Causa | Solução |
|---|---|---|
| Demora e dá erro (timeout) | firewall do servidor bloqueando | rode o `firewall_api.bat` **como administrador** de novo; veja a linha abaixo |
| Continua dando timeout | você clicou em **Cancelar** no aviso do Python, e o Windows criou uma regra de **bloqueio** (bloqueio vence a liberação) | no servidor: Painel de Controle → **Firewall do Windows Defender** → **Permitir um aplicativo** → **Alterar configurações** → marque **Privada** e **Pública** em todas as linhas **Python** → OK |
| *Connection refused* / recusada | worker parado, ou `API_HOST=127.0.0.1` | painel → **▶ Iniciar**; em ⚙ Configuração → API direta deixe `API_HOST` = `0.0.0.0` |
| Funcionava e parou | o IP do servidor mudou | veja o IP novo na aba 🌐 Acesso e reserve-o no roteador (6.1, item 5) |
| Nada responde, nem o `healthz` | PCs em redes diferentes: Wi-Fi de **convidados**, "isolamento de AP/clientes" ligado no roteador, ou VPN ligada | conecte os dois na rede principal; desligue a VPN para testar |
| `401` | chave errada | copie de novo na aba 🌐 Acesso |
| `403 IP não permitido` | o PC não está em `API_ALLOWED_IPS` | acrescente o IP dele ou deixe o campo vazio |
| `403 tls_required` | o servidor só aceita `https://` da rede (`API_LAN_REQUIRE_TLS=true`) | use `https://` (o chat faz sozinho) ou desligue essa opção (6.5) |

### 6.5 Conversa criptografada na rede de casa (https)

Pela internet, o endereço do ngrok já é `https://`. Na rede de casa, o worker também atende **`https://` na mesma
porta 8790**: não precisa de regra nova no firewall, e o `http://` continua funcionando para quem já usa.

| Quem conecta | O que fazer |
|---|---|
| Chat no navegador ([10.7](#107-abrir-o-chat-aqui-com-o-modelo-rodando-em-outro-pc)) e cofre ([10.9](#109-cofre-janela-só-na-ram)) de outro PC | **nada**: o chat passa a usar `https://` sozinho e o card do PC mostra **🔒 criptografada** |
| Dolphin Chat, Cline, Continue, Open WebUI… | continuam em `http://IP:8790/v1`; para criptografar, use o endereço da internet (já é https) |
| Seu código | `https://IP:8790/v1` com o certificado do servidor fixado (exemplo abaixo) |

**Como funciona, em uma frase:** na primeira vez que liga, o worker cria um **certificado próprio** (a "identidade"
dele) e mostra a **impressão digital** na aba 🌐 Acesso. O chat de outro PC guarda esse certificado no primeiro contato
e, daí em diante, **só aceita exatamente ele**: outro computador no caminho não lê a conversa nem se passa pelo
servidor.

**Conferir (opcional, uma vez):** no chat, Configurações → LLM, passe o mouse sobre **🔒 criptografada** no card do PC.
O começo da impressão digital que aparece (ex.: `59:08:6A:9D:…`) tem de ser igual ao começo da **Impressão digital**
na aba 🌐 Acesso do painel do servidor.

<p align="center"><img src="docs/img/painel-https.png" alt="Aba Acesso do painel com Base URL (rede local), Rede local cifrada com o endereço https e a tag TLS, e a Impressão digital do certificado" width="760"></p>

| Situação | O que acontece | O que fazer |
|---|---|---|
| Servidor com o worker antigo | o card mostra **sem criptografia** | atualize a pasta `firebase-worker` do servidor, reinicie o worker e clique no **cadeado** do card do PC |
| *"certificado diferente do salvo"* | o servidor apresentou outra identidade | reinstalou o worker ou apagou `local_data\tls` lá? Clique no **cadeado** do card, confira a impressão digital nova com o painel e aceite. Não mexeu em nada? **Não aceite.** |
| Quer recusar `http://` de outros PCs | — | painel → ⚙ Configuração → API direta → **`API_LAN_REQUIRE_TLS`** = `true` → Salvar → Parar e Iniciar. O próprio servidor e o túnel continuam; programas da rede que só falam http param de funcionar |
| Quer desligar o https | — | `API_TLS` = `false` (não recomendado) |

No seu código (Python), copie o certificado do servidor (`firebase-worker\local_data\tls\certificado.pem`: é público,
pode copiar; a chave privada `chave.pem` **não** sai de lá):

```python
import ssl, httpx
from openai import OpenAI

ctx = ssl.create_default_context(cafile="certificado.pem")   # só aceita o seu servidor
ctx.check_hostname = False                                    # o certificado fixado já identifica o servidor
c = OpenAI(base_url="https://192.168.0.50:8790/v1", api_key="SUA_CHAVE", http_client=httpx.Client(verify=ctx))
```

---

## Passo 7 — Usar de qualquer lugar (internet)

Usamos o **ngrok**, que é gratuito e dá um **endereço fixo** com HTTPS, sem abrir portas no roteador.

### 7.1 Criar a conta e pegar o token

1. Crie uma conta grátis em **[dashboard.ngrok.com/signup](https://dashboard.ngrok.com/signup)**.
2. No menu, abra **Your Authtoken** e copie o token. **Não compartilhe esse token.**
3. No menu, abra **Domains** (ou **Universal Gateway → Domains**) e pegue o seu **domínio estático grátis**,
   algo como `palavra-palavra-palavra.ngrok-free.dev`.

### 7.2 Instalar o ngrok na pasta do projeto

1. Baixe o ngrok para Windows em **[ngrok.com/download](https://ngrok.com/download)** (um arquivo `.zip`).
2. Crie a pasta `C:\uncesorend\ngrok`. Clique com o botão direito no `.zip` baixado → **Extrair Tudo…** → **Extrair**
   e mova o **`ngrok.exe`** que saiu dele para `C:\uncesorend\ngrok`.
3. Abra o **Bloco de Notas** e cole o texto abaixo. Use o botão de copiar no canto do quadro e **não mexa nos espaços
   do começo das linhas**: eles fazem parte do formato. Troque `COLE_SEU_AUTHTOKEN_AQUI` pelo seu token e
   `SEU-DOMINIO` pelo seu domínio do 7.1.
4. **Arquivo → Salvar como** → vá até `C:\uncesorend\ngrok` → em **Tipo**, escolha **Todos os arquivos** → nome
   **`ngrok.yml`** → **Salvar**.

```yaml
version: 3
agent:
  authtoken: COLE_SEU_AUTHTOKEN_AQUI
endpoints:
  - name: uncesorend
    url: https://SEU-DOMINIO.ngrok-free.dev
    upstream:
      url: http://127.0.0.1:8790
```

> 🛡️ O antivírus apagou ou bloqueou o `ngrok.exe`? Alguns antivírus desconfiam de programas de túnel. Baixe de novo
> do site oficial e libere a pasta `C:\uncesorend\ngrok` no antivírus.

### 7.3 Avisar o painel

Painel → **⚙ Configuração → Painel**, preencha e **Salve**:

| Campo | Valor |
|---|---|
| `PUBLIC_URL` | `https://SEU-DOMINIO.ngrok-free.dev` (sem `/v1` no fim) |
| `TUNNEL_COMMAND` | `C:\uncesorend\ngrok\ngrok.exe start --all --config C:\uncesorend\ngrok\ngrok.yml --log C:\uncesorend\ngrok\ngrok.log` |
| `AUTO_START_WORKER` | `true` (o padrão: já liga tudo ao abrir) |

### 7.4 Ligar e testar

1. Aba **🌐 Acesso** → **▶ Ligar túnel**. O cabeçalho passa a mostrar **internet online**.
2. Clique em **Testar endereço público**: deve aparecer ✔ com o tempo de resposta.
3. Pronto: seu endereço é **`https://SEU-DOMINIO.ngrok-free.dev/v1`** e funciona de qualquer lugar.

> ⚠️ **Voltou uma página HTML em vez da resposta?** No plano grátis, o ngrok mostra uma página de aviso para quem
> acessa **pelo navegador**. O Dolphin Chat já se previne, e programas como o Cline, o Continue e os SDKs da OpenAI
> costumam funcionar sem nada a mais. Se o seu código roda dentro de uma página da web (ou recebeu HTML), envie o
> cabeçalho `ngrok-skip-browser-warning: 1`: os exemplos do Passo 8 já mostram como.

**Alternativa sem limites do plano grátis:** Cloudflare Tunnel com um domínio seu. Veja
[firebase-worker/docs/GUIA_API_OPENAI.md](firebase-worker/docs/GUIA_API_OPENAI.md#o-túnel-ngrok).

---

## Passo 8 — Conectar seus programas

Os dados são sempre estes (estão na aba **🌐 Acesso**):

| Campo | Valor |
|---|---|
| **Base URL** | `https://SEU-DOMINIO.ngrok-free.dev/v1` (fora de casa) ou `http://IP-DO-PC:8790/v1` (em casa) |
| **API Key** | a sua `API_KEY` |
| **Modelo** | `dolphin` |
| **Contexto** | o número de **Contexto** da aba 🌐 Acesso (16 384 tokens no padrão) · resposta até 4096 |

> Quer 32 768 tokens por pedido (conversas e arquivos maiores)? Em placa de 24 GB: painel → **⚡ Perfis** →
> **Memória longa** → **Aplicar ao formulário** → **💾 Salvar no worker.env** → **Parar** e **Iniciar**. O preço é
> atender uma conversa por vez.

### 🐬 Dolphin Chat — extensão para Cursor e VS Code (inclusa neste projeto)

Um chat igual ao dos assistentes famosos, **dentro do editor**, que funciona até no plano grátis do Cursor. Tem dois
modos: **💬 Chat** (só conversa) e **🛠 Agente** (lê o projeto, edita arquivos e roda comandos, **sempre pedindo a
sua aprovação**).

**Instalar:**

1. Precisa do **[VS Code](https://code.visualstudio.com)** ou do **[Cursor](https://cursor.com)** instalado.
2. Pegue o arquivo da extensão: no PC com o projeto, ele está em `C:\uncesorend\dolphin-chat\dolphin-chat-0.1.3.vsix`.
   Num PC sem o projeto, abra a pasta `dolphin-chat` nesta página do GitHub → clique em `dolphin-chat-0.1.3.vsix` →
   botão **Download raw file** (a setinha para baixo, à direita).
3. No Cursor ou VS Code: **Ctrl+Shift+P** → digite `Install from VSIX` → **Extensions: Install from VSIX...** →
   escolha o arquivo.
4. **Ctrl+Shift+P** → `Developer: Reload Window`.

**Configurar (uma vez):**

1. **Ctrl+Shift+P** → **Dolphin: Configurar chave da API** → cole a chave (fica no cofre de senhas do editor).
2. **Ctrl+,** (Configurações) → procure **dolphin.baseUrl** → coloque a sua Base URL (com `/v1`). No próprio
   servidor, o padrão `http://127.0.0.1:8790/v1` já serve.
3. Se a aba 🌐 Acesso mostra **Contexto** diferente de 16384, procure **dolphin.contextTokens** e coloque esse número.

**Onde ela fica no editor:**

| Onde | O que faz |
|---|---|
| **💬 Dolphin** na barra de status (canto inferior esquerdo) | abre o chat numa aba no meio da tela (atalho **Ctrl+Alt+D**) |
| ícone do **golfinho** na barra lateral | abre o chat na lateral. Dica: arraste o ícone para a barra lateral **direita** |
| botões no topo do chat na lateral | **＋** nova conversa · **🕘** conversas anteriores · **↗** abrir o chat numa aba · **⚙** configurações |
| botão direito num trecho de código selecionado | **Dolphin: Perguntar sobre a seleção** (atalho **Ctrl+Alt+E**) e **Dolphin: Corrigir a seleção** |
| **Ctrl+Shift+P** → digite `Dolphin` | configurar ou remover a chave, nova conversa, conversas anteriores, abrir em aba, configurações |

#### A tela do chat na primeira vez

<p align="center"><img src="docs/img/dolphin-chat-inicio.png" alt="Dolphin Chat sem chave configurada: faixa Falta a chave da API com o botão Configurar chave, sugestões de pergunta e a caixa de mensagem com o modo Agente" width="600"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | situação da conexão | **sem chave**, **offline** (servidor fora do ar) ou **dolphin · online**. Clique para testar de novo |
| 2 | **🕘** | conversas anteriores (são salvas sozinhas) |
| 3 | **＋** | nova conversa |
| 4 | **⚙** | configurações da extensão (endereço, modelo, temperatura… [lista completa](dolphin-chat/README.md#configurações)) |
| 5 | **Configurar chave** | pede a `API_KEY` (aba 🌐 Acesso do painel) e guarda no cofre de senhas do editor, não em arquivo |
| 6 | sugestões | um clique manda a pergunta; as que falam do "arquivo aberto" já levam o arquivo junto |
| 7 | chip do arquivo aberto | o arquivo aberto no editor. Clique para mandar o arquivo inteiro junto (aceso = vai junto) |
| 8 | caixa de mensagem | **Enter** envia, **Shift+Enter** quebra a linha. Digite **@** para anexar arquivos |
| 9 | modo | **🛠 Agente** (lê, edita arquivos e roda comandos, com a sua aprovação) ou **💬 Chat** (só conversa) |
| 10 | **📎** | anexar arquivos do projeto à mensagem |
| 11 | **Enviar** | manda a mensagem; vira **Parar** enquanto o modelo responde |
| 12 | dica | lembra como o modo escolhido funciona |

#### Modo Chat: respostas com código

<p align="center"><img src="docs/img/dolphin-chat-chat.png" alt="Dolphin Chat no modo Chat com uma resposta em Python e os botões Copiar, Inserir, Aplicar e Novo, e os chips da seleção, do arquivo aberto e de um anexo" width="600"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **dolphin · online** | conectado ao servidor (passe o mouse para ver o tempo de resposta) |
| 2 | título | o começo da primeira mensagem da conversa |
| 3 | linguagem | a linguagem do bloco de código |
| 4 | **Copiar** | copia o código |
| 5 | **Inserir** | põe o código onde está o cursor no editor (ou no lugar do trecho selecionado) |
| 6 | **Aplicar** | troca o arquivo aberto por este código, mostrando antes a diferença (diff) para você conferir |
| 7 | **Novo** | abre o código num arquivo novo |
| 8 | chip da seleção (**✂ arquivo:linhas**) | o trecho selecionado no editor vai junto sozinho; clique para tirar |
| 9 | chip do arquivo aberto | apagado = não vai; clique para mandar o arquivo inteiro |
| 10 | arquivo anexado (**📎**) | vai junto na próxima mensagem; o **✕** tira |
| 11 | **💬 Chat** | o modo desta conversa |

#### Modo Agente: ele edita, você aprova

<p align="center"><img src="docs/img/dolphin-chat-agente.png" alt="Dolphin Chat no modo Agente: leu o arquivo, explicou o erro e pede aprovação para editar, com os botões Aprovar, Recusar e Sempre aprovar edições e a diferença da linha" width="600"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | anexo da mensagem | o arquivo que foi junto com o pedido |
| 2 | ação feita (**📖 Ler**) | cada passo do agente vira uma linha; **✓** = feito. Clique na linha para ver o resultado |
| 3 | nome do arquivo | clique para abrir o arquivo no editor |
| 4 | ação esperando você (**✏️ Editar**) | borda amarela e **aguardando você**: nada muda no arquivo sem a sua resposta |
| 5 | diff no editor | a diferença abre no editor, lado a lado, para você conferir |
| 6 | **Aprovar** | aplica a edição (dá para desfazer com **Ctrl+Z** no arquivo) |
| 7 | **Recusar** | não edita; o agente fica sabendo e tenta outro caminho |
| 8 | **Sempre aprovar edições** | não pergunta de novo **nesta conversa** |
| 9 | o que muda | **−** a linha antiga, **+** a linha nova |
| 10 | **Parar** | interrompe o agente |
| 11 | dica | enquanto ele trabalha, você já pode digitar a próxima mensagem |

Ler e buscar arquivos do projeto não pede aprovação; arquivos **fora** da pasta do projeto pedem.

#### Modo Agente: comandos no terminal

<p align="center"><img src="docs/img/dolphin-chat-comando.png" alt="Dolphin Chat no modo Agente pedindo para rodar python -m pytest -q, depois de listar e buscar arquivos e de um comando recusado" width="600"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **📁 Listar arquivos** | o agente procurou arquivos no projeto |
| 2 | **🔎 Buscar** | procurou um texto dentro dos arquivos |
| 3 | **▶ Comando** | um comando que ele quis rodar |
| 4 | **recusado** | você recusou: o agente recebe a recusa e muda de plano |
| 5 | comando esperando você | outro comando, aguardando a sua aprovação |
| 6 | o comando exato | o que vai rodar (PowerShell, na pasta do projeto, até 120 s) |
| 7 | **Aprovar** | roda o comando; a saída volta para o agente |
| 8 | **Recusar** | não roda |
| 9 | **Sempre rodar comandos** | não pergunta de novo **nesta conversa**. Use com cuidado: comandos podem apagar arquivos |

#### Conversas anteriores e servidor fora do ar

<p align="center"><img src="docs/img/dolphin-chat-historico.png" alt="Lista de conversas anteriores do Dolphin Chat com título, data e botão de apagar" width="600"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | conversa | clique para abrir (as 40 mais recentes ficam salvas) |
| 2 | data | quando ela foi usada pela última vez |
| 3 | **🗑** | apaga a conversa |
| 4 | **✕** | fecha a lista |

<p align="center"><img src="docs/img/dolphin-chat-offline.png" alt="Topo do Dolphin Chat com o aviso Servidor fora do ar e o botão Tentar de novo" width="600"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **offline** | o servidor não respondeu |
| 2 | **Tentar de novo** | testa de novo. A faixa diz o motivo; as soluções estão em [Problemas comuns](#-problemas-comuns) |

Todas as configurações e os erros mais comuns da extensão: [dolphin-chat/README.md](dolphin-chat/README.md).

### Cline (VS Code / Cursor, grátis)

1. Extensões (**Ctrl+Shift+X**) → **Cline** → Instalar.
2. "How will you use Cline?" → **Bring my own API key**.
3. **API Provider:** `OpenAI Compatible` (não escolha `OpenAI`).
4. **Base URL**, **API Key** e **Model ID** = `dolphin`.
5. **Model Configuration:** Context Window = o **Contexto** da aba 🌐 Acesso (`16384` no padrão), Max Output `4096`,
   *Supports Images* desmarcado.

### Continue (VS Code / Cursor, grátis)

Em `C:\Users\SEU-NOME\.continue\config.yaml` (o arquivo de configuração do Continue; também abre pela engrenagem
dele):

```yaml
models:
  - name: Dolphin
    provider: openai
    model: dolphin
    apiBase: https://SEU-DOMINIO.ngrok-free.dev/v1
    apiKey: SUA_API_KEY
    roles: [chat, edit, apply]
    defaultCompletionOptions:
      contextLength: 16384   # o Contexto da aba 🌐 Acesso
      maxTokens: 4096
```

### Cursor (modelos nativos)

No **plano grátis**, o Cursor bloqueia modelos próprios no Agent/Edit ("requires a paid subscription") — use o
**Dolphin Chat** ou o **Cline**. No plano pago: **Ctrl+Shift+J** → **Models** → **Add Custom Model** `dolphin` →
**API Keys** → OpenAI API Key = sua chave → **Override OpenAI Base URL** = o endereço **da internet** (o da rede de
casa não funciona, porque os pedidos saem dos servidores do Cursor).

### Chat no navegador deste projeto (em outro PC)

O chat do [Passo 10](#passo-10--chat-no-navegador-opcional) também conecta no servidor: **Configurações → LLM →
Adicionar PC**, dê um nome, cole a Base URL e a chave. Dá para salvar vários servidores e usar um em cada conversa,
ao mesmo tempo. Passo a passo no [10.7](#107-abrir-o-chat-aqui-com-o-modelo-rodando-em-outro-pc).

### Open WebUI, LibreChat, n8n, LangChain…

Escolha "OpenAI compatible" / "Custom provider" e preencha Base URL, chave e `dolphin`.

### No seu código

Os exemplos leem a chave da variável de ambiente `DOLPHIN_API_KEY`, para ela não ficar escrita no código. Para
criá-la no Windows, uma vez, no PowerShell: `setx DOLPHIN_API_KEY "SUA_CHAVE"`. Depois **abra um terminal novo**: o
`setx` só vale para as janelas abertas depois dele.

**Python** (`pip install openai`):

```python
import os
from openai import OpenAI

client = OpenAI(
    base_url="https://SEU-DOMINIO.ngrok-free.dev/v1",
    api_key=os.environ["DOLPHIN_API_KEY"],               # nunca escreva a chave no código
    default_headers={"ngrok-skip-browser-warning": "1"},
)

# resposta completa
r = client.chat.completions.create(
    model="dolphin",
    messages=[{"role": "user", "content": "Explique recursão em 2 frases."}],
)
print(r.choices[0].message.content)

# streaming (o texto aparece aos poucos)
for chunk in client.chat.completions.create(
    model="dolphin", stream=True,
    messages=[{"role": "user", "content": "Conte até 5."}],
):
    print(chunk.choices[0].delta.content or "", end="", flush=True)
```

**Node.js** (`npm install openai`):

```js
import OpenAI from "openai";

const client = new OpenAI({
  baseURL: "https://SEU-DOMINIO.ngrok-free.dev/v1",
  apiKey: process.env.DOLPHIN_API_KEY,
  defaultHeaders: { "ngrok-skip-browser-warning": "1" },
});

const r = await client.chat.completions.create({
  model: "dolphin",
  messages: [{ role: "user", content: "Olá!" }],
});
console.log(r.choices[0].message.content);
```

**curl** (Linux e macOS; no Windows, use o exemplo do [Passo 5](#passo-5--testar-a-api)):

```bash
curl https://SEU-DOMINIO.ngrok-free.dev/v1/chat/completions \
  -H "Authorization: Bearer $DOLPHIN_API_KEY" \
  -H "Content-Type: application/json" \
  -H "ngrok-skip-browser-warning: 1" \
  -d '{"model":"dolphin","messages":[{"role":"user","content":"Olá"}]}'
```

Também funcionam **ferramentas / function calling** (`tools`, `tool_calls`) no formato da OpenAI.
Guia completo para integrar em outro programa ou agente (streaming, ferramentas, limites, erros):
**[firebase-worker/docs/INTEGRAR_API_AGENTE.md](firebase-worker/docs/INTEGRAR_API_AGENTE.md)**.

---

## Passo 9 — Ligar junto com o Windows

1. Confira que o worker inicia sozinho (o padrão): Painel → **⚙ Configuração → Painel** → `AUTO_START_WORKER`
   ligado. Se você desligou, ligue de novo e clique em **💾 Salvar no worker.env**.
2. Aperte **Win + R**, digite `shell:startup` e **Enter** (abre a pasta de inicialização).
3. Em outra janela, abra `C:\uncesorend`, **segure a tecla Alt** e arraste o `start.bat` para a pasta de
   inicialização: isso cria um **atalho** (o arquivo original fica onde está). Outro jeito: botão direito no
   `start.bat` → **Criar atalho** (no Windows 11, primeiro **Mostrar mais opções**) → arraste o atalho.
4. **Configurações → Sistema → Energia** → "Suspender" = **Nunca** (PC suspenso não responde).

Assim, ao ligar o PC e entrar no Windows, o painel abre, o modelo carrega e o túnel liga sozinho.

> **O túnel sem precisar entrar no Windows (opcional, avançado):** instale o ngrok como serviço (Prompt de Comando
> **como administrador**): `C:\uncesorend\ngrok\ngrok.exe service install --config C:\uncesorend\ngrok\ngrok.yml` e
> depois `C:\uncesorend\ngrok\ngrok.exe service start`. Em seguida deixe `TUNNEL_COMMAND` vazio no painel. Atenção:
> isso liga **só o túnel**. O worker continua esperando alguém entrar no Windows; até lá, o endereço da internet
> responde **502**.

---

## Passo 10 — Chat no navegador (opcional)

Um chat completo no navegador (endereço `http://127.0.0.1:7860`). As conversas ficam guardadas no próprio navegador.
O modelo pode rodar **neste PC** (sem chave e sem internet) ou **em outros PCs da rede**, cada um com o nome que você
der: o chat abre no notebook, quem pensa é o PC da placa de vídeo, e cada conversa pode usar um PC diferente, ao mesmo
tempo (veja o [10.7](#107-abrir-o-chat-aqui-com-o-modelo-rodando-em-outro-pc)).

> ⚠️ **Use um de cada vez:** o chat carrega o modelo na placa por conta própria. Com o worker (`start.bat`) também
> aberto, o modelo ficaria duas vezes na placa e não caberia. Feche um antes de abrir o outro.

### 10.1 Instalar (uma vez)

Se você fez o [Passo 2](#passo-2--instalar-uma-vez), **o chat já está instalado**: o instalador põe o chat e o
servidor juntos, com o mesmo motor e o mesmo modelo. Pule para o 10.2.

> 💡 **Este PC só vai abrir o chat e usar o modelo de outro PC?** (notebook, PC sem placa NVIDIA) Instale só o chat,
> sem baixar o modelo: abra a pasta `C:\uncesorend`, clique na barra de endereço do Explorador, digite `cmd` e
> **Enter**, e na janela preta rode **`instalar.bat --so-chat`**. Leva 1 a 2 minutos e não baixa os 14 a 19 GB. Pelo
> comando da Opção A do Passo 1, rode antes `$env:UNCESOREND_SO_CHAT = '1'`. Num PC sem placa NVIDIA, a instalação
> comum já faz isso sozinha. Depois siga o [10.7](#107-abrir-o-chat-aqui-com-o-modelo-rodando-em-outro-pc).

### 10.2 Abrir

1. Dê dois cliques em **`start_chat.bat`** (ou aperte **1** no fim da instalação).
2. Abre uma **janela preta** (deixe aberta). Ela carrega o modelo e abre o navegador sozinha: 10 a 60 s num SSD,
   alguns minutos num HD.
3. Para desligar, **feche a janela preta**: o modelo sai da placa e a memória é liberada.

### 10.3 Conhecer a tela

<p align="center"><img src="docs/img/chat-principal.png" alt="Chat no navegador com as conversas organizadas na lateral, uma resposta com bloco de código, o uso do PC no topo e a caixa de mensagem" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **🔍** | busca nas conversas, pelo título e pelo texto (print abaixo) |
| 2 | **Novo bate-papo** | começa uma conversa nova, salva no navegador |
| 3 | **Conversa só na RAM** | começa uma conversa que nunca vai para o disco ([10.8](#108-conversa-só-na-ram)) |
| 4 | **Fixados** | conversas fixadas no topo da lista |
| 5 | **Projetos** | pastas de conversas (aqui, a pasta **Automação**, com 2 conversas) |
| 6 | **…** | o menu da conversa: o mesmo do botão direito ([10.4](#104-organizar-as-conversas-botão-direito)) |
| 7 | grupo (seção) | um grupo de conversas, aqui **Instagram**. A setinha recolhe e abre |
| 8 | ponto branco | resposta nova que você ainda não viu (conversa não lida) |
| 9 | **Bate-papos** | conversas que não estão em pasta nem em grupo |
| 10 | **Arquivadas** | conversas guardadas fora da lista; clique para ver |
| 11 | **Siga @cavaleiro.ai** | link para o Instagram do autor |
| 12 | **Configurações** | todos os ajustes do chat ([10.6](#106-configurações-com-explicação-em-cada-campo)) |
| 13 | modelo em uso | o modelo, se está **online** e em qual PC ele roda |
| 14 | uso do PC ao vivo | em qual PC a conversa roda e o uso de **GPU** (com a temperatura), **VRAM**, **CPU** e **RAM**. Passe o mouse para ver detalhes. A temperatura da CPU só aparece com o [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) aberto e o *Remote Web Server* dele ligado (porta 8085) |
| 15 | painel lateral | abre e fecha as Configurações |
| 16 | sua mensagem | o que você mandou |
| 17 | ações da sua mensagem | **copiar** e **editar** (veja "Editando mensagem" abaixo) |
| 18 | **Copiar** do bloco de código | copia só o código |
| 19 | ações da resposta | **copiar** e **gerar de novo** (a última resposta) |
| 20 | números da resposta | velocidade (tokens por segundo), tamanho (tokens) e tempo |
| 21 | **+** | anexa arquivos de texto (ou arraste o arquivo para a tela) |
| 22 | caixa de mensagem | **Enter** envia, **Shift+Enter** quebra a linha |
| 23 | botão de modo e modelo | o modo (aqui **Preciso**) e o modelo. Clique para trocar ([10.5](#105-trocar-de-modelo-sem-fechar-o-chat)) |
| 24 | **enviar** | vira **■ parar** enquanto o modelo responde (**Esc** também para) |
| 25 | rodapé | lembra onde as conversas ficam guardadas |

**Outras situações da mesma tela:**

<table><tr>
<td width="50%"><img src="docs/img/chat-vazio.png" alt="Conversa nova com Em que posso ajudar e o modelo dolphin rodando no PC da 3090"></td>
<td width="50%"><img src="docs/img/chat-gerando.png" alt="Resposta chegando aos poucos, com o círculo girando na lista e o botão de parar"></td>
</tr><tr>
<td><b>Conversa nova.</b> 1: a tela de começo; 2: qual modelo responde e em qual PC; 3: a barra de uso mostra o PC desta conversa</td>
<td><b>Respondendo.</b> 1: o círculo girando na lista diz que essa conversa está respondendo (dá para abrir outra enquanto isso); 2: o texto chega aos poucos; 3: <b>■</b> para a resposta</td>
</tr></table>

<table><tr>
<td width="50%"><img src="docs/img/chat-barra-fechada.png" alt="Barra lateral recolhida com os botões de abrir a barra, novo bate-papo e conversa só na RAM"></td>
<td width="50%"><img src="docs/img/chat-busca.png" alt="Busca com a palavra post mostrando só a conversa Ideias de posts para a semana"></td>
</tr><tr>
<td><b>Barra lateral recolhida</b> (o primeiro ícone do topo recolhe e abre). 1: abre a barra; 2: novo bate-papo; 3: conversa só na RAM</td>
<td><b>Busca.</b> Digite e a lista mostra só as conversas com aquele texto no título ou nas mensagens</td>
</tr></table>

<table><tr>
<td width="50%"><img src="docs/img/chat-anexo.png" alt="Caixa de mensagem com o arquivo contrato-aluguel.txt anexado"></td>
<td width="50%"><img src="docs/img/chat-editando.png" alt="Caixa de mensagem no modo Editando mensagem com o botão Cancelar"></td>
</tr><tr>
<td><b>Anexo.</b> 1: o arquivo vai junto com a próxima mensagem; 2: o <b>×</b> tira o anexo</td>
<td><b>Editando mensagem</b> (lápis embaixo de uma mensagem sua). 1: o texto volta para a caixa; ao enviar, a mensagem é trocada e a resposta é gerada de novo (o que vinha depois dela sai da conversa); 2: <b>Cancelar</b> desiste</td>
</tr></table>

### 10.4 Organizar as conversas (botão direito)

<table><tr>
<td width="40%" valign="top"><img src="docs/img/chat-menu-conversa.png" alt="Menu do botão direito numa conversa com o submenu Mover para seção aberto"></td>
<td valign="top">

**Numa conversa** (botão direito ou o **…**):

| Item | O que faz |
|---|---|
| **Marcar como não lida** | põe o ponto de não lida |
| **Fixar** | leva a conversa para **Fixados** |
| **Mudar o nome** | troca o título |
| **Adicionar ao projeto ▸** | põe numa pasta (ou cria uma) |
| **Mover para seção ▸** | põe num grupo, volta para **Bate-papos** ou cria um **Novo grupo…** |
| **Arquivar** | tira da lista (fica em **Arquivadas**) |
| **Apagar** | apaga a conversa (pergunta antes) |

</td></tr></table>

<table><tr>
<td width="40%" valign="top"><img src="docs/img/chat-menu-pasta.png" alt="Menu do botão direito numa pasta de projeto"></td>
<td valign="top">

**Numa pasta ou grupo:**

| Item | O que faz |
|---|---|
| **Nova conversa nesta pasta** | começa uma conversa já dentro dela |
| **Renomear pasta** | troca o nome |
| **Recolher** / **Expandir** | esconde ou mostra as conversas dela |
| **Mover para cima** / **para baixo** | muda a ordem na lista (aparece quando há mais de uma) |
| **Apagar pasta (manter conversas)** | as conversas voltam para **Bate-papos** |
| **Apagar pasta e conversas** | apaga tudo (pergunta antes) |

</td></tr></table>

<table><tr>
<td width="40%" valign="top"><img src="docs/img/chat-menu-vazio.png" alt="Menu do botão direito num espaço vazio da lista com novo bate-papo, nova pasta de projeto e novo grupo"></td>
<td valign="top">

**Num espaço vazio da lista:** **Novo bate-papo**, **Nova pasta de projeto** e **Novo grupo (seção)**.

Também dá para **arrastar** uma conversa até uma pasta ou grupo.

</td></tr></table>

### 10.5 Trocar de modelo sem fechar o chat

Clique no botão ao lado de enviar (ex.: **Preciso · Dolphin Q4_K_M**). Ele tem duas abas:

<table><tr>
<td width="50%" valign="top"><img src="docs/img/chat-modo.png" alt="Aba Modo com as receitas Preciso, Equilibrado, Código, Criativo, Histórias, Mirostat e Ajustar tudo"></td>
<td width="50%" valign="top"><img src="docs/img/chat-modelo.png" alt="Aba Modelo com o PC da 3090 em uso nesta conversa, Adicionar outro PC, os modelos deste PC com tamanho e se cabem na placa e Parar o modelo deste PC"></td>
</tr><tr>
<td valign="top"><b>Modo</b>: receitas prontas de ajustes. <b>Preciso</b> (padrão, respostas diretas e fiéis), <b>Equilibrado</b>, <b>Código</b>, <b>Criativo</b>, <b>Histórias</b> e <b>Mirostat</b>. <b>Ajustar tudo…</b> abre as Configurações</td>
<td valign="top"><b>Modelo</b>: <b>Esta conversa roda em</b> (os PCs salvos, ✓ = o desta conversa) e <b>Adicionar outro PC…</b> (<a href="#107-abrir-o-chat-aqui-com-o-modelo-rodando-em-outro-pc">10.7</a>). Em <b>Este PC</b>, os modelos da pasta <code>models</code> com o tamanho e se cabem na placa; <b>Parar o modelo deste PC</b> libera a placa</td>
</tr></table>

Ao clicar num modelo deste PC, o chat mostra as três etapas:

1. **Limpa a VRAM e a RAM**: desliga o modelo atual e espera a placa devolver a memória;
2. **Carrega o novo modelo**;
3. **Lê a conversa aberta**: o novo modelo já entra sabendo o que foi conversado, e a próxima resposta sai rápido.

No fim aparece um aviso como *"Pronto: … · liberou 13,4 GB · leu a conversa (2100 tokens em 0,8 s)"*. Se o modelo
novo não abrir (falta de memória, arquivo incompleto), o chat explica o motivo em palavras simples e **volta sozinho
para o anterior**. Também dá para trocar em **Configurações → LLM**:

<p align="center"><img src="docs/img/chat-llm.png" alt="Seção LLM das configurações com onde a conversa roda, os modelos deste PC com o botão Usar e o campo para um arquivo de outra pasta" width="393"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **Onde esta conversa roda** | os PCs que podem responder: este e os que você adicionar |
| 2 | **Este PC** | **nesta conversa** = é ele que responde. **Parar** desliga o modelo e libera a placa |
| 3 | **+ Adicionar PC** | usar o modelo de outro PC da rede ([10.7](#107-abrir-o-chat-aqui-com-o-modelo-rodando-em-outro-pc)) |
| 4 | **Modelos deste PC** | os arquivos `.gguf` da pasta `models`, com o tamanho e se cabem na placa (**ligado** = em uso) |
| 5 | **Usar** | troca para este modelo (as três etapas acima) |
| 6 | **Abrir sempre com o modelo escolhido** | ligado, a escolha fica salva para a próxima vez que abrir o `start_chat.bat`; desligado, vale só até fechar |
| 7 | **Usar um arquivo de outra pasta** | cole o caminho completo de um `.gguf` e clique em **Carregar**. Dica: no Explorador, **Shift** + botão direito no arquivo → **Copiar como caminho** |
| 8 | **Abrir a pasta models** | abre a pasta no Explorador, para você colocar modelos novos |
| 9 | **Atualizar lista** | procura os modelos de novo |

### 10.6 Configurações (com explicação em cada campo)

Clique em **Configurações** (embaixo, na lateral) ou no ícone do canto superior direito. Tudo é salvo sozinho.

<table><tr>
<td width="45%" valign="top"><img src="docs/img/chat-config.png" alt="Painel de configurações com as seções LLM, Modo, Modelo, Amostragem, Penalidades, Formato, Sistema, Servidor e Backup"></td>
<td valign="top">

| Nº | Seção | Para que serve |
|---|---|---|
| 1 | **LLM** | o modelo e onde ele roda ([10.5](#105-trocar-de-modelo-sem-fechar-o-chat) e [10.7](#107-abrir-o-chat-aqui-com-o-modelo-rodando-em-outro-pc)) |
| 2 | **Modo** | receitas prontas: Preciso, Equilibrado, Código, Criativo, Histórias, Mirostat |
| 3 | **Modelo** | o essencial: **system prompt** (as instruções fixas, ex.: "responda sempre em português"), temperatura, tamanho da resposta, seed e quantas mensagens anteriores enviar |
| 4 | **Amostragem** | como as palavras são escolhidas |
| 5 | **Penalidades** | contra repetição |
| 6 | **Formato** | onde parar, forçar JSON ou um formato próprio |
| 7 | **Sistema** | desempenho e aparência: tamanho do texto, largura, tecla de envio, barra de uso do PC |
| 8 | **Servidor** | informações do modelo e do PC que responde |
| 9 | **Backup** | exportar e importar as configurações e as conversas (com pastas e grupos) |
| 10 | **Restaurar padrões** | volta todos os ajustes ao padrão (as conversas ficam) |
| 11 | **✕** | fecha as configurações |

</td></tr></table>

**Cada campo tem um `?`**: passe o mouse (ou toque) para ler o que ele faz, em palavras simples:

<p align="center"><img src="docs/img/chat-ajuda.png" alt="Explicação do campo Temperature aberta ao passar o mouse no ponto de interrogação" width="437"></p>

> 💡 O modelo funciona melhor com um bom **system prompt** e temperatura baixa (o autor recomenda **0,15**). O modo
> **Preciso** já vem assim.

Cada seção aberta, com todos os campos (clique para abrir):

<details><summary><b>Modo e Modelo</b></summary>

<p align="center"><img src="docs/img/chat-secao-modo-modelo.png" alt="Seções Modo e Modelo abertas: as seis receitas e os campos system prompt, temperature, máximo de tokens, seed e memória da conversa" width="379"></p>

**Modo:** um clique numa receita (Preciso, Equilibrado, Código, Criativo, Histórias, Mirostat) aplica os ajustes dela.

**Modelo**

| Campo | Padrão | Para que serve |
|---|---|---|
| System prompt | assistente útil e direto, que responde no idioma de quem pergunta | Personalidade, regras e tom. Vale para a conversa inteira. |
| Temperature | `0.15` | Aleatoriedade. O autor do modelo recomenda 0.15. Mais alto = mais criativo. |
| Máx. de tokens na resposta | `2048` | Limite de tamanho da resposta. Contexto do servidor: 16384 tokens. |
| Seed | `-1` | -1 = aleatória. Número fixo + temperatura 0 repete sempre a mesma resposta. |
| Memória da conversa (mensagens) | `0` | Quantas mensagens anteriores enviar. 0 = a conversa inteira. |

</details>

<details><summary><b>Amostragem</b></summary>

<p align="center"><img src="docs/img/chat-secao-amostragem.png" alt="Seção Amostragem aberta com Top-K, Top-P, Min-P, Typical-P, temperatura dinâmica, XTC, Mirostat e a ordem dos samplers" width="379"></p>

**Amostragem**

| Campo | Padrão | Para que serve |
|---|---|---|
| Top-K | `40` | Considera só os K tokens mais prováveis. 0 = desligado. |
| Top-P (nucleus) | `0.95` | Considera os tokens que somam P de probabilidade. 1 = desligado. |
| Min-P | `0.05` | Descarta tokens com probabilidade < min_p × a do melhor. 0 = desligado. |
| Typical-P | `1.0` | Amostragem típica. 1 = desligado. |
| Top-nσ | `-1.0` | Mantém tokens a até n desvios-padrão do melhor. -1 = desligado. |
| Min keep | `0` | Mínimo de tokens que cada filtro deve manter. |
| Temperatura dinâmica: faixa | `0.0` | Varia a temperatura em ±faixa conforme a incerteza. 0 = desligado. |
| Temperatura dinâmica: expoente | `1.0` | Curva da temperatura dinâmica. |
| XTC: probabilidade | `0.0` | Exclude Top Choices: às vezes descarta as opções mais óbvias. 0 = desligado. |
| XTC: limiar | `0.1` | Só tokens acima deste limiar podem ser descartados. |
| Mirostat | `Desligado` | Controla a 'surpresa' do texto. Ligado, ignora Top-K/P/Min-P. |
| Mirostat: tau (alvo) | `5.0` | Entropia alvo. Menor = mais focado. |
| Mirostat: eta (aprendizado) | `0.1` | Velocidade de ajuste. |
| Ordem dos samplers | todos, na ordem padrão | Quais filtros rodam e em que ordem. Marque/desmarque e use as setas. |

</details>

<details><summary><b>Penalidades e Formato</b></summary>

<p align="center"><img src="docs/img/chat-secao-penalidades-formato.png" alt="Seções Penalidades e Formato abertas com repeat penalty, DRY, sequências de parada, formato JSON, gramática e logit bias" width="379"></p>

**Penalidades**

| Campo | Padrão | Para que serve |
|---|---|---|
| Repeat penalty | `1.05` | Penaliza repetir tokens recentes. 1 = desligado. |
| Repeat: janela (tokens) | `64` | Quantos tokens olhar para trás. 0 = desligado. |
| Presence penalty | `0.0` | Incentiva falar de assuntos novos. |
| Frequency penalty | `0.0` | Penaliza palavras proporcionalmente a quanto já apareceram. |
| DRY: força | `0.0` | Anti-repetição de frases inteiras. 0 = desligado; 0.8 é um bom começo. |
| DRY: base | `1.75` | Quão rápido a penalidade cresce com o tamanho da repetição. |
| DRY: tamanho permitido | `2` | Repetições até esse tamanho não são penalizadas. |
| DRY: janela (tokens) | `64` | Quantos tokens olhar para trás. 0 = desligado. |
| DRY: quebras de sequência (JSON) | `DEFAULT_BREAKERS` | Lista JSON de textos que reiniciam a detecção de repetição. |

**Formato**

| Campo | Padrão | Para que serve |
|---|---|---|
| Sequências de parada | (vazio) | Uma por linha (use \n para quebra de linha). A geração para ao produzir qualquer uma. |
| Formato da resposta | `Texto livre` | Força a saída a ser JSON válido. |
| JSON Schema | (vazio) | Usado quando o formato é 'JSON seguindo o schema'. |
| Gramática GBNF | (vazio) | Tem prioridade sobre o formato JSON. |
| Logit bias (JSON) | (vazio) | Ex.: [["palavra", -100]] proíbe; [["sim", 5]] favorece. |
| Ignorar fim de texto (EOS) | desligado | Continua gerando até o limite de tokens, mesmo quando o modelo quer parar. |

</details>

<details><summary><b>Sistema</b></summary>

<p align="center"><img src="docs/img/chat-secao-sistema.png" alt="Seção Sistema aberta com cache do prompt, tempo máximo, timeout, tamanho do texto, largura, tecla de envio e barra de uso do PC" width="379"></p>

**Sistema**

| Campo | Padrão | Para que serve |
|---|---|---|
| Reaproveitar cache do prompt | ligado | Não reprocessa o histórico a cada mensagem. Deixe ligado. |
| Tokens fixos ao estourar o contexto (n_keep) | `0` | Quantos tokens do início manter quando o contexto enche. -1 = todos. |
| Tempo máximo de geração (ms) | `0` | Para a resposta depois desse tempo. 0 = sem limite. |
| Timeout da conexão (s) | `900` | Quanto esperar o servidor antes de desistir. |
| Tamanho do texto | `Médio` | Opções: Pequeno, Médio, Grande. |
| Largura da conversa | `Normal` | Opções: Estreita, Normal, Larga, Tela inteira. |
| Enviar mensagem com | Enter (Shift+Enter quebra linha)… | Opções: Enter (Shift+Enter quebra linha), Ctrl+Enter (Enter quebra linha). |
| Mostrar velocidade (tok/s) em cada resposta | ligado | Mostra a velocidade e o total de tokens embaixo de cada resposta. |
| Mostrar uso do PC no topo (GPU, VRAM, CPU, RAM) | ligado | Temperatura da CPU aparece se o LibreHardwareMonitor estiver aberto com o servidor web ligado. |
| Atualizar o uso do PC a cada | `2 segundos` | Opções: 1 segundo, 2 segundos, 5 segundos. |

</details>

<details><summary><b>Servidor e Backup</b></summary>

<p align="center"><img src="docs/img/chat-secao-servidor-backup.png" alt="Seções Servidor e Backup abertas com as informações do PC que responde e os botões de exportar e importar" width="379"></p>

**Servidor** (só leitura): onde o modelo roda, o endereço, se a conexão é criptografada (com o começo da impressão
digital), o modelo, o tempo de resposta e quais ajustes valem lá. Contexto, camadas na GPU, threads e flash attention
são opções de inicialização: mude no `config.json` (`ctx_size`, `n_gpu_layers`, `threads`, `flash_attn`,
`extra_server_args`) e reabra o `start_chat.bat`.

**Backup:**

| Botão | O que faz |
|---|---|
| **Exportar configurações** / **Importar configurações** | guarda ou traz de volta todos os ajustes, num arquivo JSON |
| **Exportar conversas** / **Importar conversas** | guarda ou traz de volta as conversas, com pastas e grupos (as conversas só na RAM nunca entram) |
| **Apagar todas** | apaga todas as conversas salvas neste navegador (pergunta antes) |

</details>

### 10.7 Abrir o chat aqui, com o modelo rodando em outro PC

Exemplo: o modelo roda no **PC da placa de vídeo** (o servidor) e você conversa pelo **notebook**, com a tela, as
pastas e as conversas do chat no notebook, sem pesar nada nele. Dá para salvar **vários PCs**, cada um com o nome que
você quiser, e cada conversa escolhe o seu: duas conversas em PCs diferentes respondem **ao mesmo tempo**.

```
 Notebook: start_chat.bat ──(rede de casa ou internet)──▶ PC da 3090:  start.bat (worker, porta 8790)
                          └────────────────────────────▶ Escritório:  start.bat (worker, porta 8790)
```

**Em cada PC com placa de vídeo (uma vez):** faça os Passos 1 a 3 e o [6.1](#61-no-servidor-o-pc-com-a-placa-uma-vez)
(liberar a porta no firewall). Anote a **Base URL (rede local)** e a **chave** da aba 🌐 Acesso do painel.

**No notebook:**

1. Baixe e instale o projeto ([Passos 1](#passo-1--baixar-o-projeto) e [2](#passo-2--instalar-uma-vez)) só com o
   chat, como na dica do [10.1](#101-instalar-uma-vez): `instalar.bat --so-chat`. Num notebook sem placa NVIDIA, a
   instalação comum já faz isso. (Quer rodar um modelo no notebook também? Use a instalação comum.)
2. Abra o **`start_chat.bat`**. Se o notebook não tem modelo, a janela avisa e o chat abre assim mesmo.
3. **Configurações → LLM → Adicionar PC** e preencha como no print:

<p align="center"><img src="docs/img/chat-outro-pc.png" alt="Configurações → LLM → Adicionar um PC: nome PC da 3090, endereço, chave, Desligar o modelo deste PC, os botões Testar, Salvar e usar nesta conversa e Cancelar e o resultado do teste" width="393"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **Nome** | o que você quiser, ex.: `PC da 3090`. Aparece no topo, na lista de conversas e no botão do modo |
| 2 | **Endereço** | a Base URL do outro PC, ex.: `http://192.168.0.50:8790/v1`. Fora de casa, o endereço da internet (`https://….ngrok-free.dev/v1`, [Passo 7](#passo-7--usar-de-qualquer-lugar-internet)) |
| 3 | **Chave da API** | a chave de lá (aba 🌐 Acesso do painel, ou a linha `API_KEY=` do `worker.env`). Fica salva só neste PC e não aparece de novo |
| 4 | **Desligar o modelo deste PC** | ligado, tira o modelo **deste** PC da placa ao salvar (libera a VRAM e a RAM daqui) |
| 5 | **Testar** | confere o endereço e a chave, sem salvar |
| 6 | **Salvar e usar nesta conversa** | salva o PC e já usa na conversa aberta |
| 7 | **Cancelar** | desiste |
| 8 | resultado do teste | *"Funcionou: dolphin respondeu em … ms"*. Com o worker atualizado, também *"Conversa criptografada (https), certificado 59:08:…"*: o chat troca o endereço para `https://` sozinho ([6.5](#65-conversa-criptografada-na-rede-de-casa-https)). Confira o começo do certificado com a aba Acesso do painel de lá |

Pronto: embaixo da lateral aparece **online · PC da 3090**, o botão ao lado de enviar mostra **dolphin · PC da 3090**
e a barra do topo passa a mostrar **GPU, VRAM, CPU e RAM daquele PC**. Repita o passo 3 para cada outro PC.

<p align="center"><img src="docs/img/chat-pcs.png" alt="Configurações → LLM com Este PC e o PC da 3090 em uso nesta conversa, criptografada, com os botões de cadeado, editar e remover" width="393"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | o PC da conversa | **✓** e **nesta conversa**: é ele que responde. Embaixo: o modelo, o endereço e o tipo (servidor da API) |
| 2 | **🔒 criptografada** | a conversa vai cifrada até ele (passe o mouse para ver o começo da impressão digital). Sem https, aparece **sem criptografia** |
| 3 | cadeado | liga o https ou confere o certificado de novo |
| 4 | lápis | muda o nome, o endereço ou a chave (print abaixo) |
| 5 | lixeira | tira o PC da lista; as conversas dele passam para o padrão |
| 6 | **Este PC** | **Usar** carrega o modelo daqui nesta conversa; **Parar** libera a placa |
| 7 | aviso | onde as conversas novas começam (no último PC escolhido) e quais ajustes valem no servidor da API |

<p align="center"><img src="docs/img/chat-pc-editar.png" alt="Edição do PC da 3090 com o campo da chave vazio mostrando chave salva, vazio igual a manter" width="393"></p>

Ao editar um PC (lápis), o campo da chave (1) fica vazio: **vazio = manter a chave salva** (aparece o final dela
para você conferir). Só preencha se a chave de lá mudou.

**Conversas em PCs diferentes ao mesmo tempo:**

1. Abra (ou comece) uma conversa e escolha o PC dela: botão do modo → aba **Modelo** → **PC da 3090**.
2. Mande a mensagem.
3. Sem esperar, clique em **Novo bate-papo**, escolha outro PC (ex.: **Escritório** ou **Este PC**) e mande outra.

As duas respondem juntas. Na lista da esquerda, cada conversa mostra o nome do PC dela e um círculo girando enquanto
responde. A barra do topo sempre mostra o PC da conversa aberta.

| Situação | O que fazer |
|---|---|
| Mudar o PC da conversa aberta | botão do modo → aba **Modelo** → clique no PC; ou Configurações → LLM → **Usar** no PC |
| Usar o modelo deste PC | Configurações → LLM → **Este PC** → **Usar** (carrega o modelo e lê a conversa), ou escolha um modelo em **Modelos deste PC** |
| Mudar o nome, o endereço ou a chave de um PC | Configurações → LLM → ícone de lápis no PC (chave em branco = manter a salva) |
| Ver se a conversa com um PC vai criptografada | o card do PC mostra **🔒 criptografada** ou **sem criptografia**; o **cadeado** ao lado do lápis liga o https (ou confere o certificado) |
| Tirar um PC da lista | ícone de lixeira no PC; as conversas dele passam para o padrão |
| Liberar a placa deste PC | Configurações → LLM → **X** no cartão **Este PC** (ou, ao adicionar um PC, **Desligar o modelo deste PC**) |
| Onde as conversas novas começam | no último PC escolhido (aparece embaixo da lista de PCs) |
| Trocar o modelo que um PC usa | no painel daquele PC (aba ▣ Modelo) |
| Abrir já apontando para um PC, pelo terminal | `start_chat.bat --remoto http://192.168.0.50:8790/v1` (usa o PC salvo com esse endereço, ou cria um com o IP como nome; a chave é colocada na tela); para voltar: `start_chat.bat --local` |

Também funciona com **outro chat** em vez do worker: no PC da placa, abra `start_chat.bat --server-only` com
`"server_host": "0.0.0.0"` no `config.json` (sem chave: só numa rede de confiança), libere a porta com
`firebase-worker\firewall_api.bat 8080` como administrador e use o endereço `http://IP-DELE:8080`. Nesse caso
todos os ajustes do painel valem, e ao escolher esse PC o modelo de lá já lê a conversa aberta. Só a barra do topo
fica sem números ("sem dados"): o llama-server sozinho não informa o uso do PC.

> **O que muda usando o worker:** ele aceita temperatura, top-k, top-p, min-p, penalidades de repetição, seed,
> paradas, JSON e tamanho da resposta. Os outros ajustes avançados do painel (DRY, XTC, Mirostat, gramática…) são
> ignorados lá. As chaves (e o certificado de cada PC, para o https) ficam salvos só no notebook, em
> `local_data\chat_engine.json` (fora do Git), e as chaves não aparecem de novo na tela. Ao abrir, o chat passa para
> `https://` os PCs salvos com `http://` cujo worker já oferece https. Os números da barra do topo vêm da rota `GET /v1/system` do worker (precisa da chave): se aparecer
> *"versão antiga"*, atualize a pasta `firebase-worker` daquele PC e reinicie o worker.

Mais detalhes (portas, `config.json`, opções do `start_chat.bat`): [docs/CHAT_LOCAL.md](docs/CHAT_LOCAL.md).

### 10.8 Conversa só na RAM

O **Novo bate-papo** fica salvo no navegador, ou seja, no disco deste PC. Para o que não pode ficar gravado, clique em
**Conversa só na RAM** na barra lateral (com a barra recolhida, o cadeado no topo). O próprio chat passa para o modo
só na RAM, nesta mesma aba: nada abre em outra janela.

<p align="center"><img src="docs/img/chat-so-ram-vazia.png" alt="Conversa só na RAM recém-aberta: caixa com o que é garantido, os avisos de cada PC e o que o navegador não deixa garantir" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **Conversa só na RAM** | o modo está ligado nesta aba; ao lado, o PC que responde |
| 2 | garantias e avisos | **✓** o que é garantido com o PC escolhido; **⚠** os avisos de cada PC (arquivo de paginação sem criptografia, hibernação ligada, dumps de falha) |
| 3 | **O que o navegador não deixa garantir** | clique para ver os limites do navegador (explicados mais abaixo) |
| 4 | rodapé e caixa tracejada | lembram que nada desta conversa é salvo |

<p align="center"><img src="docs/img/chat-so-ram.png" alt="Conversa só na RAM em andamento: grupo Só na RAM na lateral, linha de resumo no topo com o link detalhes e a resposta do modelo" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | grupo **Só na RAM** | as conversas só na RAM ficam aqui, sem pastas, fixar nem arquivar. Somem ao fechar a aba |
| 2 | resumo | com a conversa em andamento, a caixa de garantias vira uma linha |
| 3 | **detalhes** | abre a caixa completa de novo |
| 4 | rodapé | nada é salvo: fechar ou recarregar a aba apaga tudo |

- A conversa fica só na memória desta aba: não vai para o armazenamento do navegador, para o **Exportar** nem para o
  título da aba. **Fechar ou recarregar a aba apaga para sempre** (o navegador pergunta antes).
- O chat não grava nem registra o texto. O modelo responde sem reaproveitar cache, numa vaga reservada que é apagada
  logo depois de cada resposta, mesmo se a aba fechar no meio.
- Com o worker de outro PC, o pedido vai com `X-Volatil: 1`: o servidor de lá confirma que não grava nada e limpa o
  motor. Se ele não confirmar (worker antigo), a resposta é descartada antes de aparecer.
- **Nunca pela internet:** só este PC ou um PC da rede de casa (com `https://` quando o worker de lá oferece).
- Na caixa de mensagem ficam desligados o corretor do navegador (o corretor avançado manda o texto para a nuvem) e a
  tradução automática. O texto também não vai para o preenchimento automático do navegador.

**O navegador tem limites:** ele não trava a memória (o Windows pode copiar partes dela para o arquivo de paginação),
a janela aparece em prints e copiar usa a área de transferência normal. Para isso existe o **cofre**, um programa à
parte numa janela própria: dois cliques em **`start_cofre.bat`** na pasta principal
([10.9](#109-cofre-janela-só-na-ram)).

| | Conversa só na RAM (no chat) | Cofre (`start_cofre.bat`) |
|---|---|---|
| Onde | nesta aba do chat | janela própria |
| Grava em disco | nada | nada |
| Memória | da aba, pode ir para o arquivo de paginação | travada na RAM e zerada ao apagar e ao fechar |
| Prints e gravações de tela | aparecem | a janela fica de fora |
| Copiar | área de transferência normal | fora do histórico (Win+V) e da nuvem, some em 30 s |
| Notas de texto e imagens | não | sim |
| Modelo | este PC ou um PC da rede de casa | este PC ou um PC da rede de casa |

Com o PC salvo em `https://`, as duas atravessam a rede **criptografadas**, com o certificado conferido antes de
enviar. Como funciona e os testes: [docs/CHAT_LOCAL.md](docs/CHAT_LOCAL.md#conversa-no-hd-ou-só-na-ram) e
[docs/COFRE.md](docs/COFRE.md).

### 10.9 Cofre (janela só na RAM)

O cofre é um programa à parte, numa janela própria, para conversas e anotações que não podem ficar gravadas em lugar
nenhum. Dois cliques em **`start_cofre.bat`** na pasta principal (não precisa do chat aberto). Só existe uma janela
do cofre por vez: abrir de novo traz para a frente a que já está aberta.

> Estes prints foram tirados num modo de teste. No uso normal, a janela do cofre **fica preta em prints e gravações
> de tela**: é uma das proteções.

<p align="center"><img src="docs/img/cofre-conversa.png" alt="Cofre na aba Conversa, com as proteções ativas, o PC da 3090 pronto e criptografado, uma pergunta e a resposta do modelo" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **Apagar tudo agora** | zera notas, imagens, conversa e área de transferência na hora |
| 2 | faixa amarela | lembra que tudo existe só na memória: fechar a janela, reiniciar ou desligar o PC perde tudo. Se a memória não puder ser travada, a faixa fica vermelha e o cofre não aceita conteúdo |
| 3 | proteções | **✓** memória travada na RAM, captura de tela bloqueada, sem dumps de falha, cópia fora do histórico e da nuvem, notas sem rede. Passe o mouse para ver os detalhes; **✕** vermelho = não foi possível |
| 4 | **Apagar tudo se o PC suspender ou hibernar** | vem ligado: antes de o PC suspender ou hibernar, o cofre apaga tudo |
| 5 | **Avisos do sistema** | o que o Windows pode copiar para fora do cofre (arquivo de paginação, hibernação, dumps de falha de outros programas). Clique para abrir (o print das notas mostra aberto). Eles não bloqueiam o uso |
| 6 | abas | **Conversa** e **Notas** |
| 7 | **Modelo** | quem responde: este PC ou um PC salvo no chat ([10.7](#107-abrir-o-chat-aqui-com-o-modelo-rodando-em-outro-pc)), só da rede de casa |
| 8 | situação | **pronto** e o que o servidor garante: modo volátil confirmado (não grava, não registra em log e limpa o motor) e conexão criptografada com o certificado fixado |
| 9 | conversa | fica só na memória do cofre |
| 10 | caixa de mensagem | **Enter** envia, **Shift+Enter** quebra a linha |
| 11 | **Enviar** | manda a mensagem |
| 12 | **Parar** | interrompe a resposta |
| 13 | **Nova conversa** | apaga a conversa atual e começa outra |
| 14 | memória travada | quantas áreas e quanto da RAM o cofre está segurando (nada disso vai para o disco) |

<p align="center"><img src="docs/img/cofre-notas.png" alt="Cofre na aba Notas com duas notas de texto, os avisos do sistema abertos e os botões Nova nota, Colar imagem, Apagar nota e Copiar" width="900"></p>

| Nº | O que é | Para que serve |
|---|---|---|
| 1 | **Nova nota** | cria uma nota de texto |
| 2 | **Colar imagem** | cola uma imagem da área de transferência (ou **Ctrl+V**) |
| 3 | lista de notas | clique numa nota para abrir |
| 4 | tipo da nota | lembra que a nota é editada ali mesmo, sem salvar |
| 5 | **Apagar nota** | apaga a nota aberta |
| 6 | **Copiar (some em 30 s)** | copia sem ir para o histórico (**Win+V**) nem para a nuvem; depois de 30 s a área de transferência é limpa |
| 7 | texto da nota | escreva aqui |

**Fechar a janela:** se houver conteúdo, o cofre pede confirmação; depois zera tudo e encerra. Como cada proteção
funciona, os testes e o uso com outros PCs: [docs/COFRE.md](docs/COFRE.md).

---

## 🔄 Trocar de modelo

**Outra versão do Dolphin** (`Q4_K_M`, `Q5_K_M`, `Q6_K` ou `Q8_0`): rode **`instalar.bat --modelo Q5_K_M`**, como na
dica do [Passo 2](#passo-2--instalar-uma-vez). Ele baixa e deixa o chat e o servidor usando essa versão (no servidor,
vale a partir do próximo **▶ Iniciar**; no chat, da próxima vez que abrir).

**Outro modelo qualquer:** coloque o arquivo `.gguf` na pasta **`C:\uncesorend\models\`**. Ele aparece nos dois:

- **Servidor:** Painel → **▣ Modelo** → selecione → **★ Tornar padrão** → **■ Parar worker** → **▶ Iniciar**. Os
  programas continuam usando o nome `dolphin`: quem decide qual modelo roda é o painel. Para usar `.gguf` de outras
  pastas, ponha-as em `MODELS_DIR` (separadas por `;`).
- **Chat:** botão do modo → aba **Modelo** ([10.5](#105-trocar-de-modelo-sem-fechar-o-chat)). Não precisa fechar nada.

Modelos `.gguf` são encontrados no [Hugging Face](https://huggingface.co/models?library=gguf) (procure o nome do
modelo + "GGUF"). Qualquer modelo de conversa funciona (Llama, Qwen, Gemma, Mistral…). Regra prática: o arquivo
deve ter uns **2 GB a menos que a memória da sua placa** para rodar rápido.

---

## 🔁 Atualizar e desinstalar

**Atualizar para uma versão nova do projeto:**

1. Feche as janelas pretas (servidor e chat).
2. Rode o comando da [Opção A do Passo 1](#passo-1--baixar-o-projeto) de novo (se instalou em outra pasta, rode antes
   o mesmo `$env:UNCESOREND_PASTA`). Ele baixa os arquivos novos por cima dos antigos e roda o instalador, que só
   instala o que mudou: leva segundos. Se você ainda não aceitou os [Termos de Uso](TERMOS_DE_USO.md), ou se eles
   mudaram de versão, o instalador pede o aceite antes (**S** + **Enter**).

Instalou pelo ZIP? Baixe o ZIP novo, extraia numa pasta temporária (ex.: `C:\novo`), copie tudo de dentro dela
(**Ctrl+A**, **Ctrl+C**) para `C:\uncesorend` (**Ctrl+V** → **Substituir os arquivos no destino**) e dê dois cliques
no `instalar.bat`. Com Git: `git pull` na pasta e `instalar.bat`.

Suas configurações e dados **não estão no ZIP** e continuam no lugar: `worker.env` (com a chave), os modelos
(`models\`), o motor (`llama.cpp\`), o `ngrok\`, as conversas e os PCs salvos (`local_data\`). O `config.json` do
chat volta ao padrão e o instalador aponta de novo para o seu modelo; se você mudou outra coisa nele (contexto,
portas), anote antes e refaça depois.

**Desinstalar:**

1. Feche as janelas pretas.
2. Apague a pasta `C:\uncesorend` (leva junto modelos, configurações e conversas guardadas no servidor).
3. Se fez o Passo 9: **Win + R** → `shell:startup` → apague o atalho do `start.bat`. Se instalou o ngrok como serviço,
   antes de apagar a pasta rode `C:\uncesorend\ngrok\ngrok.exe service uninstall` como administrador.
4. Se rodou o `firewall_api.bat`: Painel de Controle → **Firewall do Windows Defender** → **Configurações avançadas**
   → **Regras de Entrada** → apague **uncesorend worker API 8790**.
5. Opcional: o Python 3.12 sai em **Configurações → Aplicativos**, e as conversas do chat no navegador somem ao limpar
   os dados de navegação do endereço `127.0.0.1`.

---

## 🔐 Segurança

- **Todo pedido precisa da chave.** Sem ela: erro `401`.
- **Pela internet só as rotas de modelo funcionam** (`/v1/models`, `/v1/chat/completions`). O agente do servidor e o MCP,
  que executam comandos no seu PC, respondem `403` para quem vem de fora (`API_PUBLIC_AGENT=false`). Não ligue isso
  sem entender o risco.
- **A chave vazou?** Painel → **⚙ Configuração → API direta** → troque `API_KEY` → **Salvar** → **Parar** e **Iniciar** o worker →
  atualize os seus programas.
- **Conversa que não pode ficar gravada:** use a **Conversa só na RAM** do chat ou o cofre
  ([10.8](#108-conversa-só-na-ram)). Nenhum dos dois grava nada em disco; o worker confirma o modo volátil
  (`X-Volatil`) e o motor é limpo depois de cada resposta.
- **Na rede de casa a conversa vai criptografada** quando o chat usa `https://` (automático com o worker
  atualizado, [6.5](#65-conversa-criptografada-na-rede-de-casa-https)). Programas que só falam `http://` mandam a
  conversa e a chave abertas pela rede: numa rede que não é sua (hotel, trabalho), use o endereço da internet, que é
  sempre https, ou ligue `API_LAN_REQUIRE_TLS`.
- **Nunca compartilhe** o `firebase-worker\worker.env` (tem a sua chave) nem o `ngrok\ngrok.yml` (tem o seu token do
  ngrok). Se for publicar uma cópia do projeto (no GitHub, por exemplo), o `.gitignore` já deixa esses arquivos, as
  conversas e os modelos de fora; confira com `git status` antes do primeiro `git push`.

---

## 🩺 Problemas comuns

| Sintoma | Causa | Solução |
|---|---|---|
| A janela preta **abre e fecha na hora** | erro logo no começo: instalação não feita, ZIP aberto sem extrair, pasta errada | veja a mensagem: abra a pasta do `.bat`, clique na barra de endereço do Explorador, digite `cmd` e **Enter**; na janela que abrir, digite o nome do arquivo (ex.: `start.bat`) e **Enter**. A mensagem fica na tela |
| **"O Windows protegeu o computador"** | aviso do Windows para arquivos baixados da internet (aparece no `instalar.bat`) | **Mais informações** → **Executar assim mesmo**. O instalador tira a marca dos outros `.bat`, e o aviso não volta |
| `[erro] o instalador do Python terminou com o código …` | o Python não pôde ser instalado sozinho | instale o [Python 3.12.10](https://www.python.org/downloads/release/python-31210/) marcando **Add python.exe to PATH** e rode o `instalar.bat` de novo |
| O comando da Opção A dá **erro vermelho** | colado no Prompt de Comando (cmd), e não no PowerShell, ou sem internet | abra o **PowerShell** (tecla **Windows** → `PowerShell`), confira a internet e cole de novo |
| O painel **não abriu** no navegador | o navegador não foi aberto sozinho | com a janela preta aberta, abra o navegador e digite `http://127.0.0.1:8765` |
| Download parou com **disco cheio** | falta espaço | libere espaço (o instalador diz quanto precisa) e rode o `instalar.bat` de novo: continua de onde parou |
| O motor nunca fica pronto e o **≣ Log** fala em **CUDA** | driver da NVIDIA antigo | atualize o driver ([nvidia.com/drivers](https://www.nvidia.com/drivers)), reinicie o PC e ligue de novo |
| O antivírus **apagou o `ngrok.exe`** | alguns antivírus desconfiam de programas de túnel | baixe de novo do site oficial e libere a pasta `C:\uncesorend\ngrok` no antivírus |
| **401** / unauthorized | chave errada | copie de novo pelo painel; sem espaços e sem `API_KEY=` |
| **403** em `/v1/agent` ou `/mcp` | proposital pela internet | use só as rotas de modelo |
| **404** | endereço errado | a Base URL termina em `/v1` |
| **429** | as vagas estão ocupadas | espere um pouco; os SDKs repetem sozinhos |
| **502** (do ngrok) | túnel no ar, worker parado | painel → **▶ Iniciar** |
| **ERR_NGROK_3200** / offline | túnel desligado ou PC desligado | painel → 🌐 Acesso → **▶ Ligar túnel** |
| Volta uma **página HTML** | faltou o cabeçalho do ngrok | envie `ngrok-skip-browser-warning: 1` |
| **400 context_length_exceeded** | a conversa passou do contexto por pedido (o número da aba 🌐 Acesso; 16 384 no padrão) | comece uma conversa nova / anexe menos arquivos; no programa, use como contexto o número da aba 🌐 Acesso |
| Motor fica em "carregando" | modelo em HD lento ou falta de VRAM | mova `models\` para SSD; feche jogos/ComfyUI; **Limpar VRAM** |
| Muito lento (1–5 tokens/s) | o modelo não coube inteiro na placa | use uma versão menor (`instalar.bat --modelo Q4_K_M`) ou menos contexto |
| Cursor: "requires a paid subscription" | limite do plano grátis | use o **Dolphin Chat** ou o **Cline** |
| Sobrou memória presa na placa | o PC travou com o modelo carregado | painel → **Limpar VRAM/RAM** ou `limpar_vram.bat` |
| Chat local: embaixo da lateral aparece **offline** ou **carregando o modelo…** | a janela preta foi fechada, o modelo ainda está carregando, ou o `start.bat` foi aberto (o servidor fecha o modelo do chat para caber na placa) | abra o `start_chat.bat` de novo (com o servidor fechado), ou espere; se a janela fechar sozinha, leia o fim de `logs\llama-server.log` |
| Chat local: "Execute o instalar.bat primeiro" | a instalação não foi feita | rode o `instalar.bat` ([Passo 2](#passo-2--instalar-uma-vez)) |
| Chat local: muito lento ou não carrega | o worker (`start.bat`) também está aberto | feche um dos dois: a placa não cabe dois modelos |
| Chat local: botões e menus novos não aparecem | o navegador guardou a versão antiga da página | aperte **Ctrl+F5** |
| Chat local: não troca de modelo | arquivo maior que a placa ou download incompleto | o aviso explica o motivo e o chat volta ao modelo anterior; escolha um `.gguf` menor |
| Chat local: sem temperatura da CPU | o Windows não mostra sem um programa extra | abra o LibreHardwareMonitor com *Options → Remote Web Server* ligado |
| Chat local: perdi as conversas | ficam no navegador: outro navegador ou limpar dados apaga | **Configurações → Backup → Exportar** de vez em quando |
| Chat com outro PC: "Não encontrei nada em …" | IP ou porta errados, outro PC desligado, worker parado ou firewall | confira a Base URL na aba 🌐 Acesso de lá; rode o `firewall_api.bat` lá; veja o [6.4](#64-não-conecta-no-outro-pc) |
| Chat com outro PC: "Chave errada ou faltando" / **NOME-DO-PC: chave recusada** | a chave mudou ou foi colada com espaço | Configurações → LLM → lápis no PC → cole a chave de novo (aba 🌐 Acesso de lá) → **Salvar** |
| Chat com outro PC: "esse PC está ocupado" | as vagas de lá estão em uso (outros programas ou outras conversas usando o modelo) | espere alguns segundos e envie de novo |
| Chat com outro PC: demora uns 2 minutos e diz que **está ocupado** | o pedido esperou 120 s na fila do worker (`API_QUEUE_TIMEOUT_S`) e as duas vagas continuaram em uso: outro programa pedindo respostas longas, ou o modelo de lá lento demais | veja no painel de lá quem está usando. Se o modelo de lá gera poucos tokens por segundo: Gerenciador de Tarefas de lá → **Desempenho → GPU**. **Memória compartilhada da GPU** alta quer dizer que o modelo não coube na placa (outro programa, como o ComfyUI, segurando memória de vídeo): libere a memória dele e reinicie o worker |
| Chat com outro PC: barra do topo mostra "sem dados" | o PC é outro chat (`--server-only`), está fora do ar, ou o worker de lá é de uma versão antiga | atualize a pasta `firebase-worker` daquele PC e reinicie o worker; com `--server-only` não há números |
| Chat: "O modelo deste PC está desligado" | a conversa usa **Este PC** e o modelo daqui foi desligado | Configurações → LLM → **Este PC** → **Usar**, ou mude a conversa para outro PC |
| Chat com outro PC: o card mostra **sem criptografia** | o worker de lá é de uma versão antiga ou está com `API_TLS=false` | atualize a pasta `firebase-worker` daquele PC, reinicie o worker e clique no **cadeado** do card |
| Chat ou cofre: *"certificado diferente do salvo"* / **NOME-DO-PC: certificado diferente do salvo** | o servidor apresentou outra identidade (worker reinstalado, pasta `local_data\tls` apagada, ou outro computador se passando por ele) | se você mexeu no servidor: **cadeado** do card → confira a impressão digital com a aba 🌐 Acesso de lá → aceite. Se não mexeu: não aceite e verifique a rede |
| Cofre: "esse PC só aceita conversa criptografada" | o servidor está com `API_LAN_REQUIRE_TLS=true` e o PC está salvo com `http://` | clique no **cadeado** do card do PC no chat e abra o cofre de novo |
| Conversa só na RAM: *"não vai pela internet"* | a conversa está num PC salvo com o endereço da internet (ngrok) | botão do modo → aba **Modelo** → **Este PC** ou o PC pelo endereço da rede de casa (ou **Escolher o PC** na caixa do topo) |
| Conversa só na RAM: *"log detalhado"* | `-v` ou `-lv 4` em `extra_server_args` (chat) ou em `LLAMACPP_EXTRA_ARGS` (worker): o motor gravaria a conversa no log | tire essa opção e reabra o `start_chat.bat` (ou reinicie o worker de lá) |
| Conversa só na RAM: *"não confirmou o modo só na RAM"* | o worker daquele PC é de uma versão antiga | atualize a pasta `firebase-worker` daquele PC e reinicie o worker |

---

## 📖 Glossário

Palavras que aparecem neste guia, em ordem alfabética. Os conceitos de IA (modelo, VRAM, contexto…) estão
explicados em [Aprenda como funciona](#-aprenda-como-funciona).

| Palavra | O que é |
|---|---|
| **`.bat`** | arquivo com uma lista de comandos do Windows. Dois cliques executam. Dá para ler no Bloco de Notas (botão direito → **Editar**) |
| **`0.0.0.0`** | numa configuração de servidor, quer dizer "atender pedidos de qualquer PC da rede", e não só do próprio PC |
| **`127.0.0.1`** | o endereço que sempre aponta para **o próprio PC**. Por isso o painel (`127.0.0.1:8765`) só abre no servidor |
| **Agente** | modo em que o modelo usa ferramentas (roda comandos, lê e grava arquivos) para cumprir uma tarefa, em vez de só responder |
| **Authtoken (ngrok)** | a senha da sua conta do ngrok, que o programa usa para criar o túnel. Não é a mesma coisa que a chave da API |
| **Base URL** | o endereço que os programas usam para falar com o servidor, sempre terminando em `/v1`. Ex.: `http://192.168.0.50:8790/v1` |
| **Cabeçalho** | informação extra que vai junto com cada pedido (ex.: a chave vai no cabeçalho `Authorization`) |
| **Chave da API** (`API_KEY`) | a senha que os programas mandam em cada pedido. Sem ela, o servidor recusa (erro 401) |
| **CUDA** | a tecnologia da NVIDIA que deixa programas usarem a placa de vídeo para fazer contas. Vem com o driver |
| **Docker / VPS** | Docker roda programas em "caixas" isoladas; VPS é um servidor alugado na internet. Só aparecem na versão para Linux |
| **Domínio estático (ngrok)** | o endereço fixo e gratuito que o ngrok dá para a sua conta, como `palavra-palavra.ngrok-free.dev` |
| **Driver** | o programa que faz o Windows conversar com a placa de vídeo |
| **Extensão (`.vsix`)** | um complemento para o VS Code ou o Cursor. O `.vsix` é o arquivo de instalação dela |
| **Firewall** | a proteção do Windows que decide quais conexões vindas da rede podem entrar no PC |
| **Git** | programa para baixar e acompanhar versões de projetos. Opcional aqui: o ZIP faz o mesmo |
| **HTML / JSON** | HTML é o formato das páginas da web; JSON é o formato de texto com `{ }` que os programas trocam entre si |
| **IP** | o "número de endereço" de um aparelho na rede. Na rede de casa costuma começar com `192.168.` |
| **llama-server** | o programa do llama.cpp que carrega o modelo na placa e responde aos pedidos (o "motor") |
| **MCP** | um padrão para editores como o Cursor usarem ferramentas externas. Aqui, permite usar o agente do servidor dentro do editor |
| **Porta** | um número que separa os serviços de um mesmo PC: o painel usa a 8765, a API usa a 8790 |
| **PowerShell / Prompt de Comando** | janelas onde se digitam comandos. Abra pela tecla **Windows** digitando `PowerShell` ou `cmd` |
| **Roteador** | o aparelho da internet de casa, que cria a rede (cabo e Wi-Fi) e entrega um IP para cada aparelho |
| **Rota / endpoint** | o "caminho" de um serviço depois do endereço: `/v1/chat/completions` é a rota de conversa |
| **SDK** | biblioteca pronta para usar um serviço dentro do seu código (ex.: o pacote `openai` do Python) |
| **Token (do modelo)** | pedaço de palavra (3 a 4 letras, em média). Contexto e tamanho da resposta são medidos em tokens |
| **tok/s** | tokens por segundo: a velocidade com que o modelo escreve |
| **Túnel** | ligação que o ngrok faz entre a internet e o seu PC, sem abrir portas no roteador |
| **Vagas (slots)** | quantas conversas o motor atende ao mesmo tempo (2 no padrão). As outras esperam na fila |
| **VPN** | programa que desvia a internet do PC por outro lugar. Ligada, pode impedir que os PCs da casa se enxerguem |
| **Wi-Fi de convidados / isolamento de AP** | redes do roteador em que os aparelhos não se enxergam entre si. Use a rede principal |

---

## 🎓 Aprenda como funciona

**LLM (modelo de linguagem):** um programa treinado para prever a próxima palavra. Repetindo isso muito rápido ele
escreve respostas, código e textos. O "24B" significa **24 bilhões de parâmetros** (os "números" que ele aprendeu).

**GGUF e quantização:** o modelo original ocupa ~48 GB. A **quantização** guarda cada número com menos bits
(`Q4` ≈ 4 bits, `Q6` ≈ 6 bits), reduzindo para 13–19 GB com perda pequena de qualidade. **GGUF** é o formato de arquivo
desses modelos compactados.

**VRAM:** a memória da placa de vídeo. O modelo precisa caber nela para ser rápido (~35–45 palavras por segundo numa
RTX 3090). Se não cabe, parte vai para a RAM e fica até 10× mais lento.

**llama.cpp:** o programa que "roda" o arquivo GGUF na placa NVIDIA (usando CUDA). Ele já vem compilado: o instalador só baixa.

**Contexto (tokens):** quanto texto o modelo "enxerga" de uma vez — pergunta + histórico + resposta. Um **token** é
um pedaço de palavra (~3 a 4 letras). No padrão são **16 384 tokens** por pedido (~12 mil palavras); o perfil
**Memória longa** sobe para 32 768. O valor em uso aparece em **Contexto**, na aba 🌐 Acesso do painel.

**Slots (vagas):** quantas conversas o motor atende **ao mesmo tempo** (no padrão, 2). Os pedidos a mais esperam numa
fila. O contexto total do motor é dividido entre as vagas: 32 768 ÷ 2 = 16 384 por pedido.

**KV cache:** a "memória de trabalho" de cada conversa na placa. `q8_0` usa metade da memória do padrão, quase sem perda.

**Temperatura:** criatividade. `0.2–0.3` para código e respostas exatas; `0.7–1.0` para textos criativos.

**System prompt:** as instruções fixas que dizem ao modelo como se comportar ("responda em português", "seja direto").

**API compatível com a OpenAI:** a OpenAI criou um "idioma" padrão (`/v1/chat/completions`) que quase todo programa de
IA entende. Como este servidor fala o mesmo idioma, basta trocar o **endereço** e a **chave**.

**Streaming (SSE):** em vez de esperar a resposta inteira, o servidor manda pedaços conforme gera — é o efeito do
texto "sendo digitado".

**Function calling / ferramentas:** o modelo pode pedir para "chamar uma função" (ler um arquivo, buscar algo). O seu
programa executa e devolve o resultado; o modelo continua. É assim que a extensão edita arquivos.

**Túnel (ngrok):** o seu PC faz uma conexão de saída até o ngrok; quem acessa o endereço público é encaminhado por
ela até o seu PC. Por isso não precisa abrir portas no roteador.

**HTTPS (TLS):** a mesma conversa, só que embaralhada com uma chave combinada na hora entre os dois PCs. Quem estiver
no meio (outro aparelho no Wi-Fi, o roteador) vê só bytes sem sentido. A chave muda a cada conexão, então gravar o
tráfego hoje não ajuda a ler depois.

**Certificado e impressão digital:** o certificado é a "carteira de identidade" do servidor; a impressão digital é um
resumo dele (SHA-256), tipo `59:08:6A:9D:…`. Sites da internet têm certificados assinados por empresas
(autoridades). O worker cria o próprio, então o chat faz como o SSH: guarda a identidade no primeiro contato e depois
só aceita ela (isso se chama **fixar o certificado**, ou *pinning*).

**Memória travada (cofre):** o Windows pode copiar partes da RAM para o disco (arquivo de paginação) quando falta
memória. O cofre pede ao Windows para nunca fazer isso com os buffers dele (`VirtualLock`) e os zera antes de
devolver.

**Cache de prompts:** o motor guarda conversas recentes para responder mais rápido quando elas continuam. Ótimo no dia a
dia; no modo volátil, desligado (`--cache-ram 0`) e o slot é limpo depois de cada resposta.

Leitura mais profunda: [docs/COMO_FUNCIONA.md](docs/COMO_FUNCIONA.md) (arquitetura, caminho de uma mensagem e consumo
de memória medido).

---

## 🧩 Outros recursos do projeto

| Recurso | Para quê | Guia |
|---|---|---|
| **API com memória** `POST /v1/chat` | o servidor guarda o histórico de cada conversa (`codigo_chat`) | [GUIA_API_DIRETA.md](firebase-worker/docs/GUIA_API_DIRETA.md) |
| **Agente no servidor** `POST /v1/agent` | o modelo executa tarefas com ferramentas no PC (shell, Python, arquivos, web) — **só rede local** | [GUIA_AGENTE.md](firebase-worker/docs/GUIA_AGENTE.md) |
| **MCP** `POST /mcp` | usar o agente como ferramenta no Cursor / Claude Desktop — **só rede local** | [GUIA_MCP_CURSOR.md](firebase-worker/docs/GUIA_MCP_CURSOR.md) |
| **Chat local** | chat no navegador, só neste PC ([Passo 10](#passo-10--chat-no-navegador-opcional)) | [docs/CHAT_LOCAL.md](docs/CHAT_LOCAL.md) |
| **Conversa só na RAM e cofre** | conversa que não fica gravada, no próprio chat ou numa janela própria com memória travada e notas ([10.8](#108-conversa-só-na-ram)) | [docs/COFRE.md](docs/COFRE.md) |
| **HTTPS na rede de casa** | conversa criptografada entre os PCs, certificado fixado ([6.5](#65-conversa-criptografada-na-rede-de-casa-https)) | [GUIA_API_DIRETA.md](firebase-worker/docs/GUIA_API_DIRETA.md#7-https-na-rede-local) |
| **Vídeo tutorial** | o código do vídeo narrado de ~10 min com a instalação passo a passo (Remotion); o README da pasta mostra como gerar o MP4 | [video-tutorial/README.md](video-tutorial/README.md) |
| **Servidor Linux** | versão para VPS Ubuntu com Docker | [inference-node/README.md](inference-node/README.md) |
| Referência completa do worker | todos os campos, paralelismo, falhas | [firebase-worker/README.md](firebase-worker/README.md) |

---

## 📁 Estrutura das pastas

```
uncesorend/
├─ instalar.bat              ▶ instala tudo (uma vez; rodar de novo continua downloads e atualiza)
├─ instalar.ps1              o instalador em si (o instalar.bat chama este)
├─ instalar-web.ps1          o comando de um passo (Passo 1, Opção A): baixa o projeto e chama o instalar.ps1
├─ LICENSE                   a licença: uso livre e gratuito, com crédito obrigatório a @cavaleiro.ai
├─ TERMOS_DE_USO.md          os termos de uso: fins acadêmicos, sem garantias, responsabilidades
├─ start.bat                 ▶ liga o servidor (abre o painel)
├─ start_chat.bat            ▶ abre o chat no navegador
├─ start_cofre.bat           ▶ abre o cofre (conversa e notas só na RAM) sem o chat
├─ llama.cpp/  models/       motor e modelo, baixados pelo instalador e usados pelo chat e pelo servidor (fora do Git)
├─ .venv/                    bibliotecas do chat, criadas pelo instalador (fora do Git)
├─ config.json               configuração do chat (modelo, contexto, portas)
├─ limpar_vram.bat           encerra sobras do chat que prendem a placa
├─ app/                      código do chat
│  ├─ launcher.py            sobe o motor e o chat; troca de modelo
│  ├─ frontend.py            servidor da página (FastAPI) e explicações dos campos
│  ├─ download_model.py      baixa o modelo do Hugging Face (o instalador usa)
│  ├─ tls_pc.py              https com o certificado de cada PC fixado
│  ├─ so_ram.py              conversa só na RAM no próprio chat (vaga do modelo apagada, X-Volatil)
│  ├─ sysmon.py              leitura de GPU, VRAM, CPU e RAM para o topo
│  └─ web/                   a página (index.html, app.js, style.css)
├─ firebase-worker/          o servidor (worker + painel + API)
│  ├─ start_worker.bat       chamado pelo start.bat
│  ├─ firewall_api.bat       libera a porta 8790 na rede (como administrador)
│  ├─ limpar_vram.bat        encerra sobras que prendem a memória da placa
│  ├─ setup_worker.bat       nome antigo: chama o instalar.bat da pasta principal
│  ├─ worker.env.example     modelo de configuração (o worker.env real NÃO vai para o GitHub)
│  ├─ worker/                código: API, painel, agente, memória, motor, modo volátil, https (tls.py)
│  ├─ docs/                  guias (API, agente, MCP, integração)
│  ├─ tests/                 testes automáticos (pytest)
│  ├─ .venv/                 bibliotecas do servidor, criadas pelo instalador (fora do Git)
│  └─ local_data/tls/        certificado do https, criado na 1ª vez (fora do Git; chave.pem nunca sai daí)
├─ cofre/                    o cofre: memória travada e zerada, janela, testes (docs/COFRE.md)
├─ dolphin-chat/             extensão do Cursor / VS Code (+ o .vsix pronto)
├─ docs/                     este guia: imagens, como funciona, chat local
├─ local_data/  logs/        configurações salvas do chat, aceite dos termos e log do motor (fora do Git)
├─ ngrok/                    ngrok.exe e ngrok.yml, criados por você no Passo 7 (fora do Git)
├─ video-tutorial/           vídeo tutorial (Remotion)
└─ inference-node/           versão para servidor Linux
```

---

## 🛠 Para desenvolvedores

```bat
:: --- na pasta firebase-worker ---
cd /d C:\uncesorend\firebase-worker

:: testes do servidor (110 testes, incluindo o https na mesma porta)
.venv\Scripts\python -m pytest tests

:: conversar pelo terminal com o worker em execução
.venv\Scripts\python scripts\chat_api.py --chat 1001 "Olá, quem é você?"
.venv\Scripts\python scripts\chat_api.py --chat 1001 --stream "Repita minha primeira pergunta"

:: --- na pasta principal ---
cd /d C:\uncesorend

:: instalar sem perguntas (PC de testes): aceita os Termos de Uso e não pergunta o que abrir no fim
instalar.bat --aceito-termos --sem-abrir

:: testes do cofre (48; o -B é obrigatório; os de https usam o .venv do worker para gerar certificados)
.venv\Scripts\python -B -X utf8 -m unittest cofre.testes.test_cofre -v

:: teste da conversa só na RAM do chat (38 provas; llama-server e worker falsos)
.venv\Scripts\python -B -X utf8 app\testes\teste_so_ram.py
```

```bash
# extensão: testes contra o servidor real e empacotamento
cd dolphin-chat
node test/live.js https://SEU-DOMINIO.ngrok-free.dev/v1
npx @vscode/vsce package --allow-missing-repository --skip-license
```

---

## 📜 Licença e Termos de Uso

Este projeto foi feito **para fins acadêmicos** (estudo, ensino e pesquisa), é **gratuito** e vem **sem garantia
nenhuma**. Ao baixar, instalar ou usar, você aceita os **[Termos de Uso](TERMOS_DE_USO.md)** e a
**[Licença](LICENSE)**. Na primeira instalação, o instalador mostra um resumo e pede o aceite. Em resumo:

- ✅ **Pode:** usar para qualquer finalidade lícita, copiar, modificar, traduzir e compartilhar, de graça.
- 📌 **Precisa:** manter o crédito **Siga [@cavaleiro.ai](https://www.instagram.com/cavaleiro.ai/) no Instagram**
  visível e com o link funcionando (no chat: o botão da barra lateral e o link do rodapé), também nas versões
  modificadas e quando oferecer o projeto a outras pessoas pela rede; levar junto os arquivos `LICENSE` e
  `TERMOS_DE_USO.md`; avisar que a versão foi modificada.
- 🚫 **Não pode:** vender, alugar ou cobrar pelo projeto ou por versões modificadas; remover, esconder ou alterar o
  crédito; usar para qualquer fim ilegal; usar se tiver menos de 18 anos.
- ⚠️ **Responsabilidade:** o modelo não tem censura e pode errar, inventar ou gerar conteúdo ofensivo ou ilegal. O que
  você pede, o que faz com as respostas, o seu PC, os seus dados e quem você deixa usar são responsabilidade **só
  sua**. O autor não responde por nenhum dano, na máxima extensão permitida pela lei.

O modelo, o llama.cpp, as bibliotecas e os programas que o instalador baixa são de terceiros e têm licenças
próprias (item 7 da [Licença](LICENSE)).

---

## Créditos

- Criado por **Cavaleiro AI**: siga [@cavaleiro.ai no Instagram](https://www.instagram.com/cavaleiro.ai/) para mais
  dicas de IA.
- Modelo: [Dolphin-Mistral-24B-Venice-Edition](https://huggingface.co/dphn/Dolphin-Mistral-24B-Venice-Edition)
  (dphn / Cognitive Computations), GGUF por [bartowski](https://huggingface.co/bartowski/cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-GGUF).
- Motor: [llama.cpp](https://github.com/ggml-org/llama.cpp) · Túnel: [ngrok](https://ngrok.com).

> ⚖️ Este é um modelo **sem filtros de conteúdo**. Você é responsável pelo uso que faz dele e pelo que expõe na
> internet. Veja os [Termos de Uso](TERMOS_DE_USO.md).
