"""DP-017: the tenant graph flag reaches SearchQuery on /search and /chat."""

import inspect
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from src.domain.abstractions.config import TenantConfiguration
from src.domain.abstractions.identity import UserContext
from src.domain.retrieval.query_builder import build_search_query
from src.main import app
from src.routers import chat, search

client = TestClient(app)


def _payload():
    return SimpleNamespace(
        query="Who founded Acme?",
        collection_id=None,
        filters=[],
        tags=[],
    )


def test_builder_reads_tenant_graph_flag():
    config = TenantConfiguration()
    config.feature_flags.enable_graph_rag = True
    assert build_search_query("tenant-1", config, _payload()).enable_graph_search is True

    config.feature_flags.enable_graph_rag = False
    assert build_search_query("tenant-1", config, _payload()).enable_graph_search is False


def test_search_and_chat_routes_use_the_shared_builder():
    assert "build_search_query(" in inspect.getsource(search.search_documents)
    assert "_build_search_query(" in inspect.getsource(chat.send_chat_message)


@patch(
    "src.adapters.api.security.identity_provider.validate_token", new_callable=AsyncMock
)
@patch("src.routers.search.config_service.get_tenant_config", new_callable=AsyncMock)
@patch("src.routers.search.search_service.search", new_callable=AsyncMock)
def test_search_router_forwards_graph_flag(mock_search, mock_get_config, mock_validate):
    mock_validate.return_value = UserContext(
        user_id="user_123",
        tenant_id="tenant_123",
        roles=["client"],
        scopes=["document:read"],
    )
    config = TenantConfiguration()
    config.feature_flags.enable_graph_rag = True
    mock_get_config.return_value = config
    mock_search.return_value = MagicMock(
        query="Who founded Acme?",
        results=[],
        search_meta=MagicMock(
            strategy="hybrid", total_candidates=0, returned_results=0, duration_ms=1.0
        ),
    )

    response = client.post(
        "/v1/tenants/tenant_123/search",
        headers={"Authorization": "Bearer ret_live_validtoken.secret"},
        json={"query": "Who founded Acme?"},
    )

    assert response.status_code == 200
    assert mock_search.call_args[0][0].enable_graph_search is True
