#!/usr/bin/env bash
set -e

echo "=========================================================="
echo "🚀 Initializing Retriever Enterprise Cognitive Engine..."
echo "=========================================================="

# Load persisted self-host secrets for any value not already in the
# environment. Values are never printed.
DATA_DIR="${DATA_DIR:-/data}"
SECRETS_FILE="$DATA_DIR/secrets.env"
if [ ! -f "$SECRETS_FILE" ] && [ -f /app/scripts/bootstrap_secrets.py ]; then
    # First boot on a bare host: generate once and persist with mode 0600.
    # Compose deployments pass secrets explicitly, so this only runs when the
    # operator did not provision them.
    python3 /app/scripts/bootstrap_secrets.py --data-dir "$DATA_DIR" >/dev/null
fi
if [ -f "$SECRETS_FILE" ]; then
    while IFS='=' read -r key value; do
        case "$key" in
            ''|\#*) continue ;;
        esac
        if [ -z "${!key:-}" ]; then
            export "$key=$value"
        fi
    done < "$SECRETS_FILE"
fi

if [ -z "${ADMIN_MASTER_KEY:-}" ] || [ -z "${SECRET_KEY:-}" ]; then
    echo "ERROR: ADMIN_MASTER_KEY and SECRET_KEY must be set."
    echo "Run: python scripts/bootstrap_secrets.py --data-dir $DATA_DIR"
    exit 1
fi

# Wait for database connection
if [ -n "$DATABASE_URL" ]; then
    echo "Waiting for database to become available..."
    for i in $(seq 1 30); do
        python3 -c "
import asyncio, os
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
async def check():
    url = os.environ.get('DATABASE_URL')
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        await conn.execute(text('SELECT 1'))
    await engine.dispose()
try:
    asyncio.run(check())
    exit(0)
except Exception:
    exit(1)
" 2>/dev/null && break
        echo "Database unavailable, waiting 2s ($i/30)..."
        sleep 2
    done
fi

# If a custom command is provided (e.g. Celery worker), execute it after DB readiness
if [ $# -gt 0 ]; then
    echo "Executing custom command: $@"
    cd /app
    exec "$@"
fi

echo "Running database schema migrations..."
cd /app/apps/api
alembic upgrade head || {
    echo "Warning: Alembic migration encountered an issue, proceeding with fallback..."
}

echo "Seeding demo tenant and master demo key..."
python3 /app/scripts/seed_demo_tenant.py || {
    echo "Warning: Demo seeding warning, proceeding to start service..."
}

echo "Starting Uvicorn HTTP server on :8000..."
exec uvicorn src.main:app --host 0.0.0.0 --port 8000 --log-level info
