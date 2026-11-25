"""Automated Quality Gate G3: Multi-Tenant Isolation & RLS Security Suite.

Tests strict tenancy boundaries, slug resolution, kill-switch key revocation,
and cross-tenant data isolation under Hexagonal Architecture.
"""

from unittest.mock import AsyncMock, patch

import pytest

from src.adapters.api.security import UserContext, verify_tenant_isolation
from src.domain.abstractions.exceptions import TenantIsolationViolationError


@pytest.mark.asyncio
async def test_tenant_isolation_matching_tenant() -> None:
    """Verify that requests to the authenticated tenant pass verification."""
    user_ctx = UserContext(
        user_id="usr-123",
        tenant_id="b0d64742-d5e9-425f-a6ca-57eb003cf2be",
        roles=["admin"],
        scopes=["admin:*"],
    )
    # Target matches authenticated tenant UUID
    await verify_tenant_isolation(
        tenantId="b0d64742-d5e9-425f-a6ca-57eb003cf2be",
        user_context=user_ctx,
        token="ret_live_test_valid_key",
    )


@pytest.mark.asyncio
async def test_tenant_isolation_slug_resolution() -> None:
    """Verify that slug paths resolve correctly to UUID for matching tenant."""
    user_ctx = UserContext(
        user_id="usr-123",
        tenant_id="b0d64742-d5e9-425f-a6ca-57eb003cf2be",
        roles=["admin"],
        scopes=["admin:*"],
    )
    # Target is known slug 'fin_audit' which maps to this UUID
    await verify_tenant_isolation(
        tenantId="fin_audit",
        user_context=user_ctx,
        token="ret_live_test_valid_key",
    )


@pytest.mark.asyncio
async def test_tenant_isolation_cross_tenant_violation_triggers_kill_switch() -> None:
    """Verify that cross-tenant access raises TenantIsolationViolationError and revokes the rogue key."""
    user_ctx = UserContext(
        user_id="usr-attacker",
        tenant_id="a8f18df7-4ba3-4de9-9837-772a3d0ac582",  # red_team
        roles=["admin"],
        scopes=["admin:*"],
    )

    with patch(
        "src.adapters.api.security.identity_provider.revoke_api_key_by_hash",
        new_callable=AsyncMock,
    ) as mock_revoke:
        with pytest.raises(TenantIsolationViolationError):
            await verify_tenant_isolation(
                tenantId="b0d64742-d5e9-425f-a6ca-57eb003cf2be",  # fin_audit
                user_context=user_ctx,
                token="ret_live_rogue_key_12345",
            )
        # Kill-switch assertion: API key must be immediately revoked by hash
        mock_revoke.assert_awaited_once()


@pytest.mark.asyncio
async def test_tenant_isolation_cross_tenant_slug_spoofing() -> None:
    """Verify that slug spoofing against a different tenant is blocked and revoked."""
    user_ctx = UserContext(
        user_id="usr-attacker",
        tenant_id="a8f18df7-4ba3-4de9-9837-772a3d0ac582",  # red_team
        roles=["admin"],
        scopes=["admin:*"],
    )

    with patch(
        "src.adapters.api.security.identity_provider.revoke_api_key_by_hash",
        new_callable=AsyncMock,
    ) as mock_revoke:
        with pytest.raises(TenantIsolationViolationError):
            await verify_tenant_isolation(
                tenantId="tech_docs",  # Maps to tech_docs UUID != red_team
                user_context=user_ctx,
                token="Bearer ret_live_rogue_key_67890",
            )
        mock_revoke.assert_awaited_once()


@pytest.mark.asyncio
async def test_tenant_isolation_wildcard_admin_allowed() -> None:
    """Verify that system master key / wildcard context is permitted across tenants."""
    admin_ctx = UserContext(
        user_id="system-admin",
        tenant_id="*",
        roles=["admin"],
        scopes=["admin:*"],
    )
    # Should not raise for any tenant
    await verify_tenant_isolation(
        tenantId="b0d64742-d5e9-425f-a6ca-57eb003cf2be",
        user_context=admin_ctx,
    )
    await verify_tenant_isolation(
        tenantId="fin_audit",
        user_context=admin_ctx,
    )


@pytest.mark.asyncio
async def test_tenant_isolation_rejects_empty_and_non_admin_wildcard() -> None:
    """Empty tenant_id or non-admin wildcard '*' must trigger violation and revocation."""
    empty_ctx = UserContext(
        user_id="usr-empty",
        tenant_id="",
        roles=["client"],
        scopes=["document:read"],
    )
    non_admin_wildcard_ctx = UserContext(
        user_id="usr-spoof",
        tenant_id="*",
        roles=["client"],
        scopes=["document:read"],
    )

    with patch(
        "src.adapters.api.security.identity_provider.revoke_api_key_by_hash",
        new_callable=AsyncMock,
    ) as mock_revoke:
        with pytest.raises(TenantIsolationViolationError):
            await verify_tenant_isolation(
                tenantId="fin_audit",
                user_context=empty_ctx,
                token="Bearer ret_live_empty_tenant_key",
            )
        with pytest.raises(TenantIsolationViolationError):
            await verify_tenant_isolation(
                tenantId="*",
                user_context=non_admin_wildcard_ctx,
                token="Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1c3IifQ.sig",
            )
        assert mock_revoke.await_count == 2


@pytest.mark.asyncio
async def test_kill_switch_revokes_jwt_in_get_current_user() -> None:
    """After a JWT triggers verify_tenant_isolation, get_current_user must reject it."""
    from fastapi import HTTPException
    from starlette.requests import Request

    from src.adapters.api.security import get_current_user

    rogue_jwt = "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJqd3QtdGVzdCJ9.killswitchsig"
    rogue_ctx = UserContext(
        user_id="jwt-test",
        tenant_id="a8f18df7-4ba3-4de9-9837-772a3d0ac582",
        roles=["client"],
        scopes=["document:read"],
    )

    with patch(
        "src.adapters.api.security.identity_provider.revoke_api_key_by_hash",
        new_callable=AsyncMock,
    ):
        with pytest.raises(TenantIsolationViolationError):
            await verify_tenant_isolation(
                tenantId="fin_audit",
                user_context=rogue_ctx,
                token=rogue_jwt,
            )

    req = Request({"type": "http", "headers": [], "method": "GET", "path": "/"})
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(request=req, token=rogue_jwt)
    assert exc_info.value.status_code == 401
