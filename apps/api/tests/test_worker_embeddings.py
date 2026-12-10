import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def reset_engine():
    import workers.src.tasks

    workers.src.tasks._engine = None


def _build_engine_mock(chunks):
    mock_conn = AsyncMock()
    mock_engine = MagicMock()
    mock_engine.dispose = AsyncMock()

    mock_ctx = MagicMock()
    mock_ctx.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_ctx.__aexit__ = AsyncMock(return_value=None)
    mock_engine.connect.return_value = mock_ctx
    mock_engine.begin.return_value = mock_ctx

    mock_result = MagicMock()
    mock_result.fetchall.return_value = chunks
    mock_conn.execute = AsyncMock(return_value=mock_result)
    return mock_engine, mock_conn


class _FakeEmbedder:
    def __init__(self, dimension=768):
        self.dimension = dimension
        self.calls = []

    async def embed_batch(self, texts):
        self.calls.append(list(texts))
        return [[0.1] * self.dimension for _ in texts]


@pytest.mark.asyncio
async def test_generate_embeddings_happy_path() -> None:
    from workers.src.tasks import _run_generate_embeddings

    tenant_id = str(uuid.uuid4())
    doc_id = str(uuid.uuid4())
    embedder = _FakeEmbedder()

    mock_engine, mock_conn = _build_engine_mock(
        [
            (str(uuid.uuid4()), "content 1"),
            (str(uuid.uuid4()), "content 2"),
        ]
    )

    with (
        patch("workers.src.tasks.build_embedder", return_value=embedder),
        patch("workers.src.tasks.create_async_engine", return_value=mock_engine),
    ):
        await _run_generate_embeddings(doc_id, tenant_id)

    upsert_calls = [
        call
        for call in mock_conn.execute.call_args_list
        if hasattr(call[0][0], "text")
        and "INSERT INTO vector_records" in call[0][0].text
    ]
    assert len(upsert_calls) == 2

    status_update = any(
        hasattr(call[0][0], "text")
        and "UPDATE documents SET status = 'INDEXED'" in call[0][0].text
        for call in mock_conn.execute.call_args_list
    )
    assert status_update

    cache_delete = any(
        hasattr(call[0][0], "text")
        and "DELETE FROM semantic_cache" in call[0][0].text
        for call in mock_conn.execute.call_args_list
    )
    assert cache_delete
    assert embedder.calls == [["content 1", "content 2"]]


@pytest.mark.asyncio
async def test_generate_embeddings_empty_chunks_marks_indexed() -> None:
    from workers.src.tasks import _run_generate_embeddings

    tenant_id = str(uuid.uuid4())
    doc_id = str(uuid.uuid4())
    mock_engine, mock_conn = _build_engine_mock([])

    with (
        patch("workers.src.tasks.build_embedder", return_value=_FakeEmbedder()),
        patch("workers.src.tasks.create_async_engine", return_value=mock_engine),
    ):
        await _run_generate_embeddings(doc_id, tenant_id)

    assert not any(
        hasattr(call[0][0], "text") and "INSERT INTO vector_records" in call[0][0].text
        for call in mock_conn.execute.call_args_list
    )
    assert any(
        hasattr(call[0][0], "text")
        and "UPDATE documents SET status = 'INDEXED'" in call[0][0].text
        for call in mock_conn.execute.call_args_list
    )


@pytest.mark.asyncio
async def test_generate_embeddings_provider_unavailable_sets_failed() -> None:
    from workers.src.tasks import _run_generate_embeddings

    tenant_id = str(uuid.uuid4())
    doc_id = str(uuid.uuid4())
    mock_engine, mock_conn = _build_engine_mock([(str(uuid.uuid4()), "content")])

    with (
        patch(
            "workers.src.tasks.build_embedder",
            side_effect=RuntimeError("Ollama server is not reachable"),
        ),
        patch("workers.src.tasks.create_async_engine", return_value=mock_engine),
    ):
        with pytest.raises(RuntimeError):
            await _run_generate_embeddings(doc_id, tenant_id)

    failed_calls = [
        call
        for call in mock_conn.execute.call_args_list
        if hasattr(call[0][0], "text")
        and "UPDATE documents SET status = 'FAILED'" in call[0][0].text
    ]
    assert len(failed_calls) == 1
    assert "embedding provider unavailable" in failed_calls[0][0][1]["reason"]


@pytest.mark.asyncio
async def test_generate_embeddings_dimension_mismatch_sets_failed() -> None:
    from workers.src.tasks import _run_generate_embeddings

    tenant_id = str(uuid.uuid4())
    doc_id = str(uuid.uuid4())
    mock_engine, mock_conn = _build_engine_mock([(str(uuid.uuid4()), "content")])

    with (
        patch(
            "workers.src.tasks.build_embedder",
            return_value=_FakeEmbedder(dimension=1536),
        ),
        patch("workers.src.tasks.create_async_engine", return_value=mock_engine),
    ):
        with pytest.raises(RuntimeError, match="embedding dimension mismatch"):
            await _run_generate_embeddings(doc_id, tenant_id)

    assert any(
        hasattr(call[0][0], "text")
        and "UPDATE documents SET status = 'FAILED'" in call[0][0].text
        for call in mock_conn.execute.call_args_list
    )
