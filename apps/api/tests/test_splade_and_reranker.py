"""Unit tests for Reranker Microservice (TEI)."""

from unittest.mock import MagicMock, patch

import pytest

from src.adapters.cognitive.tei_reranker_adapter import TeiRerankerAdapter
from src.domain.abstractions.retrieval import SearchResult

# ── 1. Unit Test: TeiRerankerAdapter HTTP Endpoint Calling & Filtering ──────


@pytest.mark.asyncio
@patch("httpx.AsyncClient.post")
async def test_tei_reranker_adapter_success(mock_post):
    """Verify TeiRerankerAdapter sends HTTP POST to TEI service and re-scores candidates."""
    mock_res = MagicMock()
    mock_res.status_code = 200
    mock_res.raise_for_status = MagicMock()
    mock_res.json.return_value = [
        {"index": 1, "score": 0.92},
        {"index": 0, "score": 0.45},
    ]
    mock_post.return_value = mock_res

    adapter = TeiRerankerAdapter(endpoint_url="http://localhost:8080")
    candidates = [
        SearchResult(chunk_id="c0", document_id="d0", content="Text zero", score=0.5),
        SearchResult(chunk_id="c1", document_id="d1", content="Text one", score=0.6),
    ]

    reranked = await adapter.rerank(
        query="test query", candidates=candidates, top_n=2, threshold=0.7
    )

    assert len(reranked) == 1
    assert reranked[0].chunk_id == "c1"
    assert reranked[0].score == 0.92
    assert mock_post.called


@pytest.mark.asyncio
@patch("httpx.AsyncClient.post")
async def test_tei_reranker_adapter_fallback_on_error(mock_post):
    """Verify TeiRerankerAdapter falls back to original candidates when TEI endpoint fails."""
    mock_post.side_effect = Exception("Connection refused")

    adapter = TeiRerankerAdapter(endpoint_url="http://localhost:8080")
    candidates = [
        SearchResult(chunk_id="c0", document_id="d0", content="Text zero", score=0.5),
    ]

    reranked = await adapter.rerank(
        query="test query", candidates=candidates, top_n=1, threshold=0.7
    )

    assert len(reranked) == 1
    assert reranked[0].chunk_id == "c0"
