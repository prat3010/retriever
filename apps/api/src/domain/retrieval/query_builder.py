from typing import Any

from src.domain.abstractions.config import TenantConfiguration
from src.domain.abstractions.retrieval import SearchQuery


def build_search_query(
    tenantId: str,
    tenant_config: TenantConfiguration,
    payload: Any,
    user_id: str | None = None,
    user_role: str | None = None,
    user_groups: list[str] | None = None,
    *,
    top_k: int | None = None,
    hybrid_alpha: float | None = None,
    enable_lora_adapter: bool | None = None,
    reranker_engine: str | None = None,
    enable_colbert_rerank: bool | None = None,
) -> SearchQuery:
    raw_user_id = user_id or getattr(payload, "user_id", None)
    raw_user_role = user_role or getattr(payload, "user_role", None)
    clean_user_id = raw_user_id if isinstance(raw_user_id, str) else None
    clean_user_role = raw_user_role if isinstance(raw_user_role, str) else None

    resolved_alpha = float(getattr(tenant_config, "hybrid_alpha", 0.7) or 0.7)
    if hybrid_alpha is not None:
        resolved_alpha = hybrid_alpha

    resolved_lora = bool(getattr(tenant_config, "active_lora_adapter", None))
    if enable_lora_adapter is not None:
        resolved_lora = enable_lora_adapter

    resolved_engine = str(getattr(tenant_config, "reranker_engine", "cohere") or "cohere")
    if reranker_engine is not None:
        resolved_engine = reranker_engine

    resolved_colbert = resolved_engine == "colbert"
    if enable_colbert_rerank is not None:
        resolved_colbert = enable_colbert_rerank

    allowed_filter_fields = sorted(
        {
            field
            for extractor in (getattr(tenant_config, "metadata_extractors", None) or [])
            for field in (getattr(extractor, "schema_definition", None) or {})
        }
    )

    return SearchQuery(
        query=payload.query,
        tenant_id=tenantId,
        collection_id=getattr(payload, "collection_id", None),
        user_id=clean_user_id,
        user_role=clean_user_role,
        user_groups=user_groups or [],
        top_k=top_k if top_k is not None else tenant_config.retrieval_settings.top_k,
        filters=payload.filters,
        tags=payload.tags,
        allowed_filter_fields=allowed_filter_fields,
        enable_hybrid=tenant_config.feature_flags.enable_hybrid_search,
        enable_reranking=tenant_config.feature_flags.enable_reranking,
        enable_bm25=tenant_config.bm25_settings.enable_bm25,
        enable_mmr=tenant_config.mmr_settings.enable_mmr,
        enable_query_rewriting=tenant_config.feature_flags.enable_query_rewriting,
        rrf_k=tenant_config.retrieval_settings.rrf_k,
        reranking_threshold=tenant_config.retrieval_settings.reranking_threshold,
        rerank_candidate_multiplier=tenant_config.retrieval_settings.rerank_candidate_multiplier,
        enable_web_search=tenant_config.feature_flags.enable_web_search,
        web_search_provider=tenant_config.retrieval_settings.web_search_provider,
        web_search_api_key=tenant_config.retrieval_settings.web_search_api_key,
        web_search_threshold=tenant_config.retrieval_settings.web_search_threshold,
        web_search_max_results=tenant_config.retrieval_settings.web_search_max_results,
        enable_self_query=tenant_config.feature_flags.enable_self_query,
        enable_query_intent=tenant_config.feature_flags.enable_query_intent,
        enable_graph_search=getattr(
            tenant_config.feature_flags, "enable_graph_rag", False
        ),
        hybrid_alpha=resolved_alpha,
        enable_lora_adapter=resolved_lora,
        reranker_engine=resolved_engine,
        enable_colbert_rerank=resolved_colbert,
    )
