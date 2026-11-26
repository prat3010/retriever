"""Neural ONNX ColBERT Late-Interaction MaxSim Engine (M124).

Implements authentic contextual token-level late interaction:
    MaxSim(Q, D) = (1 / |Q|) * Σ_{q in Q} max_{d in D} (E_Q(q) · E_D(d)^T)

Supports lightweight in-process ONNX execution via FastEmbed LateInteractionTextEmbedding.
Includes seamless zero-dependency fallback to BatchColbertMaxSimEngine when running
in minimal environments or without pre-warmed weights.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from src.domain.abstractions.retrieval import SearchResult
from src.domain.abstractions.tokenizer import load_colbert_model
from src.domain.retrieval.colbert_engine import (
    BatchColbertMaxSimEngine,
    compute_colbert_maxsim,
    tokenize_technical_terms,
)

logger = logging.getLogger(__name__)


def _compute_embedding_maxsim(q_embeddings: Any, d_embeddings: Any) -> float:
    """Compute MaxSim(Q, D) = mean_{q in Q} max_{d in D} (q · d) without numpy."""
    q_rows = [[float(x) for x in row] for row in q_embeddings]
    d_rows = [[float(x) for x in row] for row in d_embeddings]
    if not q_rows or not d_rows:
        return 0.0
    max_sims = [
        max(sum(qv * dv for qv, dv in zip(q_row, d_row, strict=False)) for d_row in d_rows)
        for q_row in q_rows
    ]
    return float(sum(max_sims) / len(max_sims))


class NeuralColbertEngine:
    """Hardware-aware, ONNX-accelerated ColBERT MaxSim reranking engine."""

    def __init__(
        self,
        model_name: str = "colbert-ir/colbertv2.0",
        dim: int = 128,
        prefer_neural: bool = False,
        require_neural: bool = False,
        neural_model: Any | None = None,
        maxsim_fn: Callable[[Any, Any], float] | None = None,
    ) -> None:
        self.model_name = model_name
        self.dim = dim
        self.prefer_neural = prefer_neural
        self.require_neural = require_neural
        self._neural_model: Any | None = neural_model
        self._maxsim_fn = maxsim_fn or _compute_embedding_maxsim
        self._fallback_engine = BatchColbertMaxSimEngine(dim=dim)
        self._is_neural = neural_model is not None

        if (prefer_neural or require_neural) and neural_model is None:
            self._try_load_neural_model()
            if require_neural and not self._is_neural:
                raise RuntimeError(
                    f"ENABLE_NEURAL_COLBERT=true requires fastembed and model '{model_name}', but weights could not be loaded."
                )

    def _try_load_neural_model(self) -> None:
        """Attempt to lazily load ONNX ColBERT embedding model via adapter loader."""
        try:
            model = load_colbert_model(self.model_name)
            if model is not None:
                self._neural_model = model
                self._is_neural = True
                logger.info(
                    "Neural ONNX ColBERT model '%s' loaded successfully.",
                    self.model_name,
                )
            else:
                self._neural_model = None
                self._is_neural = False
        except Exception as exc:
            logger.debug(
                "Neural ColBERT model '%s' unavailable (%s). Using deterministic MaxSim hash engine.",
                self.model_name,
                exc,
            )
            self._neural_model = None
            self._is_neural = False

    @property
    def is_neural(self) -> bool:
        return self._is_neural

    @property
    def is_neural_active(self) -> bool:
        """Return True if running authentic neural ONNX weights."""
        return self._is_neural

    def score_pair(self, query: str, document_text: str) -> float:
        """Compute late-interaction MaxSim score between query and a document."""
        if self._is_neural and self._neural_model is not None:
            try:
                q_embeddings = next(iter(self._neural_model.embed([query])))
                d_embeddings = next(iter(self._neural_model.embed([document_text])))
                return self._maxsim_fn(q_embeddings, d_embeddings)
            except Exception as exc:
                logger.debug(
                    "Neural MaxSim score_pair failed: %s, falling back to lexical MaxSim", exc
                )

        # Fallback to deterministic lexical token MaxSim
        q_tokens = tokenize_technical_terms(query)
        d_tokens = tokenize_technical_terms(document_text)
        return compute_colbert_maxsim(q_tokens, d_tokens)

    def rerank_candidates(
        self,
        query: str,
        candidates: list[SearchResult],
        top_k: int = 10,
        threshold: float = 0.0,
    ) -> list[SearchResult]:
        """Rerank candidate SearchResults using ColBERT token-level late-interaction."""
        if not candidates or not query.strip():
            return candidates[:top_k]

        if self._is_neural and self._neural_model is not None:
            try:
                doc_texts = [c.content for c in candidates]
                q_embeddings = next(iter(self._neural_model.embed([query])))
                d_embeddings_list = list(self._neural_model.embed(doc_texts))

                scored_candidates: list[SearchResult] = []
                for idx, c in enumerate(candidates):
                    neural_score = self._maxsim_fn(
                        q_embeddings, d_embeddings_list[idx]
                    )

                    # Blend neural late-interaction score with upstream retrieval score
                    blended = 0.85 * neural_score + 0.15 * min(1.0, c.score)
                    if blended >= threshold:
                        scored_candidates.append(
                            c.model_copy(update={"score": round(blended, 4)})
                        )

                scored_candidates.sort(key=lambda x: x.score, reverse=True)
                return scored_candidates[:top_k]
            except Exception as exc:
                logger.debug(
                    "Neural rerank_candidates failed: %s, falling back to hash", exc
                )

        # Fallback path using batch deterministic MaxSim
        q_tokens = tokenize_technical_terms(query)
        doc_token_batches = [tokenize_technical_terms(c.content) for c in candidates]
        scores = self._fallback_engine.batch_maxsim(q_tokens, doc_token_batches)

        reranked: list[SearchResult] = []
        for c, s in zip(candidates, scores, strict=False):
            blended = 0.85 * s + 0.15 * min(1.0, c.score)
            if blended >= threshold:
                reranked.append(c.model_copy(update={"score": round(blended, 4)}))

        reranked.sort(key=lambda x: x.score, reverse=True)
        return reranked[:top_k]
