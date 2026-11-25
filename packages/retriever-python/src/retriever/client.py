"""Official Python Client for Retriever Enterprise Cognitive Engine."""

from collections.abc import AsyncIterator, Iterator
import json
from pathlib import Path
from typing import Any

import httpx

from retriever.exceptions import (
    ApiRequestError,
    AuthenticationError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitExceededError,
)
from retriever.models import (
    CognitiveMemoryNode,
    ConnectorConfigDTO,
    ConnectorManifestDTO,
    ConnectorSyncResponseDTO,
    DocumentResponse,
    McpToolDefinition,
    MultimodalGraphResponseDTO,
    ReActEvent,
    SchematicDiagramDTO,
    SearchResponse,
    SearchResultItem,
    SwarmDebateResult,
)

_SWARM_ROLE_ALIASES = {
    "auditor": "forensic_auditor",
    "synthesizer": "code_synthesizer",
    "skeptic": "skeptic_critic",
}


def _normalize_swarm_roles(roles: list[str] | None) -> list[str]:
    default_roles = ["planner", "forensic_auditor", "code_synthesizer", "skeptic_critic"]
    return [_SWARM_ROLE_ALIASES.get(r, r) for r in (roles or default_roles)]


def _parse_swarm_debate_result(data: dict[str, Any], roles: list[str]) -> SwarmDebateResult:
    if "winning_consensus" in data or "consensus_confidence" in data:
        pruned = data.get("hallucinations_pruned", [])
        return SwarmDebateResult(
            debate_id=data.get("debate_id", ""),
            consensus_response=data.get("winning_consensus", ""),
            quorum_confidence=data.get("consensus_confidence", 0.0),
            rounds_evaluated=data.get("rounds_completed", 0),
            participating_roles=data.get("active_roles", roles),
            pruned_hallucinations_count=len(pruned) if isinstance(pruned, list) else int(pruned or 0),
            consensus_reached=bool(data.get("quorum_reached", True)),
        )
    return SwarmDebateResult.model_validate(data)


def _parse_memory_node(m: dict[str, Any], default_tenant_id: str) -> CognitiveMemoryNode:
    if "memory_id" in m and "category" in m and "content" in m:
        return CognitiveMemoryNode.model_validate(m)
    mtype = m.get("memory_type", "episodic")
    category = "factual" if mtype == "semantic" else mtype
    return CognitiveMemoryNode(
        memory_id=m.get("id", ""),
        tenant_id=m.get("tenant_id", default_tenant_id),
        category=category if category in ("episodic", "procedural", "factual") else "episodic",
        content=m.get("distilled_insight", m.get("query", "")),
        retention_score=m.get("importance_score", 0.5),
        stability=m.get("stability_score", 1.0),
        created_at=str(m.get("created_at", "")),
    )


def _handle_error(response: httpx.Response) -> None:
    if response.status_code == 401:
        raise AuthenticationError("Invalid or missing API key.")
    if response.status_code == 403:
        raise PermissionDeniedError(
            "Tenant isolation boundary violation or forbidden access."
        )
    if response.status_code == 404:
        raise NotFoundError("Requested resource not found.")
    if response.status_code == 429:
        raise RateLimitExceededError("Rate limit or token quota exceeded.")
    if response.is_error:
        raise ApiRequestError(response.status_code, response.text, response.text)


class RetrieverClient:
    """Synchronous Client for Retriever Cognitive Engine."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "http://localhost:8000",
        tenant_id: str = "00000000-0000-0000-0000-000000000001",
        user_id: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.tenant_id = tenant_id
        self.user_id = user_id
        headers = {
            "X-API-Key": self.api_key,
            "Authorization": f"Bearer {self.api_key}",
        }
        if self.user_id:
            headers["X-User-ID"] = self.user_id

        self._client = httpx.Client(
            base_url=self.base_url,
            headers=headers,
            timeout=timeout,
        )

    def __enter__(self) -> "RetrieverClient":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    # ── Search & Retrieval (Batteries #1, #2, #3) ────────────────────────────

    def search(
        self,
        query: str,
        limit: int = 10,
        enable_colbert_rerank: bool = True,
        hybrid_alpha: float = 0.7,
        filters: list[dict[str, Any]] | None = None,
        tags: list[str] | None = None,
    ) -> SearchResponse:
        payload = {
            "query": query,
            "limit": limit,
            "enable_hybrid": True,
            "hybrid_alpha": hybrid_alpha,
            "reranker_engine": "colbert" if enable_colbert_rerank else "cohere",
            "filters": filters or [],
            "tags": tags or [],
        }
        resp = self._client.post(
            f"/v1/tenants/{self.tenant_id}/search",
            json=payload,
        )
        _handle_error(resp)
        data = resp.json()
        items = [
            SearchResultItem(
                chunk_id=item.get("chunkId") or item.get("chunk_id", ""),
                document_id=item.get("documentId") or item.get("document_id", ""),
                content=item["content"],
                score=item["score"],
                metadata=item.get("metadata", {}),
            )
            for item in data.get("results", [])
        ]
        return SearchResponse(
            results=items,
            total=data.get("total", len(items)),
            latency_ms=data.get("latency_ms", 0.0),
            strategy_used=data.get("strategy_used", "hybrid"),
            cached=data.get("cached", False),
        )

    # ── Documents (Battery #4) ───────────────────────────────────────────────

    def upload_document(
        self,
        file_path_or_bytes: str | Path | bytes,
        filename: str,
        mime_type: str = "text/markdown",
    ) -> DocumentResponse:
        if isinstance(file_path_or_bytes, (str, Path)):
            with open(file_path_or_bytes, "rb") as f:
                content = f.read()
        else:
            content = file_path_or_bytes

        files = {"file": (filename, content, mime_type)}
        resp = self._client.post(f"/v1/tenants/{self.tenant_id}/documents", files=files)
        _handle_error(resp)
        return DocumentResponse.model_validate(resp.json())

    def list_documents(self, limit: int = 50) -> list[DocumentResponse]:
        resp = self._client.get(f"/v1/tenants/{self.tenant_id}/documents?limit={limit}")
        _handle_error(resp)
        data = resp.json()
        items = data if isinstance(data, list) else data.get("items", [])
        return [DocumentResponse.model_validate(d) for d in items]

    # ── ReAct Streaming Chat (Battery #20) ────────────────────────────────────

    def chat_stream(
        self,
        session_id: str,
        message: str,
    ) -> Iterator[ReActEvent]:
        payload = {
            "content": message,
            "stream": True,
            "agentic_mode": True,
        }
        with self._client.stream(
            "POST",
            f"/v1/tenants/{self.tenant_id}/chat/sessions/{session_id}/messages",
            json=payload,
            headers={"Accept": "text/event-stream"},
        ) as response:
            _handle_error(response)
            for line in response.iter_lines():
                line = line.strip()
                if not line or not line.startswith("data:"):
                    continue
                data_str = line.removeprefix("data:").strip()
                if data_str == "[DONE]":
                    break
                try:
                    parsed = json.loads(data_str)
                    yield ReActEvent.model_validate(parsed)
                except Exception:
                    yield ReActEvent(type="token", content=data_str)

    # ── Cognitive Memory (Battery #21) ───────────────────────────────────────

    def query_memory(self, query: str, limit: int = 5) -> list[CognitiveMemoryNode]:
        resp = self._client.get(
            f"/v1/tenants/{self.tenant_id}/memory/nodes",
            params={"query": query, "limit": limit},
        )
        _handle_error(resp)
        return [_parse_memory_node(m, self.tenant_id) for m in resp.json()]

    # ── Multi-Agent Swarm Quorum (Battery #22) ────────────────────────────────

    def swarm_debate(
        self,
        task: str,
        roles: list[str] | None = None,
        max_rounds: int = 2,
    ) -> SwarmDebateResult:
        active_roles = _normalize_swarm_roles(roles)
        payload = {
            "tenant_id": self.tenant_id,
            "prompt": task,
            "active_roles": active_roles,
            "max_rounds": max_rounds,
        }
        resp = self._client.post(
            f"/v1/tenants/{self.tenant_id}/agentic/swarm/debate",
            json=payload,
        )
        _handle_error(resp)
        return _parse_swarm_debate_result(resp.json(), active_roles)

    # ── Universal MCP Protocol (Battery #19) ─────────────────────────────────

    def list_mcp_tools(self) -> list[McpToolDefinition]:
        resp = self._client.get("/v1/mcp/tools")
        _handle_error(resp)
        data = resp.json()
        tools = data.get("tools", [])
        return [McpToolDefinition.model_validate(t) for t in tools]

    # ── Community Connectors & CDC Pipeline (Battery #23) ──────────────────────

    def list_connector_manifests(self) -> list[ConnectorManifestDTO]:
        resp = self._client.get("/v1/admin/connectors/manifests")
        _handle_error(resp)
        data = resp.json()
        return [
            ConnectorManifestDTO.model_validate(m) for m in data.get("manifests", [])
        ]

    def list_connectors(self) -> list[ConnectorConfigDTO]:
        resp = self._client.get(f"/v1/admin/tenants/{self.tenant_id}/connectors")
        _handle_error(resp)
        return [ConnectorConfigDTO.model_validate(c) for c in resp.json()]

    def create_connector(
        self,
        name: str,
        connector_type: str,
        configuration: dict[str, Any] | None = None,
        sync_interval_minutes: int = 1440,
    ) -> ConnectorConfigDTO:
        payload = {
            "name": name,
            "connector_type": connector_type,
            "configuration": configuration or {},
            "sync_interval_minutes": sync_interval_minutes,
        }
        resp = self._client.post(
            f"/v1/admin/tenants/{self.tenant_id}/connectors",
            json=payload,
        )
        _handle_error(resp)
        return ConnectorConfigDTO.model_validate(resp.json())

    def trigger_connector_sync(self, connector_id: str) -> ConnectorSyncResponseDTO:
        resp = self._client.post(
            f"/v1/admin/tenants/{self.tenant_id}/connectors/{connector_id}/sync"
        )
        _handle_error(resp)
        return ConnectorSyncResponseDTO.model_validate(resp.json())

    # ── Multimodal Vision GraphRAG & Schematic Ingestion (Battery #25) ─────────

    def extract_schematic_text(
        self,
        content: str,
        filename: str = "architecture.svg",
        document_id: str | None = None,
    ) -> SchematicDiagramDTO:
        payload = {"content": content, "filename": filename, "document_id": document_id}
        resp = self._client.post(
            f"/v1/tenants/{self.tenant_id}/vision/schematic/extract-text",
            json=payload,
        )
        _handle_error(resp)
        return SchematicDiagramDTO.model_validate(resp.json())

    def query_multimodal_graph(
        self,
        entity_query: str,
        max_hops: int = 2,
    ) -> MultimodalGraphResponseDTO:
        payload = {
            "tenant_id": self.tenant_id,
            "entity_query": entity_query,
            "max_hops": max_hops,
            "include_visual_boxes": True,
        }
        resp = self._client.post(
            f"/v1/tenants/{self.tenant_id}/vision/graph/query",
            json=payload,
        )
        _handle_error(resp)
        return MultimodalGraphResponseDTO.model_validate(resp.json())

    def get_document_schematics(self, document_id: str) -> dict[str, Any]:
        resp = self._client.get(
            f"/v1/tenants/{self.tenant_id}/vision/schematics/{document_id}"
        )
        _handle_error(resp)
        return resp.json()

    def get_multimodal_vision_status(self) -> dict[str, Any]:
        resp = self._client.get("/v1/graph/multimodal/status")
        _handle_error(resp)
        return resp.json()

    def get_voice_stream_url(
        self,
        session_id: str,
        sensitivity: float = 0.65,
        silence_threshold_ms: int = 400,
        voice: str = "neural_natural",
        speed: float = 1.0,
    ) -> str:
        """Returns the full WebSocket URL for full-duplex real-time voice streaming."""
        ws_proto = "wss" if self.base_url.startswith("https") else "ws"
        host = self.base_url.split("://")[-1].rstrip("/")
        return (
            f"{ws_proto}://{host}/v1/tenants/{self.tenant_id}/voice/stream/{session_id}"
            f"?token={self.api_key}&sensitivity={sensitivity}&silence_threshold_ms={silence_threshold_ms}&voice={voice}&speed={speed}"
        )

    # ── Hierarchical Memory Augmentation with Graph-of-Thoughts (GoT) Planning (Battery #30 / M123) ──

    def create_got_plan(
        self,
        query: str,
        context: dict[str, Any] | None = None,
        branch_factor: int = 3,
        max_depth: int = 4,
        prune_threshold: float = 0.35,
        convergence_threshold: float = 0.85,
    ) -> dict[str, Any]:
        payload = {
            "query": query,
            "context": context or {},
            "branch_factor": branch_factor,
            "max_depth": max_depth,
            "prune_threshold": prune_threshold,
            "convergence_threshold": convergence_threshold,
        }
        resp = self._client.post(
            f"/v1/tenants/{self.tenant_id}/got/plans", json=payload
        )
        _handle_error(resp)
        return resp.json()

    def get_got_plan(self, plan_id: str) -> dict[str, Any]:
        resp = self._client.get(f"/v1/tenants/{self.tenant_id}/got/plans/{plan_id}")
        _handle_error(resp)
        return resp.json()

    def step_got_plan(
        self,
        plan_id: str,
        action: str,
        node_id: str | None = None,
        parent_ids: list[str] | None = None,
        feedback: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "action": action,
            "node_id": node_id,
            "parent_ids": parent_ids,
            "feedback": feedback,
        }
        resp = self._client.post(
            f"/v1/tenants/{self.tenant_id}/got/plans/{plan_id}/step", json=payload
        )
        _handle_error(resp)
        return resp.json()

    def execute_got_plan(
        self, plan_id: str, max_iterations: int = 10
    ) -> dict[str, Any]:
        resp = self._client.post(
            f"/v1/tenants/{self.tenant_id}/got/plans/{plan_id}/execute?max_iterations={max_iterations}"
        )
        _handle_error(resp)
        return resp.json()

    def aggregate_got_thoughts(
        self,
        plan_id: str,
        parent_node_ids: list[str],
        prompt: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "parent_node_ids": parent_node_ids,
            "prompt": prompt,
        }
        resp = self._client.post(
            f"/v1/tenants/{self.tenant_id}/got/plans/{plan_id}/aggregate", json=payload
        )
        _handle_error(resp)
        return resp.json()

    def get_hierarchical_memory(self) -> dict[str, Any]:
        resp = self._client.get(f"/v1/tenants/{self.tenant_id}/got/memory/hierarchy")
        _handle_error(resp)
        return resp.json()

    def distill_got_plan(
        self,
        plan_id: str,
        target_tier: str = "L3_SEMANTIC",
        distillation_prompt: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "graph_id": plan_id,
            "target_layer": target_tier,
        }
        if distillation_prompt is not None:
            payload["distillation_prompt"] = distillation_prompt
        resp = self._client.post(
            f"/v1/tenants/{self.tenant_id}/got/memory/distill", json=payload
        )
        _handle_error(resp)
        return resp.json()

    def simulate_got_math(
        self,
        thoughts_generated: int = 5,
        aggregation_in_degree: int = 3,
        depth: int = 4,
        ebbinghaus_elapsed_hours: float = 24.0,
        retention_factor_s: float = 18.0,
    ) -> dict[str, Any]:
        payload = {
            "thoughts_generated": thoughts_generated,
            "aggregation_in_degree": aggregation_in_degree,
            "depth": depth,
            "ebbinghaus_elapsed_hours": ebbinghaus_elapsed_hours,
            "retention_factor_s": retention_factor_s,
        }
        resp = self._client.post("/v1/got/simulate", json=payload)
        _handle_error(resp)
        return resp.json()


class AsyncRetrieverClient:
    """Asynchronous Client for Retriever Cognitive Engine."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "http://localhost:8000",
        tenant_id: str = "00000000-0000-0000-0000-000000000001",
        user_id: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.tenant_id = tenant_id
        self.user_id = user_id
        headers = {
            "X-API-Key": self.api_key,
            "Authorization": f"Bearer {self.api_key}",
        }
        if self.user_id:
            headers["X-User-ID"] = self.user_id

        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers=headers,
            timeout=timeout,
        )

    async def __aenter__(self) -> "AsyncRetrieverClient":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def search(
        self,
        query: str,
        limit: int = 10,
        enable_colbert_rerank: bool = True,
        hybrid_alpha: float = 0.7,
        filters: list[dict[str, Any]] | None = None,
        tags: list[str] | None = None,
    ) -> SearchResponse:
        payload = {
            "query": query,
            "limit": limit,
            "enable_hybrid": True,
            "hybrid_alpha": hybrid_alpha,
            "reranker_engine": "colbert" if enable_colbert_rerank else "cohere",
            "filters": filters or [],
            "tags": tags or [],
        }
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/search",
            json=payload,
        )
        _handle_error(resp)
        data = resp.json()
        items = [
            SearchResultItem(
                chunk_id=item.get("chunkId") or item.get("chunk_id", ""),
                document_id=item.get("documentId") or item.get("document_id", ""),
                content=item["content"],
                score=item["score"],
                metadata=item.get("metadata", {}),
            )
            for item in data.get("results", [])
        ]
        return SearchResponse(
            results=items,
            total=data.get("total", len(items)),
            latency_ms=data.get("latency_ms", 0.0),
            strategy_used=data.get("strategy_used", "hybrid"),
            cached=data.get("cached", False),
        )

    async def chat_stream(
        self,
        session_id: str,
        message: str,
    ) -> AsyncIterator[ReActEvent]:
        payload = {
            "content": message,
            "stream": True,
            "agentic_mode": True,
        }
        async with self._client.stream(
            "POST",
            f"/v1/tenants/{self.tenant_id}/chat/sessions/{session_id}/messages",
            json=payload,
            headers={"Accept": "text/event-stream"},
        ) as response:
            _handle_error(response)
            async for line in response.aiter_lines():
                line = line.strip()
                if not line or not line.startswith("data:"):
                    continue
                data_str = line.removeprefix("data:").strip()
                if data_str == "[DONE]":
                    break
                try:
                    parsed = json.loads(data_str)
                    yield ReActEvent.model_validate(parsed)
                except Exception:
                    yield ReActEvent(type="token", content=data_str)

    async def swarm_debate(
        self,
        task: str,
        roles: list[str] | None = None,
        max_rounds: int = 2,
    ) -> SwarmDebateResult:
        active_roles = _normalize_swarm_roles(roles)
        payload = {
            "tenant_id": self.tenant_id,
            "prompt": task,
            "active_roles": active_roles,
            "max_rounds": max_rounds,
        }
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/agentic/swarm/debate",
            json=payload,
        )
        _handle_error(resp)
        return _parse_swarm_debate_result(resp.json(), active_roles)

    # ── Community Connectors & CDC Pipeline (Battery #23) ──────────────────────

    async def list_connector_manifests(self) -> list[ConnectorManifestDTO]:
        resp = await self._client.get("/v1/admin/connectors/manifests")
        _handle_error(resp)
        data = resp.json()
        return [
            ConnectorManifestDTO.model_validate(m) for m in data.get("manifests", [])
        ]

    async def list_connectors(self) -> list[ConnectorConfigDTO]:
        resp = await self._client.get(f"/v1/admin/tenants/{self.tenant_id}/connectors")
        _handle_error(resp)
        return [ConnectorConfigDTO.model_validate(c) for c in resp.json()]

    async def create_connector(
        self,
        name: str,
        connector_type: str,
        configuration: dict[str, Any] | None = None,
        sync_interval_minutes: int = 1440,
    ) -> ConnectorConfigDTO:
        payload = {
            "name": name,
            "connector_type": connector_type,
            "configuration": configuration or {},
            "sync_interval_minutes": sync_interval_minutes,
        }
        resp = await self._client.post(
            f"/v1/admin/tenants/{self.tenant_id}/connectors",
            json=payload,
        )
        _handle_error(resp)
        return ConnectorConfigDTO.model_validate(resp.json())

    async def trigger_connector_sync(
        self, connector_id: str
    ) -> ConnectorSyncResponseDTO:
        resp = await self._client.post(
            f"/v1/admin/tenants/{self.tenant_id}/connectors/{connector_id}/sync"
        )
        _handle_error(resp)
        return ConnectorSyncResponseDTO.model_validate(resp.json())

    # ── Multimodal Vision GraphRAG & Schematic Ingestion (Battery #25) ─────────

    async def extract_schematic_text(
        self,
        content: str,
        filename: str = "architecture.svg",
        document_id: str | None = None,
    ) -> SchematicDiagramDTO:
        payload = {"content": content, "filename": filename, "document_id": document_id}
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/vision/schematic/extract-text",
            json=payload,
        )
        _handle_error(resp)
        return SchematicDiagramDTO.model_validate(resp.json())

    async def query_multimodal_graph(
        self,
        entity_query: str,
        max_hops: int = 2,
    ) -> MultimodalGraphResponseDTO:
        payload = {
            "tenant_id": self.tenant_id,
            "entity_query": entity_query,
            "max_hops": max_hops,
            "include_visual_boxes": True,
        }
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/vision/graph/query",
            json=payload,
        )
        _handle_error(resp)
        return MultimodalGraphResponseDTO.model_validate(resp.json())

    async def get_document_schematics(self, document_id: str) -> dict[str, Any]:
        resp = await self._client.get(
            f"/v1/tenants/{self.tenant_id}/vision/schematics/{document_id}"
        )
        _handle_error(resp)
        return resp.json()

    async def get_multimodal_vision_status(self) -> dict[str, Any]:
        resp = await self._client.get("/v1/graph/multimodal/status")
        _handle_error(resp)
        return resp.json()

    def get_voice_stream_url(
        self,
        session_id: str,
        sensitivity: float = 0.65,
        silence_threshold_ms: int = 400,
        voice: str = "neural_natural",
        speed: float = 1.0,
    ) -> str:
        """Returns the full WebSocket URL for full-duplex real-time voice streaming."""
        ws_proto = "wss" if self.base_url.startswith("https") else "ws"
        host = self.base_url.split("://")[-1].rstrip("/")
        return (
            f"{ws_proto}://{host}/v1/tenants/{self.tenant_id}/voice/stream/{session_id}"
            f"?token={self.api_key}&sensitivity={sensitivity}&silence_threshold_ms={silence_threshold_ms}&voice={voice}&speed={speed}"
        )

    # ── Zero-Knowledge Proof (ZKP) Vector Attestation & Grounding (Battery #26 / M118) ──

    async def get_zkp_health(self) -> dict[str, Any]:
        resp = await self._client.get("/v1/zkp/health")
        _handle_error(resp)
        return resp.json()

    async def compute_document_merkle_root(
        self, document_id: str, chunks: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/zkp/merkle-root/{document_id}",
            json={"chunks": chunks or []},
        )
        _handle_error(resp)
        return resp.json()

    async def get_chunk_inclusion_proof(
        self,
        chunk_id: str,
        document_id: str,
        chunks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/zkp/proof/chunk/{chunk_id}",
            json={"document_id": document_id, "chunks": chunks or []},
        )
        _handle_error(resp)
        return resp.json()

    async def issue_grounding_certificate(
        self,
        document_id: str,
        query: str,
        response_text: str,
        cited_chunks: list[dict[str, Any]],
        all_document_chunks: list[dict[str, Any]],
        similarity_bound: float = 0.7,
        ttl_seconds: float = 86400.0,
    ) -> dict[str, Any]:
        payload = {
            "document_id": document_id,
            "query": query,
            "response": response_text,
            "cited_chunks": cited_chunks,
            "all_document_chunks": all_document_chunks,
            "similarity_bound": similarity_bound,
            "ttl_seconds": ttl_seconds,
        }
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/zkp/attest", json=payload
        )
        _handle_error(resp)
        return resp.json()

    async def verify_grounding_certificate(
        self,
        certificate: dict[str, Any],
        query: str | None = None,
        response_text: str | None = None,
        expected_document_root: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "certificate": certificate,
            "query": query,
            "response": response_text,
            "expected_document_root": expected_document_root,
        }
        resp = await self._client.post("/v1/zkp/verify", json=payload)
        _handle_error(resp)
        return resp.json()

    async def list_grounding_certificates(
        self, limit: int = 50
    ) -> list[dict[str, Any]]:
        resp = await self._client.get(
            f"/v1/tenants/{self.tenant_id}/zkp/certificates", params={"limit": limit}
        )
        _handle_error(resp)
        return resp.json()

    # --- Enterprise Identity Federation & RB-VAC (M119, Battery #27) ---

    async def get_saml_config(self) -> dict[str, Any]:
        resp = await self._client.get(
            f"/v1/tenants/{self.tenant_id}/identity/saml/config"
        )
        _handle_error(resp)
        return resp.json()

    async def configure_saml_idp(self, config: dict[str, Any]) -> dict[str, Any]:
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/identity/saml/config", json=config
        )
        _handle_error(resp)
        return resp.json()

    async def get_sp_metadata_xml(self) -> str:
        resp = await self._client.get(
            f"/v1/tenants/{self.tenant_id}/identity/saml/metadata"
        )
        _handle_error(resp)
        return resp.text

    async def validate_saml_acs(self, saml_response_b64: str) -> dict[str, Any]:
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/identity/saml/acs",
            json={"saml_response": saml_response_b64},
        )
        _handle_error(resp)
        return resp.json()

    async def generate_scim_token(self) -> dict[str, Any]:
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/identity/scim/token"
        )
        _handle_error(resp)
        return resp.json()

    async def list_scim_users(
        self, start_index: int = 1, count: int = 20, filter_query: str | None = None
    ) -> dict[str, Any]:
        params = {"startIndex": start_index, "count": count}
        if filter_query:
            params["filter"] = filter_query
        resp = await self._client.get(
            f"/v1/scim/v2/tenants/{self.tenant_id}/Users", params=params
        )
        _handle_error(resp)
        return resp.json()

    async def create_scim_user(self, user_payload: dict[str, Any]) -> dict[str, Any]:
        resp = await self._client.post(
            f"/v1/scim/v2/tenants/{self.tenant_id}/Users", json=user_payload
        )
        _handle_error(resp)
        return resp.json()

    async def patch_scim_user(
        self, user_id: str, operations: list[dict[str, Any]]
    ) -> dict[str, Any]:
        resp = await self._client.patch(
            f"/v1/scim/v2/tenants/{self.tenant_id}/Users/{user_id}",
            json={"Operations": operations},
        )
        _handle_error(resp)
        return resp.json()

    async def delete_scim_user(self, user_id: str) -> bool:
        resp = await self._client.delete(
            f"/v1/scim/v2/tenants/{self.tenant_id}/Users/{user_id}"
        )
        _handle_error(resp)
        return True

    async def list_scim_groups(
        self, start_index: int = 1, count: int = 20
    ) -> dict[str, Any]:
        params = {"startIndex": start_index, "count": count}
        resp = await self._client.get(
            f"/v1/scim/v2/tenants/{self.tenant_id}/Groups", params=params
        )
        _handle_error(resp)
        return resp.json()

    async def create_scim_group(self, group_payload: dict[str, Any]) -> dict[str, Any]:
        resp = await self._client.post(
            f"/v1/scim/v2/tenants/{self.tenant_id}/Groups", json=group_payload
        )
        _handle_error(resp)
        return resp.json()

    async def simulate_rbvac(
        self,
        user_id: str,
        email: str,
        security_groups: list[str],
        candidates: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "user_id": user_id,
            "email": email,
            "security_groups": security_groups,
            "candidates": candidates or [],
        }
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/identity/rbvac/simulate", json=payload
        )
        _handle_error(resp)
        return resp.json()

    # --- Continuous DPO / ORPO Preference Fine-Tuning (M120) ---

    async def get_tuning_config(self) -> dict[str, Any]:
        resp = await self._client.get(f"/v1/tenants/{self.tenant_id}/tuning/config")
        _handle_error(resp)
        return resp.json()

    async def update_tuning_config(
        self, config_payload: dict[str, Any]
    ) -> dict[str, Any]:
        config_payload["tenant_id"] = self.tenant_id
        resp = await self._client.put(
            f"/v1/tenants/{self.tenant_id}/tuning/config", json=config_payload
        )
        _handle_error(resp)
        return resp.json()

    async def list_preference_pairs(
        self, limit: int = 50, offset: int = 0
    ) -> dict[str, Any]:
        params = {"limit": limit, "offset": offset}
        resp = await self._client.get(
            f"/v1/tenants/{self.tenant_id}/tuning/pairs", params=params
        )
        _handle_error(resp)
        return resp.json()

    async def harvest_preference_pair(
        self,
        prompt: str,
        winning_response: str,
        losing_response: str,
        source_message_id: str | None = None,
        feedback_rating: int = 1,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        payload = {
            "prompt": prompt,
            "winning_response": winning_response,
            "losing_response": losing_response,
            "source_message_id": source_message_id,
            "feedback_rating": feedback_rating,
            "tags": tags or [],
        }
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/tuning/pairs", json=payload
        )
        _handle_error(resp)
        return resp.json()

    async def delete_preference_pair(self, pair_id: str) -> bool:
        resp = await self._client.delete(
            f"/v1/tenants/{self.tenant_id}/tuning/pairs/{pair_id}"
        )
        _handle_error(resp)
        return True

    async def trigger_tuning_job(
        self,
        objective: str = "dpo",
        hyperparams: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload = {"objective": objective, "hyperparameters": hyperparams}
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/tuning/jobs", json=payload
        )
        _handle_error(resp)
        return resp.json()

    async def list_tuning_jobs(self, limit: int = 20) -> list[dict[str, Any]]:
        params = {"limit": limit}
        resp = await self._client.get(
            f"/v1/tenants/{self.tenant_id}/tuning/jobs", params=params
        )
        _handle_error(resp)
        return resp.json()

    async def get_tuning_job(self, job_id: str) -> dict[str, Any]:
        resp = await self._client.get(
            f"/v1/tenants/{self.tenant_id}/tuning/jobs/{job_id}"
        )
        _handle_error(resp)
        return resp.json()

    async def promote_tuning_adapter(self, job_id: str) -> dict[str, Any]:
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/tuning/jobs/{job_id}/promote"
        )
        _handle_error(resp)
        return resp.json()

    async def rollback_tuning_adapter(
        self, target_adapter_id: str | None = None
    ) -> dict[str, Any]:
        url = f"/v1/tenants/{self.tenant_id}/tuning/rollback"
        params = {"target_adapter_id": target_adapter_id} if target_adapter_id else {}
        resp = await self._client.post(url, params=params)
        _handle_error(resp)
        return resp.json()

    async def simulate_tuning_math(
        self,
        prompt: str,
        beta: float = 0.1,
        lambda_orpo: float = 0.1,
        pi_theta_win_prob: float = 0.85,
        pi_ref_win_prob: float = 0.50,
        pi_theta_lose_prob: float = 0.15,
        pi_ref_lose_prob: float = 0.50,
    ) -> dict[str, Any]:
        payload = {
            "prompt": prompt,
            "beta": beta,
            "lambda_orpo": lambda_orpo,
            "pi_theta_win_prob": pi_theta_win_prob,
            "pi_ref_win_prob": pi_ref_win_prob,
            "pi_theta_lose_prob": pi_theta_lose_prob,
            "pi_ref_lose_prob": pi_ref_lose_prob,
        }
        resp = await self._client.post("/v1/tuning/math/simulate", json=payload)
        _handle_error(resp)
        return resp.json()

    # --- Benchmark Gatekeeper (M122) ---

    async def list_benchmark_suites(self) -> list[dict[str, Any]]:
        resp = await self._client.get(f"/v1/tenants/{self.tenant_id}/benchmarks/suites")
        _handle_error(resp)
        return resp.json()

    async def create_benchmark_suite(
        self,
        name: str,
        description: str = "",
        k_cutoff: int = 10,
        gate_policy: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload = {
            "name": name,
            "description": description,
            "k_cutoff": k_cutoff,
            "gate_policy": gate_policy,
        }
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/benchmarks/suites", json=payload
        )
        _handle_error(resp)
        return resp.json()

    async def list_benchmark_runs(
        self, suite_id: str | None = None
    ) -> list[dict[str, Any]]:
        query = f"?suite_id={suite_id}" if suite_id else ""
        resp = await self._client.get(
            f"/v1/tenants/{self.tenant_id}/benchmarks/runs{query}"
        )
        _handle_error(resp)
        return resp.json()

    async def get_benchmark_run(self, run_id: str) -> dict[str, Any]:
        resp = await self._client.get(
            f"/v1/tenants/{self.tenant_id}/benchmarks/runs/{run_id}"
        )
        _handle_error(resp)
        return resp.json()

    async def trigger_benchmark_run(
        self,
        suite_id: str,
        checkpoint_or_commit: str,
        is_baseline: bool = False,
        samples: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        payload = {
            "suite_id": suite_id,
            "checkpoint_or_commit": checkpoint_or_commit,
            "is_baseline": is_baseline,
            "samples": samples,
        }
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/benchmarks/runs", json=payload
        )
        _handle_error(resp)
        return resp.json()

    async def evaluate_regression_gate(
        self,
        suite_id: str,
        candidate_run_id: str,
        baseline_run_id: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "suite_id": suite_id,
            "candidate_run_id": candidate_run_id,
            "baseline_run_id": baseline_run_id,
        }
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/benchmarks/evaluate-gate", json=payload
        )
        _handle_error(resp)
        return resp.json()

    async def simulate_benchmark_math(
        self,
        baseline_mean: float,
        baseline_std: float,
        candidate_mean: float,
        candidate_std: float,
        baseline_n: int = 30,
        candidate_n: int = 30,
        metric_type: str = "latency_p95",
        alpha: float = 0.05,
        tolerance_threshold_pct: float = 10.0,
    ) -> dict[str, Any]:
        payload = {
            "metric_type": metric_type,
            "baseline_mean": baseline_mean,
            "baseline_std": baseline_std,
            "baseline_n": baseline_n,
            "candidate_mean": candidate_mean,
            "candidate_std": candidate_std,
            "candidate_n": candidate_n,
            "alpha": alpha,
            "tolerance_threshold_pct": tolerance_threshold_pct,
        }
        resp = await self._client.post("/v1/benchmarks/math/simulate", json=payload)
        _handle_error(resp)
        return resp.json()

    # ── Hierarchical Memory Augmentation with Graph-of-Thoughts (GoT) Planning (Battery #30 / M123) ──

    async def create_got_plan(
        self,
        query: str,
        context: dict[str, Any] | None = None,
        branch_factor: int = 3,
        max_depth: int = 4,
        prune_threshold: float = 0.35,
        convergence_threshold: float = 0.85,
    ) -> dict[str, Any]:
        payload = {
            "query": query,
            "context": context or {},
            "branch_factor": branch_factor,
            "max_depth": max_depth,
            "prune_threshold": prune_threshold,
            "convergence_threshold": convergence_threshold,
        }
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/got/plans", json=payload
        )
        _handle_error(resp)
        return resp.json()

    async def get_got_plan(self, plan_id: str) -> dict[str, Any]:
        resp = await self._client.get(
            f"/v1/tenants/{self.tenant_id}/got/plans/{plan_id}"
        )
        _handle_error(resp)
        return resp.json()

    async def step_got_plan(
        self,
        plan_id: str,
        action: str,
        node_id: str | None = None,
        parent_ids: list[str] | None = None,
        feedback: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "action": action,
            "node_id": node_id,
            "parent_ids": parent_ids,
            "feedback": feedback,
        }
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/got/plans/{plan_id}/step", json=payload
        )
        _handle_error(resp)
        return resp.json()

    async def execute_got_plan(
        self, plan_id: str, max_iterations: int = 10
    ) -> dict[str, Any]:
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/got/plans/{plan_id}/execute?max_iterations={max_iterations}"
        )
        _handle_error(resp)
        return resp.json()

    async def aggregate_got_thoughts(
        self,
        plan_id: str,
        parent_node_ids: list[str],
        prompt: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "parent_node_ids": parent_node_ids,
            "prompt": prompt,
        }
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/got/plans/{plan_id}/aggregate", json=payload
        )
        _handle_error(resp)
        return resp.json()

    async def get_hierarchical_memory(self) -> dict[str, Any]:
        resp = await self._client.get(
            f"/v1/tenants/{self.tenant_id}/got/memory/hierarchy"
        )
        _handle_error(resp)
        return resp.json()

    async def distill_got_plan(
        self,
        plan_id: str,
        target_tier: str = "L3_SEMANTIC",
        distillation_prompt: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "graph_id": plan_id,
            "target_layer": target_tier,
        }
        if distillation_prompt is not None:
            payload["distillation_prompt"] = distillation_prompt
        resp = await self._client.post(
            f"/v1/tenants/{self.tenant_id}/got/memory/distill", json=payload
        )
        _handle_error(resp)
        return resp.json()

    async def simulate_got_math(
        self,
        thoughts_generated: int = 5,
        aggregation_in_degree: int = 3,
        depth: int = 4,
        ebbinghaus_elapsed_hours: float = 24.0,
        retention_factor_s: float = 18.0,
    ) -> dict[str, Any]:
        payload = {
            "thoughts_generated": thoughts_generated,
            "aggregation_in_degree": aggregation_in_degree,
            "depth": depth,
            "ebbinghaus_elapsed_hours": ebbinghaus_elapsed_hours,
            "retention_factor_s": retention_factor_s,
        }
        resp = await self._client.post("/v1/got/simulate", json=payload)
        _handle_error(resp)
        return resp.json()
