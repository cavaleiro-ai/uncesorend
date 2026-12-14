#!/usr/bin/env bash
# Baixa o modelo do motor configurado no .env:
#   - perfil llamacpp: o GGUF (GGUF_REPO/GGUF_FILE) para ./models, com retomada e conferência de tamanho
#   - perfil vllm: o repositório MODEL_ID para o volume hf_cache
# Uso: bash scripts/download_model.sh
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
set -a; [[ -f .env ]] && source .env; set +a

PROFILE="${COMPOSE_PROFILES:-llamacpp}"
if [[ "$PROFILE" == *llamacpp* ]]; then
  REPO="${GGUF_REPO:-bartowski/cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-GGUF}"
  FILE="${GGUF_FILE:-cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q6_K.gguf}"
  URL="https://huggingface.co/${REPO}/resolve/main/${FILE}"
  mkdir -p models
  DEST="models/${FILE}"
  AUTH=()
  [[ -n "${HF_TOKEN:-}" ]] && AUTH=(-H "Authorization: Bearer ${HF_TOKEN}")
  EXPECTED=$(curl -sIL "${AUTH[@]}" "$URL" | grep -i '^x-linked-size:' | tail -1 | tr -dc '0-9' || true)
  if [[ -f "$DEST" ]]; then
    ACTUAL=$(stat -c %s "$DEST")
    if [[ -z "$EXPECTED" || "$ACTUAL" == "$EXPECTED" ]]; then
      echo "[ok] ${DEST} já presente ($((ACTUAL / 1024 / 1024)) MiB)"
      exit 0
    fi
    echo "[aviso] ${DEST} tem tamanho ${ACTUAL}, esperado ${EXPECTED}; baixando de novo"
    rm -f "$DEST"
  fi
  echo "[download] ${REPO} :: ${FILE} (${EXPECTED:-?} bytes) -> ${DEST}"
  curl -L -C - --retry 10 --retry-delay 5 --progress-bar "${AUTH[@]}" -o "${DEST}.part" "$URL"
  ACTUAL=$(stat -c %s "${DEST}.part")
  if [[ -n "$EXPECTED" && "$ACTUAL" != "$EXPECTED" ]]; then
    echo "[erro] tamanho ${ACTUAL} diferente do esperado ${EXPECTED}; rode de novo para retomar" >&2
    exit 1
  fi
  mv "${DEST}.part" "$DEST"
  echo "[ok] salvo em ${DEST} ($((ACTUAL / 1024 / 1024)) MiB)"
else
  MODEL="${MODEL_ID:-dphn/Dolphin-Mistral-24B-Venice-Edition-FP8}"
  echo "[download] ${MODEL} para o volume hf_cache (vLLM) ..."
  docker compose run --rm --no-deps --entrypoint "" vllm \
    python3 -c "from huggingface_hub import snapshot_download; p=snapshot_download('${MODEL}'); print('ok:', p)"
fi
