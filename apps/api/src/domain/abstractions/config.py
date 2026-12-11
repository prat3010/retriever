from abc import ABC, abstractmethod
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.domain.abstractions.connector import ConnectorConfig
from src.domain.abstractions.experiment import ExperimentConfig


class FeatureFlags(BaseModel):
    enable_hybrid_search: bool = True
    enable_reranking: bool = True
    enable_sse_streaming: bool = True
    enable_web_search: bool = True
    # Self-query asks an LLM to invent metadata filters from free text. Leave
    # it opt-in: an unvalidated hallucinated filter makes valid documents
    # disappear from results.
    enable_self_query: bool = False
    enable_query_rewriting: bool = False
    enable_corrective_retrieval: bool = False
    enable_query_intent: bool = False
    enable_graph_rag: bool = True
    allow_platform_key: bool = False


class ModelPricing(BaseModel):
    input_cost_per_1k: float = 0.0
    output_cost_per_1k: float = 0.0
    currency: str = "USD"


DEFAULT_PRICING: dict[str, ModelPricing] = {
    "openai/gpt-4o": ModelPricing(input_cost_per_1k=2.5, output_cost_per_1k=10.0),
    "openai/gpt-4o-mini": ModelPricing(input_cost_per_1k=0.15, output_cost_per_1k=0.60),
    "gemini-3.6-flash": ModelPricing(input_cost_per_1k=0.075, output_cost_per_1k=0.30),
    "gemini-2.5-flash": ModelPricing(input_cost_per_1k=0.075, output_cost_per_1k=0.30),
    "gemini-1.5-flash": ModelPricing(input_cost_per_1k=0.075, output_cost_per_1k=0.30),
    "gemini-1.5-pro": ModelPricing(input_cost_per_1k=1.25, output_cost_per_1k=5.0),
    "gpt-4o": ModelPricing(input_cost_per_1k=2.5, output_cost_per_1k=10.0),
    "gpt-4o-mini": ModelPricing(input_cost_per_1k=0.15, output_cost_per_1k=0.60),
    "claude-3-5-sonnet-20240620": ModelPricing(
        input_cost_per_1k=3.0, output_cost_per_1k=15.0
    ),
    "claude-3-haiku": ModelPricing(input_cost_per_1k=0.25, output_cost_per_1k=1.25),
}


class AIProviderConfig(BaseModel):
    provider_name: str = "gemini"
    api_key: str | None = None
    base_url: str | None = "https://generativelanguage.googleapis.com/v1beta/openai/"
    default_model: str = "gemini-2.5-flash"
    vision_model: str = "nvidia/nemotron-nano-12b-v2-vl:free"
    fallback_provider: str = ""
    fallback_model: str = ""
    retry_attempts: int = 2
    retry_delay_ms: int = 500
    pricing: dict[str, ModelPricing] = Field(
        default_factory=lambda: dict(DEFAULT_PRICING)
    )


class EmbeddingProviderConfig(BaseModel):
    provider_name: str = "openai"
    api_key: str | None = None
    model_name: str = "text-embedding-004"
    dimension: int = 768


class StorageProviderConfig(BaseModel):
    provider_type: str = "local"
    bucket_name: str | None = None
    local_path: str = "./storage"


class BM25Settings(BaseModel):
    enable_bm25: bool = True
    k1: float = 1.5
    b: float = 0.75
    rerank_top_k: int = 50


class MMRSettings(BaseModel):
    enable_mmr: bool = True
    mmr_lambda: float = 0.7
    mmr_top_k: int = 10


class CorrectiveRetrievalSettings(BaseModel):
    enable_corrective_retrieval: bool = False
    max_retrieval_rounds: int = 2
    confidence_threshold: float = 0.4
    judge_model: str = "openai/gpt-4o"


class QueryIntentSettings(BaseModel):
    enable_query_intent: bool = False
    classifier_model: str = "openai/gpt-4o"


class BudgetSettings(BaseModel):
    daily_cost_budget: float | None = None
    monthly_cost_budget: float | None = None
    hard_limit_action: str = "warn_only"  # "warn_only", "block", "downgrade_free_model"
    free_fallback_model: str = "ollama/qwen2.5:14b"
    currency: str = "USD"


class GatewaySettings(BaseModel):
    primary_model: str = "gemini-2.5-flash"
    fallback_models: list[str] = Field(
        default_factory=lambda: ["openai/gpt-4o-mini", "ollama/qwen2.5:14b"]
    )
    latency_sla_ms: int = 4000
    cooldown_seconds: int = 60
    retry_attempts: int = 2


class RetrievalSettings(BaseModel):
    top_k: int = 10
    rrf_k: int = 60
    reranking_threshold: float = 0.7
    rerank_candidate_multiplier: int = 5
    chunk_size: int = 500
    chunk_overlap: int = 100
    citation_template: str = "[Source: {filename}]"
    summarize_after_turns: int = 15
    web_search_threshold: float = 0.65
    web_search_provider: str = "tavily"
    web_search_api_key: str | None = None
    web_search_max_results: int = 5
    json_schema: dict | None = None


class SecuritySettings(BaseModel):
    enable_rls: bool = True
    api_key_expiration_days: int = 90
    data_retention_ttl_days: int | None = None
    enable_pii_anonymization: bool = False


class RateLimits(BaseModel):
    requests_per_minute: int = 60
    tokens_per_minute: int = 100000


class TenantQuotaSettings(BaseModel):
    max_documents: int | None = None
    max_storage_bytes: int | None = None
    max_monthly_tokens: int | None = None
    max_daily_requests: int | None = None
    soft_limit_percentage: float = 80.0


class ChunkingSettings(BaseModel):
    strategy: Literal["fixed_window", "recursive", "semantic"] = "fixed_window"
    chunk_size: int = 500
    chunk_overlap: int = 100
    semantic_threshold: float = 0.95
    enable_hierarchical: bool = False
    hierarchical_group_size: int = 5


class MetadataExtractorConfig(BaseModel):
    name: str
    extractor_type: Literal["regex", "llm"]
    pattern: str | None = None
    schema_definition: dict[str, Any] | None = None


class GuardrailConfig(BaseModel):
    name: str
    guard_type: Literal["pii_regex", "llm_safety"]
    patterns: list[str] | None = None
    llm_prompt_template: str | None = None


class GraphSettings(BaseModel):
    graph_engine: Literal["postgres", "neo4j", "auto"] = "postgres"
    max_hops: int = 2
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password"


class EvaluationSettings(BaseModel):
    enable_online_tracing: bool = True
    online_sample_rate: float = 0.2
    hallucination_threshold: float = 0.2


class TenantConfiguration(BaseModel):
    tenant_id: str | None = None
    feature_flags: FeatureFlags = Field(default_factory=FeatureFlags)
    ai_provider: AIProviderConfig = Field(default_factory=AIProviderConfig)
    embedding_provider: EmbeddingProviderConfig = Field(
        default_factory=EmbeddingProviderConfig
    )
    storage_provider: StorageProviderConfig = Field(
        default_factory=StorageProviderConfig
    )
    retrieval_settings: RetrievalSettings = Field(default_factory=RetrievalSettings)
    bm25_settings: BM25Settings = Field(default_factory=BM25Settings)
    mmr_settings: MMRSettings = Field(default_factory=MMRSettings)
    corrective_retrieval_settings: CorrectiveRetrievalSettings = Field(
        default_factory=CorrectiveRetrievalSettings
    )
    query_intent_settings: QueryIntentSettings = Field(
        default_factory=QueryIntentSettings
    )
    graph_settings: GraphSettings = Field(default_factory=GraphSettings)
    evaluation_settings: EvaluationSettings = Field(default_factory=EvaluationSettings)
    budget_settings: BudgetSettings = Field(default_factory=BudgetSettings)
    gateway_settings: GatewaySettings = Field(default_factory=GatewaySettings)
    security_settings: SecuritySettings = Field(default_factory=SecuritySettings)
    rate_limits: RateLimits = Field(default_factory=RateLimits)
    quota_settings: TenantQuotaSettings = Field(default_factory=TenantQuotaSettings)
    chunking_settings: ChunkingSettings = Field(default_factory=ChunkingSettings)
    metadata_extractors: list[MetadataExtractorConfig] = Field(default_factory=list)
    guardrails: list[GuardrailConfig] = Field(default_factory=list)
    experiments: list[ExperimentConfig] = Field(default_factory=list)
    connectors: list[ConnectorConfig] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True)

    def redact_secrets(self) -> "TenantConfiguration":
        """Return a copy of the configuration with sensitive credentials masked."""
        copied = self.model_copy(deep=True)
        if copied.ai_provider.api_key is not None:
            copied.ai_provider.api_key = "********"
        if copied.embedding_provider.api_key is not None:
            copied.embedding_provider.api_key = "********"
        return copied


class ConfigRegistry(ABC):
    @abstractmethod
    async def get_raw_config(self, tenant_id: str | None) -> dict[str, Any] | None:
        """Retrieve raw configuration dictionary from database."""
        pass

    @abstractmethod
    async def save_raw_config(
        self, tenant_id: str | None, config_data: dict[str, Any]
    ) -> None:
        """Persist raw configuration dictionary to database."""
        pass


class ConfigCache(ABC):
    @abstractmethod
    async def get_cached_config(self, tenant_id: str) -> TenantConfiguration | None:
        """Fetch cached tenant configurations, returning None if cache misses."""
        pass

    @abstractmethod
    async def set_cached_config(
        self, tenant_id: str, config: TenantConfiguration
    ) -> None:
        """Cache configuration parameters with TTL boundary."""
        pass

    @abstractmethod
    async def get_cached_global_config(self) -> TenantConfiguration | None:
        """Fetch cached global configurations, returning None if cache misses."""
        pass

    @abstractmethod
    async def set_cached_global_config(self, config: TenantConfiguration) -> None:
        """Cache global configurations with TTL."""
        pass

    @abstractmethod
    async def invalidate_config(self, tenant_id: str) -> None:
        """Invalidate the cached tenant configuration parameters immediately."""
        pass

    @abstractmethod
    async def invalidate_global_config(self) -> None:
        """Invalidate the cached global configuration parameters immediately."""
        pass
