"""H12 regression tests: tier quotas, quota enforcement, and key expiry/auth."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.adapters.database.models import (
    ApiKeyDb,
    ConfigurationDb,
    TenantConfigDb,
    TenantDb,
)
from src.config import settings
from src.domain.abstractions.config import TenantConfiguration, TenantQuotaSettings
from src.domain.abstractions.exceptions import AuthenticationError
from src.domain.abstractions.identity import UserContext
from src.domain.abstractions.inference import ChatSessionInfo
from src.domain.abstractions.retrieval import SearchMeta, SearchResponse
from src.domain.abstractions.tenant import Tenant
from src.domain.quota.tier_quotas import (
    has_quota_limits,
    quota_settings_for_tier,
)
from src.main import app

client = TestClient(app)


class _AsyncSessionCtx:
    def __init__(self, session: MagicMock) -> None:
        self.session = session

    async def __aenter__(self) -> MagicMock:
        return self.session

    async def __aexit__(self, *args) -> bool:
        return False


def test_tier_quotas_populate_non_null_limits_and_aliases() -> None:
    starter = quota_settings_for_tier("standard")
    pro = quota_settings_for_tier("premium")
    business = quota_settings_for_tier("enterprise")

    assert starter.max_monthly_tokens == 250_000
    assert starter.max_documents == 1_000
    assert starter.max_storage_bytes == 100 * 1024 * 1024
    assert starter.max_daily_requests is not None
    assert has_quota_limits(starter) is True

    assert pro.max_monthly_tokens == 1_500_000
    assert pro.max_documents == 10_000
    assert pro.max_storage_bytes == 2 * 1024 * 1024 * 1024
    assert pro.max_daily_requests is not None

    assert business.max_monthly_tokens == 10_000_000
    assert business.max_documents == 50_000
    assert business.max_storage_bytes == 10 * 1024 * 1024 * 1024
    assert business.max_daily_requests is not None

    assert quota_settings_for_tier("starter_inr") == starter
    assert quota_settings_for_tier("growth_usd") == pro
    assert quota_settings_for_tier("business") == business
    assert has_quota_limits(TenantQuotaSettings()) is False


@pytest.mark.asyncio
@patch(
    "src.adapters.database.tenant_repository.tenant_session", autospec=True
)
async def test_create_tenant_persists_tier_quota_settings(mock_session_ctx) -> None:
    from src.adapters.database.tenant_repository import SqlTenantRegistry

    mock_session = MagicMock()
    mock_session.flush = AsyncMock()
    mock_session.add = MagicMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session_ctx.return_value.__aenter__.return_value = mock_session

    def _set_created_at(obj):
        if getattr(obj, "created_at", None) is None and hasattr(obj, "created_at"):
            obj.created_at = datetime.now(UTC)

    mock_session.add.side_effect = _set_created_at

    tenant = await SqlTenantRegistry().create_tenant(
        name="Acme", tier="premium", isolation_level="logical"
    )

    assert tenant.tier == "premium"
    added = [call.args[0] for call in mock_session.add.call_args_list]
    assert any(isinstance(obj, TenantDb) for obj in added)
    assert any(isinstance(obj, TenantConfigDb) for obj in added)
    config_rows = [obj for obj in added if isinstance(obj, ConfigurationDb)]
    assert len(config_rows) == 1
    row = config_rows[0]
    assert row.key == "config_payload"
    quotas = row.value["quota_settings"]
    assert quotas["max_monthly_tokens"] == 1_500_000
    assert quotas["max_documents"] == 10_000
    assert quotas["max_daily_requests"] is not None
    assert all(value is not None for value in quotas.values())


@pytest.mark.asyncio
@patch(
    "src.adapters.database.tenant_repository.tenant_session", autospec=True
)
async def test_update_tenant_tier_refreshes_quota_settings(mock_session_ctx) -> None:
    from src.adapters.database.tenant_repository import SqlTenantRegistry

    tenant_uuid = uuid.uuid4()
    db_tenant = TenantDb(
        tenant_id=tenant_uuid,
        name="Acme",
        status="active",
        tier="starter",
        isolation_level="logical",
    )
    db_tenant.created_at = datetime.now(UTC)
    db_config = ConfigurationDb(
        tenant_id=tenant_uuid,
        key="config_payload",
        value={
            "feature_flags": {"enable_reranking": True},
            "quota_settings": {"max_monthly_tokens": 250_000},
        },
        version=3,
    )
    tenant_result = MagicMock()
    tenant_result.scalar_one_or_none.return_value = db_tenant
    config_result = MagicMock()
    config_result.scalar_one_or_none.return_value = db_config

    mock_session = MagicMock()
    mock_session.execute = AsyncMock(side_effect=[tenant_result, config_result])
    mock_session.flush = AsyncMock()
    mock_session_ctx.return_value.__aenter__.return_value = mock_session

    updated = await SqlTenantRegistry().update_tenant(
        str(tenant_uuid), tier="enterprise"
    )

    assert updated is not None
    assert updated.tier == "enterprise"
    assert db_tenant.tier == "enterprise"
    assert db_config.value["feature_flags"] == {"enable_reranking": True}
    assert db_config.value["quota_settings"]["max_monthly_tokens"] == 10_000_000
    assert db_config.value["quota_settings"]["max_documents"] == 50_000
    assert db_config.version == 4


@pytest.mark.asyncio
@patch(
    "src.adapters.database.tenant_repository.tenant_session", autospec=True
)
async def test_update_tenant_tier_creates_missing_quota_config(mock_session_ctx) -> None:
    from src.adapters.database.tenant_repository import SqlTenantRegistry

    tenant_uuid = uuid.uuid4()
    db_tenant = TenantDb(
        tenant_id=tenant_uuid,
        name="Legacy",
        status="active",
        tier="starter",
        isolation_level="logical",
    )
    db_tenant.created_at = datetime.now(UTC)
    tenant_result = MagicMock()
    tenant_result.scalar_one_or_none.return_value = db_tenant
    config_result = MagicMock()
    config_result.scalar_one_or_none.return_value = None

    mock_session = MagicMock()
    mock_session.execute = AsyncMock(side_effect=[tenant_result, config_result])
    mock_session.flush = AsyncMock()
    mock_session.add = MagicMock()
    mock_session_ctx.return_value.__aenter__.return_value = mock_session

    await SqlTenantRegistry().update_tenant(str(tenant_uuid), tier="pro")

    added = [call.args[0] for call in mock_session.add.call_args_list]
    config_rows = [obj for obj in added if isinstance(obj, ConfigurationDb)]
    assert len(config_rows) == 1
    assert config_rows[0].value["quota_settings"]["max_monthly_tokens"] == 1_500_000


@pytest.mark.asyncio
@patch(
    "src.adapters.database.config_repository.tenant_session", autospec=True
)
async def test_config_registry_falls_back_to_tier_quotas_for_legacy_tenant(
    mock_session_ctx,
) -> None:
    from src.adapters.database.config_repository import SqlConfigRegistry

    tenant_id = str(uuid.uuid4())
    lookup_session = MagicMock()
    lookup_result = MagicMock()
    lookup_result.scalar_one_or_none.return_value = None
    lookup_session.execute = AsyncMock(return_value=lookup_result)

    tier_session = MagicMock()
    tier_result = MagicMock()
    tier_result.scalar_one_or_none.return_value = "premium"
    tier_session.execute = AsyncMock(return_value=tier_result)
    mock_session_ctx.side_effect = [
        _AsyncSessionCtx(lookup_session),
        _AsyncSessionCtx(tier_session),
    ]

    registry = SqlConfigRegistry(
        key_encryption_key="test-kek-must-be-32-bytes-long-for-fernet="
    )
    raw = await registry.get_raw_config(tenant_id=tenant_id)

    assert raw is not None
    assert raw["quota_settings"]["max_monthly_tokens"] == 1_500_000
    assert raw["quota_settings"]["max_documents"] == 10_000


@patch("src.main.config_service.invalidate_tenant_cache", new_callable=AsyncMock)
@patch("src.main.tenant_registry.update_tenant", new_callable=AsyncMock)
@patch("src.main.audit_logger.write", new_callable=AsyncMock)
def test_admin_update_tenant_tier_invalidates_config_cache(
    mock_audit, mock_update, mock_invalidate
) -> None:
    tenant_id = str(uuid.uuid4())
    mock_update.return_value = Tenant(
        tenant_id=tenant_id,
        name="Acme",
        status="active",
        tier="enterprise",
        created_at="2026-01-01T00:00:00+00:00",
    )
    response = client.patch(
        f"/v1/admin/tenants/{tenant_id}",
        json={"tier": "enterprise"},
        headers={"X-Admin-Master-Key": settings.ADMIN_MASTER_KEY},
    )
    assert response.status_code == 200
    assert response.json()["tier"] == "enterprise"
    mock_invalidate.assert_awaited_once_with(tenant_id)


@patch("src.adapters.api.security.identity_provider.validate_token", new_callable=AsyncMock)
@patch("src.routers.search.config_service.get_tenant_config", new_callable=AsyncMock)
@patch("src.routers.search.search_service.search", new_callable=AsyncMock)
@patch("src.routers.search.log_writer.write_log", new_callable=AsyncMock)
def test_search_enforces_tier_monthly_token_quota_429(
    mock_write_log, mock_search, mock_get_config, mock_validate
) -> None:
    tenant_id = str(uuid.uuid4())
    mock_validate.return_value = UserContext(
        user_id=str(uuid.uuid4()),
        tenant_id=tenant_id,
        roles=["client"],
        scopes=["document:read"],
    )
    mock_get_config.return_value = TenantConfiguration(
        tenant_id=tenant_id,
        quota_settings=quota_settings_for_tier("starter"),
    )

    with (
        patch(
            "src.routers.search.quota_service.get_daily_request_usage",
            new_callable=AsyncMock,
            return_value=0,
        ),
        patch(
            "src.routers.search.quota_service.get_monthly_token_usage",
            new_callable=AsyncMock,
            return_value=250_000,
        ),
    ):
        response = client.post(
            f"/v1/tenants/{tenant_id}/search",
            json={"query": "quota test", "limit": 5},
            headers={"Authorization": "Bearer ret_live_validtoken.secret"},
        )

    assert response.status_code == 429
    assert response.headers["Quota-Exceeded-Resource"] == "monthly_tokens"
    assert response.headers["Quota-Limit"] == "250000"
    assert response.headers["Quota-Usage"] == "250100"
    mock_search.assert_not_awaited()
    mock_write_log.assert_not_awaited()


@patch("src.adapters.api.security.identity_provider.validate_token", new_callable=AsyncMock)
@patch("src.routers.search.config_service.get_tenant_config", new_callable=AsyncMock)
@patch("src.routers.search.search_service.search", new_callable=AsyncMock)
@patch("src.routers.search.log_writer.write_log", new_callable=AsyncMock)
def test_search_records_metered_usage_under_tier_quota(
    mock_write_log, mock_search, mock_get_config, mock_validate
) -> None:
    tenant_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    mock_validate.return_value = UserContext(
        user_id=user_id,
        tenant_id=tenant_id,
        roles=["client"],
        scopes=["document:read"],
    )
    mock_get_config.return_value = TenantConfiguration(
        tenant_id=tenant_id,
        quota_settings=quota_settings_for_tier("starter"),
    )
    mock_search.return_value = SearchResponse(
        query="metered search",
        results=[],
        search_meta=SearchMeta(
            strategy="hybrid",
            total_candidates=0,
            returned_results=0,
            duration_ms=1.0,
        ),
    )

    with (
        patch(
            "src.routers.search.quota_service.get_daily_request_usage",
            new_callable=AsyncMock,
            return_value=0,
        ),
        patch(
            "src.routers.search.quota_service.get_monthly_token_usage",
            new_callable=AsyncMock,
            return_value=0,
        ),
    ):
        response = client.post(
            f"/v1/tenants/{tenant_id}/search",
            json={"query": "metered search", "limit": 5},
            headers={"Authorization": "Bearer ret_live_validtoken.secret"},
        )

    assert response.status_code == 200
    mock_search.assert_awaited_once()
    mock_write_log.assert_awaited_once()
    log = mock_write_log.await_args.args[0]
    assert log.tenant_id == tenant_id
    assert log.user_id == user_id
    assert log.model_used == "search"
    assert log.input_tokens == 100


@patch("src.adapters.api.security.identity_provider.validate_token", new_callable=AsyncMock)
@patch("src.routers.chat.config_service.get_tenant_config", new_callable=AsyncMock)
@patch("src.routers.chat.inference_orchestrator.get_session", new_callable=AsyncMock)
@patch("src.routers.chat.inference_orchestrator.generate", new_callable=AsyncMock)
def test_chat_enforces_tier_quota_429(
    mock_generate, mock_get_session, mock_get_config, mock_validate
) -> None:
    user_id = str(uuid.uuid4())
    tenant_id = str(uuid.uuid4())
    mock_validate.return_value = UserContext(
        user_id=user_id,
        tenant_id=tenant_id,
        roles=["client"],
        scopes=["document:write", "chat:write"],
    )
    mock_get_session.return_value = ChatSessionInfo(
        session_id="sess_123",
        tenant_id=tenant_id,
        user_id=user_id,
        created_at="2026-01-01T00:00:00Z",
    )
    mock_get_config.return_value = TenantConfiguration(
        tenant_id=tenant_id,
        quota_settings=quota_settings_for_tier("starter"),
    )

    with (
        patch(
            "src.routers.chat.quota_service.get_daily_request_usage",
            new_callable=AsyncMock,
            return_value=0,
        ),
        patch(
            "src.routers.chat.quota_service.get_monthly_token_usage",
            new_callable=AsyncMock,
            return_value=250_000,
        ),
    ):
        response = client.post(
            f"/v1/tenants/{tenant_id}/chat/sessions/sess_123/messages",
            json={"query": "Hello"},
            headers={
                "Authorization": "Bearer ret_live_validtoken.secret",
                "X-User-ID": user_id,
            },
        )

    assert response.status_code == 429
    assert response.headers["Quota-Exceeded-Resource"] == "monthly_tokens"
    mock_generate.assert_not_awaited()


@patch("src.adapters.api.security.identity_provider.validate_token", new_callable=AsyncMock)
@patch("src.routers.document.config_service.get_tenant_config", new_callable=AsyncMock)
@patch(
    "src.routers.document.quota_service.get_storage_usage", new_callable=AsyncMock
)
def test_upload_enforces_tier_storage_quota(
    mock_get_storage, mock_get_config, mock_validate
) -> None:
    tenant_id = str(uuid.uuid4())
    mock_validate.return_value = UserContext(
        user_id=str(uuid.uuid4()),
        tenant_id=tenant_id,
        roles=["client"],
        scopes=["document:write"],
    )
    mock_get_config.return_value = TenantConfiguration(
        tenant_id=tenant_id,
        quota_settings=quota_settings_for_tier("starter"),
    )
    mock_get_storage.return_value = (0, 100 * 1024 * 1024)

    response = client.post(
        f"/v1/tenants/{tenant_id}/documents",
        headers={"Authorization": "Bearer ret_live_validtoken.secret"},
        files={"file": ("big.pdf", b"data", "application/pdf")},
    )

    assert response.status_code == 402
    assert response.headers["Quota-Exceeded-Resource"] == "storage_bytes"
    assert response.headers["Quota-Limit"] == str(100 * 1024 * 1024)


@pytest.mark.asyncio
@patch(
    "src.adapters.database.identity_repository.tenant_session", autospec=True
)
async def test_validate_token_rejects_expired_key(mock_session_ctx) -> None:
    from src.adapters.database.identity_repository import SqlIdentityProvider

    tenant_uuid = uuid.uuid4()
    db_key = ApiKeyDb(
        key_id=uuid.uuid4(),
        tenant_id=tenant_uuid,
        name="expired-key",
        prefix="ret_live_exp",
        key_hash="hash",
        role="client",
        status="active",
        expires_at=datetime.now(UTC) - timedelta(days=1),
    )
    mock_session = MagicMock()
    mock_result = MagicMock()
    mock_result.first.return_value = (db_key, "active")
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session_ctx.return_value.__aenter__.return_value = mock_session

    with pytest.raises(AuthenticationError) as exc_info:
        await SqlIdentityProvider().validate_token("ret_live_expired.secret")

    assert "expired" in str(exc_info.value)


@pytest.mark.asyncio
@patch(
    "src.adapters.database.identity_repository.tenant_session", autospec=True
)
async def test_validate_token_rejects_suspended_tenant_key(mock_session_ctx) -> None:
    from src.adapters.database.identity_repository import SqlIdentityProvider

    db_key = ApiKeyDb(
        key_id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        name="active-key",
        prefix="ret_live_sus",
        key_hash="hash",
        role="client",
        status="active",
        expires_at=datetime.now(UTC) + timedelta(days=10),
    )
    mock_session = MagicMock()
    mock_result = MagicMock()
    mock_result.first.return_value = (db_key, "suspended")
    mock_session.execute = AsyncMock(return_value=mock_result)
    mock_session_ctx.return_value.__aenter__.return_value = mock_session

    with pytest.raises(AuthenticationError) as exc_info:
        await SqlIdentityProvider().validate_token("ret_live_suspended.secret")

    assert "suspended" in str(exc_info.value)


@patch("src.adapters.api.security.identity_provider.validate_token", new_callable=AsyncMock)
def test_expired_or_suspended_key_fails_http_auth_401(mock_validate) -> None:
    mock_validate.side_effect = AuthenticationError("API key token has expired.")
    response = client.get(
        "/v1/auth/session",
        headers={"Authorization": "Bearer ret_live_expired.secret"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
@patch(
    "src.adapters.database.identity_repository.tenant_session", autospec=True
)
async def test_create_api_key_defaults_to_finite_expiry(mock_session_ctx) -> None:
    from src.adapters.database.identity_repository import SqlIdentityProvider

    tenant_id = str(uuid.uuid4())
    mock_session = MagicMock()
    added: list[ApiKeyDb] = []

    def _capture_add(obj):
        added.append(obj)

    def _flush():
        for obj in added:
            obj.created_at = datetime.now(UTC)

    mock_session.add.side_effect = _capture_add
    mock_session.flush = AsyncMock(side_effect=_flush)
    mock_session_ctx.return_value.__aenter__.return_value = mock_session

    provider = SqlIdentityProvider()
    _, default_meta = await provider.create_api_key(
        tenant_id=tenant_id, name="default-key"
    )
    assert default_meta.expires_at is not None
    default_expiry = datetime.fromisoformat(default_meta.expires_at)
    assert timedelta(days=89) < default_expiry - datetime.now(UTC) <= timedelta(days=91)

    _, short_meta = await provider.create_api_key(
        tenant_id=tenant_id, name="short-key", expires_in_days=5
    )
    assert short_meta.expires_at is not None
    short_expiry = datetime.fromisoformat(short_meta.expires_at)
    assert timedelta(days=4) < short_expiry - datetime.now(UTC) <= timedelta(days=6)
    assert all(key.expires_at is not None for key in added)


def test_invalidate_tenant_token_cache_drops_tenant_entries() -> None:
    from src.adapters.database import identity_repository as repo

    repo._token_cache["h1"] = (
        0.0,
        None,
        UserContext(
            user_id="u1", tenant_id="t1", roles=["client"], scopes=["document:read"]
        ),
    )
    repo._token_cache["h2"] = (
        0.0,
        None,
        UserContext(
            user_id="u2", tenant_id="t2", roles=["client"], scopes=["document:read"]
        ),
    )
    try:
        repo.invalidate_tenant_token_cache("t1")
        assert "h1" not in repo._token_cache
        assert "h2" in repo._token_cache
    finally:
        repo._token_cache.pop("h1", None)
        repo._token_cache.pop("h2", None)
