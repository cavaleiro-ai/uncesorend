# Dolphin Chat

Chat e agente de código com o seu modelo próprio (o Dolphin-Mistral-24B rodando no seu PC servidor) dentro do **Cursor** e do
**VS Code**, no estilo do painel do Claude. Funciona no plano grátis do Cursor: não usa o sistema de modelos dele.

## Instalar

1. No Cursor: **Ctrl+Shift+P** → `Extensions: Install from VSIX...` → escolha `dolphin-chat-0.1.3.vsix`.
   (Ou no terminal: `cursor --install-extension dolphin-chat-0.1.3.vsix`.)
2. Clique no ícone do golfinho na barra lateral esquerda (ou **Ctrl+Alt+D**).
3. Na primeira vez, clique em **Configurar chave** e cole a `API_KEY` (painel do PC servidor → aba 🌐 Acesso → clique na
   chave). Ela fica no cofre de senhas do editor, não em arquivo.
4. O topo do chat mostra **dolphin · online** quando está conectado.

Dica: arraste o ícone do golfinho para a barra lateral **direita** (secundária) para ficar como o painel do Claude.

## Usar

| O quê | Como |
|---|---|
| Conversar | digite e **Enter** (Shift+Enter quebra linha). **Parar** interrompe. |
| Modo | **🛠 Agente**: lê o projeto, edita arquivos e roda comandos, sempre pedindo sua aprovação. **💬 Chat**: só conversa. |
| Anexar arquivos | **📎** ou digite `@` |
| Arquivo aberto / seleção | os chips acima da caixa: clique para incluir ou tirar. A seleção entra sozinha. |
| Perguntar sobre um trecho | selecione → botão direito → **Dolphin: Perguntar sobre a seleção** (Ctrl+Alt+E) ou **Corrigir a seleção** |
| Blocos de código | **Copiar**, **Inserir** no cursor, **Aplicar** ao arquivo aberto (mostra o diff antes), **Novo** arquivo |
| Conversas | **🕘** lista as anteriores (salvas automaticamente); **＋** começa outra |
| Em aba | botão ↗ no topo do painel: abre um chat separado numa aba do editor |

### Aprovações do agente

- **Editar/criar arquivo**: o diff abre no editor; no chat, **Aprovar**, **Recusar** ou **Sempre aprovar edições**
  (só nesta conversa). As edições entram no desfazer (Ctrl+Z) do arquivo.
- **Comandos**: mostra o comando exato antes de rodar (PowerShell no Windows, na pasta do projeto).
- Ler e buscar arquivos do projeto não pede aprovação; arquivos fora da pasta do projeto pedem.

## Configurações

**⚙** no topo do chat (ou Settings → procure "dolphin"):

| Configuração | Padrão |
|---|---|
| `dolphin.baseUrl` | `http://127.0.0.1:8790/v1` (no próprio PC servidor). Na rede de casa: `http://IP-DO-SERVIDOR:8790/v1`; pela internet: o endereço do ngrok (painel → aba 🌐 Acesso) |
| `dolphin.model` | `dolphin` |
| `dolphin.defaultMode` | `agent` |
| `dolphin.temperature` | `0.3` |
| `dolphin.maxTokens` | `4096` |
| `dolphin.contextTokens` | `16384`, o padrão do servidor (o histórico antigo é encurtado para caber). Use o **Contexto** da aba 🌐 Acesso do painel |
| `dolphin.systemPrompt` | instruções extras para todas as conversas |
| `dolphin.agent.maxSteps` | `20` ações por mensagem |
| `dolphin.agent.autoApproveEdits` | `false` |
| `dolphin.agent.commandTimeoutSeconds` | `120` |

Comandos (Ctrl+Shift+P → "Dolphin"): Configurar chave da API, Remover chave da API, Nova conversa, Conversas
anteriores, Abrir chat em uma aba, Configurações.

## Problemas

| Aparece | O que fazer |
|---|---|
| "sem chave" | Ctrl+Shift+P → Dolphin: Configurar chave da API |
| 401 | chave errada: configure de novo (só o que vem depois de `API_KEY=`) |
| "túnel do ngrok desligado" / offline | ligue o PC servidor e abra o `start.bat` da pasta do projeto (ou painel → 🌐 Acesso → Ligar túnel) |
| 502 | o worker está parado: painel do PC servidor → ▶ Iniciar |
| 429 | servidor ocupado; a extensão tenta de novo sozinha |
| O agente explica mas não edita | peça "aplique a correção"; a extensão já insiste uma vez sozinha |

## Desenvolvimento

- `extension.js`: painel, sessões, histórico, aprovações. `lib/api.js`: cliente OpenAI com streaming.
  `lib/agent.js`: laço do agente e corte de contexto. `lib/tools.js`: ferramentas no editor. `lib/prompts.js`:
  instruções e definição das ferramentas. `media/`: tela do chat.
- Teste contra o servidor real (lê a chave do `worker.env`): `node test/live.js [baseUrl]`.
- Gerar o pacote: `npx @vscode/vsce package --allow-missing-repository --skip-license`.
