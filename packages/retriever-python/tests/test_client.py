"""Unit tests for Retriever Python Client SDK."""

import json

import httpx
import pytest
from retriever import (
    AsyncRetrieverClient,
    AuthenticationError,
    RetrieverClient,
    SearchResponse,
)


def test_client_init_and_headers():
    client = RetrieverClient(
        api_key="test_api_key_123",
        base_url="http://localhost:8000/",
        tenant_id="tenant-uuid-1",
        user_id="user-uuid-1",
    )
    assert client.base_url == "http://localhost:8000"
    assert client._client.headers["X-API-Key"] == "test_api_key_123"
    assert client._client.headers["Authorization"] == "Bearer test_api_key_123"
    assert client._client.headers["X-User-ID"] == "user-uuid-1"
    client.close()


def test_search_request_formatting(monkeypatch):
    captured_request = {}

    def mock_post(url, json=None, headers=None, **kwargs):
        captured_request["url"] = str(url)
        captured_request["json"] = json
        return httpx.Response(
            status_code=200,
            json={
                "results": [
                    {
                        "chunkId": "c-100",
                        "documentId": "d-200",
                        "content": "ColBERT token-level late interaction",
                        "score": 0.985,
                        "metadata": {"title": "ColBERT Overview"},
                    }
                ],
                "total": 1,
                "latency_ms": 14.5,
                "strategy_used": "hybrid_colbert",
                "cached": False,
            },
        )

    client = RetrieverClient(
        api_key="ret_live_test_key",
        base_url="http://localhost:8000",
        tenant_id="00000000-0000-0000-0000-000000000001",
    )
    monkeypatch.setattr(client._client, "post", mock_post)

    response = client.search(
        "How does ColBERT work?", limit=5, enable_colbert_rerank=True
    )

    assert isinstance(response, SearchResponse)
    assert response.total == 1
    assert response.results[0].chunk_id == "c-100"
    assert response.results[0].score == 0.985
    assert "ColBERT" in response.results[0].content
    assert captured_request["json"]["query"] == "How does ColBERT work?"
    assert captured_request["json"]["reranker_engine"] == "colbert"
    assert captured_request["json"]["limit"] == 5
    client.close()


def test_auth_error_handling(monkeypatch):
    def mock_post_401(*args, **kwargs):
        return httpx.Response(status_code=401, json={"detail": "Unauthorized"})

    client = RetrieverClient(
        api_key="invalid_key",
        base_url="http://localhost:8000",
        tenant_id="00000000-0000-0000-0000-000000000001",
    )
    monkeypatch.setattr(client._client, "post", mock_post_401)

    with pytest.raises(AuthenticationError):
        client.search("test")
    client.close()


@pytest.mark.asyncio
async def test_async_client_lifecycle():
    async with AsyncRetrieverClient(
        api_key="ret_live_test",
        base_url="http://localhost:8000",
        tenant_id="00000000-0000-0000-0000-000000000001",
    ) as client:
        assert client.base_url == "http://localhost:8000"
    assert client._client.is_closed


def test_connector_manifests_sdk(monkeypatch):
    def mock_get(url, **kwargs):
        return httpx.Response(
            status_code=200,
            json={
                "manifests": [
                    {
                        "connector_type": "database_cdc",
                        "name": "Relational Database CDC",
                        "description": "High-watermark CDC",
                        "icon": "database",
                        "supports_incremental": True,
                        "required_parameters": ["host", "database", "user", "tables"],
                        "optional_parameters": {},
                    }
                ],
                "total": 1,
            },
        )

    client = RetrieverClient(
        api_key="ret_live_test_key",
        base_url="http://localhost:8000",
        tenant_id="00000000-0000-0000-0000-000000000001",
    )
    monkeypatch.setattr(client._client, "get", mock_get)

    manifests = client.list_connector_manifests()
    assert len(manifests) == 1
    assert manifests[0].connector_type == "database_cdc"
    assert manifests[0].supports_incremental is True
    client.close()


def test_extract_schematic_and_vision_methods(monkeypatch):
    """Verify synchronous vision methods on RetrieverClient."""

    def mock_post(url, json=None, **kwargs):
        u = str(url)
        if "schematic/extract-text" in u:
            return httpx.Response(
                status_code=200,
                json={
                    "diagram_id": "diag_test_123",
                    "filename": "arch.svg",
                    "width": 1920.0,
                    "height": 1080.0,
                    "elements": [
                        {
                            "element_id": "elem_1",
                            "label": "API Gateway",
                            "element_type": "gateway",
                            "bounding_box": {
                                "ymin": 0.1,
                                "xmin": 0.1,
                                "ymax": 0.3,
                                "xmax": 0.4,
                                "confidence": 0.95,
                            },
                            "confidence": 0.95,
                        }
                    ],
                    "connectors": [],
                    "summary": "Test architecture summary.",
                },
            )
        if "vision/graph/query" in u:
            return httpx.Response(
                status_code=200,
                json={
                    "root_entity": "API Gateway",
                    "nodes": [
                        {
                            "id": "api_gateway",
                            "label": "API Gateway",
                            "node_type": "visual_component",
                            "bounding_box": {
                                "ymin": 0.1,
                                "xmin": 0.1,
                                "ymax": 0.3,
                                "xmax": 0.4,
                                "confidence": 0.95,
                            },
                        }
                    ],
                    "edges": [],
                    "cross_modal_links_count": 0,
                    "triples_count": 1,
                },
            )
        return httpx.Response(status_code=404, text="Not Found")

    client = RetrieverClient(
        api_key="ret_live_test_key",
        base_url="http://localhost:8000",
        tenant_id="00000000-0000-0000-0000-000000000001",
    )
    monkeypatch.setattr(client._client, "post", mock_post)

    diag = client.extract_schematic_text("<svg>...</svg>", "arch.svg")
    assert diag.diagram_id == "diag_test_123"
    assert len(diag.elements) == 1
    assert diag.elements[0].label == "API Gateway"
    assert diag.elements[0].bounding_box.ymin == 0.1

    graph = client.query_multimodal_graph("API Gateway")
    assert graph.root_entity == "API Gateway"
    assert len(graph.nodes) == 1
    client.close()


def test_voice_streaming_url_formatting():
    """Verify WebSocket URL generation for voice streaming."""
    client = RetrieverClient(
        api_key="ret_live_secret",
        base_url="https://api.retriever.run",
        tenant_id="tn_test_voice",
    )
    url = client.get_voice_stream_url(
        session_id="vcs_12345",
        sensitivity=0.75,
        silence_threshold_ms=300,
        voice="warm_conversational",
        speed=1.1,
    )
    assert url.startswith(
        "wss://api.retriever.run/v1/tenants/tn_test_voice/voice/stream/vcs_12345"
    )
    assert "token=ret_live_secret" in url
    assert "sensitivity=0.75" in url
    assert "silence_threshold_ms=300" in url
    assert "voice=warm_conversational" in url
    assert "speed=1.1" in url
    client.close()


def test_canonical_swarm_memory_and_got_endpoints():
    """Verify Python SDK targets real OpenAPI routes and schemas for memory, swarm, and GoT."""
    recorded: list[tuple[str, str, dict | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode()) if request.content else None
        recorded.append((request.method, str(request.url), body))
        if request.url.path.endswith("/memory/nodes"):
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "node_1",
                        "tenant_id": "tn_1",
                        "memory_type": "episodic",
                        "distilled_insight": "Prefer HNSW iterative scan",
                        "importance_score": 0.88,
                        "stability_score": 1.5,
                        "created_at": 1700000000.0,
                    }
                ],
            )
        if request.url.path.endswith("/agentic/swarm/debate"):
            return httpx.Response(
                200,
                json={
                    "debate_id": "deb_9",
                    "winning_consensus": "Adopt HNSW",
                    "consensus_confidence": 0.91,
                    "rounds_completed": 2,
                    "active_roles": ["planner", "forensic_auditor"],
                    "hallucinations_pruned": [],
                    "quorum_reached": True,
                },
            )
        return httpx.Response(200, json={"status": "ok"})

    client = RetrieverClient(
        api_key="ret_live_secret",
        base_url="http://localhost:8000",
        tenant_id="tn_1",
    )
    client._client = httpx.Client(
        base_url="http://localhost:8000",
        transport=httpx.MockTransport(handler),
    )

    nodes = client.query_memory("HNSW", limit=4)
    assert len(nodes) == 1
    assert nodes[0].memory_id == "node_1"
    assert nodes[0].content == "Prefer HNSW iterative scan"

    debate = client.swarm_debate("Choose index", roles=["planner", "auditor"])
    assert debate.consensus_response == "Adopt HNSW"
    assert debate.participating_roles == ["planner", "forensic_auditor"]

    client.get_hierarchical_memory()
    client.distill_got_plan("plan_7", target_tier="L3_SEMANTIC")

    assert recorded[0][0] == "GET"
    assert "/v1/tenants/tn_1/memory/nodes" in recorded[0][1]
    assert recorded[1][1] == "http://localhost:8000/v1/tenants/tn_1/agentic/swarm/debate"
    assert recorded[1][2] == {
        "tenant_id": "tn_1",
        "prompt": "Choose index",
        "active_roles": ["planner", "forensic_auditor"],
        "max_rounds": 2,
    }
    assert recorded[2][1] == "http://localhost:8000/v1/tenants/tn_1/got/memory/hierarchy"
    assert recorded[3][1] == "http://localhost:8000/v1/tenants/tn_1/got/memory/distill"
    assert recorded[3][2] == {"graph_id": "plan_7", "target_layer": "L3_SEMANTIC"}
    client.close()
