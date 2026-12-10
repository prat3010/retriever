"""Payment history and retired billing endpoints.

Razorpay billing is owned by the website. Retriever keeps the historical
transaction ledger read-only for operators; it no longer creates checkout
sessions or accepts payment webhooks (DP-022).
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.adapters.api.security import verify_admin_key
from src.container import payment_repo

router = APIRouter(prefix="/v1", tags=["Payments"])

_RETIRED = (
    "Retriever billing is retired. Razorpay subscriptions and checkout are "
    "managed by the website; no Retriever endpoint creates checkout sessions "
    "or upgrades quotas from payment webhooks."
)


@router.post(
    "/payments/checkout-session",
    status_code=status.HTTP_410_GONE,
    deprecated=True,
)
async def retired_checkout_session() -> Any:
    """Retired: the website owns checkout sessions."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail=_RETIRED,
    )


@router.post(
    "/payments/webhooks/{provider}",
    status_code=status.HTTP_410_GONE,
    deprecated=True,
)
async def retired_payment_webhook(provider: str) -> Any:
    """Retired: the website verifies Razorpay webhooks and updates quotas."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail=_RETIRED,
    )


@router.get(
    "/admin/tenants/{tenantId}/payments/ledger",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def get_tenant_payment_ledger(
    tenantId: str,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Any:
    """Retrieve the historical transaction ledger for a tenant (Admin only)."""
    items, total = await payment_repo.list_transactions(
        tenantId, limit=limit, offset=offset
    )
    return {"items": items, "total": total, "limit": limit, "offset": offset}
