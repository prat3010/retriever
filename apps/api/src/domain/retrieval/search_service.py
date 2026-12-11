"""Hybrid Search Service.

Orchestrates parallel dense vector and sparse keyword searches, merges results
using Reciprocal Rank Fusion (RRF), and optionally refines via cross-encoder
reranking. Depends only on domain abstractions — no infrastructure imports.
"""

import asyncio
import hashlib
import json
import logging
import time
from collections.abc import Callable
from typing import Any
from uuid import uuid4

logger = logging.getLogger(__name__)

from src.domain.abstractions.graph import BaseGraphRepository
from src.domain.abstractions.retrieval import (
    EmbeddingProvider,
    KeywordSearchProvider,
    MetadataFilter,
    QueryIntentClassifier,
    QueryRewriterProvider,
    RerankerProvider,
    SearchMeta,
    SearchQuery,
    SearchResponse,
    SearchResult,
    SelfQueryProvider,
    SemanticCacheProvider,
    VectorSearchProvider,
)
from src.domain.abstractions.web_search import WebSearchProvider


def compute_cache_fingerprint(query: SearchQuery) -> str:
    """Hash every dimension that changes which chunks a query may see.

    The query text is intentionally excluded: it is matched separately so
    semantic similarity still works, while filters and ACLs still scope the
    candidate set.
    """
    filters = []
    for f in query.filters:
        dumped = f.model_dump() if hasattr(f, "model_dump") else dict(f)
        filters.append(
            {
                "field": str(dumped.get("field", "")),
                "operator": str(dumped.get("operator", "")),
                "value": dumped.get("value"),
            }
        )
    filters.sort(key=lambda item: (item["field"], item["operator"], str(item["value"])))

    payload = {
        "tenant_id": query.tenant_id,
        "filters": filters,
        "tags": sorted(query.tags or []),
        "collection_id": query.collection_id or "",
        "user_id": query.user_id or "",
        "user_role": query.user_role or "",
        "user_groups": sorted(query.user_groups or []),
        "enable_acl_filter": query.enable_acl_filter,
        "top_k": query.top_k,
        "enable_hybrid": query.enable_hybrid,
        "enable_bm25": query.enable_bm25,
        "enable_reranking": query.enable_reranking,
        "enable_mmr": query.enable_mmr,
        "enable_graph_search": query.enable_graph_search,
        "enable_self_query": query.enable_self_query,
        "enable_query_rewriting": query.enable_query_rewriting,
        "enable_web_search": query.enable_web_search,
        "reranker_engine": query.reranker_engine,
        "enable_colbert_rerank": query.enable_colbert_rerank,
        "hybrid_alpha": query.hybrid_alpha,
        "fusion_strategy": query.fusion_strategy,
    }
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class HybridSearchService:
    """Core retrieval engine implementing hybrid search with RRF fusion."""

    def __init__(
        self,
        vector_search: VectorSearchProvider,
        keyword_search: KeywordSearchProvider,
        embedder: EmbeddingProvider,
        reranker: RerankerProvider,
        cache_provider: SemanticCacheProvider = None,
        web_search: WebSearchProvider | None = None,
        brave_search: WebSearchProvider | None = None,
        self_query: SelfQueryProvider | None = None,
        query_rewriter: QueryRewriterProvider | None = None,
        query_intent_classifier: QueryIntentClassifier | None = None,
        web_search_factory: Callable[[str, str], WebSearchProvider | None]
        | None = None,
        graph_repository: BaseGraphRepository | None = None,
        colbert_engine: Any | None = None,
        lora_repository: Any | None = None,
    ) -> None:
        self.vector_search = vector_search
        self.keyword_search = keyword_search
        self.embedder = embedder
        self.reranker = reranker
        self.cache_provider = cache_provider
        self.web_search = web_search
        self.brave_search = brave_search
        self.self_query = self_query
        self.query_rewriter = query_rewriter
        self.query_intent_classifier = query_intent_classifier
        self.web_search_factory = web_search_factory
        self.graph_repository = graph_repository
        self.colbert_engine = colbert_engine
        self.lora_repository = lora_repository

    async def search(self, query: SearchQuery) -> SearchResponse:
        """Execute the full hybrid search pipeline with speculative parallel pre-retrieval."""
        start_time = time.monotonic()
        cache_fingerprint = compute_cache_fingerprint(query)

        # Check exact query cache BEFORE speculative pre-retrieval LLM calls
        if self.cache_provider is not None:
            try:
                cached_exact = await self.cache_provider.get_cached_search_by_query_text(
                    query.tenant_id, query.query, cache_fingerprint
                )
                if cached_exact is not None and isinstance(cached_exact, list):
                    duration_ms = (time.monotonic() - start_time) * 1000.0
                    return SearchResponse(
                        query=query.query,
                        results=cached_exact,
                        search_meta=SearchMeta(
                            strategy="exact_cache_hit",
                            total_candidates=len(cached_exact),
                            returned_results=len(cached_exact),
                            duration_ms=round(duration_ms, 2),
                            stages={
                                "embedding_ms": 0.0,
                                "search_ms": 0.0,
                                "fusion_ms": 0.0,
                            },
                        ),
                    )
            except Exception as exc:
                logger.warning(
                    f"Exact query cache lookup failed for tenant '{query.tenant_id}': {exc}"
                )

        # -1. Classify query intent and override top_k / feature flags
        if query.enable_query_intent and self.query_intent_classifier:
            try:
                intent = await self.query_intent_classifier.classify(query.query)
                query.top_k = intent.top_k
                query.enable_hybrid = intent.enable_hybrid
                query.enable_reranking = intent.enable_reranking
                query.enable_web_search = intent.enable_web_search
            except Exception as exc:
                logger.warning(
                    f"Query intent classification failed for query '{query.query[:50]}': {exc}"
                )

        # 0. Speculative pre-retrieval execution: fan-out Self-Query, HyDE, and Raw Query Embedding concurrently
        async def _run_self_query() -> list[MetadataFilter]:
            # Without a tenant metadata schema there is nothing to filter on,
            # and an unconstrained LLM invents fields that hide valid results.
            if (
                query.enable_self_query
                and self.self_query
                and query.allowed_filter_fields
            ):
                return await self._parse_self_query(query.query)
            return []

        async def _run_query_rewriter() -> list[str]:
            if query.enable_query_rewriting and self.query_rewriter:
                try:
                    return await self.query_rewriter.rewrite(query.query)
                except Exception as exc:
                    logger.warning(
                        f"Query rewriting failed for query '{query.query[:50]}': {exc}"
                    )
                    return []
            return []

        embed_duration_ms: float = 0.0

        async def _run_raw_embed() -> tuple[list[float], float]:
            t_emb = time.monotonic()
            try:
                emb = await self.embedder.embed_text(query.query)
                return emb, (time.monotonic() - t_emb) * 1000.0
            except Exception as exc:
                logger.warning(
                    f"Raw query embedding failed for query '{query.query[:50]}': {exc}"
                )
                return [], (time.monotonic() - t_emb) * 1000.0

        sq_res, hyde_res, raw_embed_res = await asyncio.gather(
            _run_self_query(),
            _run_query_rewriter(),
            _run_raw_embed(),
            return_exceptions=True,
        )

        parsed_filters = sq_res if isinstance(sq_res, list) else []
        rewritten_list = hyde_res if isinstance(hyde_res, list) else []
        raw_embedding, embed_duration_ms = (
            raw_embed_res
            if isinstance(raw_embed_res, tuple) and len(raw_embed_res) == 2
            else ([], 0.0)
        )

        if parsed_filters:
            allowed = set(query.allowed_filter_fields)
            parsed_filters = [f for f in parsed_filters if f.field in allowed]
            query.filters = query.filters + parsed_filters

        # Check semantic cache table using raw query embedding
        if self.cache_provider is not None and raw_embedding:
            try:
                cached_results = await self.cache_provider.get_cached_search(
                    query.tenant_id, raw_embedding, cache_fingerprint
                )
                if cached_results is not None:
                    duration_ms = (time.monotonic() - start_time) * 1000.0
                    return SearchResponse(
                        query=query.query,
                        results=cached_results,
                        search_meta=SearchMeta(
                            strategy="semantic_cache_hit",
                            total_candidates=len(cached_results),
                            returned_results=len(cached_results),
                            duration_ms=round(duration_ms, 2),
                            stages={
                                "embedding_ms": round(embed_duration_ms, 2),
                                "search_ms": 0.0,
                                "fusion_ms": 0.0,
                            },
                        ),
                    )
            except Exception as exc:
                logger.warning(
                    f"Semantic cache lookup failed for tenant '{query.tenant_id}': {exc}"
                )

        # Determine target embedding for dense vector search (HyDE rewritten vs raw query)
        query_embedding = raw_embedding
        if rewritten_list:
            embed_query = rewritten_list[0]
            if embed_query != query.query:
                try:
                    t_hyde_emb = time.monotonic()
                    query_embedding = await self.embedder.embed_text(embed_query)
                    embed_duration_ms += (time.monotonic() - t_hyde_emb) * 1000.0
                except Exception as exc:
                    logger.warning(f"HyDE rewritten query embedding failed: {exc}")
                    query_embedding = raw_embedding

        if not query_embedding:
            try:
                t_retry_emb = time.monotonic()
                query_embedding = await self.embedder.embed_text(query.query)
                embed_duration_ms += (time.monotonic() - t_retry_emb) * 1000.0
            except Exception as exc:
                logger.error(
                    f"Query embedding failed for '{query.query[:50]}': {exc}. "
                    "Gracefully degrading to BM25 keyword retrieval."
                )
                query_embedding = []

        # 2b. Optional LoRA residual domain calibration
        if query.enable_lora_adapter and query_embedding:
            try:
                active_lora = (
                    await self.lora_repository.get_active_adapter(
                        query.tenant_id, adapter_type="embedding"
                    )
                    if self.lora_repository is not None
                    else None
                )
                if active_lora and active_lora.weights:
                    from src.domain.embeddings.lora_adapter import LoraEmbeddingAdapter

                    adapter = LoraEmbeddingAdapter(
                        dim=len(query_embedding),
                        rank=active_lora.rank,
                        alpha=active_lora.alpha,
                        weights=active_lora.weights,
                    )
                    query_embedding = adapter.adapt_vector(query_embedding)
                    logger.info(
                        "Applied active embedding LoRA adapter '%s' for tenant '%s'.",
                        active_lora.adapter_id,
                        query.tenant_id,
                    )
                else:
                    logger.info(
                        "LoRA domain adaptation requested for tenant '%s', but no active embedding adapter weights were found.",
                        query.tenant_id,
                    )
            except Exception as exc:
                logger.warning(f"LoRA domain adaptation skipped: {exc}")

        # 3. Fan-out: parallel dense + sparse searches
        t_search_start = time.monotonic()
        search_k = query.top_k * (
            query.rerank_candidate_multiplier if query.enable_reranking else 1
        )
        vector_results, keyword_results = await self._fan_out_search(
            query, query_embedding, search_k
        )
        search_duration_ms = (time.monotonic() - t_search_start) * 1000.0

        # 4. Determine strategy and fuse results
        t_fuse_start = time.monotonic()
        strategy = self._determine_strategy(query, vector_results, keyword_results)
        fused = self._fuse_results(query, strategy, vector_results, keyword_results)

        # 4b. Optional BM25 re-ranking (Stage 2) — re-scores fused candidates
        if query.enable_bm25 and fused:
            from src.domain.retrieval.bm25_reranker import bm25_rerank

            fused = bm25_rerank(query.query, fused)

        # 5. Optional reranking pass
        if query.enable_reranking and fused:
            fused, strategy = await self._apply_reranking(query, fused, strategy)

        # 5b. Optional MMR diversity sampling
        if query.enable_mmr and fused:
            from src.domain.retrieval.mmr import mmr_diversify

            fused = mmr_diversify(fused)

        # 5c. Optional GraphRAG evidence pass
        if query.enable_graph_search and self.graph_repository:
            fused = await self._apply_graph_search_pass(query, fused)

        # 6. Trim to requested limit
        final_results = fused[: query.top_k]
        fuse_duration_ms = (time.monotonic() - t_fuse_start) * 1000.0

        # 7. Web search fallback if scores are low
        if (
            query.enable_web_search
            and self.web_search is not None
            and final_results
            and final_results[0].score < query.web_search_threshold
        ):
            final_results = await self._apply_web_search_fallback(query, final_results)

        elapsed_ms = (time.monotonic() - start_time) * 1000
        response = SearchResponse(
            query=query.query,
            results=final_results,
            search_meta=SearchMeta(
                strategy=strategy,
                total_candidates=len(vector_results) + len(keyword_results),
                returned_results=len(final_results),
                duration_ms=round(elapsed_ms, 2),
                stages={
                    "embedding_ms": round(embed_duration_ms, 2),
                    "search_ms": round(search_duration_ms, 2),
                    "fusion_ms": round(fuse_duration_ms, 2),
                },
            ),
        )

        # 7. Save results to semantic cache if cache provider is set
        if self.cache_provider is not None:
            try:
                await self.cache_provider.cache_search(
                    tenant_id=query.tenant_id,
                    query_text=query.query,
                    query_embedding=query_embedding,
                    results=response.results,
                    fingerprint=cache_fingerprint,
                )
            except Exception as exc:
                logger.warning(
                    f"Failed to write results to semantic cache for tenant '{query.tenant_id}': {exc}"
                )

        return response

    async def _apply_web_search_fallback(
        self,
        query: SearchQuery,
        results: list[SearchResult],
    ) -> list[SearchResult]:
        provider = self._resolve_web_search_provider(query)
        if provider is None:
            return results
        try:
            web_results = await provider.search(
                query.query, query.web_search_max_results
            )
            max_local = max(r.score for r in results)
            for i, wr in enumerate(web_results):
                results.append(
                    SearchResult(
                        chunk_id=f"web_{uuid4().hex[:12]}",
                        document_id="__web__",
                        content=f"[Web: {wr.title}]({wr.url})\n{wr.content}",
                        score=max(0.001, max_local * (0.9 - i * 0.1)),
                    )
                )
            results.sort(key=lambda r: r.score, reverse=True)
            return results[: query.top_k]
        except Exception as exc:
            logger.warning(
                f"Web search fallback failed for query '{query.query[:50]}': {exc}"
            )
            return results

    def _resolve_web_search_provider(
        self, query: SearchQuery
    ) -> WebSearchProvider | None:
        provider_name = query.web_search_provider
        api_key = query.web_search_api_key
        if api_key:
            if self.web_search_factory is not None:
                provider = self.web_search_factory(provider_name, api_key)
                if provider is not None:
                    return provider
            return None
        if provider_name == "brave" and self.brave_search is not None:
            return self.brave_search
        return self.web_search

    async def _parse_self_query(self, query: str) -> list[MetadataFilter]:
        try:
            return await self.self_query.parse_query(query)
        except Exception as exc:
            logger.warning(f"Self-query parsing failed for query '{query[:50]}': {exc}")
            return []

    async def _fan_out_search(
        self,
        query: SearchQuery,
        query_embedding: list[float],
        search_k: int,
    ) -> tuple[list[SearchResult], list[SearchResult]]:
        """Execute vector and keyword searches concurrently with graceful degradation."""
        async def _run_vector() -> list[SearchResult]:
            try:
                return await self.vector_search.search_similar(
                    tenant_id=query.tenant_id,
                    embedding=query_embedding,
                    top_k=search_k,
                    filters=query.filters,
                    tags=query.tags,
                    collection_id=query.collection_id,
                    user_id=query.user_id,
                    user_role=query.user_role,
                    user_groups=query.user_groups,
                    enable_acl_filter=query.enable_acl_filter,
                )
            except Exception as exc:
                logger.warning(
                    f"Vector search leg failed for tenant '{query.tenant_id}': {exc}"
                )
                return []

        async def _run_keyword() -> list[SearchResult]:
            if not (query.enable_hybrid or query.enable_bm25):
                return []
            try:
                return await self.keyword_search.search_keywords(
                    tenant_id=query.tenant_id,
                    query_text=query.query,
                    top_k=search_k,
                    filters=query.filters,
                    tags=query.tags,
                    collection_id=query.collection_id,
                    user_id=query.user_id,
                    user_role=query.user_role,
                    user_groups=query.user_groups,
                    enable_acl_filter=query.enable_acl_filter,
                )
            except Exception as exc:
                logger.warning(
                    f"Keyword search leg failed for tenant '{query.tenant_id}': {exc}"
                )
                return []

        vector_results, keyword_results = await asyncio.gather(
            _run_vector(),
            _run_keyword(),
        )
        return vector_results, keyword_results

    def _determine_strategy(
        self,
        query: SearchQuery,
        vector_results: list[SearchResult],
        keyword_results: list[SearchResult],
    ) -> str:
        """Label the search strategy based on which legs succeeded."""
        if not query.enable_hybrid and not query.enable_bm25:
            return "vector_only"
        if vector_results and keyword_results:
            strat = getattr(query, "fusion_strategy", "convex")
            if strat == "rrf":
                return "hybrid_rrf"
            if strat in ("normalized", "normalized_hybrid"):
                return "normalized_hybrid"
            if (
                hasattr(query, "hybrid_alpha")
                and query.hybrid_alpha is not None
                and 0.0 <= query.hybrid_alpha <= 1.0
            ):
                return "hybrid_convex"
            return "hybrid_rrf"
        if vector_results:
            return "vector_only_degraded"
        if keyword_results:
            return "keyword_only_degraded"
        return "no_results"

    def _fuse_results(
        self,
        query: SearchQuery,
        strategy: str,
        vector_results: list[SearchResult],
        keyword_results: list[SearchResult],
    ) -> list[SearchResult]:
        """Merge result sets using the appropriate fusion strategy."""
        if strategy == "hybrid_convex":
            return self._fuse_convex_hybrid(
                vector_results, keyword_results, getattr(query, "hybrid_alpha", 0.7)
            )
        if strategy == "hybrid_rrf":
            return self._fuse_rrf(vector_results, keyword_results, query.rrf_k)
        if strategy == "normalized_hybrid":
            return self._fuse_normalized_hybrid(
                vector_results, keyword_results, query.rrf_k
            )
        if strategy in ("vector_only", "vector_only_degraded"):
            return vector_results
        if strategy == "keyword_only_degraded":
            return keyword_results
        return []

    def _fuse_convex_hybrid(
        self,
        vector_results: list[SearchResult],
        keyword_results: list[SearchResult],
        alpha: float = 0.7,
    ) -> list[SearchResult]:
        """Apply Calibrated Convex Linear Combination: alpha * DenseNorm + (1-alpha) * SparseNorm."""
        alpha_clamped = max(0.0, min(1.0, float(alpha)))
        scores: dict[str, float] = {}
        best_result: dict[str, SearchResult] = {}

        def _normalize(results: list[SearchResult]) -> dict[str, float]:
            if not results:
                return {}
            min_s = min(r.score for r in results)
            max_s = max(r.score for r in results)
            rng = max_s - min_s
            if rng <= 1e-6:
                return {r.chunk_id: 1.0 for r in results}
            return {r.chunk_id: (r.score - min_s) / rng for r in results}

        norm_vec = _normalize(vector_results)
        norm_kw = _normalize(keyword_results)

        for result in vector_results:
            d_norm = norm_vec.get(result.chunk_id, 0.0)
            scores[result.chunk_id] = (
                scores.get(result.chunk_id, 0.0) + alpha_clamped * d_norm
            )
            if result.chunk_id not in best_result:
                best_result[result.chunk_id] = result

        for result in keyword_results:
            s_norm = norm_kw.get(result.chunk_id, 0.0)
            scores[result.chunk_id] = (
                scores.get(result.chunk_id, 0.0) + (1.0 - alpha_clamped) * s_norm
            )
            if result.chunk_id not in best_result:
                best_result[result.chunk_id] = result

        sorted_ids = sorted(scores.keys(), key=lambda cid: scores[cid], reverse=True)

        return [
            best_result[cid].model_copy(update={"score": round(scores[cid], 6)})
            for cid in sorted_ids
        ]

    def _fuse_rrf(
        self,
        vector_results: list[SearchResult],
        keyword_results: list[SearchResult],
        rrf_k: int,
    ) -> list[SearchResult]:
        """Apply Reciprocal Rank Fusion across two ranked lists.

        RRF(d) = Σ  1 / (k + rank_r(d))  for each ranking r
        """
        scores: dict[str, float] = {}
        best_result: dict[str, SearchResult] = {}

        for rank, result in enumerate(vector_results):
            rrf_score = 1.0 / (rrf_k + rank + 1)
            scores[result.chunk_id] = scores.get(result.chunk_id, 0.0) + rrf_score
            if result.chunk_id not in best_result:
                best_result[result.chunk_id] = result

        for rank, result in enumerate(keyword_results):
            rrf_score = 1.0 / (rrf_k + rank + 1)
            scores[result.chunk_id] = scores.get(result.chunk_id, 0.0) + rrf_score
            if result.chunk_id not in best_result:
                best_result[result.chunk_id] = result

        sorted_ids = sorted(scores.keys(), key=lambda cid: scores[cid], reverse=True)

        return [
            best_result[cid].model_copy(update={"score": round(scores[cid], 6)})
            for cid in sorted_ids
        ]

    def _fuse_normalized_hybrid(
        self,
        vector_results: list[SearchResult],
        keyword_results: list[SearchResult],
        rrf_k: int,
    ) -> list[SearchResult]:
        """Apply Min-Max Normalized Hybrid Fusion across vector and keyword lists."""
        scores: dict[str, float] = {}
        best_result: dict[str, SearchResult] = {}

        def _normalize(results: list[SearchResult]) -> dict[str, float]:
            if not results:
                return {}
            min_s = min(r.score for r in results)
            max_s = max(r.score for r in results)
            rng = max_s - min_s
            if rng <= 1e-6:
                return {r.chunk_id: 1.0 for r in results}
            return {r.chunk_id: (r.score - min_s) / rng for r in results}

        norm_vec = _normalize(vector_results)
        norm_kw = _normalize(keyword_results)

        for rank, result in enumerate(vector_results):
            rrf_score = 1.0 / (rrf_k + rank + 1)
            raw_norm = norm_vec.get(result.chunk_id, 0.5)
            fused_score = 0.7 * rrf_score + 0.3 * (raw_norm / rrf_k)
            scores[result.chunk_id] = scores.get(result.chunk_id, 0.0) + fused_score
            if result.chunk_id not in best_result:
                best_result[result.chunk_id] = result

        for rank, result in enumerate(keyword_results):
            rrf_score = 1.0 / (rrf_k + rank + 1)
            raw_norm = norm_kw.get(result.chunk_id, 0.5)
            fused_score = 0.7 * rrf_score + 0.3 * (raw_norm / rrf_k)
            scores[result.chunk_id] = scores.get(result.chunk_id, 0.0) + fused_score
            if result.chunk_id not in best_result:
                best_result[result.chunk_id] = result

        sorted_ids = sorted(scores.keys(), key=lambda cid: scores[cid], reverse=True)

        return [
            best_result[cid].model_copy(update={"score": round(scores[cid], 6)})
            for cid in sorted_ids
        ]

    async def _apply_reranking(
        self,
        query: SearchQuery,
        candidates: list[SearchResult],
        strategy: str,
    ) -> tuple[list[SearchResult], str]:
        """Apply reranking (ColBERT MaxSim, Cohere, or local Cross-Encoder) with graceful fallback."""
        reranker_engine = getattr(query, "reranker_engine", "cohere")
        enable_colbert = getattr(query, "enable_colbert_rerank", False)

        if enable_colbert or reranker_engine == "colbert":
            try:
                colbert = self.colbert_engine
                if colbert is None:
                    from src.domain.retrieval.colbert_onnx_engine import (
                        NeuralColbertEngine,
                    )

                    colbert = NeuralColbertEngine()

                reranked = colbert.rerank_candidates(
                    query=query.query,
                    candidates=candidates,
                    top_k=query.top_k,
                    threshold=query.reranking_threshold,
                )
                strategy_tag = (
                    "_neural_colbert_maxsim"
                    if getattr(colbert, "is_neural_active", False)
                    else "_colbert_maxsim"
                )
                return reranked, strategy + strategy_tag
            except Exception as exc:
                logger.warning(
                    f"ColBERT MaxSim reranking failed for query '{query.query[:50]}': {exc}"
                )
                return candidates, strategy

        if reranker_engine == "none":
            return candidates, strategy

        try:
            reranked = await self.reranker.rerank(
                query=query.query,
                candidates=candidates,
                top_n=query.top_k,
                threshold=query.reranking_threshold,
            )
            return reranked, strategy + "_reranked"
        except Exception as exc:
            logger.warning(
                f"Reranking leg failed for query '{query.query[:50]}': {exc}"
            )
            return candidates, strategy

    async def _apply_graph_search_pass(
        self,
        query: SearchQuery,
        results: list[SearchResult],
    ) -> list[SearchResult]:
        """Perform GraphRAG triple retrieval and fuse graph evidence into results."""
        if not self.graph_repository or not query.query:
            return results

        terms = [t.strip() for t in query.query.split() if len(t.strip()) > 2]
        graph_triples = []
        for term in terms[:3]:
            try:
                g_res = await self.graph_repository.search_triples(
                    tenant_id=query.tenant_id, entity=term, max_hops=2
                )
                if g_res and g_res.triples:
                    graph_triples.extend(g_res.triples)
            except Exception as exc:
                logger.warning(
                    f"Graph triple search failed for term '{term}' on tenant '{query.tenant_id}': {exc}"
                )

        if not graph_triples:
            return results

        seen_triples: set[tuple[str, str, str]] = set()
        graph_results: list[SearchResult] = []

        for t in graph_triples:
            key = (t.subject.lower(), t.predicate.lower(), t.object.lower())
            if key not in seen_triples:
                seen_triples.add(key)
                graph_results.append(
                    SearchResult(
                        chunk_id=f"graph_{uuid4().hex[:12]}",
                        document_id=t.document_id or "__graph__",
                        content=f"[Graph Evidence] {t.subject} -- {t.predicate} --> {t.object}",
                        score=0.95,
                        metadata={
                            "type": "graph_evidence",
                            "subject": t.subject,
                            "predicate": t.predicate,
                            "object": t.object,
                            "confidence": t.confidence,
                        },
                    )
                )

        return graph_results + results
