"""Ingestion failure reasons and cache fingerprinting (DP-002 / DP-006).

Revision ID: u1v2w3x4y5z6
Revises: t1u2v3w4x5y6
Create Date: 2026-12-09 06:00:00.000000

Adds `documents.failure_reason` so a failed ingestion is observable instead of
silently stuck, and `semantic_cache.fingerprint` so cached results are scoped
to the full search fingerprint (tenant, query, filters, user, role, groups).

Existing cache rows are deleted: they were keyed only by tenant and cannot be
attributed to a safe fingerprint.
"""

from alembic import op

revision = "u1v2w3x4y5z6"
down_revision = "t1u2v3w4x5y6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE documents ADD COLUMN IF NOT EXISTS failure_reason TEXT"
    )
    op.execute(
        "ALTER TABLE semantic_cache "
        "ADD COLUMN IF NOT EXISTS fingerprint VARCHAR(64) NOT NULL DEFAULT ''"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_semantic_cache_tenant_fingerprint "
        "ON semantic_cache(tenant_id, fingerprint)"
    )
    # Legacy entries have no fingerprint and would be unpurgeable by document.
    op.execute("DELETE FROM semantic_cache WHERE fingerprint = ''")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_semantic_cache_tenant_fingerprint")
    op.execute("ALTER TABLE semantic_cache DROP COLUMN IF EXISTS fingerprint")
    op.execute("ALTER TABLE documents DROP COLUMN IF EXISTS failure_reason")
