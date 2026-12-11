from abc import ABC, abstractmethod
from typing import Any, Literal

from pydantic import BaseModel, Field

Operator = Literal[
    "eq",
    "neq",
    "in",
    "gt",
    "gte",
    "lt",
    "lte",
    "exists",
    "contains",
    "regex",
]


class MetadataFilter(BaseModel):
    field: str
    operator: Operator
    value: Any = None


class SearchQuery(BaseModel):
    query: str
    tenant_id: str
    collection_id: str | None = None
    user_id: str | None = None
    user_role: str | None = None
    user_groups: list[str] = Field(default_factory=list)
    enable_acl_filter: bool = True
    top_k: int = 10
    filters: list[MetadataFilter] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    # Metadata fields the tenant actually extracts. Self-query filters for any
    # other field are hallucinations and must never be applied.
    allowed_filter_fields: list[str] = Field(default_factory=list)
    enable_hybrid: bool = True
    enable_reranking: bool = True
    enable_self_query: bool = False
    enable_bm25: bool = False
    enable_mmr: bool = False
    enable_query_rewriting: bool = False
    enable_query_intent: bool = False
    enable_graph_search: bool = False
    rrf_k: int = 60
    reranking_threshold: float = 0.7
    rerank_candidate_multiplier: int = 5
    enable_web_search: bool = False
    web_search_provider: str = "tavily"
    web_search_api_key: str | None = None
    web_search_threshold: float = 0.65
    web_search_max_results: int = 5
    hybrid_alpha: float = 0.7
    fusion_strategy: str = "convex"
    enable_sparse_engine: bool = True
    enable_lora_adapter: bool = False
    lora_adapter_id: str | None = None
    reranker_engine: str = "cohere"
    enable_colbert_rerank: bool = False


class SearchResult(BaseModel):
    chunk_id: str
    document_id: str
    content: str
    score: float
    metadata: dict[str, Any] = Field(default_factory=dict)


class SearchMeta(BaseModel):
    strategy: str
    total_candidates: int
    returned_results: int
    duration_ms: float
    stages: dict[str, float] | None = None


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]
    search_meta: SearchMeta


class VectorSearchProvider(ABC):
    @abstractmethod
    async def search_similar(
        self,
        tenant_id: str,
        embedding: list[float],
        top_k: int,
        filters: list[MetadataFilter],
        tags: list[str],
        collection_id: str | None = None,
        user_id: str | None = None,
        user_role: str | None = None,
        user_groups: list[str] | None = None,
        enable_acl_filter: bool = True,
    ) -> list[SearchResult]:
        pass


class KeywordSearchProvider(ABC):
    @abstractmethod
    async def search_keywords(
        self,
        tenant_id: str,
        query_text: str,
        top_k: int,
        filters: list[MetadataFilter],
        tags: list[str],
        collection_id: str | None = None,
        user_id: str | None = None,
        user_role: str | None = None,
        user_groups: list[str] | None = None,
        enable_acl_filter: bool = True,
    ) -> list[SearchResult]:
        pass


class EmbeddingProvider(ABC):
    @abstractmethod
    async def embed_text(self, text: str) -> list[float]:
        pass

    @abstractmethod
    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        pass


class RerankerProvider(ABC):
    @abstractmethod
    async def rerank(
        self,
        query: str,
        candidates: list[SearchResult],
        top_n: int,
        threshold: float,
    ) -> list[SearchResult]:
        pass


class SemanticCacheProvider(ABC):
    @abstractmethod
    async def get_cached_search(
        self,
        tenant_id: str,
        query_embedding: list[float],
        fingerprint: str = "",
    ) -> list[SearchResult] | None:
        pass

    async def get_cached_search_by_query_text(
        self,
        tenant_id: str,
        query_text: str,
        fingerprint: str = "",
    ) -> list[SearchResult] | None:
        return None

    @abstractmethod
    async def cache_search(
        self,
        tenant_id: str,
        query_text: str,
        query_embedding: list[float],
        results: list[SearchResult],
        fingerprint: str = "",
    ) -> None:
        pass

    async def purge_tenant_cache(self, tenant_id: str) -> int:
        return 0

    async def purge_document_cache(self, tenant_id: str, document_id: str) -> int:
        return 0

    async def get_tenant_cache_stats(self, tenant_id: str) -> dict[str, Any]:
        return {"total_vectors": 0}


class SelfQueryProvider(ABC):
    @abstractmethod
    async def parse_query(self, query: str) -> list[MetadataFilter]:
        pass


class QueryRewriterProvider(ABC):
    @abstractmethod
    async def rewrite(self, query: str) -> list[str]:
        pass


class CorrectiveRetrievalDecision(BaseModel):
    status: Literal["CORRECT", "AMBIGUOUS", "INCORRECT"] = "CORRECT"
    needs_re_retrieval: bool = False
    needs_web_search: bool = False
    confidence_score: float = 0.0
    reason: str = ""
    reformulated_query: str | None = None
    refined_chunks: list[SearchResult] = Field(default_factory=list)


class CorrectiveRetrievalProvider(ABC):
    @abstractmethod
    async def evaluate_response(
        self,
        query: str,
        response: str,
        context_chunks: list[SearchResult],
    ) -> CorrectiveRetrievalDecision:
        pass

    @abstractmethod
    async def evaluate_candidates(
        self,
        query: str,
        candidates: list[SearchResult],
        upper_threshold: float = 0.75,
        lower_threshold: float = 0.40,
    ) -> CorrectiveRetrievalDecision:
        pass


class QueryIntent(BaseModel):
    top_k: int = 10
    enable_hybrid: bool = True
    enable_reranking: bool = True
    enable_web_search: bool = False


class QueryIntentClassifier(ABC):
    @abstractmethod
    async def classify(self, query: str) -> QueryIntent:
        pass
