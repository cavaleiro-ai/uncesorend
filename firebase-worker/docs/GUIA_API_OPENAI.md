# Usar o Dolphin de qualquer lugar (API compatível com a OpenAI)

O worker responde no mesmo formato da API da OpenAI. Qualquer programa que aceite um provedor "compatível com a
OpenAI" usa o Dolphin como se fosse mais um modelo: Cline, Continue, Cursor (plano pago), Open WebUI, LibreChat, n8n,
LangChain, o SDK `openai` de Python ou JavaScript, ou um simples `curl`.

## Dados de conexão

| Campo que o programa pede | O que colocar |
|---|---|
| Base URL (internet) | `https://seu-dominio.ngrok-free.dev/v1` |
| Base URL (rede de casa) | `http://IP-DO-SERVIDOR:8790/v1`, por exemplo `http://192.168.0.50:8790/v1` (passa sem criptografia pela rede) |
| Base URL (rede de casa, criptografada) | `https://IP-DO-SERVIDOR:8790/v1`, para quem fixa o certificado do PC: o chat, o cofre e o seu código ([GUIA_API_DIRETA.md](GUIA_API_DIRETA.md#7-https-na-rede-local)) |
| API key | a `API_KEY` do `worker.env` do PC servidor (o que vem depois de `API_KEY=`) |
| Modelo | `dolphin` (qualquer nome funciona: o worker usa o modelo carregado) |
| Contexto | o valor de **Contexto** da aba 🌐 Acesso do painel (16384 tokens por pedido no padrão; 32768 com o perfil Memória longa); resposta padrão até 4096 tokens |

O painel do PC servidor mostra tudo isso pronto para copiar, na aba **🌐 Acesso**.

## 1. Ligar o servidor (o PC com a placa de vídeo)

1. Dê dois cliques no `start.bat`, na pasta do projeto.
2. O navegador abre o painel em `http://127.0.0.1:8765`. Com `AUTO_START_WORKER=true` (o padrão) o worker já inicia
   sozinho com o modelo padrão e o painel liga o túnel do ngrok (`TUNNEL_COMMAND`).
3. Em cerca de 15 segundos o cabeçalho mostra **worker rodando**, **motor pronto** e **internet online**.
4. Na aba **🌐 Acesso**, clique em **Testar endereço público**: deve aparecer ✔ com o tempo de resposta.

O painel serve para acompanhar e mudar tudo sem editar arquivos:

| Aba | Para quê |
|---|---|
| Estado | worker, motor, GPU, iniciar/parar, limpar VRAM |
| 🌐 Acesso | endereços, chave, modelo, teste, ligar/desligar o túnel, passo a passo dos clientes |
| Modelo | escolher outro `.gguf`, iniciar com ele ou torná-lo padrão |
| Configuração | todos os campos do `worker.env` (contexto, temperatura, chave, endereço público...) |
| Log | logs do worker e do motor ao vivo |

Fechar a janela preta do `start.bat` desliga painel, worker, motor e túnel. Ao abrir de novo, o painel encerra sobras de
uma sessão anterior (worker, motor ou painel antigos) antes de iniciar.

**Trocar o modelo:** aba **Modelo** → selecione → **★ Tornar padrão** → **■ Parar worker** → **▶ Iniciar**. Os clientes
continuam usando o nome `dolphin`; quem decide o modelo real é o painel. Para mostrar outro nome, mude
`OPENAI_MODEL_NAME` em Configuração → API direta.

### Iniciar junto com o Windows

1. Aperte **Win + R**, digite `shell:startup` e Enter.
2. Clique com o botão direito no `start.bat` da pasta do projeto → **Criar atalho**, e arraste o atalho para a pasta aberta.
3. Em **Configurações → Sistema → Energia**, deixe "Suspender" em **Nunca** (PC suspenso não responde).

O túnel só funciona depois do login no Windows (é o painel que o liga). Para um servidor que responde mesmo sem login,
instale o ngrok como serviço (abaixo) e deixe `TUNNEL_COMMAND` vazio.

## 2. Configurar os programas

### Cline (VS Code ou Cursor), grátis — recomendado para agente de código

1. Extensões (**Ctrl+Shift+X**) → procure **Cline** → instalar.
2. Abra o Cline na barra lateral. Em "How will you use Cline?" escolha **Bring my own API key** → **Continue**.
3. Em **API Provider**, troque `OpenRouter` por **`OpenAI Compatible`** (não `OpenAI` nem `OpenAI Codex`).
4. Preencha:
   - **Base URL:** `https://seu-dominio.ngrok-free.dev/v1`
   - **API Key:** a sua `API_KEY`
   - **Model ID:** `dolphin`
5. Abra **Model Configuration**: Context Window = o **Contexto** da aba 🌐 Acesso (`16384` no padrão), Max Output Tokens `4096`, **Supports Images** desmarcado.
6. Deixe "Use different models for Plan and Act modes" desmarcado → **Continue**.
7. Teste: "crie um arquivo hello.py que imprime olá". O Cline pede aprovação antes de cada ação (**Approve**).

Depois, para mudar: engrenagem do Cline → API Configuration.

### Continue (VS Code ou Cursor), grátis — chat e edição de trechos

Instale a extensão **Continue** e, em `~/.continue/config.yaml`:

```yaml
models:
  - name: Dolphin
    provider: openai
    model: dolphin
    apiBase: https://seu-dominio.ngrok-free.dev/v1
    apiKey: SUA_API_KEY
    roles: [chat, edit, apply]
    defaultCompletionOptions:
      contextLength: 16384   # o Contexto da aba 🌐 Acesso
      maxTokens: 4096
```

### Cursor

No plano grátis o Cursor recusa modelo próprio no Agent e no Edit ("Agent and Edit rely on custom models that require
a paid subscription"). No grátis, use o **Cline dentro do Cursor**. Com o plano pago:

1. **Ctrl+Shift+J** → **Models** → **+ Add Custom Model** → `dolphin`, e deixe ligado.
2. Em **API Keys**: **OpenAI API Key** = sua `API_KEY`; ligue **Override OpenAI Base URL** =
   `https://seu-dominio.ngrok-free.dev/v1` (o endereço da rede de casa não serve: os pedidos saem dos
   servidores do Cursor).
3. **Verify** e escolha `dolphin` no chat. Se o Verify falhar, desligue os outros modelos da OpenAI e tente de novo.

Limitações: o Tab (autocompletar) não usa modelos próprios; a troca da Base URL vale para todos os modelos OpenAI do
Cursor; o código passa pelos servidores do Cursor. Para desfazer, desligue o Override e a chave.

### Open WebUI, LibreChat, n8n e outros

Procure "OpenAI compatible", "OpenAI API" ou "Custom provider" e use a Base URL, a chave e o modelo da tabela do topo.

### Código

```python
from openai import OpenAI
c = OpenAI(base_url="https://seu-dominio.ngrok-free.dev/v1", api_key="SUA_API_KEY")
r = c.chat.completions.create(model="dolphin", messages=[{"role": "user", "content": "Olá"}])
print(r.choices[0].message.content)
```

```javascript
import OpenAI from "openai";
const c = new OpenAI({ baseURL: "https://seu-dominio.ngrok-free.dev/v1", apiKey: process.env.API_KEY });
const r = await c.chat.completions.create({ model: "dolphin", messages: [{ role: "user", content: "Olá" }] });
```

```bash
curl https://seu-dominio.ngrok-free.dev/v1/chat/completions \
  -H "Authorization: Bearer $API_KEY" -H "Content-Type: application/json" \
  -d '{"model": "dolphin", "messages": [{"role": "user", "content": "Olá"}]}'
```

## Rotas e diferenças para a OpenAI

| Rota | O que faz |
|---|---|
| `GET /v1/models` | Lista o modelo carregado. |
| `POST /v1/chat/completions` | Chat. Aceita `stream`, `tools`, `tool_choice`, `max_tokens`/`max_completion_tokens`, `temperature`, `top_p`, `stop`, `seed`, `response_format`, `stream_options.include_usage`. |
| `GET /v1/volatil` | O que a conversa sem rastro (`X-Volatil: 1`, abaixo) garante neste PC: se o motor guarda cópias, avisos do Windows e se esta conexão é criptografada. |
| `GET /v1/system` | GPU, VRAM, CPU e RAM do PC do servidor (a barra do topo do chat). |

- **Sem memória no servidor**, como na OpenAI: mande o histórico inteiro a cada pedido. A memória por chat continua
  existindo só em `/v1/chat` e no agente.
- **Ferramentas**: o Dolphin não tem tool calling nativo. O worker descreve as ferramentas no prompt e devolve
  `tool_calls` e `finish_reason: "tool_calls"` normalmente. Uma chamada por resposta.
- **Imagens** são ignoradas: o modelo só lê texto.
- **Contexto**: passou do contexto por pedido (16k no padrão; veja a aba 🌐 Acesso), a resposta é `400` com `code: "context_length_exceeded"`.
- **Fila cheia** responde `429` com `Retry-After`. Os SDKs tentam de novo sozinhos.
- **Conversa sem rastro** (`X-Volatil: 1` no pedido): o motor não reaproveita cache, o slot dele é limpo logo
  depois da resposta, nada vai para disco nem para o log (erros vêm sem o texto), e a resposta traz
  `X-Volatil: 1`. `GET /v1/volatil` diz o que este PC garante. É o que a conversa só na RAM do chat e o cofre usam
  ([../../docs/COFRE.md](../../docs/COFRE.md)); os dois só mandam pela rede local, mas qualquer cliente pode
  mandar o cabeçalho.

## O túnel (ngrok)

Como fica no PC servidor (exemplo com o projeto na pasta `C:\uncesorend`):

- Programa e configuração em `C:\uncesorend\ngrok\` (`ngrok.exe`, `ngrok.yml` com o authtoken e o domínio fixo grátis
  `seu-dominio.ngrok-free.dev` apontando para `http://127.0.0.1:8790`).
- O painel o liga com o `TUNNEL_COMMAND` e mostra o estado em **🌐 Acesso** e no cabeçalho ("internet online").
- Plano grátis: limite mensal de tráfego e de pedidos (veja **Usage & Limits** em dashboard.ngrok.com). Navegador
  mostra um aviso do ngrok antes da página; programas e SDKs não.

Como serviço do Windows (sobe antes do login), no Prompt de Comando **como administrador**:

```
C:\uncesorend\ngrok\ngrok.exe service install --config C:\uncesorend\ngrok\ngrok.yml
C:\uncesorend\ngrok\ngrok.exe service start
```

Depois apague o `TUNNEL_COMMAND` no painel (Configuração → Painel); o painel continua mostrando o estado do túnel.

**Trocar o token do ngrok** (se vazar): gere outro em dashboard.ngrok.com → Your Authtoken, troque a linha `authtoken:`
em `ngrok.yml` e reinicie pelo painel (**■ Desligar túnel** → **▶ Ligar túnel**).

**Domínio próprio (opcional):** Cloudflare Tunnel com um domínio seu (cerca de R$ 40/ano no registro.br) dá um
endereço como `https://ia.seudominio.com.br` sem limites do plano grátis do ngrok. Em Zero Trust → Networks → Tunnels,
crie o túnel com Public Hostname apontando para `http://127.0.0.1:8790`, rode `cloudflared.exe service install <TOKEN>`
e troque `PUBLIC_URL` no painel.

## Segurança

- Todo pedido precisa da `API_KEY` (sem ela: 401). Guarde só em programas e servidores seus.
- Pedidos que chegam pelo túnel **não** usam o agente nem o MCP (`API_PUBLIC_AGENT=false`): respondem 403, porque o
  agente executa comandos no PC. Pela internet ficam liberadas só as rotas de modelo.
- A chave é uma só para todos os clientes. Se vazar: painel → Configuração → API direta → troque `API_KEY` → Salvar →
  parar e iniciar o worker. Depois atualize os programas.
- Pela internet o túnel já é `https://`. Na rede de casa, `http://` passa em texto aberto pelo cabo e pelo Wi-Fi; a
  mesma porta aceita `https://` com o certificado próprio do PC (o chat e o cofre usam sozinhos). Para recusar
  `http://` vindo de outros PCs: `API_LAN_REQUIRE_TLS=true` (programas da rede que só falam http, como o Cline com o
  endereço da rede de casa, param; neles use o endereço da internet).

## Problemas comuns

| Sintoma | Causa e solução |
|---|---|
| 401 / "unauthorized" | chave errada ou com espaço / com `API_KEY=` junto |
| "ERR_NGROK_3200" / endpoint offline | túnel desligado: painel → 🌐 Acesso → **▶ Ligar túnel** (ou o PC servidor está desligado) |
| 502 do ngrok | túnel no ar mas worker parado: painel → **▶ Iniciar** |
| 429 | as 2 vagas estão ocupadas e a fila encheu; o SDK tenta de novo |
| 403 `tls_required` | o worker está com `API_LAN_REQUIRE_TLS=true` e o programa usou `http://` da rede de casa: use o endereço da internet ou `https://` com o certificado fixado |
| 400 `context_length_exceeded` | conversa passou do contexto por pedido (16k no padrão): comece uma nova ou reduza arquivos anexados |
| Cursor: "requires a paid subscription" | limitação do plano grátis do Cursor: use o Cline |
| Cline erra o formato das ferramentas | modelo de 24B às vezes se perde; repita o pedido mais curto ou divida a tarefa |
