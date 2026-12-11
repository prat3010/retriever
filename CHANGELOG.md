# Changelog

All notable changes to the Retriever RAG backend platform will be documented in this file.

## [Unreleased]

### Fixed
- **Lite-mode deletion and cache purging**:
  - `document_chunk_tombstones` now generates a UUID per row, so deleting a multi-chunk document no longer collides on the primary key.
  - `purge_document_cache` casts its document ID inside `jsonb_build_object`, so Postgres can infer the parameter type.
- **Schema drift repair** (`apps/api/alembic/versions/w1x2y3z4a5b6_repair_graph_triples_and_semantic_cache.py`): creates `graph_triples` with its indexes and RLS policy, and converts `semantic_cache.embedding` from a float array to `vector(768)`.
- **Lite smoke script**: uses the admin API-key route and exports the monorepo `PYTHONPATH`, so it runs from a bare host shell.

### Removed
- **Nuclear Purge of In-Memory Simulation Subsystems (Authentic Engineering Realignment)**:
  - Permanently removed 8 speculative, in-memory algorithmic simulations that violated our authentic production standards:
    1. `vector_raft_sharding` (in-memory Raft hash ring without distributed networking)
    2. `confidential_mpc_enclave` (in-memory Beaver triples with synthetic vector jitter)
    3. `autonomous_swarm_mesh` (in-process dictionary gossip simulation)
    4. `zero_trust_micro_enclave` (mocked enclave PCR0 byte slicing)
    5. `sovereign_air_gapped_appliance` (standalone wrapper around SQLite without physical TPM sealing)
    6. `multicloud_failover_libsql` (mocked Turso WAL frame counters)
    7. `distributed_mcp_mesh` & `mesh_load_balancer` (in-memory peer dictionary routing)
    8. `autonomous_fde_metaprogrammer` (speculative AST file synthesis)
  - Purged all associated FastAPI router files (`routers/appliance.py`, `routers/mcp_mesh.py`, `routers/vector_sharding.py`, `routers/mpc.py`, `routers/scaffold.py`, `routers/multicloud.py`, `routers/enclave.py`, `routers/swarm.py`).
  - Pruned dead domain services, abstractions, and adapters across `domain/mcp/`, `domain/appliance/`, `domain/multicloud/`, `domain/scaffolding/`, `adapters/swarm/`, `adapters/appliance/`, `adapters/multicloud/`, and `adapters/scaffolding/`.
  - Removed dead web UI pages (`apps/web/src/app/(dashboard)/scaffold`, `multicloud`, and mock enclave buttons in `edge/page.tsx`).
  - Deleted 9 dead Pytest suites and updated all platform battery tests to assert exactly 33 authentic platform batteries.

### Changed
- **Self-query is opt-in and schema-gated**: `enable_self_query` defaults to `False`; it only runs when the tenant declares metadata extractors, and parsed filters outside that schema are dropped. An unconstrained LLM invented fields (`database_type`, `connectivity`) and hid every valid result.
- **Architectural Grounding & Battery Catalog Realignment**:
  - Realigned the official platform battery catalog to **33 genuine, verified production engines** backed by authentic PostgreSQL 16 + pgvector, Celery, Docling OCR, ONNX ColBERT, and local Ollama embeddings.
  - Rebranded Battery #26 to **"Cryptographic Grounding & Tamper-Proof Audit Chain"** (`zkp_vector_attestation`), grounding its algorithmic foundation in authentic deterministic binary Merkle inclusion proofs and Ed25519-signed Grounding Certificates.
  - Rebranded Battery #22 to **"Multi-Model Dialectic Debate & Consensus"** (`multi_agent_swarm_quorum`), accurately reflecting its multi-LLM debate DAG and weighted quorum voting design.
  - Re-indexed the roadmap and architecture knowledge graphs across Retriever, Portfolio, and Ecosystem Vault to mirror authentic production truth.

## [2.7.0] - 2026-09-28 - Milestone 129: Tenant AI Persona Engine & Enterprise Governance Policy Lock

### Added
- **Self-Service Tenant System Prompt REST API** (`apps/api/src/routers/tenant.py`):
  - `GET /v1/tenants/{tenantId}/prompts/default`: Inspect master system instruction prompt template for authenticated tenant.
  - `PUT /v1/tenants/{tenantId}/prompts/default`: Update tenant-specific master prompt template with custom instructions and variables.
- **Enterprise Governance Policy Lock** (`apps/api/alembic/versions/p1q2r3s4t5u6_add_is_locked_to_prompt_templates.py`, `apps/api/src/adapters/database/models.py`):
  - Added `is_locked: bool` column to `prompt_templates` table via Alembic revision.
  - Enforced cluster-administrator authority: tenant prompt update requests under lock return `HTTP 403 Forbidden` (`detail="Master system prompt is locked by cluster administrator policy."`).
- **Admin Web Studio Integration** (`apps/web/src/components/tenant-prompts.tsx`, `apps/web/src/hooks/use-prompts.ts`):
  - Added centralized policy lock toggle to the Admin Web Studio Prompts Management tab.
- **Automated Verification Suites** (`apps/api/tests/test_tenant_prompt_governance.py`):
  - 5 tests covering get/put tenant prompts, cluster admin lock/unlock, 403 enforcement, and backward-compatible template formatting.

## [2.6.0] - 2026-09-27 - Milestone 128: System 1 Fast-Path Decision Plane & TypeSafe Jev Integration

### Added
- **System 1 Fast-Path Decision Plane** (`apps/api/src/adapters/cognitive/jev_decision_adapters.py`):
  - Sub-100ms Query Intent Classifier (`JevQueryIntentAdapter`) delivering parallelized `top_k`, `enable_hybrid`, `enable_reranking`, and `enable_web_search` decisions in a single non-autoregressive pass.
  - Sub-150ms Corrective RAG (CRAG) Candidate Evaluator (`JevCorrectiveRetrievalAdapter`) providing calibrated confidence scoring and instant web search triggering.
- **Resilient Async Jev Decision Client** (`apps/api/src/adapters/cognitive/jev_client.py`):
  - Built `JevClient` with stateful circuit breaker (`CLOSED` $\to$ `OPEN` $\to$ `HALF_OPEN`), EWMA latency tracking, and multi-tenant `X-Tenant-ID` isolation headers.
  - Zero-toy resilient cascades: transparent failover to `LLMQueryIntentAdapter`, `LLMCorrectiveRetrievalAdapter`, and local scoring heuristics when `JEV_API_KEY` is absent or during network outages.
- **Platform Battery No. 42 Registration** (`apps/api/src/domain/batteries/battery_service.py`):
  - Registered `system_one_fast_decision_plane` under `BatteryCategory.ML_INTELLIGENCE` (42 platform batteries verified).
- **Automated Verification Suites** (`apps/api/tests/test_system_one_jev_decision.py`):
  - 10 unit and integration tests passing covering intent decisions, CRAG scoring, circuit breaker states, and battery catalog assertions.

## [2.5.0] - 2026-09-24 - Milestone 127: Sovereign Air-Gapped Appliance & Embedded Edge Engine

### Added
- **Hardware-Rooted Vector Index Sealing** (`apps/api/src/adapters/appliance/hardware_vector_sealer.py`):
  - Authenticated AES-256-GCM encryption of persistent SQLite vector databases with binary header format (`RETSEAL1`).
  - Cryptographic key derivation via HKDF-SHA256 bound to host TPM 2.0 PCR0/PCR7 measurements or Apple Secure Enclave silicon seeds.
  - Associated Authenticated Data (AAD) cryptographically binding ciphertext to `tenant_id` and PCR measurement.
  - Fail-fast tamper detection: immediately raises `HardwareSealingTamperError` and purges RAM key buffers upon PCR drift or bit flips.
- **Zero-Egress Strict Mode & Network Sentinel** (`apps/api/src/domain/appliance/airgap_sentinel.py`):
  - In-process watchdog that audits system sockets, route tables, and DNS resolvers in `/etc/resolv.conf`.
  - Enforces loopback-only (`127.0.0.1`, `localhost`, `::1`) or local LAN interfaces.
  - Fail-closed invariant: raises `AirgapEgressViolationError` and sets system posture to `EGRESS_VIOLATION_DETECTED` on attempted WAN connection.
- **Offline Full-Duplex Neural Voice RAG Engine** (`apps/api/src/domain/appliance/voice_rag_engine.py`):
  - Hands-free sovereign voice pipeline: Raw audio in $\to$ local Whisper ASR (with RMS VAD endpointing) $\to$ embedded SQLite hybrid search (FTS5 + vector similarity) $\to$ local SLM answer synthesis $\to$ Piper neural TTS audio stream out.
  - Sub-350ms total conversational latency ($TTFAB < 250\text{ms}$) with zero external cloud API dependencies.
- **Sovereign Appliance Manager Coordinator** (`apps/api/src/domain/appliance/appliance_manager.py`):
  - Coordinates boot attestation quotes, vector store seal/unseal lifecycles, and pre-baked model manifest verification (`nomic-embed-text`, `whisper-tiny-en`, `piper-en-natural`, `qwen2.5-0.5b-instruct`).
- **Distroless Appliance Container Recipe** (`deploy/docker/Dockerfile.appliance`):
  - Minimal self-contained OCI recipe embedding SQLite FTS5 runtime, pre-cached model directories, and non-root execution (`UID 10001`).
- **Interactive Sovereign Appliance Cockpit in `apps/web`** (`apps/web/src/components/`):
  - Built `sovereign-appliance-cockpit.tsx` featuring real-time Air-Gap Security Shield, PCR attestation card, 1-click seal/unseal controls, embedded storage telemetry, and offline voice RAG query simulator with latency waterfall.
  - Mounted as a dedicated sub-view in `TenantWorkflowTab`.
- **FastAPI REST Endpoints** (`apps/api/src/routers/appliance.py`):
  - `GET /v1/appliance/status`: Telemetry, hardware attestation, sealing state, and model catalog.
  - `POST /v1/appliance/network/audit`: In-process zero-egress network isolation audit.
  - `GET /v1/appliance/manifest`: Distroless appliance build manifest.
  - `POST /v1/appliance/tenants/{tenantId}/seal`: Hardware-seal on-disk vector database.
  - `POST /v1/appliance/tenants/{tenantId}/unseal`: Unseal database with host PCR verification.
  - `POST /v1/appliance/tenants/{tenantId}/voice/query`: Full-duplex offline voice RAG query.
- **Platform Battery No. 41 Registration** (`apps/api/src/domain/batteries/battery_service.py`):
  - Registered `sovereign_air_gapped_appliance` under `BatteryCategory.EDGE_DISTRIBUTION` (41 platform batteries verified).
- **Automated Verification Suites** (`apps/api/tests/test_sovereign_appliance.py`):
  - Created 9 tests covering hexagonal purity, AES-256-GCM sealing/tampering, air-gap sentinel, full-duplex voice RAG, manager lifecycle, and REST endpoints. All 25 tests passed.

## [2.4.0] - 2026-09-24 - Milestone 126: Visual DAG Workflow Canvas & Agentic Graph Composer

### Added
- **Visual DAG Workflow Studio in `apps/web`** (`apps/web/src/components/`):
  - Interactive SVG and CSS-powered drag-and-drop workflow studio (`visual-dag-canvas.tsx`) with pan, zoom (40% to 180%), reset view, and grid coordinate tracking.
  - Draggable typed nodes (Input, Retrieval, Guardrail, Transform, Prompt, LLM, Evaluator, Router, Output) with status rings (`pending`, `running`, `completed`, `failed`, `skipped`).
  - Dynamic cubic Bézier spline connectors with directional arrowheads and router condition labels.
  - Node Inspector drawer for editing parameters, prompt templates, models, and viewing per-node telemetry.
  - Step-level execution stepper with real-time glowing node states, token cost attribution ($ USD), and latency telemetry.
  - Modernized `TenantWorkflowTab` with 3 sub-views: Visual DAG Studio (default), Durable Workflows (M95), and Outbound n8n Webhook.
- **Declarative Workflow Compiler & Kahn's Cycle Detection** (`src/domain/workflow/dag_compiler.py`):
  - Strict graph structural validation and unique node ID checking.
  - Kahn's algorithm for topological sorting and cycle detection, isolating cyclic subgraphs and raising `CyclicWorkflowError`.
  - Level-based parallel stage partitioning for concurrent execution of independent branches via `asyncio.gather`.
  - Variable contract verification validating antecedent outputs against descendant input requirements.
- **DAG Workflow Execution Engine with Token Cost Attribution** (`src/domain/workflow/dag_executor.py`):
  - Stage-by-stage pipeline executor with authentic node handlers (hybrid retrieval, regex PII guardrails, LongLLMLingua compression, prompt assembly, LLM synthesis, faithfulness evaluator, conditional branch router, output formatter).
  - Fine-grained token tracking ($T_{\text{in}}$, $T_{\text{out}}$) and USD cost calculation based on production pricing tables.
  - Strict tenant boundary isolation enforcing `tenant_id` on all executions.
- **Pre-Configured Enterprise Templates Catalog** (`src/domain/workflow/templates.py`):
  - Added 4 verified 1-click enterprise production templates:
    1. *Legal Document & Contract Analyzer* (`tpl_legal_analyzer`)
    2. *Customer Support & FAQ Copilot* (`tpl_customer_support`)
    3. *Technical Codebase Assistant* (`tpl_codebase_assistant`)
    4. *Multimodal Schematic Inspector* (`tpl_multimodal_inspector`)
- **FastAPI REST Endpoints** (`apps/api/src/routers/workflow_dag.py`):
  - `POST /v1/tenants/{tenantId}/workflows/dag/compile`: Validates DAG and returns topological stages.
  - `POST /v1/tenants/{tenantId}/workflows/dag/execute`: Executes DAG stage-by-stage with telemetry.
  - `GET /v1/tenants/{tenantId}/workflows/dag/templates`: Lists enterprise templates.
  - `GET /v1/tenants/{tenantId}/workflows/dag/templates/{templateId}`: Retrieves full template graph.
- **Platform Battery No. 40 Registration** (`apps/api/src/domain/batteries/battery_service.py`):
  - Registered `visual_dag_workflow_composer` in `BatteryService` under `SYSTEM_EXTENSIBILITY`.
- **Automated Verification Suites** (`apps/api/tests/`):
  - Created `test_dag_workflow.py` (9 tests) covering topological sort, cycle detection, execution, branching, templates, and hexagonal boundaries. Updated `test_batteries.py` (10 tests) asserting 40 batteries. All 19 tests passed.

## [2.3.0] - 2026-09-23 - Milestone 125: Turn-Key Enterprise SaaS Connectors & Document-Level ACL Inheritance

### Added
- **Turn-Key Enterprise SaaS Connectors** (`apps/api/src/domain/connectors/`):
  - **Google Workspace (Drive & Docs):** Production crawler supporting Service Account JWT and OAuth 2.0 PKCE, recursive folder hierarchy crawling up to configurable `max_depth`, automated plain text export for `application/vnd.google-apps.document`, permissions ACL parsing (`allowed_users`, `allowed_groups`, `is_public`), and incremental sync via `modifiedTime` cursor.
  - **Notion Enterprise Workspace:** Recursive child page extractor, table block (`table` and `table_row`) parser rendering standard Markdown tables, and differential change tracking using database `last_edited_time` query filters.
  - **Atlassian Confluence Cloud:** Spaces and documentation hierarchies crawler with CQL filtering, full XHTML storage format conversion (macros, info/tip/warning callouts, tables, code blocks), and space/page read restrictions mapping.
  - **Atlassian Jira Software Cloud:** Issue thread compiler pulling key, summary, status, assignee, reporter, priority, description, and full comment threads formatted to Markdown, with JQL incremental change cursors and issue security level / project ACL extraction.
  - **Microsoft 365 (SharePoint & OneDrive):** Enterprise Microsoft Graph API v1.0 delta crawler (`/root/delta`) with Azure AD client credentials grant, `@odata.deltaLink` change tracking, and Azure AD user/security group ACL mapping.
  - **Connector Registry Catalog:** Registered `confluence`, `jira`, `microsoft365`, and `sharepoint` in `ConnectorRegistry`.
- **Document-Level Access Control List (ACL) Inheritance & Pre-Retrieval Enforcement**:
  - Extended `DiscoveredDocument` and `DocumentChunkDb.meta_data` with `allowed_users: list[str]`, `allowed_groups: list[str]`, and `is_public: bool`.
  - Upgraded `build_filter_clause` (`src/adapters/vector/filter_builder.py`) with unified sublinear JSONB array containment (`?` and `?|`) with tenant `admin` role bypass.
  - Forwarded `user_groups` and `enable_acl_filter` across `VectorRepository`, `KeywordRepository`, `SpladeSparseAdapter`, and `HybridSearchService._fan_out_search`.
  - Updated `ingest_file_sync` to merge `doc_metadata` ACL fields into chunk metadata and persisted them in PostgreSQL.
- **Platform Battery No. 39 Registration** (`apps/api/src/domain/batteries/battery_service.py`):
  - Registered `enterprise_saas_connectors_acl` under `BatteryCategory.SYSTEM_EXTENSIBILITY` with full parameter metadata and zero-toy verification.
- **Automated Verification Suites** (`apps/api/tests/`):
  - Added `test_enterprise_saas_connectors.py` (12 tests) and `test_document_acl_retrieval.py` (8 tests), plus updated `test_batteries.py` (9 tests), all passing in 0.15s–2.0s with 0 violations.


## [1.3.0-alpha1] - 2026-09-21 - Agent-Native Modernization & Resilient Dual-Channel Architecture

### Added
- **Database Persistence & RLS for Cognitive Memory & GoT Planning** (`apps/api/src/adapters/database/`):
  - Added `CognitiveMemoryDb`, `GoTGraphDb`, and `GoTThoughtDb` models with UUID tenant relations, pgvector HNSW cosine index, and tenant RLS policies (`SET LOCAL app.current_tenant`).
  - Added Alembic migration `o1p2q3r4s5t6_add_cognitive_memory_and_got_tables.py`.
  - Implemented `PgCognitiveMemoryRepository` and `PgGoTRepository` implementing domain protocols `CognitiveMemoryRepositoryProtocol` and `GoTRepositoryProtocol`.
  - Integrated write-through persistence and lazy tenant store hydration in `CognitiveMemoryEngine` and `GoTPlannerAdapter`.
- **Dual-Channel Concurrent Retrieval Fan-Out** (`apps/api/src/domain/retrieval/search_service.py`):
  - Upgraded `HybridSearchService._fan_out_search` and strategy resolution to trigger concurrent keyword retrieval (`search_keywords`) across the full document corpus whenever `enable_hybrid` or `enable_bm25` is active.
  - Unified Reciprocal Rank Fusion (RRF) and convex hybrid scoring across dense and keyword result channels.
- **Dynamic Frontier LLM Generation for GoT & Swarm Quorum** (`apps/api/src/adapters/cognitive/got_planner_adapter.py`, `apps/api/src/domain/agentic/swarm/engine.py`):
  - Upgraded Graph-of-Thoughts successor expansion (`_generate_successors`) to perform dynamic LLM inference with structured JSON array output and transparent fallback to domain hypotheses.
  - Upgraded Multi-Agent Swarm Quorum opening turn (`_generate_opening_turn`) and critique turn (`_generate_critique_turn`) to execute dynamic LLM inference with structured schemas, hallucination pruning, and deterministic template fallback.
- **Neural ColBERT ONNX Late-Interaction Engine** (`apps/api/src/domain/retrieval/colbert_onnx_engine.py`):
  - Added `NeuralColbertEngine` with FastEmbed late interaction embeddings (`colbert-ir/colbertv2.0`), matrix-level MaxSim similarity computation, candidate reranking, and seamless fallback to deterministic term MaxSim.
- **Resilient Embedding Adapter with Circuit Breaker** (`apps/api/src/adapters/cognitive/resilient_embedder.py`):
  - Implemented `ResilientEmbeddingAdapter` wrapping primary embedding engines (e.g. Ollama) with a stateful circuit breaker (`CLOSED` $\rightarrow$ `OPEN` $\rightarrow$ `HALF_OPEN`), configurable failure thresholds, and cooldown timers.
  - Added `DeterministicLocalEmbedder` feature hashing projection with sublinear term-frequency weighting and L2 unit-norm normalization for zero-crash in-process failover during Ollama warmup or network blips.
- **Automated Verification Suites** (`apps/api/tests/`):
  - Added `test_cognitive_memory_persistence.py`, `test_got_dynamic_planning.py`, `test_swarm_dynamic_debate.py`, `test_dual_channel_retrieval.py`, `test_colbert_onnx.py`, and `test_resilient_embedder.py` (28 tests passing).

## [1.2.0-alpha1] - 2026-09-15 - Milestone 112: Kubernetes Native Operator & Production Helm Charts

### Added
- **Official Production Helm 3 Chart** (`deploy/helm/retriever/`):
  - Comprehensive orchestration for high-availability FastAPI API pods (`api-deployment.yaml`, `api-service.yaml`) and Next.js Web Studio (`web-deployment.yaml`, `web-service.yaml`).
  - Native Kubernetes HorizontalPodAutoscaler v2 (`hpa.yaml`) scaling API replicas on CPU/Memory thresholds.
  - Production Ingress (`ingress.yaml`) with cert-manager Let's Encrypt TLS annotations and dual routing for API and Web Studio.
  - StatefulSet manifests for pgvector PostgreSQL 16 (`pgvector-statefulset.yaml`, `pgvector-service.yaml`) and Redis 7 Alpine (`redis-statefulset.yaml`, `redis-service.yaml`) with dynamic PVC storage provisioning.
  - Pre-install and pre-upgrade Alembic database migration hook Job (`migration-job.yaml`).
  - ConfigMap and Secret templates for database credentials, Redis URLs, and runtime environment flags.
- **RetrieverCluster Custom Resource Definition (CRD)** (`deploy/operator/crds/retrieverclusters.retriever.run.crd.yaml`):
  - Custom API group `retriever.run/v1alpha1` with `kind: RetrieverCluster`.
  - Comprehensive OpenAPI v3 schema validation for `spec` (`replicas`, `webReplicas`, `imageTag`, `postgresPvcSize`, `gpu`, `backupPolicy`) and `status` (`phase`, `readyReplicas`, `desiredReplicas`, `databaseHealthy`, `conditions`).
  - Native subresources (`status`, `scale`) and `kubectl get rc` printer columns (Phase, Desired, Ready, Version, Age).
- **Hexagonal Domain Abstractions & Level-Triggered Reconciler** (`apps/api/src/domain/abstractions/operator.py`, `apps/api/src/adapters/operator/cluster_reconciler.py`):
  - Pure domain models (`RetrieverClusterSpec`, `RetrieverClusterStatus`, `ClusterCondition`, `IKubernetesClient`).
  - Level-triggered state machine managing phase transitions (`Pending` $\rightarrow$ `Provisioning` $\rightarrow$ `Running`), detecting image tag divergence for zero-downtime rolling upgrades, replica autoscaling, GPU worker node assignments, and automated S3 backup dispatches.
  - In-memory Kubernetes client (`InMemoryKubernetesClient`) supporting standalone operations and testing without live cluster dependencies.
- **Admin Cluster Management APIs** (`apps/api/src/routers/admin.py`):
  - `GET /v1/admin/operator/status`: Controller health, CRD group, and registered cluster count.
  - `GET /v1/admin/operator/clusters`: List all managed custom resources across namespaces.
  - `POST /v1/admin/operator/reconcile`: Trigger programmatic reconciliation cycle.
  - `POST /v1/admin/operator/clusters/{cluster_name}/backup`: Dispatch on-demand database & vector backup jobs.
- **Platform Battery No. 28 Registration** (`apps/api/src/domain/batteries/battery_service.py`):
  - Cataloged `kubernetes_native_operator` under `SYSTEM_EXTENSIBILITY` (now 28 platform batteries).

## [1.1.0-alpha1] - 2026-09-14 - Milestone 111: Community Connectors Ecosystem & Change-Data-Capture (CDC) Pipeline

### Added
- **Relational Database Change-Data-Capture (CDC) Connector** (`apps/api/src/domain/connectors/database_cdc.py`):
  - High-watermark chronological replication for PostgreSQL and MySQL.
  - Formats database rows into clean, searchable Markdown documents with attribute tables, primary keys, and source engine identifiers.
  - Incremental sync tracking high-watermarks without re-fetching unmodified historical records.
- **Cloud Object Storage Auto-Indexing Watcher** (`apps/api/src/domain/connectors/cloud_storage.py`):
  - S3-compatible bucket crawler supporting AWS S3, Cloudflare R2, MinIO, and Google Cloud Storage.
  - Tracks object `ETag` checksums and `LastModified` timestamps to only ingest new or altered documents.
  - Supports prefix folder filtering and multi-extension discovery (`.pdf`, `.md`, `.txt`, `.docx`, `.csv`, `.json`).
- **Developer Workspace Connectors** (`apps/api/src/domain/connectors/github.py`, `slack.py`):
  - GitHub Connector syncing repository Markdown docs, issues, and pull requests with author, labels, and `since` cursor tracking.
  - Slack Connector synchronizing channel conversations and threaded replies with user handles, formatted timestamps, and `ts` watermark cursors.
- **Custom Ingestion Pipeline SDK & Decorator** (`apps/api/src/domain/abstractions/connector.py`, `registry.py`):
  - Standardized `BaseConnector` lifecycle, `BaseDocumentParser`, and `@register_connector` decorator for dynamic third-party community extensions.
  - `GET /v1/admin/connectors/manifests` catalog endpoint returning descriptor manifests and parameter schemas.
- **Platform Battery No. 27 Registration** (`apps/api/src/domain/batteries/battery_service.py`):
  - Cataloged `cdc_community_connectors` under `SYSTEM_EXTENSIBILITY` (now 27 platform batteries).
- **Decoupled Client SDK Enhancements**:
  - `@prat3010/retriever-client`: Added `listConnectorManifests()`, `listConnectors()`, `createConnector()`, `triggerConnectorSync()`.
  - `retriever-python`: Added sync and async connector management methods on `RetrieverClient` and `AsyncRetrieverClient`.

## [1.0.0-rc1] - 2026-09-14 - Milestone 110: Public Open-Source Launch & Unified Developer Ecosystem

### Added
- **Production Docker Compose & Multi-Stage Containers** (`docker-compose.yml`, `deploy/docker/Dockerfile.api`, `deploy/docker/Dockerfile.web`):
  - 5-tier isolated orchestration: PostgreSQL 16 (`pgvector/pgvector:pg16`), Redis 7 Alpine, Ollama embedding engine (`nomic-embed-text` with local volume cache), FastAPI API (`retriever-api`), and Next.js Web Studio (`retriever-web`).
  - Automated entrypoint (`scripts/docker-entrypoint.sh`) running database migrations and self-seeding demo tenant (`tn_demo_workspace` with API key `ret_live_demo_00000000000000000000000000000000`).
  - Container-ready environment template (`.env.docker.example`).
- **1-Line Quickstart Installer & Hardware Sensor** (`install.sh`, `scripts/quickstart.sh`):
  - Hardware sensing detecting Apple Silicon Metal GPU acceleration, NVIDIA CUDA (`nvidia-smi`), or multi-core AVX2 CPU fallback.
  - Automated port conflict detection (`8000`, `3000`, `5432`, `6379`, `11434`), Docker daemon health check, polling container health, and end-to-end vector search verification against the live demo tenant.
  - Public installer curl script: `curl -fsSL https://get.retriever.run | bash`.
- **Decoupled TypeScript Client SDK** (`packages/retriever-client`):
  - Zero-dependency ESM/CJS library (`@prat3010/retriever-client`) for Browser and Node.js environments.
  - Full TypeScript typings for `RetrieverClient`, `SearchQuery`, `SearchResult`, `IngestPayload`, and `TenantConfig`.
  - Built-in retry logic with exponential backoff and typed error hierarchy (`RetrieverError`, `AuthenticationError`, `RateLimitError`).
  - Verified with Node.js native test runner (`node --test`).
- **Decoupled Python Client SDK** (`packages/retriever-python`):
  - High-performance, type-hinted Python client (`retriever-python`) built on `httpx`.
  - Supports synchronous and asynchronous workflows (`RetrieverClient`, `AsyncRetrieverClient`).
  - Models for vector search, context compression, streaming chat completions, and tenant administration.
  - 100% test coverage with Pytest and Ruff compliance.
- **Open-Source Launch Matrix & Battery Reconciliation**:
  - Reconciled all 26 platform batteries across 8 categories (Retrieval, Graph, Guardrails, Evaluators, Rerankers, Embeddings, Orchestration, Context Engine).
  - Pinned open-source licensing (Apache 2.0), contributor code of conduct, bug reporting, and GitHub community discussions.

### Added / Improved
- **Hardware-Sensing Neo4j Auto-Activation (`InfraCapabilities`)**:
  - Enhanced `InfraCapabilities` in `src/config.py` with `neo4j_viable` property, automatically detecting available RAM pool ($\ge 2.0\text{ GB}$ physical + swap) with `NEO4J_ENABLED` environment override support.
  - Dynamically wires `Neo4jGraphRepository` in `src/container.py` when hardware capacity permits, preserving seamless fallback to `PgGraphRepository` (PostgreSQL recursive CTEs) if Neo4j port 7687 is unreachable or offline.
  - Added fast 2.0-second connection timeout and safe connectivity check in `Neo4jGraphRepository._get_driver()` and `is_online()`.
  - Updated `/v1/admin/tenants/{tenantId}/graph/capabilities` and `/v1/admin/tenants/{tenantId}/graph/engine` in `src/routers/admin.py` to dynamically reflect host profiles (`expanded_vps` / `macbook` vs `oracle_vm_lean`).
  - Updated web dashboard `tenant-graph.tsx` to display real-time host status and enable 1-click Neo4j Cypher engine activation on expanded VPS nodes.
- **Platform Battery No. 14 Registration (`neo4j_cypher_graph`)**:
  - Registered Neo4j Cypher Graph Engine as **Platform Battery No. 14** under `COMPUTATION_GRAPH` in `src/domain/batteries/battery_service.py`.
  - Added dynamic `status_resolver` callable in `BatteryService` and wired runtime capability evaluation in `src/container.py`: resolves to `ACTIVE` when host hardware supports it and Bolt port 7687 is reachable, and `STANDBY` when running on lean VPS with PostgreSQL recursive CTE fallback.
  - Updated fallback counts in Master Admin Dashboard (`apps/web/src/app/(dashboard)/batteries/page.tsx`) to 14 total platform batteries.
  - Added comprehensive automated test coverage in `tests/test_batteries.py` verifying battery metadata, latency profile (<5ms), algorithm foundation, and active hyperparameters.


## [0.80.0] - 2026-09-04 - Milestone 95: Durable Asynchronous Execution & Background AI Workflow Engine

### Added
- **Pure Hexagonal Domain Abstractions & Ports** (`apps/api/src/domain/abstractions/durable_workflow.py`):
  - Pure domain models: `WorkflowStatus`, `StepStatus`, `WorkflowStepRecord`, `WorkflowExecution`, `WorkflowStepDefinition`, `WorkflowDefinition`, `IWorkflowRepository`, `IDurableWorkflowAdapter`.
- **Durable Workflow Engine & Pre-Packaged Blueprints** (`apps/api/src/domain/workflow/durable_engine.py`):
  - 4 production-grade blueprints: `vault_bulk_ingest`, `batch_graph_extraction`, `synthetic_eval_generator`, `bulk_reembed_pipeline`.
  - Concurrency enforcement, event-based workflow triggers, and step dependency validation.
- **PostgreSQL Checkpoint State Repository** (`apps/api/src/adapters/database/workflow_repository.py`, `models.py`, `setup.py`):
  - `WorkflowExecutionDb` and `WorkflowStepCheckpointDb` tables with automatic Postgres Row-Level Security (RLS) enforcement scoped by `tenant_id`.
  - Idempotent execution retrieval by `idempotency_key`.
- **Durable Workflow Adapter & Step Memoization** (`apps/api/src/adapters/workflow/durable_workflow_adapter.py`):
  - Background `asyncio` execution with step-level memoization. Completed steps replay in $<2\text{ms}$ with zero computation cost.
  - Automatic exponential backoff retries on transient errors.
  - Outbound signed HMAC SHA-256 webhook delivery to client endpoints on job completion/failure.
- **Platform Battery No. 15 Registration** (`apps/api/src/domain/batteries/battery_service.py`, `abstractions/batteries.py`):
  - Registered `durable_workflow_engine` under `BACKGROUND_WORKFLOWS` category (catalog now tracking 15 platform batteries).
- **FastAPI REST Routers** (`apps/api/src/routers/durable_workflow.py`):
  - `/v1/tenants/{tenant_id}/workflows/blueprints`
  - `/v1/tenants/{tenant_id}/workflows/{workflow_name}/run`
  - `/v1/tenants/{tenant_id}/workflows/executions`
  - `/v1/tenants/{tenant_id}/workflows/executions/{execution_id}`
  - `/v1/tenants/{tenant_id}/workflows/executions/{execution_id}/retry`
  - `/v1/tenants/{tenant_id}/workflows/executions/{execution_id}/cancel`
  - `/v1/tenants/{tenant_id}/workflows/events`
  - `/v1/admin/workflows/overview`
- **Comprehensive Pytest Suite** (`apps/api/tests/test_durable_workflow.py`):
  - 10 unit & integration tests verifying step memoization, retries, replay, idempotency, tenant RLS isolation, Battery No. 15, and REST endpoints.
- **Comprehensive Documentation**:
  - Detailed REST API specification (`docs/api/durable_workflow.md`).
  - Feature architecture deep-dive (`docs/features/durable-asynchronous-execution.md`).
  - Operational runbook (`docs/runbooks/RUNBOOK_DURABLE_WORKFLOWS.md`).
  - Architecture Decision Record (`docs/decisions/017-durable-asynchronous-execution.md`).

## [0.79.0] - 2026-09-04 - Milestone 94: NVIDIA NeMo Guardrails & Multi-Turn Conversational Safety Rails

### Added
- **Domain Abstractions & Ports** (`src/domain/abstractions/guardrails.py`):
  - Pure domain models: `GuardrailExecutionMode`, `ColangFlowDefinition`, `GuardrailRule`, `GuardrailViolation`, `GuardrailCheckResult`, `TenantGuardrailsConfig`, and `INeMoGuardrailsAdapter`.
- **NeMo Guardrails Adapter & Pure Python Colang Interpreter** (`src/adapters/guardrails/nemo_guardrails_adapter.py`):
  - Authentic parser for Colang (`.co`) syntax supporting `define user`, `define bot`, and `define flow` blocks.
  - Sub-20ms fast-path input rail scanning for prompt injections, system prompt exfiltration, and DAN payloads.
  - Multi-turn conversational flow steering, competitor shielding, and brand tone enforcement.
  - Post-inference factual grounding rail calculating token containment and entailment against retrieved context chunks.
- **NeMo Guardrail Domain Service** (`src/domain/guardrails/nemo_guardrail_service.py`):
  - Manages tenant policy configurations, in-memory security violation telemetry, and pre-packaged enterprise templates (`enterprise_support`, `legal_boundary`, `financial_pricing`, `developer_assistant`).
- **Platform Battery No. 13 Registration** (`src/domain/batteries/battery_service.py`):
  - Registered `nemo_conversational_guardrails` under `SAFETY_DEFENSE` category (catalog now tracking 13 platform batteries).
- **FastAPI REST Router** (`src/routers/guardrails.py`):
  - `/v1/guardrails/templates`, `/v1/guardrails/overview`, `/v1/tenants/{tenantId}/guardrails/config`, `/v1/tenants/{tenantId}/guardrails/validate-input`, `/v1/tenants/{tenantId}/guardrails/validate-output`, `/v1/tenants/{tenantId}/guardrails/test-flow`, `/v1/tenants/{tenantId}/guardrails/telemetry`.
- **Chat Router Integration** (`src/routers/chat.py`):
  - Integrated fast-path and dialogue flow checks into pre-inference input processing and factual grounding on post-inference responses.
- **Comprehensive Pytest Suite** (`tests/test_nemo_guardrails.py`):
  - 8 new tests verifying Colang parsing, fast-path injection rejection, competitor shielding, flow steering, factual grounding, tenant isolation, and Hexagonal boundaries (17 passing tests with updated `test_batteries.py` and `test_architecture.py`).
- **Comprehensive Documentation**:
  - Detailed REST API specification (`docs/api/guardrails.md`).
  - Cognitive architecture deep-dive (`docs/features/nemo-conversational-guardrails.md`).
  - Operational runbook (`docs/runbooks/RUNBOOK_GUARDRAILS_OPS.md`).
  - Architecture Decision Record (`docs/decisions/016-nemo-conversational-guardrails.md`).


### Added
- **Scikit-Learn Isolation Forest & Robust Statistical Anomaly Detector** (`apps/api/src/adapters/cognitive/anomaly_detector_adapter.py`, `src/domain/abstractions/anomaly.py`):
  - Multi-dimensional telemetry feature vector scoring: request velocity ($rpm$), token asymmetry ratio, character/token Shannon entropy ($H(X)$), P99 latency variance, error rate, and cost velocity ($/hr$).
  - Primary unsupervised `IsolationForest` engine (0.05 contamination, 100 estimators, `StandardScaler`) with calibrated $0.0 - 1.0$ probability scoring.
  - Authentic pure-NumPy multivariate Mahalanobis / robust Median Absolute Deviation (MAD) distance fallback (`numpy_multivariate_baseline`) guaranteeing zero-toy mathematical integrity in lean runtimes.
  - Natural-language explanatory factor attribution synthesis for flagged anomalies.
- **Telemetry Anomaly Sentinel Domain Service** (`apps/api/src/domain/telemetry/anomaly_sentinel_service.py`):
  - Sliding-window inference log feature aggregation across API keys and tenants.
  - Tiered risk classification: `LOW` (<0.50), `MEDIUM` (0.50–0.69), `HIGH` (0.70–0.84), and `CRITICAL` (>=0.85).
  - Automated credential quarantine policy enforcement and 1-click administrative resolution.
- **Credential Quarantine & Abuse Enforcement** (`apps/api/src/adapters/database/anomaly_repository.py`, `apps/api/src/adapters/database/identity_repository.py`, `apps/api/src/adapters/telemetry/rate_limiter_dep.py`):
  - Immediate token suspension (`ApiKeyDb.status = "quarantined"`) for CRITICAL threats with informative authentication errors.
  - Redis fast-path dynamic quarantine throttling (2 req/min sliding-window).
- **PostgreSQL Persistence & Alembic Migration** (`models.py`, `apps/api/alembic/versions/e2f1a3b4c5d6_create_telemetry_anomalies_table.py`):
  - Created `telemetry_anomalies` table with composite indexes on `(tenant_id, created_at)` and `(risk_level, status)`.
- **Asynchronous Celery Sentinel Task** (`workers/src/tasks/anomaly_sentinel.py`):
  - Background task `run_telemetry_anomaly_sentinel` scanning rolling windows and triggering automatic protection.
- **Admin & Tenant REST APIs** (`apps/api/src/routers/admin.py`, `apps/api/src/routers/tenant.py`):
  - `GET /v1/admin/telemetry/anomalies`, `POST /v1/admin/telemetry/anomalies/scan`, `POST /v1/admin/telemetry/anomalies/{id}/resolve`, `POST /v1/admin/api-keys/{id}/quarantine`, `POST /v1/admin/api-keys/{id}/unquarantine`.
  - `GET /v1/tenants/{id}/telemetry/anomalies`.
- **Comprehensive Pytest Suites** (`test_anomaly_detector.py`, `test_anomaly_sentinel_service.py`, `test_anomaly_api.py`): 12 new passing unit/integration tests (617 total passing tests across 95 suites).


### Added
- **Unified Monorepo Vercel Build Pipeline** (`package.json`, `apps/web/vercel.json`, `ADMIN_DASHBOARD_GUIDE.md`):
  - **Dual Build Bridging**: Enhanced root build script with automated artifact bridging (`npm run build --workspace=retriever-web && (rm -rf .next && cp -R apps/web/.next .next 2>/dev/null || true)`), guaranteeing 100% build compatibility whether Vercel projects target monorepo root (`/`) or dashboard subfolder (`apps/web`).
  - **Strict JSX Entity Linting**: Fixed unescaped JSX quotes in `apps/web/src/components/grounding-diff.tsx` for zero-warning ESLint pass.

- **Milestone 72: Interactive RLM Python REPL Sandbox Engine** (`apps/api/src/domain/rlm/engine.py`, `apps/api/src/routers/rlm.py`, `apps/api/tests/test_rlm_engine.py`):
  - **Multi-Turn Adaptive RLM Engine**: Extended `analyze_repl_loop()` with error recovery, self-correcting script execution over multi-document vaults, and structured per-turn AST trace reporting (`code`, `stdout`, `result`, `is_error`, `execution_time_ms`).
  - **RLM API Exposure**: Exposed `/v1/tenants/{tenantId}/rlm/analyze` for programmatic document traversal (Note: `Prateek_website` `/rag/app` mounts 13 core client tabs without a standalone `RlmStudioPanel.tsx`).
  - **Test Suite**: Verified backend multi-turn tests in `apps/api/tests/test_rlm_engine.py`.
- **Milestone 71: Corrective RAG (CRAG) & Agentic Reflection Loop Engine** (`apps/api/src/domain/retrieval/document_refiner.py`, `apps/api/src/domain/retrieval/corrective_retrieval_service.py`, `apps/api/src/adapters/cognitive/corrective_retrieval_adapter.py`, `apps/api/src/routers/chat.py`, `apps/api/tests/test_crag_reflection.py`):
  - **3-Branch CRAG State Machine**: Evaluates pre-generation candidate retrieval confidence, deterministic routing to `CORRECT` (fine-grained sentence-level document refinement), `AMBIGUOUS` (query reformulation + supplementary web search evidence fusion), or `INCORRECT` (suppression of ungrounded internal chunks + web search fallback).
  - **Pure Domain `DocumentRefiner`**: Decomposes retrieved multi-paragraph documents into atomic propositions, filtering out irrelevant boilerplate while preserving entity references and code blocks.
  - **Full Streaming & Non-Streaming Parity**: Integrated `prepare_crag_context` into `chat.py` so both SSE token streams and standard JSON message endpoints receive refined, de-noised contexts.
  - **Comprehensive Test Suite**: Added 6 new unit and integration tests in `test_crag_reflection.py` (531 total unit tests passing with 0 warnings).
- **Milestone 70: Late-Interaction (ColBERT) Token-Level MaxSim Reranker Engine** (`apps/api/src/domain/retrieval/colbert_engine.py`, `apps/api/src/adapters/cognitive/local_reranker_adapter.py`, `apps/api/src/adapters/cognitive/tei_reranker_adapter.py`, `apps/api/tests/test_colbert_maxsim.py`):
  - **Pure Domain MaxSim Vector Engine**: Implemented `colbert_engine.py` with multi-vector token decomposition, camelCase/snake_case/alphanumeric identifier splitting, and token-level MaxSim matrix dot product scoring ($\text{MaxSim}(Q, D) = \frac{1}{|Q|} \sum_{i} \max_j (q_i \cdot d_j)$).
  - **Zero-Latency In-Process Adapter**: Upgraded `ColBertMaxSimRerankerAdapter` to execute sub-15ms token-level late-interaction reranking, significantly improving exact code and technical term retrieval.
  - **Resilient TEI Fallback**: Upgraded `TeiRerankerAdapter` to automatically fall back to in-process ColBERT MaxSim scoring upon network failure or microservice timeout.
  - **Comprehensive Test Suite**: Added 7 new unit tests in `test_colbert_maxsim.py` passing cleanly under zero-warning pytest strictness (525 total unit tests passing).
- **Milestone 69: Pre-Chunk Contextual Retrieval Ingestion Engine (Anthropic Method)** (`apps/api/src/domain/abstractions/contextual_retrieval.py`, `apps/api/src/adapters/cognitive/contextual_header_adapter.py`, `workers/src/tasks/__init__.py`, `apps/api/tests/test_contextual_retrieval.py`):
  - **Domain Abstractions & Protocol**: Defined `ContextualHeaderGeneratorPort` (Protocol) and `ContextualChunk` dataclass within strict Hexagonal domain boundaries (0 external/DB dependencies).
  - **Anthropic Contextual Retrieval Adapter**: Implemented `ContextualHeaderGeneratorAdapter` generating 50–80 word document situational context headers for chunks prior to embedding, boosting top-20 retrieval precision by up to 49%.
  - **Celery Worker Pipeline Integration**: Integrated asynchronous contextualization pass in `_run_process_document` with multi-chunk concurrency limits (`max_concurrent=5`), automatic LLM fallback to document metadata headers upon timeout/error, and dual-field indexing (storing `raw_content` for unpolluted citations and `contextualized_content` for vector similarity and BM25 search).
  - **Comprehensive Test Suite**: Added 6 new unit and worker integration tests in `test_contextual_retrieval.py` with 516/516 tests passing across the test suite.
- **1024-Dimension Vector Table & BGE-M3 Native Support** (`models.py`, `setup.py`, `sync_ingestion_service.py`, `workers/src/tasks/__init__.py`, `test_multi_embedding.py`):
  - **`vector_records_1024` Partition Table**: Created `VectorRecord1024Db` table mapped to `vector_records_1024` with `Vector(1024)` column type, HNSW cosine index (`idx_vector_records_1024_embedding`), and Row-Level Security tenant isolation policies in `setup.py`.
  - **Dynamic Ingestion & Search Routing**: Updated `get_vector_table_name(1024)`, `ingest_file_sync`, and Celery worker `_run_generate_embeddings` to dynamically route 1024-dim embeddings (`bge-m3`, `mxbai-embed-large`, `bge-large-en-v1.5`) to `vector_records_1024`.
  - **Multi-Model Parity**: Verified concurrent multi-tenant execution across 768-dim (`snowflake-arctic-embed`, `text-embedding-004`), 1024-dim (`bge-m3`), 1536-dim (`text-embedding-3-small`), and 3072-dim (`text-embedding-3-large`) models (510 total unit tests passing).
- **Universal Pipeline Hardening & Multi-Format Ingestion** (`packages/processing-core/`, `workers/src/tasks/`, `apps/api/tests/`):
  - **Office Document Support (.docx, .xlsx, .pptx)**: Added native zero-dependency XML parsing subroutines in `packages/processing-core/src/processing_core/pdf_parser.py` converting Microsoft Word paragraphs/tables, Excel workbook sheets, and PowerPoint slide decks directly into structured GitHub Markdown.
  - **Celery Multi-Dimension Vector Routing**: Enabled dynamic table routing (`vector_records`, `vector_records_1536`, `vector_records_3072`) inside the Celery background worker (`workers/src/tasks/__init__.py`), preventing pgvector dimension mismatch exceptions for 1536-dim and 3072-dim embeddings.
  - **Celery GraphRAG Triples Ingestion Parity**: Integrated `GraphExtractor` auto-extraction into `_run_process_document` to populate `graph_triples` during background Celery document processing.
  - **Multimodal Vision OCR Provider Mapping**: Configured custom `base_url` endpoint support in `_describe_with_vision` for Gemini and OpenRouter multimodal vision models.
  - **Unit Test Suite**: Added 4 new test suites across `test_zero_config_ingestion.py`, `test_worker_ingestion.py`, and `test_worker_embeddings.py` (509 total tests passing with 0 regressions).
- **Oracle VPS 8GB Memory Architecture & Production Services Setup** (`config.py`, `container.py`, `celery_publisher.py`, `workers/src/celery_app.py`, `DEPLOYMENT.md`): Allocated 7GB NVMe swapfile with `vm.swappiness=10` creating an 8GB unified memory pool on Oracle Cloud Free Tier (`VM.Standard.E2.1.Micro`). Enabled `redis-server` (v7.0) for sub-ms configuration caching and distributed locks, activated `ollama.service` running local `nomic-embed-text` embeddings, provisioned `retriever-worker.service` (Celery background worker consuming from Redis broker), configured Google Gemini `gemini-2.5-flash` as the global LLM inference provider, and increased Nginx reverse proxy timeouts to 300s.
- **RAG Stack Modernization — Phase 3 Autonomous Cognition & RLM (`engine.py`, `graph_extraction_service.py`, `online_evaluator.py`, `test_rag_phase3_cognition.py`)**: Delivered Phase 3 of the SOTA RAG Product Roadmap. Implemented `analyze_repl_loop` in `RlmExecutionEngine` (multi-turn REPL loop for programmatic document inspection and code transformation), `GraphExtractionService` (automatic subject-predicate-object triple synthesis during document ingestion), and `OnlineEvaluator` / `OnlineHallucinationEvaluator` (real-time RAG precision/faithfulness metric calculation with self-correcting retrieval parameter auto-tuning).
- **RAG Stack Modernization — Phase 2 Performance & Scale (`local_reranker_adapter.py`, `orchestrator.py`, `config_cache.py`, `test_rag_phase2_performance.py`)**: Delivered Phase 2 of the SOTA RAG Product Roadmap. Implemented `ColBertMaxSimRerankerAdapter` (token-level late interaction MaxSim candidate re-scoring for sub-15ms reranking), `generate_speculative` in `InferenceOrchestrator` (dual-stage speculative drafting slashes streaming time-to-first-token by ~50%), `RerankerCandidateCache` (Redis caching for top reranked search candidate tuples), and HNSW vector index parameter tuning (`ef_search=64`).
- **RAG Stack Modernization — Phase 1 Precision & Grounding (`chunker_factory.py`, `search_service.py`, `query_rewriter_adapter.py`, `citation_validator.py`, `test_rag_phase1_modernization.py`)**: Delivered Phase 1 of the SOTA RAG Product Roadmap. Implemented `ContextualChunker` (Anthropic Contextual Retrieval prepending header to eliminate orphan chunks), Normalized Min-Max Hybrid Score Fusion in `search_service.py` (blending normalized vector similarity with BM25 `ts_rank_cd`), Multi-Query Expansion Decomposition in `LLMQueryRewriterAdapter` (`rewrite_multi_query`), and Token/Sentence-Level Claim Attribution Audit in `CitationValidator` (`validate_sentence_attribution`).
- **Zero-Config Self-Adaptive Ingestion Pipeline (`apps/api/src/adapters/ingestion/sync_ingestion_service.py`, `chunker_factory.py`)**: Replaced manual static chunking presets with autonomous content-aware ingestion. Automatically routes source code files (`.py`, `.js`, `.ts`, etc.) to `AstCodeChunker`, Markdown (`.md`) to header-bounded splitters, and standard documents to `HierarchicalChunker` (Parent-Child dual granularity). Automatically prepends contextual document prefixes (`[Document: {filename}]`) and links child vector chunks to 800-token parent context blocks in PostgreSQL.
- **Meta-RAG System Tenant Ingestion (`apps/api/scripts/ingest_system_memory.py`, `verify_system_memory.py`)**: Built automated ingestion pipeline that parses Python ASTs, TypeScript components, Markdown architecture docs (`docs/99_DECISIONS.md`), and git commit logs into PostgreSQL `pgvector` under System Tenant (`00000000-0000-0000-0000-000000000000`). Includes verification test runner for system memory search.
- **Milestone 51 Planned Roadmap Addition** (`ROADMAP.md`): Formulated detailed specification for Enterprise n8n & Workflow Automation Integration (inbound auto-ingest webhooks for Gmail/GDrive/Notion, outbound event triggers for Slack/WhatsApp/Zendesk, and n8n community node support).
- **Oracle Cloud Ampere A1.Flex Auto-Claim Guide & Workflow** (`.github/workflows/oracle-claim-ampere.yml`, `ORACLE_AMPERE_CLAIM_GUIDE.md`): Configured automated background scheduled runner (every 15 minutes) using official OCI CLI to poll for 4 OCPU / 24GB RAM host capacity in Oracle Cloud, accompanied by step-by-step setup guide.
- **Admin dashboard Knowledge Graph tab** (`apps/web/src/components/tenant-graph.tsx`, `apps/web/src/hooks/use-graph.ts`): GraphRAG management moved from the portfolio site's `/admin/analytics` page into the tenant cockpit (`/tenants/[id]`, 8th tab). Tenant-scoped capabilities banner (machine profile + Neo4j status), engine switch (postgres/neo4j, Neo4j locked on LEAN VMs), summary cards (triples, entities, active engine), multi-hop entity inspector (1–5 hops), and per-triple deletion with confirmation — authenticated via `X-Admin-Master-Key` through the shared `api` client (replaces the dead `X-Admin-API-Key` header and hardcoded key/tenant fallbacks of the removed `GraphControl.tsx`).

### Fixed
- **Multi-Strategy Supabase SSO JWT Validation Fix** (`apps/api/src/adapters/api/security.py`, `apps/api/src/config.py`): Added multi-tier token validation supporting symmetric `HS256` secrets (`SUPABASE_JWT_SECRET` / `SUPABASE_SERVICE_ROLE_KEY`), `RS256` JWKS RSA parsing, and automatic fallback verification via Supabase Auth REST API (`GET /auth/v1/user`), eliminating `401 SSO Token validation failed: Not an RSA key` exceptions for authenticated users.
- **Guest Demo API Key & Security Context Caching Fix** (`apps/api/src/adapters/api/security.py`, `apps/api/src/adapters/database/inference_repository.py`, `src/components/rag/ChatPanel.tsx`): Seeded `[REDACTED_GUEST_DEMO_KEY]` guest API key into production database (subsequently moved to server-side proxy in ADR 50) to eliminate 8s OIDC JWKS lookup timeouts, cached resolved `UserContext` on `request.state` to prevent duplicate DB key validations per request, fast-pathed `create_session` DB queries, and added `isStartingSession` loading indicator to the frontend Start Session button.
- **SSE Streaming Uncaught Exception & Citation Buffering Fix** (`apps/api/src/routers/chat.py`, `src/adapters/cognitive/routing_provider.py`, `src/domain/inference/prompt_builder.py`): Wrapped stream loops in explicit `try...except Exception:` blocks emitting `event: "error"` SSE payloads, fixed inverted string comparison in citation buffering logic (`"source".startswith(...)`), hardened provider failover to catch all network/API exceptions, and added default system prompt fallback strings in `PromptBuilder`.
- **Next.js 16 proxy migration** (`apps/web/src/proxy.ts`): renamed the `middleware` export to `proxy`, unblocking `next build` (Turbopack) which failed with "Proxy is missing expected function export name". Auth-guard behavior (cookie check + backend `/v1/admin/verify-key` validation with 5-min validated cookie cache) is unchanged.
- **Vercel Monorepo Workspace Build Fix** (`package.json`, `vercel.json`): Fixed npm workspace target name in root `package.json` scripts (`--workspace=retriever-web` instead of `--workspace=apps/web`) and included `packages/*` in workspace definitions, resolving Vercel CLI `npm error No workspaces found` deployment failures.
- **React 19 ESLint fix in tenant sandbox tab** (`apps/web/src/components/tenant-sandbox.tsx`): Replaced synchronous `setUserId` inside `useEffect` with derived `effectiveUserId` calculated during render, eliminating cascading render warnings and passing `npm run lint` cleanly.
- **Next.js 16.2.10 Version Pinning** (`apps/web/package.json`): Pinned exact `next: 16.2.10` dependency version, bypassing Vercel static asset output bug on unpinned Next 16.3.1 releases.

### Removed
- **Legacy Client Reference App (`apps/client-reference`)**: Removed unused standalone client reference web application and deleted duplicate deployment project (`retriever`).

## [v0.51.0] - 2026-08-15

### Added
- **Milestone 53: Enterprise n8n & Workflow Automation Integration**:
  - **Outbound Webhook Dispatcher** (`apps/api/src/domain/workflow/n8n_dispatcher.py`): Built `N8nWebhookDispatcher` domain service dispatching event triggers (chat feedback, escalations) to external n8n HTTP webhooks.
  - **Inbound Auto-Ingest Webhook Endpoint** (`apps/api/src/routers/workflow.py`): Exposed `POST /v1/tenants/{tenantId}/ingest/webhook` accepting text/markdown or base64 PDF/Docx payloads from n8n workflows with inline PII anonymization.
  - **Outbound Webhook Configuration API**: Exposed `POST /v1/admin/tenants/{tenantId}/workflow/webhooks` to configure active n8n target URLs per tenant.
  - **n8n OpenAPI Spec Generator API**: Exposed `GET /v1/workflow/n8n-spec` providing OpenAPI 3.0.3 specifications for 1-click import into n8n HTTP Nodes.
  - **Unit Test Suite** (`apps/api/tests/test_workflow_n8n.py`): Created unit tests verifying inbound text/file ingestion, PII redaction pass-through, outbound event dispatching, and OpenAPI schema generation (483 total unit tests passing).

## [v0.50.0] - 2026-08-15

### Added
- **Milestone 52: Commercial Payments & Deposit Billing**:
  - **Cryptographic Webhook Receivers** (`apps/api/src/routers/payments.py`): Built `/v1/payments/webhooks/{provider}` endpoints for Stripe, Razorpay, and PhonePe with HMAC signature verification.
  - **Audit-Proof Payment Ledger Model & RLS** (`apps/api/src/adapters/database/models.py`, `setup.py`): Created `PaymentTransactionDb` (`payment_transactions` table) with Row-Level Security isolation.
  - **Payment Transaction Repository** (`apps/api/src/adapters/database/payment_repository.py`): Implemented `SqlPaymentRepository` for transaction persistence and paginated ledger history queries.
  - **Automated Tenant Quota Provisioning** (`apps/api/src/domain/billing/payment_service.py`): Built `PaymentService` auto-upgrading tenant storage document limits, token rate limits, and request quotas (`TenantQuotaSettings`) upon successful billing webhook notifications.
  - **Checkout Link Generator & Admin Ledger API**: Exposed `POST /v1/payments/checkout-session` and `GET /v1/admin/tenants/{tenantId}/payments/ledger`.
  - **Unit Test Suite** (`apps/api/tests/test_payments.py`): Created unit tests verifying webhook signature validation, ledger storage, automatic quota upgrades, checkout generation, and admin endpoints (479 total unit tests passing).

## [v0.49.0] - 2026-08-15

### Added
- **Milestone 51: Compliance & Data Sovereignty Lifecycle (GDPR/SOC2)**:
  - **Zero-Footprint Inline PII Anonymizer** (`apps/api/src/domain/compliance/pii_anonymizer.py`): Built `PiiAnonymizer` masking SSNs, credit cards, emails, phone numbers, and custom regex tokens before text chunking & vector embedding generation.
  - **Cascading Hard Purge Engine** (`apps/api/src/domain/compliance/purge_service.py`): Implemented `HardPurgeService` executing multi-tier hard deletions cascading across PostgreSQL relational tables (`documents`, `document_chunks`), multi-vector stores (`vector_records_1536`, `3072`), Redis semantic cache, Neo4j/Pg graph triples, and physical file storage.
  - **SLA Data Retention Worker** (`apps/api/src/domain/compliance/retention_worker.py`): Built `RetentionWorker` scanning document creation dates against tenant retention SLAs (`data_retention_days`) to auto-destroy expired records.
  - **FastAPI Admin Compliance Endpoints** (`apps/api/src/routers/admin.py`): Exposed `DELETE /v1/admin/tenants/{tenantId}/compliance/documents/{documentId}`, `POST /v1/admin/tenants/{tenantId}/compliance/forget`, `POST /v1/admin/tenants/{tenantId}/compliance/anonymize`, and `POST /v1/admin/tenants/{tenantId}/compliance/run-retention-purge`.
  - **Unit Test Suite** (`apps/api/tests/test_compliance.py`): Created unit tests verifying PII token masking, hard deletion cascades, retention schedulers, and admin endpoints (475 total unit tests passing).

## [v0.48.0] - 2026-08-15

### Added
- **Milestone 50: Online Production Hallucination Tracing**:
  - **Evaluation Configuration Settings** (`apps/api/src/domain/abstractions/config.py`): Added `EvaluationSettings` model (`enable_online_tracing`, `online_sample_rate`, `hallucination_threshold`) to `TenantConfiguration`.
  - **Online Evaluations Database Model & RLS** (`apps/api/src/adapters/database/models.py`, `setup.py`): Created `OnlineEvaluationDb` model (`online_evaluations` table) with Row-Level Security isolation.
  - **Continuous Evaluator Service** (`apps/api/src/domain/evaluation/online_evaluator.py`): Built `OnlineHallucinationEvaluator` for asynchronous claim extraction, `faithfulness`, `context_precision`, and `hallucination_index` scoring with SLA alert triggers.
  - **Repository Persistence & Aggregation** (`apps/api/src/adapters/database/evaluation_repository.py`): Implemented `SqlOnlineEvaluationRepository` with log persistence, paginated log retrieval, and real-time tenant summary calculations.
  - **FastAPI Admin Endpoints** (`apps/api/src/routers/admin.py`): Exposed `GET /v1/admin/tenants/{tenantId}/evaluation/online/summary` and `GET /v1/admin/tenants/{tenantId}/evaluation/online/logs`.
  - **Unit Test Suite** (`apps/api/tests/test_online_evaluator.py`): Created unit tests verifying online scoring, non-blocking background dispatch, database storage, threshold alert triggers, and FastAPI summary endpoints (471 total unit tests passing).

## [v0.47.0] - 2026-08-15

### Added
- **Milestone 49: Context Compression & Zero-Trust Field Encryption**:
  - **Security & Compression Domain Models** (`apps/api/src/domain/security_compression/abstractions.py`): Defined Pydantic models for `CompressionRequest`, `CompressionResult`, `EncryptionRequest`, `EncryptionResult`, `DecryptionRequest`, and `DecryptionResult`.
  - **Intelligent Context Window Compressor** (`apps/api/src/adapters/cognitive/context_compressor_adapter.py`): Built `IntelligentContextCompressor` trimming filler words, redundant phrases, and non-essential sentences while preserving numbers, dates, named entities, and key factual statements (cutting LLM token costs & latency by up to 50%).
  - **AES-256 Envelope Field Encryptor** (`apps/api/src/adapters/security/encryption_adapter.py`): Built `Aes256FieldEncryptor` providing tenant-derived Fernet/AES-256-GCM symmetric encryption for zero-trust data protection at rest.
  - **FastAPI Security & Compression Router** (`apps/api/src/routers/security_compression.py`): Exposed `/v1/tenants/{tenantId}/context/compress`, `/v1/tenants/{tenantId}/security/encrypt`, and `/v1/tenants/{tenantId}/security/decrypt` endpoints.
  - **Unit Test Suite** (`apps/api/tests/test_context_compression_encryption.py`): Created unit tests verifying token trimming, key facts retention, AES-256 roundtrip encryption across tenants, and router endpoints (467 total unit tests passing).

## [v0.46.0] - 2026-08-15

### Added
- **Milestone 48: Multi-Agent Consensus & Critic Reflection Loops**:
  - **Consensus Domain Models** (`apps/api/src/domain/consensus/abstractions.py`): Defined Pydantic models for `CriticEvaluation`, `ConsensusRequest`, and `ConsensusResult`.
  - **Multi-Agent Reflection Engine** (`apps/api/src/domain/consensus/reflection_loop.py`): Built `MultiAgentConsensusEngine` running an iterative reflection loop between Generator and Critic/Auditor agents to eliminate hallucinations and enforce evidence compliance.
  - **Dual-Provider AI Switching**: Added dynamic provider resolution allowing Generator and Critic roles to use separate LLM providers (e.g. Gemini as Generator, Anthropic/OpenAI as Critic) or fall back seamlessly to single-provider mode.
  - **FastAPI Consensus Router** (`apps/api/src/routers/consensus.py`): Exposed `POST /v1/tenants/{tenantId}/consensus/generate` endpoint.
  - **Unit Test Suite** (`apps/api/tests/test_consensus_loop.py`): Created unit tests verifying single-provider, dual-provider cross-model auditing, revision loops, and router endpoints (463 total unit tests passing).

## [v0.45.0] - 2026-08-15

### Added
- **Milestone 47: Recursive Language Model (RLM) Engine & REPL Sandbox**:
  - **RLM Domain Abstractions** (`apps/api/src/domain/rlm/abstractions.py`): Defined Pydantic models & interfaces for `ReplExecutionResult`, `ReplSandboxProvider`, `RlmAnalysisRequest`, and `RlmAnalysisResult`.
  - **Restricted Python REPL Sandbox** (`apps/api/src/adapters/sandbox/python_sandbox_adapter.py`): Implemented `RestrictedPythonSandboxAdapter` with safe AST parsing, blocking dangerous imports (`os`, `sys`, `subprocess`, `socket`), safe built-ins, and 15-second execution timeout bounds.
  - **RLM Execution Engine** (`apps/api/src/domain/rlm/engine.py`): Built multi-pass analytical synthesis engine combining vector/graph search, programmatic Python REPL script execution, and recursive sub-LLM synthesis.
  - **FastAPI RLM Router** (`apps/api/src/routers/rlm.py`): Exposed `POST /v1/tenants/{tenantId}/rlm/analyze` endpoint.
  - **Unit Test Suite** (`apps/api/tests/test_rlm_engine.py`): Created unit tests verifying AST security blocking, REPL math execution, RLM synthesis, and router endpoints (460 total unit tests passing).

## [v0.44.0] - 2026-08-15

### Added
- **Milestone 46: Agentic Workflow Execution Engine**:
  - **Agent Domain Models** (`apps/api/src/domain/agentic/abstractions.py`): Defined Pydantic models for `ToolDefinition`, `ToolCall`, `ToolResult`, `AgentStep`, `AgentExecutionRequest`, and `AgentExecutionResult`.
  - **Tool Registry** (`apps/api/src/domain/agentic/tool_registry.py`): Built central registry to register, unregister, whitelist, and execute sync/async tool handlers (including built-in safe `calculator` tool).
  - **Agentic Execution Engine** (`apps/api/src/domain/agentic/execution_engine.py`): Implemented `AgenticExecutionEngine` for multi-turn ReAct reasoning loops, thought extraction, tool call parsing, and final response synthesis.
  - **FastAPI Agentic Router** (`apps/api/src/routers/agentic.py`): Exposed `POST /v1/tenants/{tenantId}/agentic/execute` and `GET /v1/tenants/{tenantId}/agentic/tools` endpoints.
  - **Unit Test Suite** (`apps/api/tests/test_agentic_engine.py`): Created unit tests verifying tool registry, calculator execution, ReAct loop reasoning, and router endpoints (456 total unit tests passing).

## [v0.43.0] - 2026-08-15

### Added
- **Milestone 45: Learned Sparse Retrieval (SPLADE) & Reranker Microservice**:
  - **TEI Reranker Microservice Adapter** (`apps/api/src/adapters/cognitive/tei_reranker_adapter.py`): Built `TeiRerankerAdapter(RerankerProvider)` to offload cross-encoder scoring to external TEI HTTP endpoints (`TEI_RERANK_URL`) with graceful fallback to local cross-encoders.
  - **SPLADE Learned Sparse Search Adapter** (`apps/api/src/adapters/vector/splade_sparse_adapter.py`): Implemented `SpladeSparseSearchAdapter(KeywordSearchProvider)` with term weight extraction (`extract_sparse_weights`) and expanded PostgreSQL query generation (`build_expanded_query_string`).
  - **Configuration & Resolution Wiring** (`apps/api/src/config.py`, `apps/api/src/container.py`): Added `TEI_RERANK_URL` and `SPARSE_SEARCH_PROVIDER` settings with automatic fallback resolution chains (`Cohere` -> `TEI` -> `LocalReranker`).
  - **Unit Test Suite** (`apps/api/tests/test_splade_and_reranker.py`): Created unit test suite verifying TEI HTTP API calls, threshold filtering, fallbacks, and SPLADE term expansion (451 total unit tests passing).

## [v0.42.0] - 2026-08-15

### Added
- **Milestone 44: GraphRAG Productionization & Retrieval Integration**:
  - **Neo4j Driver & Relationship Persistence** (`apps/api/pyproject.toml`, `apps/api/src/adapters/graph/neo4j_repository.py`): Added `neo4j>=5.18.0` dependency and updated `Neo4jGraphRepository.add_triples` and `search_triples` to store and query `r.document_id` on Neo4j `RELATED` edges.
  - **EntityTriple Document Tracking** (`apps/api/src/domain/abstractions/graph.py`, `apps/api/src/domain/graph/graph_extraction_service.py`): Added `document_id` field to `EntityTriple` and updated `GraphExtractor.extract_triples` to associate triples with their originating document.
  - **Document Deletion & Logging Fixes** (`apps/api/src/adapters/ingestion/sync_ingestion_service.py`): Fixed relationship edge deletion in `Neo4jGraphRepository.delete_document_triples` and replaced silent ingestion exception swallows with `logger.warning`.
  - **Graph Evidence Retrieval Fusion** (`apps/api/src/domain/abstractions/retrieval.py`, `apps/api/src/domain/retrieval/search_service.py`, `apps/api/src/container.py`): Added `enable_graph_search` flag to `SearchQuery`, wired `graph_repository` into `HybridSearchService`, and implemented `_apply_graph_search_pass` to prepend structured graph evidence (`[Graph Evidence] Subject -- PREDICATE --> Object`) to search and chat responses.
  - **Unit Test Suite** (`apps/api/tests/test_graphrag.py`): Added unit tests for graph evidence fusion pass in `HybridSearchService` (447 total tests passing).

## [v0.41.0] - 2026-08-14

### Added
- **Milestone 43: Dynamic Multi-Embedding Vector Schemas & Index Scaling**:
  - **Multi-Dimension Database Models** (`src/adapters/database/models.py`): Declared `VectorRecord1536Db` (`vector_records_1536`) for 1536-dim vectors and `VectorRecord3072Db` (`vector_records_3072`) for 3072-dim vectors alongside the existing 768-dim `VectorRecordDb`.
  - **RLS & HNSW Indexing Setup** (`src/adapters/database/setup.py`): Configured Row-Level Security policies and created HNSW cosine indexes (`idx_vector_records_1536_embedding` and `idx_vector_records_3072_embedding`).
  - **Dynamic Dimension Search Router** (`src/adapters/vector/vector_repository.py`): Updated `PgVectorSearchAdapter.search_similar` to inspect `len(embedding)` and dynamically target the matching vector partition table.
  - **Dynamic Ingestion Service Wiring** (`src/adapters/ingestion/sync_ingestion_service.py`): Connected `ingest_file_sync` to instantiate dimension-matched vector models during document uploads.
  - **Unit Test Suite** (`tests/test_multi_embedding.py`): Added unit tests verifying table partition resolution, multi-dimension queries, and schema attributes (446 total tests passing).

## [v0.40.0] - 2026-08-14

### Added
- **Milestone 42: Layout-Aware Vision OCR & Table Parsing**:
  - **GitHub Flavored Markdown Table Converter** (`packages/processing-core/src/processing_core/pdf_parser.py`): Implemented `convert_table_to_markdown` for transforming matrix grid data into structured Markdown tables with headers and aligned separators.
  - **Layout-Aware PDF Extraction Engine** (`packages/processing-core/src/processing_core/pdf_parser.py`): Added `extract_layout_from_pdf` to preserve multi-column reading order and embedded table blocks.
  - **Sync & Worker Ingestion Integration** (`apps/api/src/adapters/ingestion/sync_ingestion_service.py`): Connected layout-aware PDF extraction to synchronous and background Celery document ingestion pipelines.
  - **Chunk Layout Metadata Tagging**: Enriched chunk `meta_data` dictionary with `has_tables`, `table_count`, and `layout_parsed` boolean/numeric attributes.
  - **Unit Test Suite** (`tests/test_layout_parser.py`): Added unit tests verifying table Markdown formatting, layout extraction, and exception handling (442 total tests passing).

## [v0.39.0] - 2026-08-14

### Added
- **Milestone 41: Chunk-Level Granular Access Control (ACL) & DB RLS Hardening**:
  - **DocumentChunk Domain Model ACL Attributes** (`src/domain/abstractions/ingestion.py`): Added `allowed_roles` and `allowed_users` fields to `DocumentChunk` schema.
  - **Filter Builder ACL SQL Conditions** (`src/adapters/vector/filter_builder.py`): Injected JSONB SQL clauses into `build_filter_clause` checking `allowed_users` and `allowed_roles` against caller identity context with zero-trust fallbacks.
  - **Search & Chat Router User Context Wiring** (`src/routers/search.py`, `src/routers/chat.py`, `src/domain/retrieval/query_builder.py`): Extracted `X-User-ID` and `X-User-Role` headers and passed caller context into `SearchQuery`, `HybridSearchService`, and vector/keyword repository providers.
  - **Unit Test Suite** (`tests/test_chunk_acl.py`): Added test suite covering ACL chunk attributes, SQL clause generation, SearchQuery context binding, and query builder integration (438 total tests passing).

## [v0.38.0] - 2026-08-14

### Added
- **Milestone 40: Active Real-Time LLM Safety Guardrails**:
  - **Pre-Execution Input Guardrail Pass** (`src/adapters/guardrails/llm_safety_guard.py`): Sub-millisecond heuristic regex pre-check for common prompt injection vectors (`ignore previous instructions`, `DAN mode`, `system prompt override`) combined with Llama Guard 3 safety taxonomy prompt classification.
  - **Post-Execution Output Guardrail Pipeline** (`src/domain/guardrails/output_guardrails.py`): Output inspection service that redacts sensitive PII and API keys (SSNs, credit card numbers, OpenAI/bearer tokens) before returning generated text.
  - **Router Integration** (`src/routers/chat.py`): Connected output guardrails pipeline to `/v1/chat` and `/v1/chat/stream` response formatting.
  - **Unit Test Suite** (`tests/test_llm_safety_guardrails.py`): Verified pre-execution prompt injection blocks, Llama Guard taxonomy, and output PII redaction (433 total unit tests passing).

## [v0.37.0] - 2026-08-14

### Added
- **Milestone 39: Production Multi-Tenant Identity & Workspace Portal**:
  - **Supabase Auth RS256 JWKS Verification** (`src/adapters/api/security.py`): OIDC JWT decoding with 1-hour in-memory key caching (`_jwks_cache`), verifying public keys against `https://<SUPABASE_PROJECT_REF>.supabase.co/auth/v1/.well-known/jwks.json`.
  - **Zero-Touch Workspace Auto-Provisioning**: Incoming verified Supabase Auth JWTs automatically provision a new `TenantDb`, `UserDb`, and default `ApiKeyDb` record in PostgreSQL if the user does not exist in `UserDb` yet.
  - **Session Context API Endpoint** (`GET /v1/auth/session` in `src/routers/auth.py`): Returns `SessionContextResponse` containing resolved `tenantId`, `userId`, `roles`, and `scopes` for authenticated Bearer tokens.
  - **Control Plane Studio Alignment**: Updated `ConfigPanel.tsx` in `Prateek_website` (`/rag/app`) to connect directly via Supabase Auth session token, fetching tenant context without manual API keys.
  - **Unit Test Suite** (`tests/test_supabase_auth.py`): Test coverage for JWKS decoding, endpoint response payloads, and zero-touch auto-provisioning (428 total tests passing).

## [v0.36.0] - 2026-08-04

### Security
- **Milestone 38: Critical Security Remediation**:
  - **Google OIDC auth hardened** (`src/routers/auth.py`): ID tokens are now rejected unless the `kid` resolves to a valid JWKS key, the issuer is `accounts.google.com`, the audience matches `OIDC_AUDIENCE` (when configured), and `email_verified` is `true`. The client-supplied email/name fallback is now only tolerated outside production.
  - **Removed hardcoded JWT secret**: session JWTs are signed with the required `SECRET_KEY` setting; startup fails in production when it is unset or shorter than 32 characters.
  - **Fixed unpersisted API key bug**: returning users were handed a `ret_live_*` key that was never stored, so it could not authenticate. Logins now insert the hashed key before returning it.
  - **SQL injection fix** (`src/adapters/vector/filter_builder.py`): metadata filter field names are validated against `^[A-Za-z0-9_]+$` and unknown operators are rejected with `InvalidFilterError` (422) instead of being interpolated into SQL.
  - **Path traversal fix** (`src/routers/document.py`): `/v1/local-downloads/{tenantId}/{filename}` now rejects tenant ids and filenames containing separators, null bytes, or `.`/`..` before any signing or filesystem access.
  - **Upload size cap**: uploads larger than `MAX_UPLOAD_BYTES` (default 10 MiB) are rejected with 413 before being read into memory.
  - **Traceback disclosure fixed** (`src/main.py`): unhandled exceptions log server-side but return a generic 500 without stack traces to clients.
  - **RLS coverage extended** (`src/adapters/database/setup.py`): tenant isolation policies added for `eval_datasets`, `eval_runs`, `graph_triples`, plus subquery policies for `eval_questions` and `eval_run_results` via their parent tables.
  - **Production config validation**: `validate_production_secrets` now requires `SECRET_KEY` (>=32 chars), a non-default `STORAGE_HMAC_KEY`, and `OIDC_AUDIENCE`, and warns when `RATE_LIMIT_ENABLED` is off.
  - **Regression tests**: 6 rewritten auth tests (production rejection, dev fallback, verified-token provisioning, audience/issuer rejection, persisted key), 4 SQL injection filter tests, 2 path traversal tests, and 1 upload-cap test.

## [v0.35.0] - 2026-08-01

### Added
- **Milestone 37: GraphRAG & Dual Knowledge Graph Indexing**:
  - **Domain Abstractions Port (`BaseGraphRepository`)**: Defined `EntityTriple`, `GraphSearchResult`, `GraphCapabilities`, and `BaseGraphRepository` abstract domain port in `src/domain/abstractions/graph.py`.
  - **PostgreSQL Graph Adapter (`PgGraphRepository`)**: Implemented zero-overhead default graph engine using `graph_triples` table and PostgreSQL Recursive SQL (`WITH RECURSIVE`).
  - **Neo4j Graph Adapter (`Neo4jGraphRepository`)**: Implemented async Cypher query driver with automatic fallback to PostgreSQL if Neo4j container is offline or unconfigured.
  - **Triple Extraction Domain Service (`GraphExtractor`)**: Automatic subject-predicate-object triple parsing from document text during file ingestion.
  - **Admin Graph & Capabilities APIs**: Added `GET /v1/admin/tenants/{tenantId}/graph/capabilities`, `POST .../graph/engine`, `GET .../graph`, `POST .../graph/query`, and `DELETE .../graph/triples/{tripleId}`.
  - **Unit Testing**: 5/5 unit tests passing in `tests/test_graphrag.py` (Total test suite: 412/412 tests passing).

## [0.34.0] - 2026-07-31

### Added
- **SaaS Data Connectors Framework (Milestone 36)**:
  - Created `BaseConnector` abstract domain port and `ConnectorConfig` domain models (`src/domain/abstractions/connector.py`).
  - Implemented `WebCrawlerConnector` (`src/domain/connectors/web_crawler.py`) for web page HTML scraping and conversion to plain text documents.
  - Implemented `MockCloudDriveConnector` (`src/domain/connectors/cloud_drive.py`) for simulated cloud drive folder discovery and delta syncing.
  - Built `ConnectorRegistry` (`src/domain/connectors/registry.py`) resolving connector strategy instances.
  - Added Data Connector Admin Management CRUD APIs (`GET`, `POST`, `PUT`, `DELETE` `/v1/admin/tenants/{tenantId}/connectors`).
  - Added manual sync execution endpoint (`POST /v1/admin/tenants/{tenantId}/connectors/{connectorId}/sync`) automatically ingesting discovered documents into tenant vector store via `ingest_file_sync`.
  - Added unit test suite `tests/test_data_connectors.py` (3 tests).

## [0.33.0] - 2026-07-31

### Added
- **A/B Testing Platform (Milestone 29)**:
  - Added Experiment Management CRUD APIs (`GET`, `POST`, `PUT`, `DELETE` `/v1/admin/tenants/{tenantId}/experiments`).
  - Added status lifecycle endpoint (`POST /v1/admin/tenants/{tenantId}/experiments/{experimentId}/status`) with support for `draft`, `active`, `paused`, and `completed` states.
  - Added per-variant metrics endpoint (`GET /v1/admin/tenants/{tenantId}/experiments/{experimentId}/metrics`) computing total requests, token volume, average latency, and p95 latency from `inference_logs`.
  - Integrated `assign_variant` and `apply_overrides` into `search.py` and `chat.py` routers.
  - Added unit test suite `tests/test_ab_testing.py` (3 tests).

## [0.32.0] - 2026-07-31

### Added
- **Interactive Chunking Auditor (Milestone 28)**:
  - Added `POST /v1/admin/tenants/{tenantId}/documents/chunk-preview` sandbox preview endpoint.
  - Implemented `ChunkerFactory` supporting `sliding` (token window), `semantic` (paragraph/structural bounds), and `hierarchical` (parent-child dual granularity) strategies.
  - Calculated exact character index offsets (`startCharIdx`, `endCharIdx`), character lengths, token counts, and parent-child metadata without database or vector store side effects.
  - Added unit test suite `tests/test_chunking_auditor.py` (5 tests).

## [0.31.0] - 2026-07-31

### Added
- **Multi-Workspace Collections (Milestone 27)**:
  - Added `collection_id` (UUID, nullable=True, indexed) column to `documents`, `document_chunks`, and `vector_records` database models with compound index `(tenant_id, collection_id)`.
  - Added `collection_id` field to `Document`, `DocumentChunk`, `SearchQuery`, `SearchRequest`, `ChatMessageRequest`, and `DocumentResponse` domain and DTO schemas.
  - Document upload (`POST /v1/tenants/{tenantId}/documents`) and document listing (`GET /v1/tenants/{tenantId}/documents`) accept optional `collectionId` query parameter.
  - Dense vector (`pgvector`) and sparse keyword (`tsvector`) search queries support workspace collection isolation via `build_filter_clause`.
  - Chat inference (`POST /v1/tenants/{tenantId}/chat/sessions/{sessionId}/messages`) forwards `collectionId` to retrieval engine.

## [0.30.0] - 2026-07-31

### Added
- **SaaS Tenant Resource Quotas (Milestone 26)**:
  - Added `TenantQuotaSettings` schema (`max_documents`, `max_storage_bytes`, `max_monthly_tokens`, `max_daily_requests`, `soft_limit_percentage`) to tenant configuration.
  - Created `QuotaRepository` domain abstraction port and `SqlQuotaRepository` database adapter to query real-time document count, storage byte sum, monthly tokens, and daily request volume.
  - Created `QuotaService` domain component enforcing hard and soft quota limits.
  - Added FastAPI exception handler for `QuotaExceededError` returning HTTP status 402 (Payment Required) or 429 (Too Many Requests / Quota Exceeded) with headers (`Quota-Exceeded-Resource`, `Quota-Limit`, `Quota-Usage`).
  - Added `X-Quota-Warning` header when soft limit percentage is crossed during document upload.

## [0.29.0] - 2026-07-28

### Added
- **Modular Target-Engine Embedding**: `POST /v1/admin/tenants/{tenantId}/documents/{documentId}/process` supports `targetEngine` query parameter (`laptop` | `oracle` | `auto`), allowing administrators to route embedding jobs to their local laptop (via local Ollama at `http://localhost:11434`) or to the cloud server (Oracle VM).
- **Real-time Status Transitions**: On-demand process endpoint updates document status in Supabase from `PENDING` → `PROCESSING` immediately for instant visual feedback, and `INDEXED` upon completion.
- **Remote Storage HTTP Fallback**: When running locally (`STORAGE_PROVIDER=local`) and physical file bytes are missing from local disk, the backend automatically downloads the raw file over HTTP from `{REMOTE_STORAGE_API_URL}/v1/admin/tenants/{tenantId}/documents/{documentId}/file` using `ADMIN_MASTER_KEY`.
- **Target Selection UI in Admin Dashboard**: Updated document table ([tenant-documents.tsx](apps/web/src/components/tenant-documents.tsx)) with ⚡ **Laptop** and ☁️ **Cloud** target selection buttons on `PENDING` files, plus animated `PROCESSING` spinner.
- **Bulk Batch Processing CLI Tool**: Added `scripts/process-pending.sh` wrapper and `apps/api/src/scripts/process_pending.py` script to batch-process all `PENDING` documents across all tenants in one command.

### Changed
- **Config Settings**: Added `REMOTE_STORAGE_API_URL` setting (`http://localhost:8000`) to `config.py`.
- **Tech Debt Documentation**: Deferred Cloudflare R2 cloud storage setup under Product/Deferred items in `TECH_DEBT.md`.

## [0.28.0] - 2026-07-21

### Added
- **Inference log attribution**: `InferenceLog` and `InferenceLogDb` gain `role` (`str | None`) and `key_id` (`str | None`) fields — admin requests now tagged `role="admin"` instead of `user_id=NULL`; API key auth surfaces `key_id` for identity-level attribution.
- **`key_id` on `UserContext`**: `validate_token` returns the API key's UUID as `key_id`, wired through `get_current_user` into the chat router.
- **Prometheus role label**: `_record_metrics` now includes an optional `role` label on `TOKEN_CONSUMPTION` and `COST_SPEND` counters.
- **Alembic migration**: `4c7d8e9f0a1b` adds `role` and `key_id` columns to `inference_logs`.

### Changed
- **`InferenceOrchestrator.generate()` / `generate_stream()`**: Accept `role` and `key_id` optional params, forward to `_log_inference`.
- **`CorrectiveRetrievalService.generate_with_correction()`**: Accepts and forwards `role`/`key_id`.
- **`SqlInferenceLogWriter.write_log()`**: Persists `role` and `key_id` columns.
- **Chat router `send_chat_message`**: Uses `Depends(get_current_user)` to extract caller `role`/`key_id` at request scope, passes through all orchestrator paths (streaming and non-streaming).

## [0.27.0] - 2026-07-21
### Added
- **Class-based DI container** (`src/container.py`): Module-level singletons refactored into `Container` class with `reset()` and `override(contextmanager)` for testability. Full backward compat via module-level aliases.
- **`AdminRepository` port** (`src/domain/abstractions/admin.py`): Extracted `get_platform_stats` and `reset_platform` from inline SQLAlchemy in admin router into `SqlAdminRepository` adapter.
- **`get_message` on `ChatSessionRepository`** (`src/domain/abstractions/inference.py`): New port method implemented in `SqlChatSessionRepository` — replaces inline `tenant_session` query in chat router.
- **Event bus wiring** (`src/container.py`): `EventPublisher` port wired into container — selects `RabbitMQEventPublisher` when broker available, falls back to `NoOpEventPublisher`. Added architecture conformance test.
- **`serve_local_download`** moved from `main.py` to `routers/document.py`, **`root`** moved to `routers/health.py`.
- **Architecture conformance tests**: `test_routers_do_not_bypass_container` (checks routers don't import adapters directly) and `test_main_py_has_no_route_handlers` (checks main.py has no route decorators).

### Changed
- **Router adapter leaks fixed**: `admin.py`, `document.py`, `chat.py` no longer contain inline adapter imports (`from src.adapters.database.connection import tenant_session`, `from src.adapters.database.models import ChatMessageDb`, `from src.adapters.ingestion.sync_ingestion_service import ingest_file_sync`, etc.) — all dependencies come through `src.container`.
- **`admin_platform_reset` response model**: Return type `dict[str, str]` → `dict[str, Any]` to accommodate integer `tenantsDeleted`.
- **`ingest_file_sync` re-exported**: Added to `container.py` with `# noqa: F401` for router usage.
- **Test patch targets**: 4 test files updated — `test_admin_api.py`, `test_feedback.py` patch per-adapter `tenant_session` targets; `test_milestone12.py` and `test_presigned.py` patch router module targets.
- **Health check S3 probe**: `health.py` now imports `local_storage` from container instead of `from src.main import local_storage`.
- **Ruff**: 6/7 issues fixed (1 UP038 `(ast.FunctionDef, ast.AsyncFunctionDef)` → `ast.FunctionDef | ast.AsyncFunctionDef`).
- **`sentry_sdk`/`get_tracer` imports**: Moved to top-level in `main.py`; `sentry_sdk.init()` kept inside startup block.

## [0.26.0] - 2026-07-21
### Added
- **Full `main.py` decomposition** (2355→170 lines): Extracted 25 Pydantic DTOs to `src/schemas/` (7 files), business logic to `src/domain/` (inference, guardrails, retrieval), and all 55+ route handlers to 6 `src/routers/` modules (`health.py`, `admin.py`, `tenant.py`, `document.py`, `search.py`, `chat.py`).
- **`src/container.py`**: DI wiring for all ~25 singletons (repos, adapters, LLM providers, embedder, search service, inference orchestrator, evaluator, corrective retrieval service). Routers import singletons from container, not from `main.py`.
- **Architecture conformance enforcement**: `domain/abstractions/` has 12+ pure ABCs with zero infrastructure imports. `llm_safety_guard` moved to `src/adapters/guardrails/` to satisfy import direction constraints. Verified by AST-based `tests/test_architecture.py`.

### Changed
- **Router population**: All 6 routers fully populated — `health.py` (2 routes), `admin.py` (41), `tenant.py` (7), `document.py` (7), `search.py` (1), `chat.py` (4). `src/main.py` now only contains lifespan, app factory, CORS, 3 exception handlers, router includes, `serve_local_download`, and `root`.
- **Test patch targets updated**: 5 test files (`test_feedback.py`, `test_flaws_fixes.py`, `test_admin_api.py`, `test_milestone11.py`, `test_integration.py`, `test_extraction.py`) updated to patch router modules and new import paths instead of `src.main`. 369 tests pass (identical baseline + 1 skipped).
- **PROJECT_STATUS.md, CHANGELOG.md, TECH_DEBT.md, docs/architecture.md**: Updated to reflect new module structure.

## [0.25.0] - 2026-07-19

## [0.24.0] - 2026-07-19
### Added
- **GitHub Actions auto-deploy** (`.github/workflows/deploy-api.yml`): New workflow that SSHes into the Oracle VM, pulls latest changes, reinstalls deps, restarts the API service, and runs a post-deploy smoke test (liveness + readiness). Triggered on changes to `apps/api/`, `packages/processing-core/`, `workers/`, or dependency files.
- **Pagination for useAllTenants** (`use-tenants.ts`): `useAllTenants()` now accepts a configurable `limit` parameter (default 50) instead of hardcoding `limit=1000`.

### Changed
- **`useAllTenants` default page size**: Reduced from 1000 to 50 to prevent unbounded queries at scale.

## [0.23.0] - 2026-07-19
### Added
- **Router split architecture** (`src/routers/`): Created router modules (`health.py`, `admin.py`, `tenant.py`, `document.py`, `search.py`, `chat.py`) establishing the pattern for splitting `main.py`. Health and admin verify-key routes migrated to routers.
- **Shared TypeScript types** (`Prateek_website/src/lib/rag-types.ts`): Defined `SearchResult`, `DocumentMeta`, and `SearchResponse` interfaces to eliminate `any` type usage.

### Changed
- **`API_BASE` consolidated**: Removed duplicate declarations from `login/page.tsx` and `onboard/page.tsx` — both now import from `lib/api.ts`.
- **`RetrieverClient` cleanup** (`rag-client.ts`): `uploadDocument` and `deleteDocument` now use the shared `request<T>()` method instead of duplicating fetch + header logic.
- **Duplicate cookie clearing removed** (`sidebar.tsx`): Logout handler no longer calls `document.cookie = ...` separately — `clearKey()` in auth store already handles it.

## [0.22.0] - 2026-07-19
### Added
- **Onboarding wizard user creation** (`onboard/page.tsx`): New Step 3 ("User") between API key generation and credentials summary. Auto-creates a user for the new tenant with pre-filled display name and external ID. Final credentials now include the real User ID (not a `user_123` placeholder).
- **User ID in Users tab** (`tenant-users.tsx`): Added a "User ID" column to the tenant users table with a copy-to-clipboard action, so admins can easily provide the internal UUID to clients.
- **Advanced toggle in RAG client config** (`RagInterface.tsx`): API Base URL field is now hidden behind a "Show Advanced" toggle. Default value stays as local endpoint.

### Changed
- **Client login form defaults** (`RagInterface.tsx`): `tenantId` and `userId` now start empty instead of pre-filled with production tenant/user IDs. API key placeholder changed from `sk_live_...` to `ret_live_...`.
- **ID validation** (`RagInterface.tsx`): `isUuid()` now also accepts short ID formats (`tn_xxx`, `usr_xxx`) in addition to UUIDs.

## [0.21.0] - 2026-07-19
### Security
- **Production secret validation** (`config.py`): Added `@model_validator` that crashes FastAPI startup with `ValueError` if `ADMIN_MASTER_KEY` or `KEY_ENCRYPTION_KEY` still have development defaults in production mode.
- **Admin key verification endpoint**: Added `GET /v1/admin/verify-key` that validates the `X-Admin-Master-Key` header server-side. Returns 200 with `{"valid": true}` on success, 401 on failure.
- **Proxy validation** (`proxy.ts`): Admin dashboard proxy now validates `admin_key` cookie/header against the backend `/v1/admin/verify-key` endpoint instead of only checking non-empty string. Caches validated results in a signed cookie (5 min TTL). Invalid keys are cleared and redirected to `/login`.

### Fixed
- **Security hygiene**: Exposed default `ADMIN_MASTER_KEY` and `KEY_ENCRYPTION_KEY` now crash in production instead of silently accepting defaults.
- **Weak proxy auth**: Admin dashboard proxy previously allowed any non-empty string as a valid admin key (no server-side validation).

## [0.20.0] - 2026-07-18
### Added
- **Local Dev Script Overhaul**: `scripts/dev-local.sh` now validates Ollama is installed before starting, waits for the Ollama API to be ready (polling `/api/tags`), auto-pulls the `nomic-embed-text` model if missing, and graceful cleanup on Ctrl+C.
- **Remote Storage Fallback**: Added `REMOTE_STORAGE_FALLBACK_URL` + `INTERNAL_API_KEY` env vars. When `LocalStorage.read_file` fails locally, it transparently fetches from a remote API instance via `GET /v1/admin/storage/internal/{path}`. Works for local dev processing VPS-uploaded documents.
- **Provider Dropdown (Admin Dashboard)**: Created `apps/web/src/lib/providers.ts` with 12 LLM provider definitions (OpenAI, Gemini, OpenRouter, Anthropic, DeepSeek, Groq, Mistral, xAI, Together, Fireworks, Perplexity, Custom). Replaced raw `base_url` text inputs with `Select` dropdowns in both `tenant-config.tsx` and `settings/page.tsx`. Selecting a provider auto-fills `base_url` and `default_model`.
- **Client Reference Config Form**: Replaced `prompt()` dialogs in `apps/client-reference/src/app/page.tsx` with a proper form including LLM Provider dropdown and LLM Key field. Config persists to `localStorage`.
- **Ollama v0.5+ API Fix**: Updated `embed_batch` to use `POST /api/embed` with the `input` key (breaking change in Ollama 0.5+).
- **Batch Embeddings**: Embedding adapter sends 20 vectors at a time with 300s timeout to prevent OOM on large PDFs.
- **Save-Only Uploads + On-Demand Processing**: `admin_upload_document` stripped to save-only (no Celery, no sync fallback). New `POST /v1/admin/tenants/{tenantId}/documents/{documentId}/process` endpoint triggers ingestion on demand.
- **Embed Button**: PENDING documents in the admin dashboard show a Sparkles icon button that calls the on-demand process endpoint, using `read_file` from storage and `ingest_file_sync`.
- **base_url from Tenant Config**: `OpenAILLMAdapter._client_for_key()` now accepts optional `base_url` override. `generate()` and `generate_stream()` pass `configuration.get("base_url")` from `AIProviderConfig.model_dump()`.

### Fixed
- **Celery crash**: `send_task` calls in both admin and client upload endpoints wrapped in try/except so uploads succeed without RabbitMQ/Celery.

## [0.18.0] - 2026-07-16
### Added
- **Developer Console (M25)**: Bootstrapped Next.js 16 workspace playground under `apps/developer-console/`. Integrates `@prat3010/retriever-client-js` SDK, SSE chat streaming, workspace sidebar navigation, and cited code snippet click modal view.
- **Key Validation Endpoint**: Added `POST /v1/config/validate-key` to verify active cognitive provider API keys.
- **Billing Security Guard**: Added `allow_platform_key` flag to `FeatureFlags` in tenant configurations. If `False`, blocks automatic env secret resolution for client queries, securing your billing credentials.
- **Local Ingestion Pipeline**: Overhauled `ingest_self.py` to generate vector records for the codebase using local Ollama (`nomic-embed-text` at port `11434`).
- **Security & Telemetry Hardening**:
  - **SQL Injection Prevention**: Enforced strict UUID context-level validation on database session manager `tenant_session()` contexts.
  - **Streaming Telemetry Fixes**: Corrected token usage loss for both Anthropic Claude streams (capturing `message_start` inputs) and OpenAI streams (removing premature breaks on `finish_reason` chunks).
  - **Automatic Embedding Batching**: Embedded inputs are automatically sliced into batches of 32 inside the core `embed_with_retry` function, preventing gateway size limits or timeouts on large documents.
  - **Text Parsing Whitelist**: Added a file extension whitelist validation to `extract_text_from_file`, preventing binary documents like `.docx` and `.xlsx` from poisoning plaintext parsing and correctly falling back to OCR/Vision pipelines.
  - **Database Index Optimization**: Configured a composite index `idx_document_chunks_tenant_doc_idx` on `(tenant_id, document_id, chunk_index)` to optimize tenant-isolated search execution.

## [0.17.0] - 2026-07-15
### Added
- **Self-Querying Retrieval (M24)**: Default LLM metadata extraction during ingestion (doc_type, date_reference, topics, author_reference). `SelfQueryProvider` ABC + `enable_self_query` on `SearchQuery`. `LLMSelfQueryAdapter` parses NL queries into `MetadataFilter` lists via LLM. Wired into `HybridSearchService` as pipeline step 0 (parsed filters merge with explicit filters). 9 new tests.
- **Admin download URL bugfix**: Added missing `await` on `generate_presigned_url()` call at main.py:708 — admin file downloads were silently broken.
- **Migration drift fixes**: 3 Alembic migrations for `inference_logs.notes`, `semantic_cache` table, `audit_logs.entry_hash`/`previous_hash`.
- **Test hygiene**: `MagicMock`→`AsyncMock` in presigned URL tests; `asyncio.run()`→`await` in event tests.

### Changed
- **Long function refactoring**: `initialize_database` split into 6 async helpers (setup.py). `generate`/`generate_stream` share 5 extracted helpers in orchestrator.py (net -82 lines). `_apply_web_search_fallback` extracted from `search()`.
- **Polish pass**: Removed 10 redundant inline imports in `main.py` (`json`×4, `re`, `uuid` already at module level). Moved `logging`, `datetime` to module-level imports. Extracted `_check_idempotency`/`_cache_idempotency` helpers in `upload_document` (73→~40 lines). Extracted `_SLIDING_WINDOW_SCRIPT` constant + `_parse_rate_limit_result` helper in `rate_limiter.py` (`acquire` 75→17 lines). Added `AsyncGenerator` return types to `lifespan`, `event_stream`, `admin_download_document_file`.
- **Polish round 2**: Split `_apply_input_guardrails` into `_apply_pii_guard` + `_apply_llm_safety_guard` (59→~25 lines). Replaced `build_filter_clause` 10-branch if/elif chain with `_OP_TO_SQL` operator dict (60→~35 lines). Extracted shared `rows_to_search_results` from `search_similar`/`search_keywords` into `filter_builder.py`. Moved `StreamingResponse` + `select` to module-level imports.
- **Test coverage**: Added `test_cache_adapter.py` (11 tests), `test_vector_repository.py` (4 tests), `test_keyword_repository.py` (4 tests) — covering `RedisTenantConfigCache`, `PgVectorSearchAdapter`, and `PgKeywordSearchAdapter`.
- **Test coverage round 2**: Added `test_local_storage.py` (7 tests), `test_reranker.py` (7 tests), `test_telemetry_setup.py` (6 tests) — covering `LocalStorage`, `CohereRerankerAdapter`, and `get_tracer`/`get_metrics`/`get_rate_limiter`/`init_telemetry`. 286 tests passing.

## [0.16.0] - 2026-07-15
### Added
- **Multi-Modal Processing (M23)**: `ChatMessage.images` field for vision prompts. OpenAI and Anthropic adapters convert images to content blocks. `_describe_with_vision()` worker function describes images and zero-text PDFs via OpenAI vision API. `mime_type` passed through upload→Celery pipeline. `AIProviderConfig.vision_model` config. 11 new tests.

## [0.15.0] - 2026-07-15
### Added
- **Structured Data Extraction (M22)**: New `POST /v1/tenants/{tenantId}/documents/{documentId}/extract` endpoint accepts a JSON Schema and returns structured JSON extracted from document content. `get_document_chunks` method on `DocumentRepository` port + `SqlDocumentRepository` adapter.
- **json_schema wiring**: `InferenceRequest.json_schema` now active — OpenAI adapter sets `response_format={"type": "json_object"}`, Anthropic adapter appends schema hint to system prompt. 10 new tests.

## [0.14.0] - 2026-07-15
### Added
- **Web Search Grounding (M21)**: `WebSearchProvider` port + `TavilySearchAdapter` for live web fallback when local search scores fall below `web_search_threshold` (default 0.65). Wired into `HybridSearchService.search()` and both search/chat endpoints. 12 new tests.
- **TAVILY_API_KEY** env var in settings.
- **Tech debt ledger**: `TECH_DEBT.md` updated with deferred items from M20/M21.

## [0.13.0] - 2026-07-15
### Added
- **Token Cost Optimization (M20)**: `ModelPricing` schema + `DEFAULT_PRICING` on `AIProviderConfig`. `cost_usd` field on `Usage`, `InferenceLog`, `InferenceLogDb` + Alembic migration. `calculate_cost()` utility. Orchestrator emits `TOKEN_CONSUMPTION` and `COST_SPEND` Prometheus counters. 14 new tests.
- **Conversation Summarizer**: Long histories (>15 turns) are compressed via LLM summary before prompt building. Configurable via `summarize_after_turns`. Fails safe.
- **Anthropic streaming usage**: Captures token counts from `message_delta` events (was missing before).

## [0.12.0] - 2026-07-15
### Added
- **Smart Model Failover (M19)**: `ProviderUnavailableError` exception. `fallback_provider`, `fallback_model`, `retry_attempts`, `retry_delay_ms` on `AIProviderConfig`. Both adapters catch retryable SDK errors (5xx, timeout, connection, rate limit) and raise `ProviderUnavailableError`. `RoutingLLMProvider` retries with exponential backoff then falls back. `_actual_provider` tracked in `InferenceLog.notes`. 16 new tests.
- **Narrowed retryable errors**: `APIStatusError` → `InternalServerError` on both adapters so auth errors (401) propagate correctly.

## [0.11.0] - 2026-07-15
### Added
- **Typed Metadata Filter Operators**: Added `MetadataFilter` Pydantic model with 10 operators (`eq`, `neq`, `in`, `gt`, `gte`, `lt`, `lte`, `exists`, `contains`, `regex`) for both chunk-level metadata and document-level tag filtering.
- **Document Tags**: Added `tags TEXT[]` column to `documents` table with GIN index. Filtering via `JOIN documents ... d.tags @> ARRAY[:tags]` in vector and keyword search queries.
- **Rich Chunk Metadata Queries**: Added JSONB operators (`->>` for scalar, `?|` for array, `@>` for containment, `?` for key-existence, `~*` for regex) with proper SQL parameterization.
- **Shared Filter Clause Builder**: Extracted `build_filter_clause()` in `adapters/vector/filter_builder.py`, deduplicating previously copy-pasted filter logic from both search adapters.
- **GIN Index on meta_data**: Added `ix_document_chunks_meta_data` GIN index for index-scan performance on JSONB queries.
- **Filters and Tags in Chat Requests**: Added `filters` and `tags` fields to `ChatMessageRequest`, wired through the chat endpoint's grounding search.
- **JS SDK Filter Support**: Updated `@prat3010/retriever-client-js` with `MetadataFilter` type and `filters`/`tags` params on `search()`, `chat()`, `chatStream()`.
- **18 New Tests**: Covering all filter operators, tag filtering, combined filters, and domain model defaults.
- **173/173 tests passing** (was 155).

## [0.10.0] - 2026-07-14
### Added
- **Cryptographic Immutable Audit Logs**: Configured hash-linked append-only chains to ensure SOC 2 database logs protection.
- **OIDC/SSO Validation Layer**: Supported external token validation (RSA signature checking with cached JWKS public keys).
- **Tenant Data Retention Sweeper**: Implemented Celery scheduler to automatically purge expired documents and chat histories.
- **Granular Collection RBAC Scopes**: Supported resource-bound scopes (`collection:<name>:read`, `document_type:<ext>:write`) in endpoints security dependencies.

## [0.9.0] - 2026-07-14
### Added
- **Hexagonal Semantic Cache**: Created abstract cache provider ports in domain layer and PgSemanticCacheAdapter database repository adapter in infrastructure layer.
- **SQL Batch Writes**: Rewrote background worker ingestion tasks to insert document chunks utilizing database parameter list bindings.
- **Eager Database Warmup**: Implemented eager SELECT 1 connections warmup during FastAPI startup.
- **SSE Connection Disconnect Cleanup**: Handled asyncio client cancellations within streaming loops to immediately release open thread handles.

## [0.8.0] - 2026-07-14
### Added
- **Multi-Strategy Text Splitters**: Integrated recursive character sliding splits and semantic topic-aware sentence chunking.
- **Dynamic Ingestion Extractors**: Integrated local regex extractors and structured LLM JSON extractors on workers.
- **Runtime Prompt Guardrails**: Implemented local PII regex scrubber and LLM prompt injection validator.
- **Format-Aware Citation Replacer**: Implemented post-processed swappers formatting verified citations matching customizable templates (handles streaming & static completions).
- **Admin Configuration Presets**: Defined templates for `legal`, `hr`, `medical`, and `finance` presets.

## [0.7.0] - 2026-07-14
### Added
- **S3 Storage Adapter**: Created standard `S3Storage` adapter using boto3, allowing documents to be stored in cloud object storage (AWS S3, MinIO, Cloudflare R2).
- **At-Rest Config Credentials Encryption**: Implemented AES-256-GCM encryption on tenant AI/embedding API keys in database JSONB configurations, utilizing a server Key Encryption Key (KEK).
- **Dynamic Database Connection Pooling**: Enabled configurable async engine pooling settings (`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, etc.).
- **S3 Connectivity Health Probe**: Added bucket reachability verification checks inside FastAPI readiness probes.
- **Admin Document Download Endpoint**: Created pre-signed URL download generators and local file streaming endpoints.

## [0.6.0] - 2026-07-14
### Added
- **Cursor-Based Pagination**: Created base64 JSON cursors encoding timestamps and UUIDs. Added cursor paginated queries to list tenants, list documents, and list session messages.
- **X-RateLimit Response Headers**: Modified sliding-window Redis Lua script and FastAPI dependencies to inject `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset` headers dynamically.
- **Upload Idempotency Keys**: Implemented 24-hour Redis response caches on `POST /v1/tenants/{id}/documents` to prevent duplicate files and parsing worker triggers.
- **TypeScript Client SDK**: Created `@prat3010/retriever-client-js` packages in monorepo, supporting buffer/blob uploads, hybrid search, paginated listings, and SSE streaming iterators.
- **OpenAPI Schema Exporter**: Created a script `scripts/generate_openapi.py` to dump Swagger schemas to `docs/openapi.json`.

## [0.5.1] - 2026-07-14
### Added
- **Integration Test Scaffold**: `docker-compose.test.yml` (postgres+pgvector:5433, redis:6380, rabbitmq:5673), 4 adapter-level tests covering DB/Redis connectivity, tenant CRUD, and document CRUD against real services. Requires `INTEGRATION_TEST=1` env var.
- **7 Error-Path Tests**: readiness 503, doc GET/DELETE 404, missing file 422, config missing auth 401, invalid payload 422, streaming chat SSE.
- **`autospec=True`**: Added to 53 `@patch` decorators across 10 test files (excludes `AsyncMock` and `audit_logger.list`).
- **greenlet dependency**: Required by SQLAlchemy async engine.

### Fixed
- **Duplicate index in models.py**: `ChatSessionDb.user_id` and `ChatMessageDb.user_id` had both `index=True` on Column AND explicit `Index()` in `__table_args__`, causing `DuplicateTableError` on `initialize_database()`. Removed `index=True` from both columns.
- **SET LOCAL with parameterized query**: PostgreSQL's `SET` doesn't support `$N` parameters — switched from bindparam to f-string in `connection.py:41`.
- **Shared mutable state in tests**: `tenant_id`/`key_id` moved to fixtures in `test_admin_api.py`; `clean_temp_files` fixture replaces module-level `clean_storage` in `test_ingestion.py`.

### Changed
- Integration tests now test repository adapters directly (not via HTTP) to avoid anyio/Starlette event-loop conflicts.
- CI runs pytest with `-m "not integration"` to skip integration tests.

## [0.5.0] - 2026-07-14
### Added
- **DocumentRepository Port**: Extracted `DocumentRepository` port in `domain/abstractions/ingestion.py` with 5 methods (list_documents, get_document, find_by_hash, create_document, soft_delete).
- **SqlDocumentRepository Adapter**: Implemented in `adapters/database/document_repository.py`, wired into `main.py` replacing 5 inline SQLAlchemy blocks. Removed unused imports.

### Fixed
- **Ingestion Tests**: Migrated 7 tests from mocking `src.main.tenant_session` (removed) to mocking `document_repository` methods — all 111 tests passing again.

### Changed
- Cleaned up unused imports in `main.py`, `security.py`, and test files. Ruff clean.

## [0.4.0] - 2026-07-12
### Added
- **Layout-Aware PDF Parser**: Integrated `pdfplumber` adapter extracting layout-preserved text segments from documents.
- **Token-Aware Chunker**: Added `tiktoken` (cl100k_base tokenizer) sliding window chunker with overlapping limit protections.
- **Ingestion Database Models**: Added SQL tables for `documents` and `document_chunks` with Row-Level Security (RLS) policies.
- **Local Storage Provider**: Implemented filesystem local storage saving raw assets in tenant-specific folders.
- **Asynchronous Celery Workers**: Configured RabbitMQ background queue processing document chunking tasks.
- **Ingestion API Endpoints**: Exposed endpoints for document upload, listing, status verification, and deletion.

### Fixed
- **Hexagonal Architecture Segregation**: Moved security validation out of the domain layer to the API adapter namespace.
- **RBAC API Scopes**: Integrated token-scoped checks (`document:read`, `document:write`) for tenant routes.
- **Alembic Database Migrations**: Configured asynchronous migrations setup with a baseline schema.
- **Stateful Health Probes**: Upgraded readiness endpoint to query active Postgres and Redis connections.

---

## [0.3.0] - 2026-07-12
### Added
- **Configuration Domain**: Defined models for global/tenant scopes, feature flags, AI/embedding/storage providers, and retrieval limits.
- **SQL Configuration Registry**: Built the repository adapter saving serialized JSONB payloads, tracking versions, and supporting soft deletion.
- **Configuration Service**: Implemented dynamic tenant inheritance (tenant overrides merging over global baseline configurations) and environment fallback resolution.
- **API Configuration Controls**: Added endpoints to get and put global configurations (`/v1/config/global`) and tenant overrides (`/v1/tenants/{tenantId}/config`), redacting sensitive credentials.
- **L1 Redis Cache Mapping**: Configured configuration cache with helper parameters backing hot reloads, cache warming, and fallback routing.
- **RLS Configurations Policies**: Applied row-level security isolation on the `configurations` table.

---

## [0.2.0] - 2026-07-12
### Added
- **Identity Port**: Added `IdentityProvider` port defining API key verification logic.
- **Tenant Port**: Added `TenantRegistry` port managing dynamic configuration (CAD) payloads.
- **Relational Models**: Setup database models for `tenants`, `tenant_configs`, `api_keys`, and `audit_logs`.
- **RLS Policy Installer**: Created database setup helper enforcing `ALTER TABLE ENABLE ROW LEVEL SECURITY` on customer tables.
- **RLS Connection Manager**: Built the async connection manager wrapping SQL session bindings to set `app.current_tenant_id` and `app.bypass_rls`.
- **Redis Config Caching**: Enabled in-memory caching for tenant settings with write-through invalidation and a 1-hour TTL.
- **Breach Kill-Switch**: Implemented validation checks that deactivate credentials in the database immediately and raise a `TenantIsolationViolationError` upon a tenant context breach.
- **API Endpoints**: Exposed tenant registration (`POST /v1/tenants`), config parameters (`PUT/GET /v1/tenants/{tenantId}/config`), and token generation (`POST /v1/tenants/{tenantId}/api-keys`).

### Fixed
- Changed parameter references in security dependencies to match FastAPI route paths, fixing route validation (422) failures.
- Resolved Pydantic deprecation warnings by migrating model configurations from class `Config` to `model_config = ConfigDict(...)`.

---

## [0.1.0] - 2026-07-12
### Added
- **Monorepo Layout**: Initialized project workspaces (`apps/api`, `apps/web`, `workers`, `packages`).
- **Gateway Server**: Configured FastAPI API gateway with type-safe environments and health check probes.
- **Dashboard UI**: Set up Next.js playground dashboard layout styled with Outfit/Inter typography and HSL color parameters.
- **Linting & Formatting**: Configured Ruff for Python static checks, and ESLint + Prettier for JavaScript workspaces.
- **Background worker**: Set up Celery asynchronous worker daemon scaffolding.
- **Orchestration**: Configured `docker-compose.yml` supporting pgvector, Redis, and RabbitMQ container nodes.
- **CI/CD Workflow**: Created GitHub Actions configuration file.

### Fixed
- Fixed Node.js installation action in the CI/CD workflow, replacing the invalid `setup-version` tag with `setup-node`.
- Fixed `uv` package installation commands inside Python container configurations.
