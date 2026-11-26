"""Add PostgreSQL RLS tables for Guardrails and Identity Federation (R3.4).

Revision ID: t1u2v3w4x5y6
Revises: s1t2u3v4w5x6
Create Date: 2026-11-25 17:16:15.000000
"""

from alembic import op

revision = "t1u2v3w4x5y6"
down_revision = "s1t2u3v4w5x6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS tenant_guardrail_policies (
            tenant_id UUID PRIMARY KEY REFERENCES tenants(tenant_id) ON DELETE CASCADE,
            config_json JSONB NOT NULL DEFAULT '{}'::jsonb,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS guardrail_violations (
            violation_id VARCHAR(64) PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(tenant_id) ON DELETE CASCADE,
            payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_guardrail_violations_tenant_id
            ON guardrail_violations(tenant_id);
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS tenant_saml_configs (
            tenant_id UUID PRIMARY KEY REFERENCES tenants(tenant_id) ON DELETE CASCADE,
            config_json JSONB NOT NULL DEFAULT '{}'::jsonb,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS tenant_scim_tokens (
            tenant_id UUID PRIMARY KEY REFERENCES tenants(tenant_id) ON DELETE CASCADE,
            token_hash VARCHAR(64) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_tenant_scim_tokens_hash
            ON tenant_scim_tokens(token_hash);
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS scim_users (
            tenant_id UUID NOT NULL REFERENCES tenants(tenant_id) ON DELETE CASCADE,
            id VARCHAR(128) NOT NULL,
            user_name VARCHAR(255) NOT NULL DEFAULT '',
            data_json JSONB NOT NULL DEFAULT '{}'::jsonb,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (tenant_id, id)
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS scim_groups (
            tenant_id UUID NOT NULL REFERENCES tenants(tenant_id) ON DELETE CASCADE,
            id VARCHAR(128) NOT NULL,
            display_name VARCHAR(255) NOT NULL DEFAULT '',
            data_json JSONB NOT NULL DEFAULT '{}'::jsonb,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (tenant_id, id)
        );
        """
    )

    rls_tables = [
        "tenant_guardrail_policies",
        "guardrail_violations",
        "tenant_saml_configs",
        "tenant_scim_tokens",
        "scim_users",
        "scim_groups",
    ]
    for tbl in rls_tables:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {tbl};")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_policy ON {tbl}
            FOR ALL
            USING (
                tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
                OR current_setting('app.bypass_rls', true) = 'true'
            )
            WITH CHECK (
                tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
                OR current_setting('app.bypass_rls', true) = 'true'
            );
            """
        )


def downgrade() -> None:
    for tbl in [
        "scim_groups",
        "scim_users",
        "tenant_scim_tokens",
        "tenant_saml_configs",
        "guardrail_violations",
        "tenant_guardrail_policies",
    ]:
        op.execute(f"DROP TABLE IF EXISTS {tbl};")
