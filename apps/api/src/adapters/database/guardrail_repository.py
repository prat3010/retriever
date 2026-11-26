"""PostgreSQL RLS repository for Programmable Rule Guardrails (R3.4)."""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.adapters.database.connection import tenant_session
from src.adapters.database.models import GuardrailViolationDb, TenantGuardrailPolicyDb
from src.domain.abstractions.guardrails import (
    GuardrailRepositoryPort,
    GuardrailViolation,
    TenantGuardrailsConfig,
)

logger = logging.getLogger("api")


class SqlGuardrailRepository(GuardrailRepositoryPort):
    """Persists tenant guardrail configs and violations in Postgres RLS tables."""

    def __init__(self, enable_db: bool = True) -> None:
        self.enable_db = enable_db

    async def get_config(self, tenant_id: str) -> TenantGuardrailsConfig | None:
        if not self.enable_db:
            return None
        try:
            tenant_uuid = uuid.UUID(tenant_id)
            async with tenant_session(tenant_id=str(tenant_uuid)) as session:
                stmt = select(TenantGuardrailPolicyDb).where(
                    TenantGuardrailPolicyDb.tenant_id == tenant_uuid
                )
                res = await session.execute(stmt)
                row = res.scalar_one_or_none()
                if row and row.config_json:
                    return TenantGuardrailsConfig.model_validate(row.config_json)
        except Exception as exc:
            logger.debug("SqlGuardrailRepository.get_config skipped: %s", exc)
        return None

    async def save_config(
        self, tenant_id: str, config: TenantGuardrailsConfig
    ) -> None:
        if not self.enable_db:
            return
        try:
            tenant_uuid = uuid.UUID(tenant_id)
            payload = config.model_dump()
            async with tenant_session(tenant_id=str(tenant_uuid)) as session:
                stmt = (
                    pg_insert(TenantGuardrailPolicyDb)
                    .values(tenant_id=tenant_uuid, config_json=payload)
                    .on_conflict_do_update(
                        index_elements=["tenant_id"],
                        set_={"config_json": payload},
                    )
                )
                await session.execute(stmt)
                await session.commit()
        except Exception as exc:
            logger.debug("SqlGuardrailRepository.save_config skipped: %s", exc)

    async def record_violations(
        self, tenant_id: str, violations: list[GuardrailViolation]
    ) -> None:
        if not self.enable_db or not violations:
            return
        try:
            tenant_uuid = uuid.UUID(tenant_id)
            async with tenant_session(tenant_id=str(tenant_uuid)) as session:
                for v in violations:
                    stmt = (
                        pg_insert(GuardrailViolationDb)
                        .values(
                            violation_id=v.violation_id,
                            tenant_id=tenant_uuid,
                            payload_json=v.model_dump(mode="json"),
                        )
                        .on_conflict_do_nothing(index_elements=["violation_id"])
                    )
                    await session.execute(stmt)
                await session.commit()
        except Exception as exc:
            logger.debug("SqlGuardrailRepository.record_violations skipped: %s", exc)

    async def list_violations(
        self, tenant_id: str, limit: int = 100
    ) -> list[GuardrailViolation]:
        if not self.enable_db:
            return []
        try:
            tenant_uuid = uuid.UUID(tenant_id)
            async with tenant_session(tenant_id=str(tenant_uuid)) as session:
                stmt = (
                    select(GuardrailViolationDb)
                    .where(GuardrailViolationDb.tenant_id == tenant_uuid)
                    .order_by(GuardrailViolationDb.created_at.desc())
                    .limit(limit)
                )
                res = await session.execute(stmt)
                rows = res.scalars().all()
                return [
                    GuardrailViolation.model_validate(r.payload_json)
                    for r in reversed(rows)
                    if r.payload_json
                ]
        except Exception as exc:
            logger.debug("SqlGuardrailRepository.list_violations skipped: %s", exc)
            return []
