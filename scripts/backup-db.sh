#!/usr/bin/env bash
# Nightly logical backup of tenant data.
#
# Preferred mode: when DATABASE_DIRECT_URL is set (Supabase direct/session
# connection, port 5432), the whole database is dumped with pg_dump in custom
# format. One pg_dump process = one consistent MVCC snapshot.
#
# Fallback mode (transaction pooler only): \copy per table. pg_dump needs
# session-scoped state that pgbouncer's transaction mode drops, so each table
# is dumped with its own implicit transaction. That fallback is pooler-safe but
# NOT a single point-in-time snapshot across tables; the manifest records this.
#
# Schema is not dumped — it is rebuilt from Alembic migrations (see restore
# procedure in docs/infrastructure/DEPLOYMENT.md).
#
# Usage: backup-db.sh [/path/to/.env]   (default /opt/retriever/.env)
set -euo pipefail

ENV_FILE="${1:-/opt/retriever/.env}"
OUTDIR="$(dirname "$ENV_FILE")/backups"
LOGDIR="$(dirname "$ENV_FILE")/logs"
KEEP_DAYS=14

[ -f "$ENV_FILE" ] || { echo "env file not found: $ENV_FILE"; exit 1; }
mkdir -p "$OUTDIR" "$LOGDIR"

url_password() {
    python3 -c "
import sys, urllib.parse
u = urllib.parse.urlsplit(sys.argv[1].replace('postgresql+asyncpg://', 'postgresql://'))
print(urllib.parse.unquote(u.password or ''))
" "$1"
}

url_psql() {
    python3 -c "
import sys, urllib.parse
u = urllib.parse.urlsplit(sys.argv[1].replace('postgresql+asyncpg://', 'postgresql://'))
print(f'postgresql://{u.username}@{u.hostname}:{u.port}{u.path}?sslmode=require')
" "$1"
}

file_sha256() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | cut -d' ' -f1
    else
        shasum -a 256 "$1" | cut -d' ' -f1
    fi
}

STARTED_AT="$(date -u +%FT%TZ)"
DATE="$(date +%F-%H%M)"
MANIFEST="$OUTDIR/${DATE}.manifest.txt"
{
    echo "format=retriever-backup-manifest-v1"
    echo "started_at=$STARTED_AT"
    echo "env_file=$ENV_FILE"
} > "$MANIFEST"

DIRECT_URL="$(grep '^DATABASE_DIRECT_URL=' "$ENV_FILE" | cut -d= -f2- || true)"
URL="$(grep '^DATABASE_URL=' "$ENV_FILE" | cut -d= -f2-)"
[ -n "$URL" ] || { echo "DATABASE_URL missing from $ENV_FILE"; exit 1; }

if [ -n "$DIRECT_URL" ] && command -v pg_dump >/dev/null 2>&1; then
    MODE="pg_dump-atomic"
    DUMP_FILE="$OUTDIR/${DATE}.dump"
    export PGPASSWORD="$(url_password "$DIRECT_URL")"
    pg_dump "$(url_psql "$DIRECT_URL")" \
        --format=custom --no-owner --no-privileges \
        --file="$DUMP_FILE" 2>>"$LOGDIR/backup.log"
    pg_restore --list "$DUMP_FILE" > "$OUTDIR/${DATE}.dump.toc"
    {
        echo "mode=$MODE"
        echo "snapshot=consistent (single pg_dump process)"
        echo "file=$(basename "$DUMP_FILE")"
        echo "bytes=$(wc -c < "$DUMP_FILE" | tr -d ' ')"
        echo "sha256=$(file_sha256 "$DUMP_FILE")"
    } >> "$MANIFEST"
else
    # Pooler-safe fallback. Per-table transactions, so not a single snapshot.
    MODE="csv-per-table"
    export PGPASSWORD="$(url_password "$URL")"
    PSQL_URL="$(url_psql "$URL")"

    TABLES="$(psql "$PSQL_URL" -t -A -c "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename NOT LIKE 'pg%' ORDER BY 1;")"
    [ -n "$TABLES" ] || { echo "no tables found — aborting"; exit 1; }

    {
        echo "mode=$MODE"
        echo "snapshot=non-atomic (one transaction per table via pooler)"
    } >> "$MANIFEST"

    while IFS= read -r t; do
        [ -n "$t" ] || continue
        FILE="$OUTDIR/${DATE}-${t}.csv.gz"
        psql "$PSQL_URL" -c "\\copy (SELECT * FROM \"$t\") TO STDOUT WITH (FORMAT csv, HEADER)" 2>>"$LOGDIR/backup.log" \
            | gzip > "$FILE"
        ROWS="$(gzip -dc "$FILE" | wc -l)"
        printf '%s\t%s rows\tsha256=%s\n' "$t" "$((ROWS - 1))" "$(file_sha256 "$FILE")" >> "$MANIFEST"
    done <<< "$TABLES"
fi

echo "finished_at=$(date -u +%FT%TZ)" >> "$MANIFEST"

find "$OUTDIR" \( -name "*.csv.gz" -o -name "*.dump" -o -name "*.dump.toc" \) -mtime +"$KEEP_DAYS" -delete
find "$OUTDIR" -name "*.manifest.txt" -mtime +"$KEEP_DAYS" -delete

echo "$(date -u +%FT%TZ) backup complete (${MODE}): ${MANIFEST##*/}" >> "$LOGDIR/backup.log"
cat "$MANIFEST"
