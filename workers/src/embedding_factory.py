"""Embedding provider selection shared by Celery workers.

The worker must use the same embedding contract as the API:

* ``EMBEDDING_PROVIDER=ollama`` (default) -> local Ollama, ``nomic-embed-text``.
* ``EMBEDDING_PROVIDER=openai`` -> OpenAI, requires ``OPENAI_API_KEY``.
* ``EMBEDDING_PROVIDER=hf`` -> Hugging Face inference API.

Missing credentials raise immediately so a misconfigured worker crashes at
startup instead of leaving documents stuck in ``INDEXING``.
"""

import os

from src.adapters.cognitive.embedding_adapter import OpenAIEmbeddingAdapter
from src.adapters.cognitive.hf_embedding_adapter import HFEmbeddingAdapter
from src.adapters.cognitive.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.domain.abstractions.retrieval import EmbeddingProvider

DEFAULT_PROVIDER = "ollama"
DEFAULT_OLLAMA_MODEL = "nomic-embed-text"
DEFAULT_OPENAI_MODEL = "text-embedding-3-small"
DEFAULT_HF_MODEL = "BAAI/bge-base-en-v1.5"
DEFAULT_DIMENSION = 768


def resolve_dimension() -> int:
    raw = os.environ.get("EMBEDDING_DIMENSION", str(DEFAULT_DIMENSION))
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"EMBEDDING_DIMENSION must be an integer, got {raw!r}") from exc


def build_embedder(
    provider: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
) -> EmbeddingProvider:
    selected = (provider or os.environ.get("EMBEDDING_PROVIDER", DEFAULT_PROVIDER)).lower()

    if selected == "openai":
        key = api_key or os.environ.get("OPENAI_API_KEY", "")
        if not key:
            raise RuntimeError(
                "EMBEDDING_PROVIDER=openai requires OPENAI_API_KEY. "
                "Set it, or use EMBEDDING_PROVIDER=ollama."
            )
        return OpenAIEmbeddingAdapter(
            api_key=key,
            model=model or os.environ.get("EMBEDDING_MODEL", DEFAULT_OPENAI_MODEL),
            dimension=resolve_dimension(),
        )

    if selected == "hf":
        key = api_key or os.environ.get("HF_API_KEY") or os.environ.get("HF_API_TOKEN", "")
        if not key:
            raise RuntimeError(
                "EMBEDDING_PROVIDER=hf requires HF_API_KEY or HF_API_TOKEN."
            )
        return HFEmbeddingAdapter(
            api_key=key,
            model=model or os.environ.get("EMBEDDING_MODEL", DEFAULT_HF_MODEL),
            dimension=resolve_dimension(),
        )

    if selected != "ollama":
        raise RuntimeError(
            f"Unknown EMBEDDING_PROVIDER={selected!r}. Use ollama, openai, or hf."
        )

    return OllamaEmbeddingAdapter(
        base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
        model=model or os.environ.get("EMBEDDING_MODEL", DEFAULT_OLLAMA_MODEL),
    )
