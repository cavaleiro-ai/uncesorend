#!/usr/bin/env bash
# Teste de ponta a ponta do nó: saúde, job síncrono por polling e passthrough streaming.
# Uso: bash scripts/smoke_test.sh [URL_DO_NO] [API_KEY]
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."

URL="${1:-http://127.0.0.1}"
KEY="${2:-$(grep -E '^WORKER_API_KEY=' .env 2>/dev/null | cut -d= -f2- || true)}"
[[ -n "$KEY" ]] || { echo "informe a API key: bash scripts/smoke_test.sh URL KEY" >&2; exit 1; }
AUTH=(-H "Authorization: Bearer ${KEY}" -H "Content-Type: application/json")

echo "== /v1/health"
curl -fsS "${AUTH[@]}" "${URL}/v1/health" | python3 -m json.tool

JOB="smoke-$(date +%s)"
echo "== POST /v1/jobs (${JOB})"
curl -fsS "${AUTH[@]}" -X POST "${URL}/v1/jobs" -d "{
  \"job_id\": \"${JOB}\", \"user_id\": \"smoke\",
  \"messages\": [{\"role\": \"user\", \"content\": \"Responda em uma frase: o que é um modelo de linguagem?\"}],
  \"params\": {\"max_tokens\": 80}
}" | python3 -m json.tool

echo "== aguardando resultado"
for _ in $(seq 1 120); do
  RESP=$(curl -fsS "${AUTH[@]}" "${URL}/v1/jobs/${JOB}")
  STATUS=$(echo "$RESP" | python3 -c 'import sys,json; print(json.load(sys.stdin)["status"])')
  [[ "$STATUS" == "queued" || "$STATUS" == "running" ]] || break
  sleep 1
done
echo "$RESP" | python3 -c 'import sys,json; d=json.load(sys.stdin); print("status:", d["status"]); r=d.get("result") or {}; print("resposta:", r.get("content")); print("usage:", r.get("usage")); print("timings:", r.get("timings")); e=d.get("error"); print("erro:", e) if e else None'

echo "== POST /v1/chat/completions (stream)"
curl -sS -N "${AUTH[@]}" -X POST "${URL}/v1/chat/completions" -d '{
  "messages": [{"role": "user", "content": "Conte até cinco."}], "stream": true, "max_tokens": 40
}' | head -c 1200
echo
echo "== OK"
