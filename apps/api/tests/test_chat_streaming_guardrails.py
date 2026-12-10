"""DP-010: streaming output guardrails, evaluation, and cache-hit validation."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.domain.abstractions.config import TenantConfiguration
from src.domain.abstractions.identity import UserContext
from src.domain.abstractions.retrieval import SearchMeta, SearchResponse
from src.main import app
from src.routers.chat import _validate_cached_completion

client = TestClient(app)


@pytest.mark.asyncio
async def test_cached_completion_strips_invalid_citations_and_blocks_bad_output():
    payload = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "Answer [Source: valid] and [Source: invented]",
                }
            }
        ],
        "citations": [{"chunk_id": "valid"}],
    }
    guardrail = AsyncMock()
    guardrail.evaluate_output.return_value = MagicMock(
        allowed=False, bot_response="blocked"
    )

    result = await _validate_cached_completion(
        payload,
        tenant_id="tenant-1",
        query="q",
        tenant_config=TenantConfiguration(),
        guardrail_service=guardrail,
    )

    assert result is None


@pytest.mark.asyncio
async def test_cached_completion_validates_and_marks_safe_entry():
    payload = {
        "choices": [{"message": {"role": "assistant", "content": "Safe answer"}}],
        "citations": [],
    }
    guardrail = AsyncMock()
    guardrail.evaluate_output.return_value = MagicMock(allowed=True)

    result = await _validate_cached_completion(
        payload,
        tenant_id="tenant-1",
        query="q",
        tenant_config=TenantConfiguration(),
        guardrail_service=guardrail,
    )

    assert result is not None
    assert result["guardrail_validated"] is True


@patch(
    "src.adapters.api.security.identity_provider.validate_token", new_callable=AsyncMock
)
@patch("src.main.inference_orchestrator.get_session", new_callable=AsyncMock)
@patch("src.main.config_service.get_tenant_config", new_callable=AsyncMock)
@patch("src.main.search_service.search", new_callable=AsyncMock)
@patch("src.routers.chat.online_evaluator.evaluate_inference", new_callable=AsyncMock)
@patch("src.main.inference_orchestrator.generate_stream")
def test_streaming_guardrail_error_is_typed_and_skips_evaluation(
    mock_generate_stream,
    mock_evaluate,
    mock_search,
    mock_get_config,
    mock_get_session,
    mock_validate,
) -> None:
    tenant_id = str(uuid.uuid4())
    mock_validate.return_value = UserContext(
        user_id=str(uuid.uuid4()),
        tenant_id=tenant_id,
        roles=["client"],
        scopes=["document:write"],
    )
    mock_get_session.return_value = MagicMock(session_id="ses_001", tenant_id=tenant_id)
    mock_get_config.return_value = TenantConfiguration(tenant_id=tenant_id)
    mock_search.return_value = SearchResponse(
        query="test",
        results=[],
        search_meta=SearchMeta(
            strategy="none", total_candidates=0, returned_results=0, duration_ms=0
        ),
    )

    async def _blocked_stream(*args, **kwargs):
        yield {"event": "token", "delta": "partial"}
        yield {
            "event": "guardrail_blocked",
            "code": "output_guardrail_blocked",
            "message": "No.",
        }

    mock_generate_stream.return_value = _blocked_stream()

    with patch.object(app.state, "maintenance_scheduler", None, create=True):
        response = client.post(
            f"/v1/tenants/{tenant_id}/chat/sessions/ses_001/messages",
            json={"query": "test", "stream": True},
            headers={"Authorization": "Bearer ret_live_validtoken.secret"},
        )

    assert response.status_code == 200
    assert "output_guardrail_blocked" in response.text
    assert '"event": "done"' not in response.text
    mock_evaluate.assert_not_awaited()


@pytest.mark.asyncio
async def test_orchestrator_does_not_persist_blocked_stream():
    from src.domain.inference.orchestrator import InferenceOrchestrator

    llm = MagicMock()

    async def _stream(request, config):
        yield {"delta": "unsafe answer"}

    llm.generate_stream = _stream

    orchestrator = InferenceOrchestrator(
        llm_provider=llm,
        prompt_builder=AsyncMock(),
        citation_validator=MagicMock(
            get_invalid_citations=lambda text: [],
            strip_invalid_citations=lambda text: text,
        ),
        session_repo=AsyncMock(),
        log_writer=AsyncMock(),
    )
    model_config = MagicMock()
    model_config.model_dump.return_value = {}
    model_config.default_model = "test-model"
    model_config.pricing = {}
    orchestrator._prepare_inference = AsyncMock(return_value=([], model_config))
    orchestrator._preflight_budget_check = AsyncMock()
    orchestrator._persist_messages = AsyncMock()
    orchestrator._record_metrics = AsyncMock()
    orchestrator._check_budget = AsyncMock()
    orchestrator._log_inference = AsyncMock()

    async def _block(text):
        return False, "blocked"

    events = [
        event
        async for event in orchestrator.generate_stream(
            tenant_id="t1",
            session_id="s1",
            query="q",
            context_chunks=[],
            tenant_config=TenantConfiguration(),
            output_guardrail=_block,
        )
    ]

    assert any(e.get("event") == "guardrail_blocked" for e in events)
    assert not any(e.get("event") == "done" for e in events)
    orchestrator._persist_messages.assert_not_awaited()
