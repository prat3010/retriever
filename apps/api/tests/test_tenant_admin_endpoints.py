"""C5 regression tests: tenant bearer keys must not mint keys or rewrite tenant config."""

import uuid
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from src.config import settings
from src.domain.abstractions.identity import ApiKeyMetadata, UserContext
from src.main import app

client = TestClient(app)
ADMIN_HEADERS = {"X-Admin-Master-Key": settings.ADMIN_MASTER_KEY}
TENANT_HEADERS = {"Authorization": "Bearer ret_live_tenant.secretpart"}


@patch(
    "src.adapters.api.security.identity_provider.validate_token",
    new_callable=AsyncMock,
)
def test_tenant_key_cannot_mint_admin_key(mock_validate) -> None:
    tenant_id = str(uuid.uuid4())
    mock_validate.return_value = UserContext(
        user_id="",
        tenant_id=tenant_id,
        roles=["client"],
        scopes=["document:write", "document:read"],
    )
    with patch(
        "src.routers.tenant.identity_provider.create_api_key",
        new_callable=AsyncMock,
    ) as mock_create:
        response = client.post(
            f"/v1/tenants/{tenant_id}/api-keys",
            json={"name": "escalated-key", "role": "admin"},
            headers=TENANT_HEADERS,
        )
    assert response.status_code == 401
    mock_create.assert_not_awaited()


@patch(
    "src.adapters.api.security.identity_provider.validate_token",
    new_callable=AsyncMock,
)
def test_tenant_key_cannot_rewrite_tenant_config(mock_validate) -> None:
    tenant_id = str(uuid.uuid4())
    mock_validate.return_value = UserContext(
        user_id="",
        tenant_id=tenant_id,
        roles=["client"],
        scopes=["document:write", "document:read"],
    )
    payload = {
        "feature_flags": {"allow_platform_key": True},
        "quota_settings": {
            "max_documents": 999999,
            "max_monthly_tokens": 999999999,
            "max_daily_requests": 999999,
        },
    }
    with patch(
        "src.routers.tenant.config_service.update_tenant_config",
        new_callable=AsyncMock,
    ) as mock_update:
        response = client.put(
            f"/v1/tenants/{tenant_id}/config",
            json=payload,
            headers=TENANT_HEADERS,
        )
    assert response.status_code == 401
    mock_update.assert_not_awaited()


@patch(
    "src.routers.tenant.identity_provider.create_api_key",
    new_callable=AsyncMock,
)
def test_admin_master_key_can_mint_api_key(mock_create) -> None:
    tenant_id = str(uuid.uuid4())
    mock_create.return_value = (
        "ret_live_abc.secret",
        ApiKeyMetadata(
            key_id="k1",
            tenant_id=tenant_id,
            name="admin-key",
            prefix="ret_live_abc",
            role="admin",
            status="active",
            created_at="2026-01-01T00:00:00",
        ),
    )
    response = client.post(
        f"/v1/tenants/{tenant_id}/api-keys",
        json={"name": "admin-key", "role": "admin"},
        headers=ADMIN_HEADERS,
    )
    assert response.status_code == 201
    assert response.json()["role"] == "admin"
    mock_create.assert_awaited_once_with(
        tenant_id=tenant_id,
        name="admin-key",
        expires_in_days=None,
        role="admin",
    )


@patch(
    "src.routers.tenant.config_service.update_tenant_config",
    new_callable=AsyncMock,
)
def test_admin_master_key_can_update_tenant_config(mock_update) -> None:
    tenant_id = str(uuid.uuid4())
    payload = {
        "feature_flags": {"allow_platform_key": True},
        "quota_settings": {
            "max_documents": 500,
            "max_monthly_tokens": 100000,
            "max_daily_requests": 1000,
        },
    }
    response = client.put(
        f"/v1/tenants/{tenant_id}/config",
        json=payload,
        headers=ADMIN_HEADERS,
    )
    assert response.status_code == 200
    mock_update.assert_awaited_once()
    saved_tenant_id, saved_config = mock_update.await_args.args
    assert saved_tenant_id == tenant_id
    assert saved_config.feature_flags.allow_platform_key is True
    assert saved_config.quota_settings.max_daily_requests == 1000


def test_tenant_admin_endpoints_reject_missing_admin_key() -> None:
    tenant_id = str(uuid.uuid4())
    assert (
        client.post(
            f"/v1/tenants/{tenant_id}/api-keys",
            json={"name": "nope", "role": "client"},
        ).status_code
        == 401
    )
    assert client.put(f"/v1/tenants/{tenant_id}/config", json={}).status_code == 401
