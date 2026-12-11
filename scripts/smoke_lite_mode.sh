#!/usr/bin/env bash
# Smoke-test the Lite deployment tier end to end.
#
# Starts the API with DEPLOYMENT_MODE=lite against an unreachable Redis,
# asserts readiness/capabilities, then provisions a tenant, uploads a document,
# waits for INDEXED, searches for its content, and deletes it.
#
# Requires: a reachable Postgres (SMOKE_DATABASE_URL) and Ollama with
# nomic-embed-text pulled (OLLAMA_BASE_URL).

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# The production systemd unit supplies this PYTHONPATH; a bare shell on the
# host does not, and uvloop would fail to import processing_core.
export PYTHONPATH="$ROOT/apps/api:$ROOT/packages/processing-core/src${PYTHONPATH:+:$PYTHONPATH}"

PORT="${SMOKE_PORT:-8099}"
BASE="http://127.0.0.1:$PORT"
LOG_FILE="$(mktemp)"
SERVER_PID=""

cleanup() {
    if [ -n "$SERVER_PID" ]; then
        kill "$SERVER_PID" 2>/dev/null || true
        wait "$SERVER_PID" 2>/dev/null || true
    fi
    rm -f "$LOG_FILE"
}
trap cleanup EXIT

random_secret() {
    python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
}

export DEPLOYMENT_MODE=lite
export REDIS_ENABLED=false
export BROKER_ENABLED=false
export WORKERS_ENABLED=false
export ENVIRONMENT=production
export ADMIN_MASTER_KEY="${ADMIN_MASTER_KEY:-$(random_secret)}"
export SECRET_KEY="${SECRET_KEY:-$(random_secret)}"
export KEY_ENCRYPTION_KEY="${KEY_ENCRYPTION_KEY:-$(python3 -c 'import base64,os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')}"
export STORAGE_HMAC_KEY="${STORAGE_HMAC_KEY:-$(random_secret)}"
export BACKUP_ENCRYPTION_KEY="${BACKUP_ENCRYPTION_KEY:-$(random_secret)}"
export ATTESTATION_AUTHORITY_SEED="${ATTESTATION_AUTHORITY_SEED:-$(random_secret)}"
export OIDC_AUDIENCE="${OIDC_AUDIENCE:-smoke-lite-client}"
export DATABASE_URL="${SMOKE_DATABASE_URL:-postgresql+asyncpg://postgres:postgres@localhost:5432/retriever_test}"
export REDIS_URL="${SMOKE_REDIS_URL:-redis://127.0.0.1:6399/0}"
export EMBEDDING_PROVIDER="${EMBEDDING_PROVIDER:-ollama}"
export OLLAMA_BASE_URL="${OLLAMA_BASE_URL:-http://localhost:11434}"
export STORAGE_PROVIDER="${STORAGE_PROVIDER:-local}"
export RATE_LIMIT_ENABLED=false
export CORS_ORIGINS="http://localhost:3000"

echo "▶️ Starting API in lite mode on port $PORT (Redis intentionally unreachable)..."
(
    cd apps/api
    exec python3 -m uvicorn src.main:app --host 127.0.0.1 --port "$PORT"
) >"$LOG_FILE" 2>&1 &
SERVER_PID=$!

for _ in $(seq 1 60); do
    if ! kill -0 "$SERVER_PID" 2>/dev/null; then
        echo "❌ API exited during startup. Log:"
        cat "$LOG_FILE"
        exit 1
    fi
    CODE="$(curl -s -o /dev/null -w '%{http_code}' "$BASE/health/liveness" || true)"
    [ "$CODE" = "200" ] && break
    sleep 1
done

if [ "${CODE:-000}" != "200" ]; then
    echo "❌ API did not become live. Log:"
    cat "$LOG_FILE"
    exit 1
fi

echo "▶️ Checking readiness ignores the disabled Redis..."
curl -fsS "$BASE/health/readiness" >/dev/null

echo "▶️ Checking capabilities contract..."
curl -fsS "$BASE/health/capabilities" | python3 -c '
import json, sys
payload = json.load(sys.stdin)
assert payload["mode"] == "lite", payload
assert payload["components"]["redis"] == "disabled", payload
assert payload["components"]["workers"] == "disabled", payload
assert payload["reasons"], payload
'

echo "▶️ Provisioning a smoke tenant..."
TENANT_ID="$(curl -fsS -X POST "$BASE/v1/tenants" \
    -H "X-Admin-Master-Key: $ADMIN_MASTER_KEY" \
    -H 'Content-Type: application/json' \
    -d '{"name":"Smoke Lite"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["tenantId"])')"

echo "▶️ Issuing a tenant API key..."
API_KEY="$(curl -fsS -X POST "$BASE/v1/admin/tenants/$TENANT_ID/api-keys" \
    -H "X-Admin-Master-Key: $ADMIN_MASTER_KEY" \
    -H 'Content-Type: application/json' \
    -d '{"name":"smoke"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["apiKey"])')"

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"; cleanup' EXIT
printf 'Retriever lite mode smoke document. Sovereign SQLite edge retrieval works offline.\n' >"$WORK_DIR/smoke.txt"

echo "▶️ Uploading a document..."
DOC_ID="$(curl -fsS -X POST "$BASE/v1/admin/tenants/$TENANT_ID/documents" \
    -H "X-Admin-Master-Key: $ADMIN_MASTER_KEY" \
    -F "file=@$WORK_DIR/smoke.txt;type=text/plain" | python3 -c 'import json,sys; print(json.load(sys.stdin)["documentId"])')"

echo "▶️ Waiting for inline ingestion to reach INDEXED..."
STATUS=""
for _ in $(seq 1 60); do
    STATUS="$(curl -fsS "$BASE/v1/admin/tenants/$TENANT_ID/documents" \
        -H "X-Admin-Master-Key: $ADMIN_MASTER_KEY" | python3 -c "
import json, sys
doc_id = '$DOC_ID'
docs = json.load(sys.stdin)
match = [d for d in docs if d['documentId'] == doc_id]
print(match[0]['status'] if match else 'MISSING')
")"
    [ "$STATUS" = "INDEXED" ] && break
    [ "$STATUS" = "FAILED" ] && break
    sleep 1
done

if [ "$STATUS" != "INDEXED" ]; then
    echo "❌ Document did not index (status=$STATUS). Log tail:"
    tail -n 80 "$LOG_FILE"
    exit 1
fi

echo "▶️ Searching for the ingested content..."
curl -fsS -X POST "$BASE/v1/tenants/$TENANT_ID/search" \
    -H "Authorization: Bearer $API_KEY" \
    -H 'Content-Type: application/json' \
    -d '{"query":"sovereign SQLite offline retrieval","limit":5}' \
    | python3 -c '
import json, sys
payload = json.load(sys.stdin)
assert payload["results"], payload
assert any("lite mode" in r["content"].lower() for r in payload["results"]), payload
'

echo "▶️ Deleting the document..."
curl -fsS -X DELETE "$BASE/v1/admin/tenants/$TENANT_ID/documents/$DOC_ID" \
    -H "X-Admin-Master-Key: $ADMIN_MASTER_KEY" >/dev/null

echo "✅ Lite mode smoke test passed."
