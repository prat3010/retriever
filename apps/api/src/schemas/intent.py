"""Schemas for Scoping Intent Classification (M85.11)."""

from pydantic import BaseModel, Field, field_validator


class ClassifyIntentRequest(BaseModel):
    prompt: str = Field(
        ...,
        min_length=1,
        max_length=16000,
        description="Natural language project description or scoping requirement",
    )
    model: str | None = Field(None, description="Optional LLM model override")
    catalog_context: str | None = Field(
        default=None,
        max_length=12000,
        description="Optional caller-supplied catalog JSON/text used to classify without hardcoded enums",
    )


class ScopingIntentResult(BaseModel):
    engagement_mode: str = Field(
        default="full",
        description="Recommended path ('full' | 'quick' | 'diagnostic')",
    )
    archetype_id: str = Field(
        default="business_multipage",
        description="Recommended archetype identifier",
    )
    base_engine_id: str = Field(
        default="multipage",
        description="Base architecture engine from active catalog (e.g. 'landing' | 'multipage' | 'saas' | 'ai_strategy_audit' | 'standalone_embed')",
    )
    feature_ids: list[str] = Field(
        default_factory=list,
        description="Recommended feature IDs from catalog",
    )
    quick_service_ids: list[str] = Field(
        default_factory=list,
        description="Recommended standalone quick-service IDs when engagement_mode='quick'",
    )
    brand_asset_id: str = Field(
        default="ready",
        description="Recommended brand asset level ('ready' | 'copy' | 'scratch')",
    )
    maintenance_plan_id: str = Field(
        default="standard",
        description="Recommended maintenance tier ('basic' | 'standard' | 'premium' | 'self')",
    )
    target_audience: str = Field(
        default="",
        description="Inferred buyer persona / business industry",
    )
    suggested_timeline: str = Field(
        default="3 to 4 Weeks",
        description="Estimated delivery window",
    )
    confidence_score: float = Field(
        default=0.90,
        ge=0.0,
        le=1.0,
        description="Confidence score between 0.0 and 1.0",
    )
    summary_rationale: str = Field(
        default="",
        description="Technical rationale for the selected architecture",
    )
    retriever_engine_recommended: bool = Field(
        default=False,
        description="Whether Retriever RAG/vector engine is recommended",
    )
    unrecognized_requirements: list[str] = Field(
        default_factory=list,
        description="Any requirements outside standard catalog",
    )

    @field_validator("engagement_mode", mode="before")
    @classmethod
    def _normalize_engagement_mode(cls, value: object) -> str:
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"full", "quick", "diagnostic"}:
                return normalized
        return "full"


class ClassifyIntentResponse(BaseModel):
    success: bool = True
    data: ScopingIntentResult
    model: str
    provider: str
    inputTokens: int = 0
    outputTokens: int = 0
    latencyMs: int = 0
