"""DP-012: tombstone inserts must generate one unique id per deleted chunk."""

import uuid

from sqlalchemy.dialects import postgresql

from src.adapters.database.edge_tombstones import record_chunk_tombstones


class _Result:
    rowcount = 2


class _CapturingSession:
    def __init__(self) -> None:
        self.statement = None

    async def execute(self, statement):
        self.statement = statement
        return _Result()


async def test_tombstone_insert_generates_per_row_ids():
    session = _CapturingSession()

    count = await record_chunk_tombstones(
        session,
        tenant_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
    )

    assert count == 2
    compiled = session.statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert "gen_random_uuid()" in sql
    assert "now()" in sql
    # A bound value here means SQLAlchemy evaluated the column default once
    # for the whole INSERT ... SELECT, producing duplicate primary keys.
    assert "tombstone_id" not in compiled.params
    assert "deleted_at" not in compiled.params
