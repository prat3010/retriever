"""Tests for Scoping Intent Classification Endpoint (M85.11)."""

import json
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from src.adapters.api.security import verify_tenant_or_admin
from src.domain.abstractions.inference import InferenceResponse, Usage
from src.main import app


@pytest.fixture(autouse=True)
def setup_dependency_overrides():
    """Automatically set up and clean up dependency overrides for each test."""
    app.dependency_overrides[verify_tenant_or_admin] = lambda: True
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return {
        "Authorization": "Bearer test-admin-key",
        "X-Tenant-ID": "test-tenant",
    }


@pytest.mark.asyncio
async def test_classify_intent_success_mock_llm(auth_headers: dict[str, str]) -> None:
    mock_llm_json = {
        "archetype_id": "voice_ai_agent_app",
        "base_engine_id": "saas",
        "feature_ids": ["ai_voice_agent", "ai_rag", "auth", "admin", "email"],
        "brand_asset_id": "comprehensive",
        "maintenance_plan_id": "premium",
        "suggested_timeline": "4 to 5 Weeks",
        "confidence_score": 0.96,
        "summary_rationale": "Configured with conversational Voice AI agent and Retriever RAG.",
        "retriever_engine_recommended": True,
        "unrecognized_requirements": [],
    }

    mock_resp = InferenceResponse(
        content=json.dumps(mock_llm_json),
        usage=Usage(input_tokens=150, output_tokens=85, total_tokens=235),
        finish_reason="stop",
    )

    with (
        patch(
            "src.container.inference_orchestrator.llm.generate", new_callable=AsyncMock
        ) as mock_gen,
        patch(
            "src.container.config_service.get_tenant_config", new_callable=AsyncMock
        ) as mock_config,
    ):
        mock_gen.return_value = mock_resp
        mock_cfg = AsyncMock()
        mock_cfg.ai_provider.model = "meta-llama/llama-3.3-70b-instruct"
        mock_cfg.ai_provider.provider_name = "groq"
        mock_config.return_value = mock_cfg

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/v1/tenants/test-tenant/intent/classify",
                headers=auth_headers,
                json={
                    "prompt": "Build a conversational Voice AI calling bot with ElevenLabs and knowledge base"
                },
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["archetype_id"] == "voice_ai_agent_app"
        assert body["data"]["base_engine_id"] == "saas"
        assert "ai_voice_agent" in body["data"]["feature_ids"]
        assert body["data"]["confidence_score"] == 0.96
        assert body["data"]["retriever_engine_recommended"] is True
        assert body["provider"] == "groq"
        assert body["inputTokens"] == 150
        assert body["outputTokens"] == 85
        assert body["latencyMs"] >= 0


@pytest.mark.asyncio
async def test_classify_intent_fallback_on_llm_error(
    auth_headers: dict[str, str],
) -> None:
    with (
        patch(
            "src.container.inference_orchestrator.llm.generate",
            side_effect=RuntimeError("LLM offline"),
        ),
        patch(
            "src.container.config_service.get_tenant_config", new_callable=AsyncMock
        ) as mock_config,
    ):
        mock_cfg = AsyncMock()
        mock_cfg.ai_provider.model = "meta-llama/llama-3.3-70b-instruct"
        mock_cfg.ai_provider.provider_name = "groq"
        mock_config.return_value = mock_cfg

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/v1/tenants/test-tenant/intent/classify",
                headers=auth_headers,
                json={
                    "prompt": "Build a private RAG knowledge base for internal document search"
                },
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["archetype_id"] == "ai_rag_app"
        assert body["data"]["base_engine_id"] == "saas"
        assert "ai_rag" in body["data"]["feature_ids"]
        assert "search" not in body["data"]["feature_ids"]
        assert "blog" not in body["data"]["feature_ids"]
        canonical_features = {
            "auth", "payments", "cms", "ai_rag", "ai_agents", "admin", "email",
            "booking", "commerce", "lms", "crm", "pwa", "i18n", "integrations",
            "video", "migration", "ai_voice_agent", "ai_vision_ocr"
        }
        assert set(body["data"]["feature_ids"]).issubset(canonical_features)
        assert body["provider"] == "fallback"


@pytest.mark.asyncio
async def test_classify_intent_fallback_booking(
    auth_headers: dict[str, str],
) -> None:
    with (
        patch(
            "src.container.inference_orchestrator.llm.generate",
            side_effect=RuntimeError("LLM offline"),
        ),
        patch(
            "src.container.config_service.get_tenant_config", new_callable=AsyncMock
        ) as mock_config,
    ):
        mock_cfg = AsyncMock()
        mock_cfg.ai_provider.model = "meta-llama/llama-3.3-70b-instruct"
        mock_cfg.ai_provider.provider_name = "groq"
        mock_config.return_value = mock_cfg

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/v1/tenants/test-tenant/intent/classify",
                headers=auth_headers,
                json={
                    "prompt": "We need doctor clinic appointment booking with calendar synchronization and deposit payment"
                },
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["archetype_id"] == "booking_appointments"
        assert body["data"]["base_engine_id"] == "multipage"
        assert "booking" in body["data"]["feature_ids"]
        assert "payments" in body["data"]["feature_ids"]
        assert body["provider"] == "fallback"


@pytest.mark.asyncio
async def test_classify_intent_rejects_empty_prompt(
    auth_headers: dict[str, str],
) -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/v1/tenants/test-tenant/intent/classify",
            headers=auth_headers,
            json={"prompt": ""},
        )

    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_classify_intent_rate_limit_exceeded(
    auth_headers: dict[str, str],
) -> None:
    mock_limiter = AsyncMock()
    mock_result = AsyncMock()
    mock_result.allowed = False
    mock_result.limit = 30
    mock_result.remaining = 0
    mock_result.reset_after = 45
    mock_result.engine = "memory"
    mock_limiter.acquire.return_value = mock_result

    with patch(
        "src.adapters.telemetry.rate_limiter_dep.get_rate_limiter",
        return_value=mock_limiter,
    ):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/v1/tenants/test-tenant/intent/classify",
                headers=auth_headers,
                json={"prompt": "Build an e-commerce platform with Stripe"},
            )

        assert resp.status_code == 429
        body = resp.json()
        assert body["detail"]["error"] == "rate_limit_exceeded"
        assert body["detail"]["scope"] == "intent"
        assert body["detail"]["retry_after_seconds"] == 45


@pytest.mark.asyncio
async def test_classify_intent_forwards_catalog_context_and_long_prompt(
    auth_headers: dict[str, str],
) -> None:
    mock_llm_json = {
        "engagement_mode": "quick",
        "archetype_id": "custom",
        "base_engine_id": "standalone_embed",
        "feature_ids": [],
        "quick_service_ids": ["speed_optimization", "seo_audit"],
        "brand_asset_id": "ready",
        "maintenance_plan_id": "self",
        "target_audience": "D2C Apparel Brand",
        "suggested_timeline": "3 to 5 Days",
        "confidence_score": 0.91,
        "summary_rationale": "Existing site only needs speed and SEO sprints.",
        "retriever_engine_recommended": False,
        "unrecognized_requirements": ["Shopify Liquid audit"],
    }
    mock_resp = InferenceResponse(
        content=json.dumps(mock_llm_json),
        usage=Usage(input_tokens=200, output_tokens=90, total_tokens=290),
        finish_reason="stop",
    )

    long_prompt = "Need speed and SEO fixes for our existing D2C store. " * 120  # > 6000 chars
    catalog_ctx = "QUICK SERVICES:\n- speed_optimization\n- seo_audit\nFEATURES:\n- credits_ledger"

    with (
        patch(
            "src.container.inference_orchestrator.llm.generate", new_callable=AsyncMock
        ) as mock_gen,
        patch(
            "src.container.config_service.get_tenant_config", new_callable=AsyncMock
        ) as mock_config,
    ):
        mock_gen.return_value = mock_resp
        mock_cfg = AsyncMock()
        mock_cfg.ai_provider.model = "meta-llama/llama-3.3-70b-instruct"
        mock_cfg.ai_provider.provider_name = "groq"
        mock_config.return_value = mock_cfg

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/v1/tenants/test-tenant/intent/classify",
                headers=auth_headers,
                json={"prompt": long_prompt, "catalog_context": catalog_ctx},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["data"]["engagement_mode"] == "quick"
        assert body["data"]["quick_service_ids"] == ["speed_optimization", "seo_audit"]
        assert body["data"]["target_audience"] == "D2C Apparel Brand"
        assert body["data"]["unrecognized_requirements"] == ["Shopify Liquid audit"]

        sent_request = mock_gen.call_args.args[0]
        assert catalog_ctx in sent_request.messages[0].content
        assert "credits_ledger" in sent_request.messages[0].content


@pytest.mark.asyncio
async def test_classify_intent_normalizes_invalid_engagement_mode_and_conservative_fallback(
    auth_headers: dict[str, str],
) -> None:
    mock_resp = InferenceResponse(
        content=json.dumps(
            {
                "engagement_mode": "invalid_mode",
                "archetype_id": "business_multipage",
                "base_engine_id": "multipage",
                "feature_ids": ["cms", "email"],
            }
        ),
        usage=Usage(input_tokens=50, output_tokens=30, total_tokens=80),
        finish_reason="stop",
    )

    with (
        patch(
            "src.container.inference_orchestrator.llm.generate", new_callable=AsyncMock
        ) as mock_gen,
        patch(
            "src.container.config_service.get_tenant_config", new_callable=AsyncMock
        ) as mock_config,
    ):
        mock_gen.return_value = mock_resp
        mock_cfg = AsyncMock()
        mock_cfg.ai_provider.model = "meta-llama/llama-3.3-70b-instruct"
        mock_cfg.ai_provider.provider_name = "groq"
        mock_config.return_value = mock_cfg

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/v1/tenants/test-tenant/intent/classify",
                headers=auth_headers,
                json={"prompt": "Website for a local carpentry studio"},
            )

        assert resp.status_code == 200
        assert resp.json()["data"]["engagement_mode"] == "full"

    with (
        patch(
            "src.container.inference_orchestrator.llm.generate",
            side_effect=RuntimeError("LLM offline"),
        ),
        patch(
            "src.container.config_service.get_tenant_config", new_callable=AsyncMock
        ) as mock_config,
    ):
        mock_cfg = AsyncMock()
        mock_cfg.ai_provider.model = "meta-llama/llama-3.3-70b-instruct"
        mock_cfg.ai_provider.provider_name = "groq"
        mock_config.return_value = mock_cfg

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/v1/tenants/test-tenant/intent/classify",
                headers=auth_headers,
                json={"prompt": "Website for a local carpentry studio"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["provider"] == "fallback"
        assert body["data"]["archetype_id"] == "business_multipage"
        assert body["data"]["base_engine_id"] == "multipage"
        assert body["data"]["brand_asset_id"] == "ready"
        assert body["data"]["maintenance_plan_id"] == "standard"
