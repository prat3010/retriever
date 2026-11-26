"""Admin API routes."""

import logging
import uuid
from typing import Any

logger = logging.getLogger(__name__)

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from pydantic import BaseModel, Field

from src.adapters.api.security import verify_admin_key
from src.container import (
    audit_logger,
    config_service,
)
from src.schemas.graph import (
    CommunityDetectRequest,
    CommunityDetectResponse,
    CommunitySummaryDTO,
    GraphCapabilitiesResponse,
    GraphEngineSwitchRequest,
    GraphQueryRequest,
    GraphQueryResponse,
    GraphSummaryResponse,
)

router = APIRouter()

@router.get(
    "/tenants/{tenantId}/graph/capabilities",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=GraphCapabilitiesResponse,
)
async def get_graph_capabilities(tenantId: str) -> GraphCapabilitiesResponse:
    """Check hardware RAM profile, supported graph engines, and active status."""
    import sys

    from src.config import InfraCapabilities
    from src.container import container

    infra = InfraCapabilities.detect()
    config = await config_service.get_tenant_config(tenantId)
    active_engine = config.graph_settings.graph_engine

    neo4j_online = False
    if hasattr(container.graph_repository, "is_online"):
        try:
            neo4j_online = await container.graph_repository.is_online()
        except Exception:
            neo4j_online = False

    if not infra.neo4j_viable:
        return GraphCapabilitiesResponse(
            machine_profile="oracle_vm_lean",
            supported_engines=["postgres"],
            active_engine="postgres",
            neo4j_status="unsupported",
            message="Neo4j engine is disabled on LEAN Oracle VM to safeguard RAM (< 2 GB). Running PostgreSQL Recursive SQL.",
        )

    profile_name = "expanded_vps" if "linux" in sys.platform.lower() else "macbook"
    message = (
        "Dual-engine support active. Neo4j is online and active."
        if neo4j_online
        else "Dual-engine support active. Neo4j is offline; queries fall back seamlessly to PostgreSQL Recursive CTEs."
    )
    return GraphCapabilitiesResponse(
        machine_profile=profile_name,
        supported_engines=["postgres", "neo4j"],
        active_engine=active_engine,
        neo4j_status="online" if neo4j_online else "offline",
        message=message,
    )


@router.post(
    "/tenants/{tenantId}/graph/engine",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def switch_graph_engine(
    tenantId: str, payload: GraphEngineSwitchRequest
) -> dict[str, Any]:
    """1-Click switch active graph engine ('postgres' | 'neo4j')."""
    from src.config import InfraCapabilities

    infra = InfraCapabilities.detect()
    if payload.engine == "neo4j" and not infra.neo4j_viable:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Neo4j engine cannot be activated on LEAN Oracle VM (RAM < 2GB limit).",
        )

    if payload.engine not in ["postgres", "neo4j"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid graph engine '{payload.engine}'. Allowed: postgres, neo4j.",
        )

    config = await config_service.get_tenant_config(tenantId)
    config.graph_settings.graph_engine = payload.engine
    await config_service.update_tenant_config(tenantId, config)

    await audit_logger.write(
        tenantId, "graph.engine_switched", f"Switched graph engine to {payload.engine}"
    )
    return {"tenantId": tenantId, "activeEngine": payload.engine, "status": "updated"}


@router.get(
    "/tenants/{tenantId}/graph",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=GraphSummaryResponse,
)
async def get_graph_summary(tenantId: str) -> GraphSummaryResponse:
    """Retrieve tenant knowledge graph statistics."""
    from src.container import container

    summary = await container.graph_repository.get_graph_summary(tenantId)
    return GraphSummaryResponse(
        tenant_id=summary["tenant_id"],
        total_triples=summary["total_triples"],
        unique_entities=summary.get("unique_entities", 0),
        storage_engine=summary.get("storage_engine", "postgres"),
        neo4j_status=summary.get("neo4j_status"),
    )


@router.post(
    "/tenants/{tenantId}/graph/query",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=GraphQueryResponse,
)
async def query_knowledge_graph(
    tenantId: str, payload: GraphQueryRequest
) -> GraphQueryResponse:
    """Execute multi-hop entity graph query."""
    from src.container import container

    res = await container.graph_repository.search_triples(
        tenant_id=tenantId,
        entity=payload.entity,
        max_hops=payload.max_hops,
    )
    return GraphQueryResponse(
        root_entity=res.root_entity,
        max_hops=res.max_hops,
        triples=res.triples,
        connected_entities=res.connected_entities,
    )


@router.delete(
    "/tenants/{tenantId}/graph/triples/{tripleId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def delete_graph_triple(tenantId: str, tripleId: str) -> dict[str, Any]:
    """Delete a single knowledge graph triple."""
    from src.container import container

    deleted = await container.graph_repository.delete_triple(tenantId, tripleId)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Triple '{tripleId}' not found.",
        )
    return {"tenantId": tenantId, "tripleId": tripleId, "status": "deleted"}


@router.post(
    "/tenants/{tenantId}/graph/communities/detect",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=CommunityDetectResponse,
)
async def detect_graph_communities(
    tenantId: str, payload: CommunityDetectRequest
) -> CommunityDetectResponse:
    """Execute Leiden community detection and hierarchical summarization for a tenant."""
    from src.container import container
    from src.domain.graph.community_summarizer import CommunitySummarizer
    from src.domain.graph.leiden_detector import LeidenCommunityDetector

    triples = await container.graph_repository.get_all_triples(tenantId, limit=1000)
    detector = LeidenCommunityDetector(
        resolution=payload.resolution,
        min_community_size=payload.min_community_size,
    )
    hierarchy = detector.detect_communities(
        tenant_id=tenantId, triples=triples, max_levels=payload.max_levels
    )

    summarizer = CommunitySummarizer()
    dto_levels: dict[int, list[CommunitySummaryDTO]] = {}

    for lvl, comms in hierarchy.levels.items():
        dto_list = []
        for c in comms:
            if payload.generate_summaries and not c.summary:
                await summarizer.summarize_community(c)
            dto_list.append(
                CommunitySummaryDTO(
                    community_id=c.community_id,
                    level=c.level,
                    title=c.title,
                    entities=c.entities,
                    triple_count=len(c.triples),
                    weight=c.weight,
                    summary=c.summary,
                )
            )
        dto_levels[lvl] = dto_list

    return CommunityDetectResponse(
        tenant_id=tenantId,
        total_communities=hierarchy.total_communities,
        modularity_score=hierarchy.modularity_score,
        levels=dto_levels,
        metadata=hierarchy.metadata,
    )


@router.get(
    "/tenants/{tenantId}/graph/communities",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=CommunityDetectResponse,
)
async def get_graph_communities(tenantId: str) -> CommunityDetectResponse:
    """Fetch current hierarchical entity communities for a tenant."""
    return await detect_graph_communities(
        tenantId, CommunityDetectRequest(max_levels=3, generate_summaries=True)
    )


class LoraTrainPair(BaseModel):
    query: str
    positive_chunk: str


class LoraTrainRequest(BaseModel):
    name: str = Field(default="Architecture Domain Adapter")
    domain_tag: str = Field(default="software_architecture")
    pairs: list[LoraTrainPair] = Field(default_factory=list)
    rank: int = Field(default=8, ge=2, le=64)
    epochs: int = Field(default=15, ge=1, le=100)
    learning_rate: float = Field(default=1e-3, ge=1e-5, le=1e-1)


class LoraAdapterDTO(BaseModel):
    adapter_id: str
    tenant_id: str
    name: str
    domain_tag: str
    rank: int
    loss_score: float | None = None
    created_at: str


class LoraTrainResponse(BaseModel):
    adapter_id: str
    tenant_id: str
    name: str
    rank: int
    loss_score: float
    message: str


@router.post(
    "/tenants/{tenantId}/lora/train",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=LoraTrainResponse,
)
async def train_lora_domain_adapter(
    tenantId: str,
    payload: LoraTrainRequest,
) -> LoraTrainResponse:
    """Train a Low-Rank Adaptation (LoRA) projection layer on domain contrastive pairs."""

    from sqlalchemy import text

    from src.adapters.database.connection import tenant_session
    from src.container import embedder
    from src.domain.embeddings.lora_adapter import (
        ContrastiveTrainer,
        LoraAdapterConfig,
        LoraEmbeddingAdapter,
    )

    pairs = payload.pairs
    # Defensive auto-fallback: if pairs empty, synthesize contrastive pairs from document chunks
    if not pairs:
        try:
            async with tenant_session(tenant_id=tenantId) as session:
                res = await session.execute(
                    text(
                        "SELECT content FROM document_chunks WHERE tenant_id = CAST(:tenant_id AS uuid) ORDER BY created_at DESC LIMIT 10"
                    ),
                    {"tenant_id": tenantId},
                )
                chunks = [
                    row[0] for row in res.fetchall() if row[0] and len(row[0]) > 20
                ]
                pairs = [
                    LoraTrainPair(
                        query=c[:80],
                        positive_chunk=c,
                    )
                    for c in chunks
                ]
        except Exception:
            pairs = []

    if len(pairs) < 2:
        # Create minimal synthetic pairs for domain calibration
        pairs = [
            LoraTrainPair(
                query="software architecture system design",
                positive_chunk="Modular scalable system architecture and microservices domain.",
            ),
            LoraTrainPair(
                query="commercial legal SOW escrow contracts",
                positive_chunk="Commercial milestone deliverables, payment escrow and legal agreement terms.",
            ),
        ]

    # Generate embeddings
    q_embeds: list[list[float]] = []
    p_embeds: list[list[float]] = []
    for p in pairs:
        qe = await embedder.embed_text(p.query)
        pe = await embedder.embed_text(p.positive_chunk)
        if qe and pe:
            q_embeds.append(qe)
            p_embeds.append(pe)

    dim = len(q_embeds[0]) if q_embeds else 768
    adapter = LoraEmbeddingAdapter(dim=dim, rank=payload.rank)
    trainer = ContrastiveTrainer(
        LoraAdapterConfig(
            dim=dim,
            rank=payload.rank,
            learning_rate=payload.learning_rate,
            epochs=payload.epochs,
        )
    )
    loss = trainer.train(
        q_embeds, p_embeds, adapter, epochs=payload.epochs, lr=payload.learning_rate
    )

    adapter_id = str(uuid.uuid4())
    weights_data = adapter.state_dict()

    async with tenant_session(tenant_id=tenantId) as session:
        import json

        await session.execute(
            text(
                """
                INSERT INTO tenant_lora_adapters (adapter_id, tenant_id, name, domain_tag, rank, loss_score, weights_json, created_at)
                VALUES (CAST(:aid AS uuid), CAST(:tid AS uuid), :name, :tag, :rank, :loss, CAST(:weights AS jsonb), NOW())
                """
            ),
            {
                "aid": adapter_id,
                "tid": tenantId,
                "name": payload.name,
                "tag": payload.domain_tag,
                "rank": payload.rank,
                "loss": loss,
                "weights": json.dumps(weights_data),
            },
        )
        await session.commit()

    return LoraTrainResponse(
        adapter_id=adapter_id,
        tenant_id=tenantId,
        name=payload.name,
        rank=payload.rank,
        loss_score=round(loss, 4),
        message="LoRA domain adapter trained and persisted successfully.",
    )


@router.get(
    "/tenants/{tenantId}/lora/adapters",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=list[LoraAdapterDTO],
)
async def list_lora_adapters(tenantId: str) -> list[LoraAdapterDTO]:
    """List all trained LoRA embedding adapters for the tenant."""
    from sqlalchemy import text

    from src.adapters.database.connection import tenant_session

    async with tenant_session(tenant_id=tenantId) as session:
        res = await session.execute(
            text(
                """
                SELECT adapter_id, tenant_id, name, domain_tag, rank, loss_score, created_at
                FROM tenant_lora_adapters
                WHERE tenant_id = CAST(:tid AS uuid)
                ORDER BY created_at DESC
                """
            ),
            {"tid": tenantId},
        )
        rows = res.fetchall()

    return [
        LoraAdapterDTO(
            adapter_id=str(r[0]),
            tenant_id=str(r[1]),
            name=r[2],
            domain_tag=r[3],
            rank=r[4],
            loss_score=r[5],
            created_at=r[6].isoformat() if hasattr(r[6], "isoformat") else str(r[6]),
        )
        for r in rows
    ]


@router.post(
    "/tenants/{tenantId}/lora/adapters/{adapterId}/activate",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def activate_lora_adapter(tenantId: str, adapterId: str) -> dict[str, str]:
    """Activate a trained LoRA adapter in the tenant configuration."""
    from sqlalchemy import text

    from src.adapters.database.connection import tenant_session

    async with tenant_session(tenant_id=tenantId) as session:
        await session.execute(
            text(
                """
                UPDATE tenant_configs
                SET active_lora_adapter = :aid
                WHERE tenant_id = CAST(:tid AS uuid)
                """
            ),
            {"aid": adapterId, "tid": tenantId},
        )
        await session.commit()

    return {
        "status": "success",
        "message": f"Adapter {adapterId} activated for tenant {tenantId}.",
    }


