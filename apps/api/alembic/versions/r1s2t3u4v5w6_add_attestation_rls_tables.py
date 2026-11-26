"""Add merkle_document_roots and grounding_certificates with FORCE RLS.

Revision ID: r1s2t3u4v5w6
Revises: q1r2s3t4u5v6
Create Date: 2026-11-25 11:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision: str = "r1s2t3u4v5w6"
down_revision: str | None = "q1r2s3t4u5v6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "merkle_document_roots",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            UUID(as_uuid=True),
            sa.ForeignKey("tenants.tenant_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_id", sa.String(255), nullable=False),
        sa.Column("root_hash", sa.String(128), nullable=False),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tree_depth", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "levels_json",
            JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "chunk_id_map",
            JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("computed_at", sa.Float(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "tenant_id", "document_id", name="uq_merkle_document_roots_tenant_doc"
        ),
    )
    op.create_index(
        "ix_merkle_document_roots_tenant_id",
        "merkle_document_roots",
        ["tenant_id"],
    )
    op.create_index(
        "ix_merkle_document_roots_document_id",
        "merkle_document_roots",
        ["document_id"],
    )

    op.create_table(
        "grounding_certificates",
        sa.Column("certificate_id", sa.String(64), primary_key=True),
        sa.Column(
            "tenant_id",
            UUID(as_uuid=True),
            sa.ForeignKey("tenants.tenant_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_id", sa.String(255), nullable=False),
        sa.Column("document_merkle_root", sa.String(128), nullable=False),
        sa.Column("query_hash", sa.String(128), nullable=False),
        sa.Column("response_hash", sa.String(128), nullable=False),
        sa.Column("similarity_bound", sa.Float(), nullable=False, server_default="0.7"),
        sa.Column(
            "chunk_commitments",
            JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("issued_at", sa.Float(), nullable=False),
        sa.Column("expires_at", sa.Float(), nullable=True),
        sa.Column("authority_public_key", sa.String(128), nullable=False),
        sa.Column("attestation_signature", sa.String(256), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_grounding_certificates_tenant_id",
        "grounding_certificates",
        ["tenant_id"],
    )
    op.create_index(
        "ix_grounding_certs_tenant_issued",
        "grounding_certificates",
        ["tenant_id", "issued_at"],
    )

    for table in ("merkle_document_roots", "grounding_certificates"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"DROP POLICY IF EXISTS tenant_isolation_policy ON {table};"
        )
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_policy ON {table}
            FOR ALL USING (
                tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
                OR current_setting('app.bypass_rls', true) = 'true'
            );
            """
        )


def downgrade() -> None:
    op.drop_table("grounding_certificates")
    op.drop_table("merkle_document_roots")
