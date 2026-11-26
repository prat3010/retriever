"""Drop purged Phase R2 tables (voice, got, durable workflows, dspy compiled prompts).

Revision ID: s1t2u3v4w5x6
Revises: r1s2t3u4v5w6
Create Date: 2026-11-25 17:10:30.000000
"""

from alembic import op

revision = "s1t2u3v4w5x6"
down_revision = "r1s2t3u4v5w6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Strict child-before-parent FK drop order
    op.execute("DROP TABLE IF EXISTS voice_turns;")
    op.execute("DROP TABLE IF EXISTS voice_sessions;")
    op.execute("DROP TABLE IF EXISTS got_thoughts;")
    op.execute("DROP TABLE IF EXISTS got_graphs;")
    op.execute("DROP TABLE IF EXISTS workflow_step_checkpoints;")
    op.execute("DROP TABLE IF EXISTS workflow_executions;")
    op.execute("DROP TABLE IF EXISTS compiled_prompt_programs;")


def downgrade() -> None:
    raise NotImplementedError(
        "Forward-only drop migration for purged Phase R2 subsystems."
    )
