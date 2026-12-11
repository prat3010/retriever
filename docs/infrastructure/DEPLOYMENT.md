# Retriever — Oracle Cloud Deployment Guide

Deployed on **Oracle Cloud** (free tier, `VM.Standard.E2.1.Micro`) + **Supabase** (free tier).  
Total monthly cost: **$0**.

---

## Architecture

```
localhost:8000
        │
    ┌───▼──────────────┐
    │   Nginx (SSL)    │   port 443 → proxy_pass → port 8000 (300s timeout)
    │   Let's Encrypt  │
    └───┬──────────────┘
        │
    ┌───▼──────────────┐       ┌────────────────────────┐
    │  API (systemd)   │ ──→   │  Ollama (systemd)      │
    │  uvicorn :8000   │       │  :11434 (bge-m3 /      │
    └───┬──────────┬───┘       │   snowflake / nomic)   │
        │          │           └────────────────────────┘
        │          │           ┌────────────────────────┐
        │          └─────────→ │  Redis (optional)      │
        │                      │  :6379 (caching/locks) │
        │                      └────────────────────────┘
    ┌───▼──────────────┐
    │  Supabase        │
    │  PostgreSQL      │
    │  + pgvector      │
    └──────────────────┘

8 GB Unified Memory Pool: 1 GB Physical RAM + 7 GB NVMe Swap (vm.swappiness=10)
```

---

## Deployment Modes

Set `DEPLOYMENT_MODE` in `.env` before first boot:

| Mode | What runs | Host requirement |
|---|---|---|
| `lite` | One API process, inline ingestion, in-process scheduler and rate limiter | 1 vCPU / 1 GB physical RAM |
| `standard` | API + one Celery worker; Redis provides broker, cache, and shared limits | 2 vCPU / 4 GB physical RAM |
| `full` | API + multiple workers + Celery beat | 4+ vCPU / 8+ GB physical RAM |
| `auto` | Chooses from cgroup-aware physical RAM and CPU cores | Any |

An explicit mode is authoritative; `REDIS_ENABLED`, `WORKERS_ENABLED`, and `BROKER_ENABLED` only override components in `auto`. **Redis, Celery, Neo4j, and S3 are optional.** Lite mode never requires Docker or a broker.

Check the resolved mode and reasons:

```sh
curl -s http://127.0.0.1:8000/health/capabilities | python3 -m json.tool
```

Run the Lite smoke test (starts the API against an unreachable Redis, provisions a tenant, uploads a document, checks search and readiness). It needs a reachable Postgres:

```sh
cd /opt/retriever
SMOKE_DATABASE_URL="postgresql+asyncpg://user:pass@host:5432/db" \
  ./scripts/smoke_lite_mode.sh
```

Use a disposable database where possible. The script creates a tenant named
`Smoke Lite`, uploads and deletes one document, and leaves the tenant behind.
If you run it against the production database, delete that tenant afterwards.

Secrets are generated once, written with mode `0600`, and never printed or overwritten:

```sh
python3 scripts/bootstrap_secrets.py --data-dir /opt/retriever/data
```

Production validation fails fast when `ADMIN_MASTER_KEY`, `SECRET_KEY`, `KEY_ENCRYPTION_KEY`, or other required secrets are missing. There are no hardcoded defaults.

---

## Prerequisites

| Account | Sign up at |
|---------|-----------|
| GitHub | github.com |
| Oracle Cloud | cloud.oracle.com |
| Supabase | supabase.com |

---

## Phase 2: Oracle Instance Setup

### 1. SSH In

```sh
ssh -i ~/.ssh/oracle_rsa ubuntu@<PUBLIC_IP>
```

### 2. Configure 7GB NVMe Swap (8GB Total Usable Memory)

```sh
# Allocate 7GB swapfile on high-speed NVMe boot volume
sudo fallocate -l 7G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# Tune kernel swappiness to preserve low-latency network buffers in physical RAM
sudo sysctl vm.swappiness=10
echo 'vm.swappiness=10' | sudo tee -a /etc/sysctl.conf
```

### 3. Install Dependencies

Lite mode needs neither Redis nor Celery. Install Redis only when you plan to
run `standard` or `full` mode.

```sh
sudo apt-get update && sudo apt-get install -y \
    python3 python3-pip python3-venv \
    nginx certbot python3-certbot-nginx \
    git curl

# Standard/Full only: Redis broker, shared cache, and shared rate limits
# sudo apt-get install -y redis-server
# sudo systemctl enable --now redis-server

# Ollama (default local embedder)
curl -fsSL https://ollama.com/install.sh | sh
ollama pull nomic-embed-text
```

### 4. Deploy the App

```sh
# Clone repo
cd /opt
sudo git clone https://github.com/prat3010/retriever.git
sudo chown -R ubuntu:ubuntu retriever
cd retriever

# Python setup
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.bashrc
uv pip compile apps/api/pyproject.toml -o requirements.txt
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Create .env (non-secret configuration only)
cat > .env << 'EOF'
ENVIRONMENT=production
DEPLOYMENT_MODE=lite
DATA_DIR=/opt/retriever/data
DATABASE_URL=postgresql+asyncpg://postgres.<YOUR_PROJECT_REF>:<YOUR_DB_PASSWORD>@aws-1-us-west-2.pooler.supabase.com:5432/postgres?prepared_statement_cache_size=0
EMBEDDING_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
# Required in production: Google OAuth client ID and your public site origin.
OIDC_AUDIENCE=<YOUR_GOOGLE_OAUTH_CLIENT_ID>
CORS_ORIGINS=https://your-domain.example
EOF

# Generate ADMIN_MASTER_KEY, SECRET_KEY, KEY_ENCRYPTION_KEY,
# STORAGE_HMAC_KEY, BACKUP_ENCRYPTION_KEY, the attestation seed, and
# POSTGRES_PASSWORD (used by the optional Docker Compose database).
# The file is chmod 0600 and is never overwritten on later runs.
python3 scripts/bootstrap_secrets.py --data-dir /opt/retriever/data
```

Optional cloud LLM keys (`OPENAI_API_KEY`, `OPENAI_BASE_URL`) live in `.env` only when cloud inference is explicitly selected. Embeddings remain local by default.

### 5. Create systemd Service for the API

```sh
sudo tee /etc/systemd/system/retriever-api.service << 'EOF'
[Unit]
Description=Retriever API
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/opt/retriever
ExecStart=/opt/retriever/.venv/bin/uvicorn src.main:app --host 127.0.0.1 --port 8000
EnvironmentFile=/opt/retriever/.env
EnvironmentFile=-/opt/retriever/data/secrets.env
Environment=PYTHONPATH=/opt/retriever/apps/api:/opt/retriever/packages/processing-core/src
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now retriever-api
```

### 6. Set Up Nginx + SSL

```sh
# Point DNS first: A record for localhost:8000 → <PUBLIC_IP>

# Nginx config
sudo tee /etc/nginx/sites-available/retriever << 'EOF'
server {
    listen 80;
    server_name localhost:8000;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
}
EOF

sudo ln -sf /etc/nginx/sites-available/retriever /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx

# SSL
sudo certbot --nginx -d localhost:8000 --non-interactive --agree-tos -m you@email.com
```

### 7. Verify

```sh
curl http://localhost:8000/health/liveness
curl http://localhost:8000/health/readiness
```

---

## Environment Variables

| Variable | Value |
|----------|-------|
| `ENVIRONMENT` | `production` for a real deployment; `development` only locally |
| `DATABASE_URL` | Supabase pooler connection string (same as before) |
| `EMBEDDING_PROVIDER` | `ollama` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` |
| `DEPLOYMENT_MODE` | `lite`, `standard`, `full`, or `auto` |
| `DATA_DIR` | Directory holding `secrets.env` and local artifacts |
| `ADMIN_MASTER_KEY` | Generated by `scripts/bootstrap_secrets.py` |
| `SECRET_KEY`, `KEY_ENCRYPTION_KEY`, `STORAGE_HMAC_KEY`, `BACKUP_ENCRYPTION_KEY`, `ATTESTATION_AUTHORITY_SEED` | Generated by `scripts/bootstrap_secrets.py` |
| `OIDC_AUDIENCE` | Google OAuth client ID; required when `ENVIRONMENT=production` |
| `OIDC_ISSUER_URL` | Optional override; defaults to the Supabase auth issuer |
| `CORS_ORIGINS` | Comma-separated browser origins allowed to call the API |
| `INTERNAL_API_KEY` | Shared secret for remote storage fallback |

---

## Updating

Production deploys are automated: pushing to `main` with changes under `apps/api/`, `packages/`, or `workers/` triggers `.github/workflows/deploy-api.yml`, which SSHes into the Oracle VM (deploy key in GitHub Secrets), pulls, and restarts `retriever-api`.

Before migrations, `scripts/deploy_release.sh` runs `scripts/reconcile_runtime_secrets.py`. It fills only missing or blank required secrets in `/opt/retriever/.env`, never overwrites existing values, and keeps the file at mode `0600`. This is how hosts bootstrapped before DP-007 receive keys such as `BACKUP_ENCRYPTION_KEY`.

Manual update (for emergency local fixes):

```sh
ssh -i ~/.ssh/oracle_rsa ubuntu@<PUBLIC_IP>
cd /opt/retriever
git pull
sudo systemctl restart retriever-api
```

### Continuous Warm-Up Timer

The VM runs its own warm-up probe every five minutes via systemd, independent of GitHub Actions (scheduled GitHub workflows are frequently delayed by hours). The deploy script installs `deploy/systemd/retriever-warmup.{service,timer}` and `/usr/local/bin/retriever-warmup.sh`.

One-time credential provisioning (kept root-only on the VM):

```sh
ssh -i ~/.ssh/oracle_rsa ubuntu@<PUBLIC_IP>
sudo install -m 600 -o ubuntu -g ubuntu /dev/null /etc/retriever-warmup.env
sudo tee /etc/retriever-warmup.env >/dev/null <<'EOF'
WARMUP_TENANT_ID=<tenant-uuid>
WARMUP_API_KEY=<read-only-tenant-key>
EOF
sudo chown ubuntu:ubuntu /etc/retriever-warmup.env
sudo chmod 600 /etc/retriever-warmup.env
sudo systemctl enable --now retriever-warmup.timer
```

Verify the timer and a manual run:

```sh
systemctl list-timers retriever-warmup.timer
sudo systemctl start retriever-warmup.service
sudo journalctl -u retriever-warmup.service -n 20 --no-pager
```

The service calls `http://127.0.0.1:8000/v1/tenants/<tenant>/warmup` and logs the JSON response, including `generation_latency_ms`. The GitHub Actions workflow remains an external canary for the public Vercel path, not the primary scheduler.

---

## Production Operations

### Nightly Database Backups

`/opt/retriever/scripts/backup-db.sh` runs via cron every night at **02:00 UTC** (see `scripts/setup_production_ops.sh`) and writes a manifest plus data into `/opt/retriever/backups/` (14-day retention).

Two modes, chosen automatically:

- **Atomic (preferred):** when `DATABASE_DIRECT_URL` is set, one `pg_dump --format=custom` process dumps the whole database from a single MVCC snapshot (`<timestamp>.dump`). This is the only mode that guarantees cross-table consistency.
- **Pooler fallback:** when only `DATABASE_URL` (Supabase transaction pooler) exists, every table is dumped as gzipped CSV with `\copy`. This is pooler-safe but each table is a separate transaction, so the files are **not** a single point-in-time snapshot. The manifest records `snapshot=non-atomic`.

`ENABLE_CLOUD_BACKUP` stays `false` by default: the experimental S3/R2 adapter is not the canonical backup path. The admin `/platform/backups/*` endpoints return `501` unless that flag is explicitly enabled.

Manual run + sanity check:

```sh
ssh -i ~/.ssh/oracle_rsa ubuntu@<PUBLIC_IP>
/opt/retriever/scripts/backup-db.sh
ls -la /opt/retriever/backups/ | tail -5
cat "$(ls -t /opt/retriever/backups/*.manifest.txt | head -1)"
```

### Restore Procedure

1. Create a fresh Supabase project (or use an existing one).
2. Point `DATABASE_URL` in `/opt/retriever/.env` at the new project, restart the API, and let Alembic rebuild the schema (`alembic upgrade head` runs at startup).
3. Restore data from the latest backup.

   Atomic dump:

   ```sh
   # on the Oracle VM, with .env updated
   cd /opt/retriever/backups
   pg_restore --no-owner --no-privileges --data-only --disable-triggers \
     -d "$DATABASE_DIRECT_URL" 2026-07-31-*.dump
   ```

   Pooler CSV fallback (load parents before children; the manifest lists counts and each file's SHA-256 — verify with `sha256sum -c` before restoring):

   ```sh
   cd /opt/retriever/backups
   for f in 2026-07-31-*.csv.gz; do
     table="${f#*-}"; table="${table%.csv.gz}"
     gzip -dc "$f" | psql "$DATABASE_URL" -c "\copy \"$table\" FROM STDIN WITH (FORMAT csv, HEADER)"
   done
   ```

4. Rebuild vector indexes if needed (`POST /v1/admin/tenants/{tenantId}/reindex` or the batch `scripts/process-pending.sh`).

The admin restore adapter (only enabled with `ENABLE_CLOUD_BACKUP=true`) reports rows actually inserted and rows skipped as duplicates; it no longer claims every row in the archive was restored.

### LLM Key Quota Alerting

`/opt/retriever/scripts/quota-alert.sh` runs daily at 08:00 UTC. It queries the provider's usage endpoint (OpenRouter `/auth/key` for the platform key) and pushes a warning when remaining credit drops below 20% (critical at 10%).

- Push channel: ntfy.sh topic from `NTFY_TOPIC` in `.env` (subscribe in the ntfy app, no account needed).
- Optional: `ALERT_WEBHOOK` in `.env` for a Slack/Discord incoming webhook.
- Free-tier / unlimited keys report as non-monitorable — the alert then recommends a prepaid key.

### Nginx Hardening (current state)

Applied on the live server:

- `limit_req_zone api:10m rate=20r/s` + `limit_req burst=40 nodelay` on `/` — per-IP rate limiting at the proxy layer.
- `Strict-Transport-Security` (max-age 31536000), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Content-Security-Policy: default-src 'none'`.
- fail2ban active with an `sshd` jail (maxretry 4, bantime 1h).
- Port 8000 is closed at the security-group level; all traffic goes through nginx on 443/80.

### Staging Environment

There is no separate staging server. The recommended process:

1. Run the repo locally (dev machine) with the same `.env` template — this is the fastest feedback loop.
2. Push to a feature branch; `ci.yml` runs lint + tests (987 tests) on every PR.
3. Merge to `main` → `deploy-api.yml` auto-deploys to Oracle and runs a post-deploy smoke test (liveness + readiness).

If a true isolated staging is ever needed, deploy a second Oracle free-tier VM following this guide and swap `CORS_ORIGINS`/`DATABASE_URL` to point at a separate Supabase project.

---

## Root Cause Addendum: Initial Chat Outage (2026-07)

**Symptom:** Chat was broken at initial production deploy; search worked, chat returned provider errors.

**Root cause:** Both LLM keys configured at the time had exhausted their quotas simultaneously — the Gemini key and the OpenAI key were both at 0 credit. The M19 Smart Model Failover correctly detected the failure and routed to the fallback provider, but there was no healthy provider left to fall back to, so every chat request failed after exhausting retries.

**Why it wasn't caught:** No quota monitoring existed, and free-tier keys do not fail loudly until hard-blocked.

**Lessons applied:**
1. Quota alerting now runs daily (`quota-alert.sh`) with ntfy/webhook push before the keys hit zero.
2. Prefer prepaid keys with a real usage limit so the alert has a threshold to measure.
3. Fallback only protects against transient outages (timeout, 5xx) — not against all providers being out of credit at once.

---

## Cleaning Up (if you ever stop using Render)

The old Render service can be deleted from the Render dashboard.  
Old Render-specific files in this repo (`deploy/start.py`) have already been removed.

---

## **Related Architecture & Cross-References**

- [Oracle Ampere Deployment Reference](ORACLE_DEPLOYMENT_REFERENCE.md)
- [Oracle Ampere VM Provisioning Guide](ORACLE_AMPERE_CLAIM_GUIDE.md)
- [System Status & Production Hardening](../operations/PROJECT_STATUS.md)