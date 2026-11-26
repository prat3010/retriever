"""Admin API routes."""

import logging
from typing import Any

logger = logging.getLogger(__name__)

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from pydantic import BaseModel

from src.adapters.api.security import verify_admin_key
from src.container import (
    audit_logger,
    identity_provider,
    user_repository,
)
from src.schemas.admin import (
    CreateApiKeyRequest,
    CreateUserRequest,
    UserResponse,
)

router = APIRouter()

class VerifyAdminKeyResponse(BaseModel):
    valid: bool


@router.get(
    "/verify-key",
    status_code=status.HTTP_200_OK,
    response_model=VerifyAdminKeyResponse,
    dependencies=[Depends(verify_admin_key)],
)
async def verify_admin_key_endpoint() -> VerifyAdminKeyResponse:
    return VerifyAdminKeyResponse(valid=True)


@router.get(
    "/tenants/{tenantId}/users",
    status_code=status.HTTP_200_OK,
    response_model=list[UserResponse],
    dependencies=[Depends(verify_admin_key)],
)
async def admin_list_users(tenantId: str) -> list[UserResponse]:
    users = await user_repository.list_users(tenantId)
    return [
        UserResponse(
            userId=u.user_id,
            tenantId=u.tenant_id,
            externalId=u.external_id,
            displayName=u.display_name,
            isActive=u.is_active,
            createdAt=u.created_at,
        )
        for u in users
    ]


@router.post(
    "/tenants/{tenantId}/users",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponse,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_create_user(tenantId: str, payload: CreateUserRequest) -> UserResponse:
    try:
        user = await user_repository.create_user(
            tenant_id=tenantId,
            external_id=payload.external_id,
            display_name=payload.display_name,
        )
        await audit_logger.write(
            tenantId, "user.created", f"User '{payload.external_id}' created"
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(e)
        ) from None
    return UserResponse(
        userId=user.user_id,
        tenantId=user.tenant_id,
        externalId=user.external_id,
        displayName=user.display_name,
        isActive=user.is_active,
        createdAt=user.created_at,
    )


@router.delete(
    "/tenants/{tenantId}/users/{userId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_delete_user(tenantId: str, userId: str) -> dict:
    await user_repository.deactivate_user(tenant_id=tenantId, user_id=userId)
    await audit_logger.write(
        tenantId, "user.deactivated", f"User '{userId}' deactivated"
    )
    return {"status": "deactivated", "userId": userId}


@router.get(
    "/tenants/{tenantId}/api-keys",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_list_api_keys(tenantId: str) -> list[dict]:
    keys = await identity_provider.list_api_keys(tenantId)
    return [
        {
            "keyId": k.key_id,
            "name": k.name,
            "prefix": k.prefix,
            "role": k.role,
            "status": k.status,
            "createdAt": k.created_at,
            "expiresAt": k.expires_at,
        }
        for k in keys
    ]


@router.post(
    "/tenants/{tenantId}/api-keys",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_create_api_key(tenantId: str, payload: CreateApiKeyRequest) -> dict:
    raw_key, metadata = await identity_provider.create_api_key(
        tenant_id=tenantId,
        name=payload.name,
        expires_in_days=payload.expires_in_days,
        role=payload.role,
    )
    await audit_logger.write(
        tenantId,
        "api_key.created",
        f"API key '{payload.name}' ({payload.role}) created",
    )
    return {
        "apiKey": raw_key,
        "keyId": metadata.key_id,
        "tenantId": metadata.tenant_id,
        "prefix": metadata.prefix,
        "role": metadata.role,
        "status": metadata.status,
        "expiresAt": metadata.expires_at,
    }


@router.delete(
    "/tenants/{tenantId}/api-keys/{keyId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_revoke_api_key(tenantId: str, keyId: str) -> dict[str, str]:
    found = await identity_provider.revoke_api_key(tenantId, keyId)
    if not found:
        raise HTTPException(status_code=404, detail="API key not found.")
    await audit_logger.write(tenantId, "api_key.revoked", f"API key '{keyId}' revoked")
    return {"status": "revoked", "keyId": keyId}


@router.post(
    "/api-keys/{key_id}/quarantine",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def quarantine_api_key(
    key_id: str,
    body: dict[str, Any],
) -> dict[str, Any]:
    """Manually quarantine an API key to suspend access immediately."""
    from src.container import anomaly_sentinel_service

    tenant_id = body.get("tenant_id")
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="tenant_id is required.",
        )
    reason = body.get("reason", "Manual administrator quarantine")
    level = body.get("level", "CRITICAL")

    success = await anomaly_sentinel_service.quarantine_key(
        key_id=key_id,
        tenant_id=tenant_id,
        reason=reason,
        level=level,
    )
    return {"status": "success", "key_id": key_id, "quarantined": success}


@router.post(
    "/api-keys/{key_id}/unquarantine",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def unquarantine_api_key(
    key_id: str,
) -> dict[str, Any]:
    """Restore a quarantined API key to active status."""
    from src.container import anomaly_sentinel_service

    success = await anomaly_sentinel_service.unquarantine_key(
        key_id=key_id,
        resolved_by="admin",
    )
    return {"status": "success", "key_id": key_id, "active": success}


