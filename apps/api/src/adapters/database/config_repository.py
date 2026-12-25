import uuid
from typing import Any

from processing_core import ConfigEncrypter
from sqlalchemy import select

from src.adapters.database.connection import tenant_session
from src.adapters.database.models import ConfigurationDb, TenantDb
from src.config import settings
from src.domain.abstractions.config import ConfigRegistry
from src.domain.quota.tier_quotas import quota_settings_for_tier


def _has_quota_limits(payload: dict[str, Any]) -> bool:
    quota = payload.get("quota_settings")
    if not isinstance(quota, dict):
        return False
    return any(
        quota.get(field) is not None
        for field in (
            "max_documents",
            "max_storage_bytes",
            "max_monthly_tokens",
            "max_daily_requests",
        )
    )


class SqlConfigRegistry(ConfigRegistry):
    def __init__(self, key_encryption_key: str | None = None) -> None:
        kek = key_encryption_key or settings.KEY_ENCRYPTION_KEY
        self.encrypter = ConfigEncrypter(kek)

    async def _tier_quota_fallback(
        self, tenant_id: str
    ) -> dict[str, Any] | None:
        """Resolve tier quota defaults for tenants without stored quota settings."""
        async with tenant_session(bypass_rls=True) as session:
            stmt = select(TenantDb.tier).where(
                TenantDb.tenant_id == uuid.UUID(tenant_id)
            )
            result = await session.execute(stmt)
            tier = result.scalar_one_or_none()
        if not tier:
            return None
        return {"quota_settings": quota_settings_for_tier(tier).model_dump()}

    def _encrypt_payload(self, config_data: dict[str, Any]) -> dict[str, Any]:
        copied = dict(config_data)
        if "ai_provider" in copied and isinstance(copied["ai_provider"], dict):
            provider = dict(copied["ai_provider"])
            if provider.get("api_key"):
                provider["api_key"] = self.encrypter.encrypt(provider["api_key"])
            copied["ai_provider"] = provider
        if "embedding_provider" in copied and isinstance(
            copied["embedding_provider"], dict
        ):
            provider = dict(copied["embedding_provider"])
            if provider.get("api_key"):
                provider["api_key"] = self.encrypter.encrypt(provider["api_key"])
            copied["embedding_provider"] = provider
        if "retrieval_settings" in copied and isinstance(
            copied["retrieval_settings"], dict
        ):
            rs = dict(copied["retrieval_settings"])
            if rs.get("web_search_api_key") and rs["web_search_api_key"] != "********":
                rs["web_search_api_key"] = self.encrypter.encrypt(
                    rs["web_search_api_key"]
                )
            copied["retrieval_settings"] = rs
        return copied

    def _decrypt_payload(self, config_data: dict[str, Any]) -> dict[str, Any]:
        copied = dict(config_data)
        if "ai_provider" in copied and isinstance(copied["ai_provider"], dict):
            provider = dict(copied["ai_provider"])
            if provider.get("api_key"):
                provider["api_key"] = self.encrypter.decrypt(provider["api_key"])
            copied["ai_provider"] = provider
        if "embedding_provider" in copied and isinstance(
            copied["embedding_provider"], dict
        ):
            provider = dict(copied["embedding_provider"])
            if provider.get("api_key"):
                provider["api_key"] = self.encrypter.decrypt(provider["api_key"])
            copied["embedding_provider"] = provider
        if "retrieval_settings" in copied and isinstance(
            copied["retrieval_settings"], dict
        ):
            rs = dict(copied["retrieval_settings"])
            if rs.get("web_search_api_key"):
                rs["web_search_api_key"] = self.encrypter.decrypt(
                    rs["web_search_api_key"]
                )
            copied["retrieval_settings"] = rs
        return copied

    async def get_raw_config(self, tenant_id: str | None) -> dict[str, Any] | None:
        """Retrieve raw configuration dictionary from database."""
        ctx_tenant = tenant_id if tenant_id else None
        bypass = True if tenant_id is None else False

        async with tenant_session(tenant_id=ctx_tenant, bypass_rls=bypass) as session:
            if tenant_id:
                stmt = select(ConfigurationDb).where(
                    ConfigurationDb.tenant_id == uuid.UUID(tenant_id),
                    ConfigurationDb.key == "config_payload",
                    ConfigurationDb.is_deleted == False,
                )
            else:
                stmt = select(ConfigurationDb).where(
                    ConfigurationDb.tenant_id.is_(None),
                    ConfigurationDb.key == "config_payload",
                    ConfigurationDb.is_deleted == False,
                )
            result = await session.execute(stmt)
            db_config = result.scalar_one_or_none()
            if not db_config:
                if tenant_id:
                    return await self._tier_quota_fallback(tenant_id)
                return None
            payload = self._decrypt_payload(db_config.value)
            if tenant_id and not _has_quota_limits(payload):
                fallback = await self._tier_quota_fallback(tenant_id)
                if fallback:
                    payload = {**payload, "quota_settings": fallback["quota_settings"]}
            return payload

    async def save_raw_config(
        self, tenant_id: str | None, config_data: dict[str, Any]
    ) -> None:
        """Persist raw configuration dictionary to database, versioning changes."""
        ctx_tenant = tenant_id if tenant_id else None
        bypass = True if tenant_id is None else False

        encrypted_data = self._encrypt_payload(config_data)

        async with tenant_session(tenant_id=ctx_tenant, bypass_rls=bypass) as session:
            if tenant_id:
                stmt = select(ConfigurationDb).where(
                    ConfigurationDb.tenant_id == uuid.UUID(tenant_id),
                    ConfigurationDb.key == "config_payload",
                    ConfigurationDb.is_deleted == False,
                )
            else:
                stmt = select(ConfigurationDb).where(
                    ConfigurationDb.tenant_id.is_(None),
                    ConfigurationDb.key == "config_payload",
                    ConfigurationDb.is_deleted == False,
                )
            result = await session.execute(stmt)
            db_config = result.scalar_one_or_none()

            if db_config:
                db_config.value = encrypted_data
                db_config.version += 1
            else:
                db_config = ConfigurationDb(
                    tenant_id=uuid.UUID(tenant_id) if tenant_id else None,
                    key="config_payload",
                    value=encrypted_data,
                    version=1,
                )
                session.add(db_config)
            await session.flush()
