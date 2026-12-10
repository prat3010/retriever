"""Edge sync monotonic sequence and deletion tombstones (DP-012).

Revision ID: v1w2x3y4z5a6
Revises: u1v2w3x4y5z6
Create Date: 2026-12-09 08:00:00.000000

Replaces OFFSET-based edge pagination with `document_chunks.sync_seq` and adds
`document_chunk_tombstones` so deletions propagate to offline replicas.
Existing edge nodes must force one full resync: their old cursors were offsets,
not sequence numbers.
"""

from alembic import op

revision = "v1w2x3y4z5a6"
down_revision = "u1v2w3x4y5z6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SEQUENCE IF NOT EXISTS document_chunks_sync_seq")
    op.execute("ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS sync_seq BIGINT")

    # Backfill in creation order so existing chunks have a stable cursor.
    op.execute(
        """
        WITH ordered AS (
            SELECT chunk_id,
                   row_number() OVER (ORDER BY created_at, chunk_id) AS rn
            FROM document_chunks
        )
        UPDATE document_chunks AS c
        SET sync_seq = o.rn
        FROM ordered AS o
        WHERE c.chunk_id = o.chunk_id
        """
    )
    op.execute(
        """
        SELECT setval(
            'document_chunks_sync_seq',
            COALESCE((SELECT MAX(sync_seq) FROM document_chunks), 0) + 1,
            false
        )
        """
    )
    op.execute(
        "ALTER TABLE document_chunks "
        "ALTER COLUMN sync_seq SET DEFAULT nextval('document_chunks_sync_seq')"
    )
    op.execute("ALTER TABLE document_chunks ALTER COLUMN sync_seq SET NOT NULL")

    # Bump the cursor whenever a chunk row is updated (e.g. re-index in place).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION set_document_chunk_sync_seq()
        RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF NEW.sync_seq IS NULL THEN
                    NEW.sync_seq := nextval('document_chunks_sync_seq');
                END IF;
            ELSIF TG_OP = 'UPDATE' THEN
                NEW.sync_seq := nextval('document_chunks_sync_seq');
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_document_chunks_sync_seq ON document_chunks"
    )
    op.execute(
        """
        CREATE TRIGGER trg_document_chunks_sync_seq
        BEFORE INSERT OR UPDATE ON document_chunks
        FOR EACH ROW EXECUTE FUNCTION set_document_chunk_sync_seq()
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS document_chunk_tombstones (
            tombstone_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(tenant_id) ON DELETE CASCADE,
            chunk_id UUID NOT NULL,
            sync_seq BIGINT NOT NULL,
            deleted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_document_chunk_tombstones_tenant_sync_seq
        ON document_chunk_tombstones(tenant_id, sync_seq)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_document_chunks_tenant_sync_seq
        ON document_chunks(tenant_id, sync_seq)
        """
    )
    op.execute(
        "ALTER TABLE document_chunk_tombstones ENABLE ROW LEVEL SECURITY"
    )
    op.execute(
        "ALTER TABLE document_chunk_tombstones FORCE ROW LEVEL SECURITY"
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation_policy ON document_chunk_tombstones
        FOR ALL USING (
            tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
            OR current_setting('app.bypass_rls', true) = 'true'
        )
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy "
        "ON document_chunk_tombstones"
    )
    op.execute("DROP TABLE IF EXISTS document_chunk_tombstones")
    op.execute(
        "DROP TRIGGER IF EXISTS trg_document_chunks_sync_seq ON document_chunks"
    )
    op.execute("DROP FUNCTION IF EXISTS set_document_chunk_sync_seq()")
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_tenant_sync_seq")
    op.execute("ALTER TABLE document_chunks DROP COLUMN IF EXISTS sync_seq")
    op.execute("DROP SEQUENCE IF EXISTS document_chunks_sync_seq")
