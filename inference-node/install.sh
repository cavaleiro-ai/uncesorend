#!/usr/bin/env bash
# Instalação do nó de inferência em Ubuntu 22.04/24.04 com GPUs NVIDIA.
# Idempotente: pode rodar de novo com segurança. Uso: sudo bash install.sh
set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")"
if [[ $EUID -ne 0 ]]; then
  echo "Execute como root: sudo bash install.sh" >&2
  exit 1
fi

log() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }

# ---------- 1. pacotes básicos ----------
log "Pacotes básicos"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq curl ca-certificates gnupg lsb-release ufw jq python3 openssl >/dev/null

# ---------- 2. driver NVIDIA ----------
if ! command -v nvidia-smi >/dev/null 2>&1; then
  log "Driver NVIDIA não encontrado: instalando (ubuntu-drivers)"
  apt-get install -y -qq ubuntu-drivers-common >/dev/null
  ubuntu-drivers install --gpgpu || ubuntu-drivers install
  echo
  echo ">>> Driver instalado. REINICIE a máquina (sudo reboot) e rode este script de novo. <<<"
  exit 0
fi
log "Driver NVIDIA OK"
nvidia-smi --query-gpu=index,name,memory.total,driver_version --format=csv,noheader

# ---------- 3. Docker ----------
if ! command -v docker >/dev/null 2>&1; then
  log "Instalando Docker"
  curl -fsSL https://get.docker.com | sh
  systemctl enable --now docker
else
  log "Docker OK ($(docker --version))"
fi

# ---------- 4. NVIDIA Container Toolkit ----------
if ! docker info 2>/dev/null | grep -qi nvidia; then
  log "Instalando NVIDIA Container Toolkit"
  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
  curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
    | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
    > /etc/apt/sources.list.d/nvidia-container-toolkit.list
  apt-get update -qq
  apt-get install -y -qq nvidia-container-toolkit >/dev/null
  nvidia-ctk runtime configure --runtime=docker
  systemctl restart docker
else
  log "NVIDIA Container Toolkit OK"
fi
log "Teste de GPU dentro de um container"
docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi -L

# ---------- 5. firewall ----------
log "Firewall (ufw): 22, 80, 443"
ufw allow 22/tcp >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null
ufw status | head -8

# ---------- 6. .env ----------
if [[ ! -f .env ]]; then
  log "Criando .env a partir de .env.example (chave de API gerada automaticamente)"
  cp .env.example .env
  KEY=$(openssl rand -hex 32)
  sed -i "s/^WORKER_API_KEY=.*/WORKER_API_KEY=${KEY}/" .env
  sed -i "s/^NODE_ID=.*/NODE_ID=$(hostname)/" .env
  echo "WORKER_API_KEY gerada: ${KEY}"
  echo "Edite .env se quiser definir NODE_DOMAIN/ACME_EMAIL (TLS), ALLOWED_IPS ou outro modelo."
else
  log ".env já existe (mantido)"
fi

# ---------- 7. modelo e serviços ----------
log "Baixando o modelo (GGUF Q6_K ~19 GB ou FP8 ~24 GB, conforme COMPOSE_PROFILES no .env)"
docker compose pull --quiet
bash scripts/download_model.sh
log "Construindo o gateway e subindo os serviços"
docker compose build --quiet gateway
docker compose up -d

# ---------- 8. espera ficar pronto ----------
KEY=$(grep -E '^WORKER_API_KEY=' .env | cut -d= -f2-)
log "Aguardando o gateway"
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8080/healthz >/dev/null 2>&1 || docker compose exec -T gateway curl -fsS http://127.0.0.1:8080/healthz >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
log "Aguardando o motor carregar o modelo (1 a 5 min; vLLM na primeira vez pode levar mais)"
for i in $(seq 1 240); do
  STATUS=$(curl -s -H "Authorization: Bearer ${KEY}" http://127.0.0.1/v1/health 2>/dev/null | jq -r '.status // empty' || true)
  if [[ "$STATUS" == "ok" ]]; then
    echo; echo "Nó pronto."
    break
  fi
  printf '.'
  sleep 10
done
echo
curl -s -H "Authorization: Bearer ${KEY}" http://127.0.0.1/v1/health | jq . || docker compose logs --tail=50

cat <<EOF

=========================================================================
 Nó instalado. Dados para cadastrar no servidor 1:
   URL do nó : http(s)://<IP ou NODE_DOMAIN deste VPS>
   API key   : ${KEY}
 Comandos úteis:
   docker compose logs -f llamacpp    # log do motor (ou: vllm)
   docker compose logs -f gateway     # log dos jobs
   docker compose restart gateway
   bash scripts/smoke_test.sh         # teste de ponta a ponta
=========================================================================
EOF
