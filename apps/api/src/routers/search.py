"""Search routes."""

from fastapi import APIRouter, Depends, Header, Security, status

from src.adapters.api.security import (
    get_current_user,
    resolve_acl_identity,
    verify_scopes,
    verify_tenant_isolation,
)
from src.adapters.telemetry.rate_limiter_dep import rate_limit
from src.container import config_service, search_service
from src.domain.abstractions.identity import UserContext
from src.domain.retrieval.experiment_service import apply_overrides, assign_variant
from src.domain.retrieval.query_builder import build_search_query
from src.schemas.search import (
    SearchMetaResponse,
    SearchRequest,
    SearchResponseDto,
    SearchResultItem,
    SearchStages,
)

router = APIRouter(tags=["Search"])


import re

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I
)


@router.post(
    "/v1/tenants/{tenantId}/search",
    status_code=status.HTTP_200_OK,
    response_model=SearchResponseDto,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["document:read"]),
        Depends(rate_limit(scope="search", max_requests=120)),
    ],
)
async def search_documents(
    tenantId: str,
    payload: SearchRequest,
    x_user_id: str | None = Header(None, alias="X-User-ID"),
    user_context: UserContext = Depends(get_current_user),
) -> SearchResponseDto:
    """Execute hybrid search across tenant document vectors and keyword indexes."""
    resolved_tenant_id = (
        user_context.tenant_id if not _UUID_RE.match(tenantId) else tenantId
    )
    # ACL identity comes from the verified credential only. X-User-Role is
    # ignored, and X-User-ID must resolve inside the authenticated tenant.
    acl_user_id, acl_role = await resolve_acl_identity(user_context, x_user_id)
    tenant_config = await config_service.get_tenant_config(resolved_tenant_id)

    if tenant_config.experiments:
        for exp in tenant_config.experiments:
            if exp.status == "active":
                variant = assign_variant(user_id=acl_user_id, experiment=exp)
                if variant:
                    tenant_config = apply_overrides(tenant_config, variant)
                    break

    raw_alpha = getattr(tenant_config, "hybrid_alpha", 0.7)
    resolved_alpha = float(raw_alpha) if isinstance(raw_alpha, int | float) else 0.7
    if payload.hybrid_alpha is not None:
        resolved_alpha = payload.hybrid_alpha

    raw_lora = getattr(tenant_config, "active_lora_adapter", None)
    resolved_lora = bool(raw_lora) if isinstance(raw_lora, str | bool) else False
    if payload.enable_lora_adapter is not None:
        resolved_lora = payload.enable_lora_adapter

    raw_engine = getattr(tenant_config, "reranker_engine", "cohere")
    resolved_engine = str(raw_engine) if isinstance(raw_engine, str) else "cohere"
    if payload.reranker_engine is not None:
        resolved_engine = payload.reranker_engine

    resolved_colbert = resolved_engine == "colbert"
    if payload.enable_colbert_rerank is not None:
        resolved_colbert = payload.enable_colbert_rerank

    query = build_search_query(
        resolved_tenant_id,
        tenant_config,
        payload,
        user_id=acl_user_id,
        user_role=acl_role,
        user_groups=user_context.groups,
        top_k=payload.limit,
        hybrid_alpha=resolved_alpha,
        enable_lora_adapter=resolved_lora,
        reranker_engine=resolved_engine,
        enable_colbert_rerank=resolved_colbert,
    )

    response = await search_service.search(query)
    return SearchResponseDto(
        query=response.query,
        results=[
            SearchResultItem(
                chunkId=r.chunk_id,
                documentId=r.document_id,
                content=r.content,
                score=r.score,
                metadata=r.metadata,
            )
            for r in response.results
        ],
        searchMeta=SearchMetaResponse(
            strategy=response.search_meta.strategy,
            totalCandidates=response.search_meta.total_candidates,
            returnedResults=response.search_meta.returned_results,
            durationMs=response.search_meta.duration_ms,
            stages=(
                SearchStages(
                    embeddingMs=response.search_meta.stages.get("embedding_ms", 0.0),
                    searchMs=response.search_meta.stages.get("search_ms", 0.0),
                    fusionMs=response.search_meta.stages.get("fusion_ms", 0.0),
                )
                if response.search_meta.stages
                else None
            ),
        ),
    )
