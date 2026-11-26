import numpy as np

from src.domain.embeddings.lora_adapter import (
    ContrastiveTrainer,
    LoraAdapterConfig,
    LoraEmbeddingAdapter,
)


def test_lora_adapter_initialization_identity():
    dim = 64
    adapter = LoraEmbeddingAdapter(dim=dim, rank=8)

    # Initial state should act as identity mapping (B=0)
    vec = np.random.randn(dim).astype(np.float32)
    vec_norm = (vec / np.linalg.norm(vec)).tolist()

    adapted = adapter.adapt_vector(vec_norm)
    assert np.allclose(vec_norm, adapted, atol=1e-5)


def test_lora_contrastive_training():
    dim = 32
    adapter = LoraEmbeddingAdapter(dim=dim, rank=4)
    trainer = ContrastiveTrainer(
        LoraAdapterConfig(dim=dim, rank=4, learning_rate=0.01, epochs=10)
    )

    rng = np.random.default_rng(42)
    queries = [rng.standard_normal(dim).tolist() for _ in range(8)]
    # Positives are correlated with queries + small noise
    positives = [
        (np.array(q) + 0.1 * rng.standard_normal(dim)).tolist() for q in queries
    ]

    loss = trainer.train(queries, positives, adapter, epochs=10, lr=0.01)
    assert loss >= 0.0

    state = adapter.state_dict()
    assert "matrix_a" in state
    assert "matrix_b" in state

    new_adapter = LoraEmbeddingAdapter(dim=dim, rank=4, weights=state)
    adapted_orig = adapter.adapt_vector(queries[0])
    adapted_new = new_adapter.adapt_vector(queries[0])
    assert np.allclose(adapted_orig, adapted_new, atol=1e-6)


async def test_hybrid_search_applies_persisted_lora_weights():
    """Verify HybridSearchService loads active tenant LoRA weights and shifts the query vector."""
    import uuid
    from unittest.mock import AsyncMock, MagicMock

    from src.adapters.database.tenant_lora_repository import SqlTenantLoraRepository
    from src.domain.abstractions.retrieval import SearchQuery
    from src.domain.abstractions.serverless_gpu import LoraAdapterMetadata
    from src.domain.retrieval.search_service import HybridSearchService

    dim = 16
    rng = np.random.default_rng(7)
    raw_q = rng.standard_normal(dim).tolist()
    queries = [raw_q for _ in range(4)]
    positives = [(np.array(raw_q) + 0.15 * rng.standard_normal(dim)).tolist() for _ in range(4)]

    trained = LoraEmbeddingAdapter(dim=dim, rank=4, alpha=16.0)
    trainer = ContrastiveTrainer(LoraAdapterConfig(dim=dim, rank=4, learning_rate=0.05, epochs=5))
    trainer.train(queries, positives, trained, epochs=5, lr=0.05)
    weights = trained.state_dict()

    tenant_id = str(uuid.uuid4())
    repo = SqlTenantLoraRepository(enable_db=False)
    await repo.register_adapter(
        tenant_id,
        LoraAdapterMetadata(
            adapter_id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            name="domain-embed-lora",
            artifact_uri="postgres://weights",
            rank=4,
            alpha=16.0,
            adapter_type="embedding",
            is_active=True,
            weights=weights,
        ),
    )

    captured_vectors: list[list[float]] = []

    async def fake_search_similar(*args, **kwargs):
        vec = kwargs["embedding"] if "embedding" in kwargs else args[1]
        captured_vectors.append(vec)
        return []

    mock_vector = MagicMock()
    mock_vector.search_similar = AsyncMock(side_effect=fake_search_similar)
    mock_keyword = MagicMock()
    mock_keyword.search_keywords = AsyncMock(return_value=[])
    mock_embedder = MagicMock()
    mock_embedder.embed_text = AsyncMock(return_value=list(raw_q))
    mock_reranker = MagicMock()

    service = HybridSearchService(
        vector_search=mock_vector,
        keyword_search=mock_keyword,
        embedder=mock_embedder,
        reranker=mock_reranker,
        lora_repository=repo,
    )

    await service.search(
        SearchQuery(
            tenant_id=tenant_id,
            query="architecture domain query",
            enable_hybrid=False,
            enable_bm25=False,
            enable_lora_adapter=True,
        )
    )

    assert len(captured_vectors) == 1
    assert not np.allclose(captured_vectors[0], raw_q, atol=1e-4)
    assert np.allclose(captured_vectors[0], trained.adapt_vector(raw_q), atol=1e-5)
