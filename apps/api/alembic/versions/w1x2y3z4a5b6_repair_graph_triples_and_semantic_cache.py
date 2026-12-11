"""Repair graph_triples and semantic_cache schema drift.

Revision ID: w1x2y3z4a5b6
Revises: v1w2x3y4z5a6
Create Date: 2026-12-11 00:00:00.000000

`graph_triples` existed only in the ORM metadata and was never created by a
migration, so GraphRAG insertion and lookup failed on every migrated database.
`semantic_cache.embedding` was created as a float array but every read/write
casts it to a pgvector `vector`, so semantic caching failed on every lookup and
insert. Both are repaired here.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "w1x2y3z4a5b6"
down_revision: str | None = "v1w2x3y4z5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS graph_triples (
            triple_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(tenant_id) ON DELETE CASCADE,
            subject varchar(255) NOT NULL,
            predicate varchar(255) NOT NULL,
            object varchar(255) NOT NULL,
            chunk_id uuid REFERENCES document_chunks(chunk_id) ON DELETE CASCADE,
            confidence double precision NOT NULL DEFAULT 1.0,
            meta_data jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_at timestamptz NOT NULL DEFAULT now()
        );
    """)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_graph_triples_tenant_id "
        "ON graph_triples (tenant_id);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_graph_triples_subject "
        "ON graph_triples (subject);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_graph_triples_predicate "
        "ON graph_triples (predicate);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_graph_triples_object "
        "ON graph_triples (object);"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_graph_triples_chunk_id "
        "ON graph_triples (chunk_id);"
    )
    op.execute("ALTER TABLE graph_triples ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE graph_triples FORCE ROW LEVEL SECURITY;")
    op.execute(
        "DROP POLICY IF EXISTS tenant_isolation_policy ON graph_triples;"
    )
    op.execute("""
        CREATE POLICY tenant_isolation_policy ON graph_triples
        FOR ALL USING (
            tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
            OR current_setting('app.bypass_rls', true) = 'true'
        );
    """)

    # Cache rows are disposable; drop them before changing the column so a
    # historical embedding of a different dimension cannot block the cast.
    op.execute("""
        DO $$
        DECLARE embedding_type text;
        BEGIN
            SELECT data_type INTO embedding_type
            FROM information_schema.columns
            WHERE table_name = 'semantic_cache'
              AND column_name = 'embedding';

            IF embedding_type = 'ARRAY' THEN
                TRUNCATE TABLE semantic_cache;
                ALTER TABLE semantic_cache
                    ALTER COLUMN embedding TYPE vector(768)
                    USING embedding::vector(768);
            END IF;
        END $$;
    """)

    # Self-query is opt-in. Existing global configs were seeded while it was
    # enabled by default, and the LLM would invent metadata fields (for
    # example "database_type" from "SQLite") that hid every valid result.
    op.execute("""
        UPDATE configurations
        SET value = jsonb_set(
            value, '{feature_flags,enable_self_query}', 'false'::jsonb, true
        )
        WHERE tenant_id IS NULL
          AND key = 'config_payload'
          AND value -> 'feature_flags' ->> 'enable_self_query' = 'true';
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE semantic_cache
            ALTER COLUMN embedding TYPE double precision[]
            USING embedding::real[]::double precision[];
    """)
    op.execute("DROP TABLE IF EXISTS graph_triples;")
