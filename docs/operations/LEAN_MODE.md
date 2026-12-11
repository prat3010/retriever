# Lean (Lite) Mode

Lite mode is the supported single-process deployment for low-RAM hosts: one API
process, PostgreSQL + pgvector, and local Ollama embeddings. It does **not**
require Docker, Redis, Celery, RabbitMQ, Neo4j, or S3.

## Resource expectations

| Resource | Minimum | Notes |
|---|---|---|
| Physical RAM | 1 GB | Swap is not counted toward capability thresholds |
| CPU | 1 core | Inline ingestion is bounded; it rejects excess work instead of exhausting the process |
| Disk | ~2 GB | Python environment, models, and local document storage |
| PostgreSQL | 16 + pgvector | Managed (Supabase) or local |
| Ollama | `nomic-embed-text` | `ollama pull nomic-embed-text` |

## One-command verification

```sh
./scripts/smoke_lite_mode.sh
```

The script starts the API with `DEPLOYMENT_MODE=lite` against an intentionally
unreachable Redis, asserts readiness and `/health/capabilities`, provisions a
tenant, uploads a document, waits for `INDEXED`, searches it, and deletes it.
It needs `SMOKE_DATABASE_URL` (or a local `retriever_test` database) and Ollama.
Use a disposable database where possible. The script creates a `Smoke Lite`
tenant and deletes only the document, so remove the tenant afterwards if you
point it at a shared database.

## Manual quickstart

```sh
git clone https://github.com/prat3010/retriever.git
cd retriever

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Generate ADMIN_MASTER_KEY, SECRET_KEY, KEY_ENCRYPTION_KEY, STORAGE_HMAC_KEY,
# BACKUP_ENCRYPTION_KEY, the attestation seed, and POSTGRES_PASSWORD.
# Mode 0600, never overwritten.
python3 scripts/bootstrap_secrets.py --data-dir ./data

export DATA_DIR="$PWD/data"
export DEPLOYMENT_MODE=lite
set -a
source ./data/secrets.env
set +a
export DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/retriever"
export EMBEDDING_PROVIDER=ollama
export OLLAMA_BASE_URL=http://localhost:11434

(cd apps/api && alembic upgrade head)

export PYTHONPATH="$PWD/apps/api:$PWD/packages/processing-core/src${PYTHONPATH:+:$PYTHONPATH}"
(cd apps/api && uvicorn src.main:app --host 0.0.0.0 --port 8000)
```

Check the resolved capabilities:

```sh
curl -s http://127.0.0.1:8000/health/capabilities | python3 -m json.tool
curl -s http://127.0.0.1:8000/health/readiness
```

## What Lite mode does

- **Ingestion:** uploads are dispatched to a bounded in-process executor that
  runs the same `ingest_file_sync` engine as Celery workers. Saturation returns
  `503 ingestion_saturated`; failures mark the document `FAILED` with a reason.
- **Scheduling:** retention, chat cleanup, cache cleanup, and stalled-document
  reconciliation run in-process, guarded by a PostgreSQL advisory lock.
- **Rate limiting:** the in-process sliding window is authoritative and reports
  `X-RateLimit-Backend: memory`.
- **Caching:** tenant configuration and semantic cache use PostgreSQL; Redis is
  not consulted.
- **Graph:** PostgreSQL graph storage is used; Neo4j is reported unavailable.

## Known limits

- **Alert history is per-process.** `AlertService` keeps recent alerts in
  memory, so they reset on restart and are not shared across API replicas. A
  durable `alert_history` table is a follow-up if retained alert history becomes
  a requirement.
- **No horizontal scaling.** One API process owns the inline ingestion ceiling
  and the in-process scheduler.
- **Local storage is not durable.** Use S3/MinIO or host snapshots for
  production document storage.
- **Backups depend on host scheduling.** `scripts/backup-db.sh` is canonical
  (02:00 UTC) but only runs when cron/systemd installs it.

## Upgrading to Standard/Full

Set `DEPLOYMENT_MODE=standard` (Redis + one Celery worker) or `full`
(multiple workers + Celery beat) on a host with at least 4 GB physical RAM.
Redis supplies the broker, shared cache, and shared rate limits. The ingestion
engine, tenant isolation, and API contracts are identical across modes.
