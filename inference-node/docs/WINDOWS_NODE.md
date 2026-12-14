# Rodar o nó de inferência no Windows (sem Docker) e usá-lo a partir do VPS

O mesmo gateway do VPS roda no seu PC com a RTX 3090, isolado em um venv Python, usando o
`llama-server` CUDA e o modelo Q6_K que o chat local já tem. O servidor 1, no VPS, chama a API
do seu PC como se fosse mais um nó. Nada é instalado fora da pasta `uncesorend`.

```
 VPS (servidor 1) ──HTTP──▶ seu PC: gateway (porta 8181) ──▶ llama-server (127.0.0.1:8182, GPU)
                 ◀──callback assinado──┘
```

Quando faz sentido: começar sem alugar GPU, ou somar o PC aos VPS como mais um nó (o servidor 1
distribui por carga). Limites: uma 3090 atende ~4 conversas de 8k tokens ao mesmo tempo com Q6_K;
o PC precisa ficar ligado, sem dormir, e a GPU livre de outros programas (ComfyUI etc.).

## 1. Instalar (neste PC ou em outro)

O `setup_node.bat` é autossuficiente. Em **outro computador** basta copiar a pasta `uncesorend`
**inteira** (ela contém `inference-node\`, `llama.cpp\`, `models\`, `instalar.ps1` e `config.json`) e rodar:

```
uncesorend\inference-node\windows\setup_node.bat
```

O que ele faz, na ordem:

| Etapa | Automático? |
|---|---|
| Python 3.12: instala pelo `winget` se não existir | sim (se o winget falhar, mostra o link do python.org) |
| `.venv` do gateway: cria, ou **recria** se veio copiado de outro PC (venvs não são portáveis) | sim |
| `llama.cpp\` (binários CUDA, 0,6 GB) e o modelo (19 GB): usa os que vieram na cópia; se faltar, baixa | sim, chamando o `instalar.ps1` da pasta principal (`--modelo` com o `GGUF_FILE` do `node.env`) |
| Driver NVIDIA | **não**: precisa estar instalado (avisa se `nvidia-smi` não existir) |
| `node.env` com `WORKER_API_KEY` aleatória e `NODE_ID` = nome do PC | sim |
| Porta no Firewall do Windows | não: `firewall_allow.bat` como administrador (só para Tailscale/port-forward) |

Dicas para a cópia: leve `models\` e `llama.cpp\` para não baixar 20 GB de novo; as pastas `.venv`
podem ficar de fora (o setup recria). Um pendrive/HD externo ou `robocopy` pela rede resolvem.
Requisitos da outra máquina: Windows 10/11 64 bits, GPU NVIDIA com driver atual (≥ 550), 32 GB de RAM,
40 GB livres em disco e internet para o setup.

## 2. Configurar (`windows\node.env`)

| Chave | Padrão | Ajuste |
|---|---|---|
| `GATEWAY_PORT` / `ENGINE_PORT` | 8181 / 8182 | portas do gateway e do motor (8080 fica para o chat local e para o Vite) |
| `GATEWAY_HOST` | `0.0.0.0` | `127.0.0.1` se for usar Cloudflare Tunnel |
| `GGUF_FILE` | Q6_K | `…Q4_K_M.gguf` dobra os slots na mesma VRAM |
| `LLAMACPP_PARALLEL` / `LLAMACPP_CTX_TOTAL` | 4 / 32768 | conversas simultâneas e contexto total (4 × 8k). Q4_K_M: 8 / 65536 |
| `ALLOWED_IPS` | vazio | IP do VPS (ou IP Tailscale dele): só ele consegue chamar |

## 3. Iniciar e parar

```
inference-node\windows\start_node.bat
```

Sobe o `llama-server` preso à própria janela (carga em ~40 s; log completo do motor, inclusive erros de CUDA, em `inference-node\logs\node-llama-server.log`; se a porta do motor estiver ocupada, usa a próxima livre),
espera ficar pronto e sobe o gateway. A tela mostra os endereços IP do PC e a chave. Fechar a janela ou
Ctrl+C encerra os dois: o motor compartilha a janela do launcher (o Windows o encerra junto) e ainda é
preso por um Job Object, sem processo fantasma na GPU. Se sobrar algo, `uncesorend\limpar_vram.bat`.

Teste no próprio PC:

```powershell
curl.exe -s -H "Authorization: Bearer SUA_CHAVE" http://127.0.0.1:8181/v1/health
```

O chat local pode usar este mesmo motor em vez de subir outro: abra o chat com
`$env:LLAMA_SERVER_URL="http://127.0.0.1:8182"; .venv\Scripts\python app\frontend.py` na pasta `uncesorend`.

## 4. Expor para o VPS

O PC está atrás do roteador da sua casa; o VPS precisa de um caminho até a porta 8181. Três opções,
da mais recomendada para a menos:

### Opção A: Tailscale (rede privada, sem abrir portas)

1. Instale o Tailscale no Windows (tailscale.com/download) e no VPS
   (`curl -fsSL https://tailscale.com/install.sh | sh && sudo tailscale up`), com a mesma conta.
2. Em cada máquina, `tailscale ip -4` mostra um IP `100.x.y.z`.
3. No PC, libere a porta no firewall: execute `windows\firewall_allow.bat` **como administrador**.
4. No `node.env`: `ALLOWED_IPS=<IP 100.x.y.z do VPS>`.
5. No servidor 1, cadastre o nó como `http://<IP 100.x.y.z do PC>:8181` com a chave.

Tráfego criptografado ponta a ponta pelo Tailscale (WireGuard); HTTP puro por dentro é seguro.
Os callbacks do PC para o VPS também funcionam pelo Tailscale (`callback_url` com o IP Tailscale
do VPS) ou pela URL pública do servidor 1.

### Opção B: Cloudflare Tunnel (URL HTTPS pública, sem abrir portas)

Precisa de um domínio na Cloudflare.

1. Instale o `cloudflared` no Windows (pacote `cloudflared` no winget: `winget install Cloudflare.cloudflared`).
2. `cloudflared tunnel login`, depois `cloudflared tunnel create no-pc` e
   `cloudflared tunnel route dns no-pc no-pc.seudominio.com`.
3. Crie `%USERPROFILE%\.cloudflared\config.yml`:
   ```yaml
   tunnel: no-pc
   credentials-file: C:\Users\SEU_USUARIO\.cloudflared\<id-do-tunel>.json
   ingress:
     - hostname: no-pc.seudominio.com
       service: http://127.0.0.1:8181
     - service: http_status:404
   ```
4. `cloudflared tunnel run no-pc` (ou `cloudflared service install` para rodar como serviço).
5. No `node.env`: `GATEWAY_HOST=127.0.0.1`, `TRUST_PROXY=true`, `ALLOWED_IPS=` (vazio: o IP visto é o da
   Cloudflare; a proteção fica por conta da chave, ou ative Cloudflare Access).
6. No servidor 1: `https://no-pc.seudominio.com`.

### Opção C: Port forwarding no roteador (mais simples, menos seguro)

1. No roteador, encaminhe a porta externa 8181 (TCP) para o IP local do PC, porta 8181; fixe o IP do
   PC (reserva DHCP).
2. `windows\firewall_allow.bat` como administrador.
3. Use um DNS dinâmico (No-IP, DuckDNS) se o seu IP público muda.
4. No `node.env`: `ALLOWED_IPS=<IP público do VPS>` (obrigatório: a API fica exposta à internet, em HTTP).
5. No servidor 1: `http://seu-ddns.duckdns.org:8181`.

## 5. Deixar sempre ligado

- Energia: Configurações → Sistema → Energia: nunca suspender; desligue "suspensão híbrida".
- Iniciar com o Windows: crie um atalho para `start_node.bat` em
  `shell:startup` (Win+R), ou uma tarefa no Agendador de Tarefas "ao fazer logon".
- Reinicializações do Windows Update: configure horário ativo para reduzir surpresas; o servidor 1
  detecta o nó fora (health) e usa outro nó ou segura a fila até ele voltar.
- GPU: feche o ComfyUI (ou use "Unload models") antes de iniciar o nó; com a VRAM ocupada o motor
  manda camadas para a CPU e fica lento (o launcher avisa).

## 6. Conferir do VPS

```bash
curl -s -H "Authorization: Bearer CHAVE" http://<endereço-do-pc>:8181/v1/health | jq .
```

Esperado `"status": "ok"`. A partir daí, o servidor 1 trata o PC como qualquer outro nó
(veja [GUIA_SERVIDOR1.md](GUIA_SERVIDOR1.md)); os callbacks saem do PC para a URL do servidor 1.

## 7. Problemas comuns

| Sintoma | Causa | Solução |
|---|---|---|
| Do VPS: conexão recusada / timeout | firewall do Windows, porta não encaminhada, Tailscale desligado | `firewall_allow.bat` como admin; `tailscale status`; teste local em 127.0.0.1 |
| `403` | IP do VPS fora de `ALLOWED_IPS` | ajuste (com Tailscale é o IP 100.x.y.z) |
| Motor lento / aviso de VRAM | ComfyUI ou outro programa na GPU | libere a GPU; ou Q4_K_M; ou menos contexto |
| Porta 8181 em uso | outro programa | mude `GATEWAY_PORT` |
| Callback não chega ao VPS | `callback_url` não alcançável do PC | teste `curl` do PC para a URL do servidor 1 |
