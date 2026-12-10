"""DP-022: Retriever no longer creates fake checkout sessions or trusts webhooks."""

import inspect

from fastapi.testclient import TestClient

from src.main import app
from src.routers import payments

client = TestClient(app)


def test_checkout_session_route_is_gone():
    response = client.post(
        "/v1/payments/checkout-session",
        json={"plan_id": "pro_inr", "currency": "INR"},
    )
    assert response.status_code == 410
    assert "website" in response.json()["detail"].lower()


def test_payment_webhook_route_is_gone():
    response = client.post(
        "/v1/payments/webhooks/razorpay",
        json={"event": "payment.captured", "plan_id": "pro_inr"},
    )
    assert response.status_code == 410
    assert "website" in response.json()["detail"].lower()


def test_payment_service_is_not_wired_into_the_router():
    source = inspect.getsource(payments)
    assert "create_checkout_session(" not in source
    assert "process_payment_webhook(" not in source
    assert "PLAN_QUOTA_MAPPING" not in source


def test_historical_ledger_route_still_exists():
    paths = app.openapi()["paths"]
    assert "/v1/admin/tenants/{tenantId}/payments/ledger" in paths
