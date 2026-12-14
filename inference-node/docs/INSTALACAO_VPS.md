# Instalação passo a passo do nó de inferência em um VPS

Este guia leva um VPS Ubuntu do zero até o nó respondendo à API, pronto para ser cadastrado no
servidor 1. Tempo típico: 20 a 40 minutos, a maior parte esperando downloads.

## 0. O que você precisa antes de começar

| Item | Mínimo | Recomendado |
|---|---|---|
| Sistema | Ubuntu 22.04 ou 24.04 (64 bits), acesso `root` ou `sudo` por SSH | idem |
| GPU | 1× RTX 3090 (24 GB) | 2× RTX 3090 |
| RAM | 32 GB | 64 GB |
| Disco livre | 60 GB | 100 GB SSD/NVMe (150 GB se for usar o perfil `vllm`) |
| Rede | portas 80 e 443 liberadas no firewall do provedor | domínio apontando para o IP (ex.: `node1.seudominio.com`) |
| No seu PC | PowerShell com `ssh`, `scp` e `tar` (já vêm no Windows 10/11) | |

Provedores de GPU com Ubuntu pré-configurado (driver NVIDIA já instalado) poupam um reboot.
Se o VPS vier "limpo", o instalador cuida do driver.

De onde vem o consumo de disco (perfil padrão `llamacpp`):

| Item | Tamanho em disco |
|---|---|
| Ubuntu + driver NVIDIA + Docker | 8 a 12 GB |
| Imagem `llama.cpp:server-cuda` (2,4 GB baixada) | ~6 GB |
| Imagens gateway, Caddy e teste de GPU | ~1 GB |
| Modelo Q6_K em `models/` | 19,4 GB |
| Logs, temporários e imagem antiga durante atualizações | 5 a 10 GB |
| **Total** | **≈ 40 a 48 GB** |

Perfil `vllm` acrescenta a imagem do vLLM (8 GB baixada, ~20 GB em disco) e o modelo FP8 (25,8 GB):
≈ 90 GB. Cada quantização extra em `models/` custa de 14 GB (Q4_K_M) a 25 GB (Q8_0).

## 0.1 Se o provedor for a Vast.ai

Na Vast.ai a maioria dos "templates" cria um **container**, não uma máquina completa: dentro dele não
há Docker, `systemd` nem `ufw`, então o `install.sh` não funciona. Escolha o template
**"Ubuntu 22.04 VM"** (imagem `vastai/kvm`, marcado como *VM*): é uma máquina virtual de verdade,
com as GPUs passadas para dentro, onde o pacote roda exatamente como descrito neste guia.

Ao alugar:

- Filtre ofertas com **2× RTX 3090** (ou 1×) e que aceitem VM (nem todo host oferece).
- Defina o **disco em 100 GB** na hora de criar (não dá para aumentar depois sem recriar).
- Em "ports", exponha a porta **80** (e 22 para SSH, que já vem). A Vast mapeia para uma porta
  externa aleatória, por exemplo `IP_DO_HOST:41234 → 80`. Essa combinação `http://IP:41234` é a URL
  do nó que você cadastra no servidor 1.
- Por causa desse mapeamento, o Let's Encrypt **não consegue emitir certificado** (ele exige as portas
  80/443 padrão). Deixe `NODE_DOMAIN=:80` no `.env` (HTTP) e proteja com `ALLOWED_IPS=<IP do servidor 1>`
  além da chave. Se quiser HTTPS mesmo assim, instale o `cloudflared` na VM e crie um Cloudflare Tunnel
  apontando para `http://127.0.0.1:80`: ele dá um domínio com HTTPS sem precisar de porta aberta.
- O driver NVIDIA costuma vir instalado na VM; se não vier, o `install.sh` instala e pede reboot
  (reiniciar a VM pela interface da Vast funciona).
- Instâncias interrompíveis (*interruptible*) podem ser desligadas pelo host; para um nó em produção
  use *on-demand*.

Se não houver oferta em modo VM, a alternativa é o template **"Llama.cpp"** (container com o
`llama-server` já compilado com CUDA). Nesse caso não se usa Docker nem Caddy: roda-se o `llama-server`
do template com os mesmos parâmetros do `docker-compose.yml` (arquivo em `/workspace/models`, `-np`,
`-c`, `-fa on`, `-ctk/-ctv q8_0`, `--jinja`, `--alias dolphin`, porta 8080) e o gateway num venv Python
(`pip install -r gateway/requirements.txt` e `uvicorn app.main:create_app --factory --port 8081` com as
variáveis do `.env` exportadas, `ENGINE_URL=http://127.0.0.1:8080/v1`), expondo a porta 8081 no
template. Esse caminho não foi testado por nós; o modo VM é o recomendado.

## 1. Acessar o VPS

No PowerShell do seu PC:

```powershell
ssh root@IP_DO_VPS
```

Na primeira vez aceite a impressão digital (`yes`). Se o provedor deu um usuário comum com `sudo`,
use `ssh usuario@IP` e acrescente `sudo` aos comandos administrativos.

## 2. Enviar o programa para o VPS

No PowerShell do seu PC, gere um pacote sem o ambiente virtual do Windows e envie:

```powershell
cd C:\uncesorend
tar --exclude=.venv --exclude=__pycache__ --exclude=.pytest_cache --exclude="models/*.gguf" -czf inference-node.tgz inference-node
scp inference-node.tgz root@IP_DO_VPS:/opt/
```

No VPS:

```bash
cd /opt && tar -xzf inference-node.tgz && rm inference-node.tgz
cd /opt/inference-node && ls
```

Você deve ver `install.sh`, `docker-compose.yml`, `.env.example`, `gateway/`, `client/`, `scripts/`, `docs/`.

**Opcional, poupa o download de 19 GB no VPS:** se a sua conexão de upload for boa, envie o GGUF
que já está no seu PC. Caso contrário pule; o instalador baixa do Hugging Face (geralmente mais rápido).

```powershell
scp "C:\uncesorend\models\cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q6_K.gguf" root@IP_DO_VPS:/opt/inference-node/models/
```

## 3. Rodar o instalador

```bash
cd /opt/inference-node
sudo bash install.sh
```

O que ele faz, na ordem, e o que esperar ver:

| Etapa | O que acontece | Se der problema |
|---|---|---|
| Pacotes básicos | `apt` instala curl, jq, ufw, python3… | precisa de internet no VPS |
| Driver NVIDIA | se `nvidia-smi` não existe, instala e **pede reboot** | rode `sudo reboot`, entre de novo e execute `sudo bash install.sh` outra vez |
| Docker | instala pelo script oficial | |
| NVIDIA Container Toolkit | permite ao Docker usar a GPU; testa com `nvidia-smi` dentro de um container | se o teste falhar, veja a seção 8 |
| Firewall | `ufw` liberando só 22, 80 e 443 | se você usa outra porta de SSH, libere antes: `ufw allow 2222/tcp` |
| `.env` | cria a partir de `.env.example` com uma `WORKER_API_KEY` aleatória e `NODE_ID` = hostname | anote a chave impressa; ela também fica em `.env` |
| Modelo | baixa o GGUF Q6_K para `models/` (ou aproveita o que você enviou) | download retomável: rode o instalador de novo se cair |
| Serviços | `docker compose up -d`: motor + gateway + Caddy | |
| Espera | aguarda o gateway e depois o motor carregar o modelo (1 a 5 min) | |

No fim aparece:

```
 Nó instalado. Dados para cadastrar no servidor 1:
   URL do nó : http(s)://<IP ou NODE_DOMAIN deste VPS>
   API key   : <64 caracteres hexadecimais>
```

## 4. Ajustar o `.env`

```bash
nano /opt/inference-node/.env
```

O que vale a pena revisar:

**Nome do nó**: `NODE_ID=node-1` (no segundo VPS, `node-2`, e assim por diante).

**Uma ou duas GPUs**: o padrão assume 2× 3090 (8 conversas de 16k). Com **uma** 3090, descomente o
preset "UMA única RTX 3090" no próprio arquivo, ou seja:

```
LLAMACPP_PARALLEL=4
LLAMACPP_CTX_TOTAL=32768
MAX_ACTIVE=4
```

**HTTPS com domínio** (recomendado para o servidor 1 chamar pela internet):

```
NODE_DOMAIN=node1.seudominio.com
ACME_EMAIL=voce@seudominio.com
```

Antes, crie no seu DNS um registro `A` de `node1` apontando para o IP do VPS e espere propagar
(`nslookup node1.seudominio.com` no seu PC deve responder o IP). O Caddy emite o certificado sozinho
na primeira requisição.

**Restringir quem chama** (recomendado): `ALLOWED_IPS=IP_DO_SERVIDOR_1`.

**Chave**: se quiser a mesma chave em todos os nós, copie o valor de `WORKER_API_KEY` entre os `.env`.

Depois de salvar:

```bash
docker compose up -d        # recria só o que mudou
```

## 5. Verificar que está funcionando

```bash
docker compose ps                                   # os 3 serviços "running"; llamacpp "healthy"
KEY=$(grep ^WORKER_API_KEY= .env | cut -d= -f2)
curl -s -H "Authorization: Bearer $KEY" http://127.0.0.1/v1/health | jq .
```

Esperado: `"status": "ok"`, `"engine": {"reachable": true, "model_loaded": true}`.
Enquanto o modelo carrega, `"status": "starting"`; se o motor caiu, `"degraded"`.

Teste completo (job + callback simulado + streaming) e medição de capacidade:

```bash
bash scripts/smoke_test.sh
python3 scripts/benchmark.py --url http://127.0.0.1 --key $KEY --jobs 8 --max-tokens 200
```

O benchmark imprime tokens/s agregados e latência por job: use para decidir `LLAMACPP_PARALLEL`.

Pela internet (do seu PC), troque `127.0.0.1` pelo domínio ou IP:

```powershell
curl.exe -s -H "Authorization: Bearer CHAVE" https://node1.seudominio.com/v1/health
```

A documentação interativa da API fica em `https://node1.seudominio.com/docs`.

## 6. Cadastrar no servidor 1

Entregue ao servidor 1 (ou ao agente que o programa) três dados: a **URL** do nó, a **API key** e o
**segredo dos callbacks** (`CALLBACK_SECRET`, que por padrão é igual à API key). O guia de integração
está em [GUIA_SERVIDOR1.md](GUIA_SERVIDOR1.md).

## 7. Operação do dia a dia

```bash
cd /opt/inference-node
docker compose ps                        # estado
docker compose logs -f llamacpp          # motor: carga, "offloaded 41/41 layers", erros de GPU
docker compose logs -f gateway           # jobs aceitos/concluídos, callbacks entregues/falhos
docker compose logs -f caddy             # TLS e requisições
docker compose restart gateway           # após mudar variáveis do gateway no .env
docker compose up -d                     # após mudar qualquer coisa no .env
docker compose down                      # parar tudo (o modelo continua em models/)
docker compose pull && docker compose build gateway && docker compose up -d   # atualizar
nvidia-smi                               # uso da(s) GPU(s)
```

**Trocar de quantização** (ex.: Q4_K_M para mais conversas simultâneas):

```bash
sed -i 's/^GGUF_FILE=.*/GGUF_FILE=cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q4_K_M.gguf/' .env
bash scripts/download_model.sh
docker compose up -d
```

**Trocar para o vLLM (FP8, 2 GPUs)**: no `.env`, `COMPOSE_PROFILES=vllm`, `ENGINE_KIND=vllm`,
`ENGINE_URL=http://vllm:8000/v1`; depois `docker compose down && docker compose up -d`.

**Reinício do VPS**: os containers voltam sozinhos (`restart: unless-stopped`); o modelo recarrega em 1 a 3 min.

**Backup**: só o `.env` importa (chave e configuração). O resto é reinstalável.

## 8. Solução de problemas

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| `nvidia-smi: command not found` após o instalador | driver instalado, falta reboot | `sudo reboot` e rode o instalador de novo |
| Teste "GPU dentro de um container" falha | toolkit não configurou o Docker | `sudo nvidia-ctk runtime configure --runtime=docker && sudo systemctl restart docker` e rode de novo |
| `docker compose ps` mostra `llamacpp` reiniciando | arquivo GGUF ausente/corrompido ou VRAM insuficiente | `docker compose logs llamacpp`; `bash scripts/download_model.sh`; reduza `LLAMACPP_CTX_TOTAL` |
| `/v1/health` fica em `starting` por mais de 10 min | modelo ainda carregando de disco lento, ou motor falhou | veja o log do motor |
| `offloaded 35/41 layers` no log | contexto grande demais para a VRAM | use o preset de 1 GPU ou diminua `LLAMACPP_CTX_TOTAL` |
| Geração lenta (< 10 tok/s por conversa) | camadas na CPU (acima) ou muitos slots ativos | idem; ou reduza `LLAMACPP_PARALLEL` |
| HTTPS não funciona / certificado não emitido | DNS não propagado, portas 80/443 bloqueadas no provedor, `ACME_EMAIL` vazio | `docker compose logs caddy`; confira `nslookup` e o firewall do provedor |
| `401` | chave errada ou header ausente | `Authorization: Bearer <WORKER_API_KEY>` |
| `403` | IP do servidor 1 fora de `ALLOWED_IPS` | ajuste o `.env` e `docker compose up -d` |
| Callbacks não chegam ao servidor 1 | servidor 1 inacessível a partir do VPS (firewall, HTTPS inválido) | do VPS: `curl -v https://servidor1/...`; veja `docker compose logs gateway` (mostra a tentativa e o erro) |
| Porta 80/443 já em uso | outro serviço web no VPS | pare-o ou mude as portas do Caddy no `docker-compose.yml` |

## 9. Adicionar outro VPS (escalar)

Repita as seções 1 a 5 no novo VPS, com `NODE_ID=node-2` e, se usar domínio, `node2.seudominio.com`.
Cadastre a nova URL e chave no servidor 1. Não há nada a sincronizar entre os nós.

## 10. Instalação manual (se o `install.sh` não puder ser usado)

```bash
# Docker
curl -fsSL https://get.docker.com | sh && systemctl enable --now docker
# NVIDIA Container Toolkit
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
  | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
  > /etc/apt/sources.list.d/nvidia-container-toolkit.list
apt-get update && apt-get install -y nvidia-container-toolkit
nvidia-ctk runtime configure --runtime=docker && systemctl restart docker
docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi -L
# Firewall
ufw allow 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable
# Configuração e subida
cd /opt/inference-node
cp .env.example .env
sed -i "s/^WORKER_API_KEY=.*/WORKER_API_KEY=$(openssl rand -hex 32)/" .env
bash scripts/download_model.sh
docker compose build gateway && docker compose up -d
```
