# 🗺️ Retriever — Open-Source Product & Architectural Roadmap

> **The un-bloated, Hexagonal alternative to LangChain + Pinecone + LiteLLM + Celery.**  
> *Strict PostgreSQL Row-Level Security, lexical & optional ONNX MaxSim reranking, GraphRAG, programmable rule guardrails, scale-to-zero vLLM serving, and sovereign edge sync.*

---

## ⚡ Current Status: Enterprise Production Ready (v2.7.0)

Retriever maintains **25 active production platform batteries** wired through strict Hexagonal dependency injection (verified via AST Zero-Toy static gates across core retrieval, multi-tenant RLS isolation, GraphRAG, visual DAG workflows, non-autoregressive decision planes, and enterprise SSO/SCIM).

👉 **Looking for granular historical milestone logs (M1–M109)?**  
See our exhaustive historical engineering record: [`docs/engineering/MILESTONES_HISTORY.md`](docs/engineering/MILESTONES_HISTORY.md).

---

## 🔋 The 25 Production Platform Batteries Matrix

All 25 batteries are registered in `BatteryService` (`apps/api/src/domain/batteries/battery_service.py`) and backed by authentic PostgreSQL 16 + pgvector, Celery async queues, `pdfplumber` (+ optional worker RapidOCR ONNX), and local Ollama embeddings:

| Battery # | Battery Identifier | Category | Architectural Foundation | Status |
|:---:|:---|:---|:---|:---:|
| **1** | `bm25_sparse_retrieval` | Core Retrieval | Dual-channel PostgreSQL FTS with English stemming, GIN indexing & Okapi BM25 Stage-2 ranking | ✅ Production |
| **2** | `pgvector_hnsw_dense` | Core Retrieval | pgvector HNSW cosine indexing with dynamic dimensionality (`768`, `1536`, `3072`) and RRF fusion | ✅ Production |
| **3** | `colbert_maxsim_reranker` | Late Interaction | Deterministic bigram Dice lexical MaxSim (opt-in `ENABLE_NEURAL_COLBERT=true` ONNX via FastEmbed) | ✅ Production |
| **4** | `pdfplumber_layout_parser` | Ingestion | `pdfplumber` text/table layout extraction + optional asynchronous Celery RapidOCR ONNX | ✅ Production |
| **5** | `rlm_python_repl` | Code Execution | Subprocess-isolated (`python -I`, `setrlimit`) Python REPL AST execution sandbox | ✅ Production |
| **6** | `graphrag_hdbscan_clustering` | Graph Reasoning | HDBSCAN semantic community detection and dual-engine GraphRAG summarization | ✅ Production |
| **7** | `neo4j_cypher_graph` | Knowledge Graph | Enterprise Cypher graph engine with automatic PostgreSQL Recursive CTE fallback (`STANDBY` when unconfigured) | ✅ Production |
| **8** | `isolation_forest_sentinel` | ML Operations | Scikit-Learn unsupervised `IsolationForest` anomaly scoring with automated token quarantine | ✅ Production |
| **9** | `token_shield_rate_limiter` | Rate Limiting | Distributed Redis sliding-window token throttling with local LRU fallback | ✅ Production |
| **10** | `llama_guard_safety_rails` | LLM Safety | Regex prompt-injection pre-filter + LLM moderation classifier (`S1–S13`) with fail-closed toggle | ✅ Production |
| **11** | `heuristic_context_compression` | Token Optimization | Deterministic lexical redundancy, filler-phrase, and factual-density pruning | ✅ Production |
| **12** | `programmable_rule_guardrails` | Conversational Safety | PostgreSQL RLS persisted regex & Colang-style dialogue rails and factual grounding checks | ✅ Production |
| **13** | `serverless_gpu_vllm` | ML Serving | Modal / BentoML vLLM client (`STANDBY` / HTTP 503 when unconfigured) & Postgres-backed embedding LoRA weights | ✅ Production |
| **14** | `sovereign_edge_sync` | Edge Distribution | Embedded SQLite 3 FTS5, binary float32 BLOB vectors & differential delta sync | ✅ Production |
| **15** | `universal_mcp_server` | Tool Protocols | JSON-RPC 2.0 & SSE Model Context Protocol server exposing dynamic platform tools | ✅ Production |
| **16** | `react_execution_loop` | Agentic Workflows | Autonomous multi-turn ReAct reasoning loop with self-healing error recovery | ✅ Production |
| **17** | `cognitive_agent_memory` | Agent Memory | PostgreSQL RLS persistence (`cognitive_memories`, 768-dim pgvector), Ebbinghaus decay & experience distillation | ✅ Production |
| **18** | `multi_agent_consensus` | Multi-Agent Systems | LLM-driven multi-perspective reflection & consensus synthesis (`/consensus/generate`) | ✅ Production |
| **19** | `cdc_community_connectors` | System Extensibility | PostgreSQL/MySQL CDC, S3/R2 object watchers, GitHub, Slack & web crawler (zero sandbox stubs) | ✅ Production |
| **20** | `multimodal_vision_graphrag` | Computation Graph | SVG/JSON diagram parsing + Vision LLM schematic extraction (fail-closed HTTP 415/503) & GraphRAG | ✅ Production |
| **21** | `signed_merkle_attestation` | Safety & Defense | PostgreSQL RLS persisted SHA-256 binary Merkle trees & Ed25519-signed Grounding Certificates | ✅ Production |
| **22** | `enterprise_identity_federation` | Safety & Defense | SAML 2.0 IdP SSO + PostgreSQL-persisted RFC 7644 SCIM 2.0 directory sync & RB-VAC filtering | ✅ Production |
| **23** | `enterprise_saas_connectors_acl` | System Extensibility | Google Workspace, Notion, Confluence/Jira, Microsoft 365 delta crawlers & JSONB ACL (`?|`) filtering | ✅ Production |
| **24** | `visual_dag_workflow_composer` | System Extensibility | Declarative DAG compilation + Kahn's cycle detection + live Search/LLM/Guardrail execution | ✅ Production |
| **25** | `system_one_fast_decision_plane` | ML Intelligence | Non-autoregressive typed decision evaluation & calibrated confidence routing (TypeSafe Jev Engine) | ✅ Production |

---

## 🚀 Active Open-Source Releases & Roadmap (2026+)

### Milestone 110: Public Open-Source Launch (v1.0.0-rc1) — **Completed**
- [x] **Public GitHub Repositories:** Both [`retriever`](https://github.com/prat3010/retriever) and [`Prateek_website`](https://github.com/prat3010/Prateek_website) published public with Apache 2.0 open-source licensing.
- [x] **1-Line Quickstart Script:** `curl -fsSL https://get.retriever.run | bash` with automated environment sensing (Apple Silicon MPS / NVIDIA CUDA / CPU) and 1-click Docker Compose launch.
- [x] **Decoupled API Client SDKs:** Standalone `@prat3010/retriever-client` on npm (TypeScript/ESM/CJS) and `retriever-python` on PyPI (Sync/Async) covering all surviving platform APIs.
- [x] **Hacker News & X Launch:** Open-source collateral, release notes, and empirical benchmarks.

### Milestone 111: Community Connectors Ecosystem (v1.1.0-alpha1) — **Completed**
- [x] **Enterprise Data Connectors:**
  - PostgreSQL & MySQL high-watermark Change-Data-Capture (CDC) connector with chronological watermark cursor tracking (`DatabaseCdcConnector`).
  - S3-compatible cloud object storage watcher for AWS S3, Cloudflare R2, MinIO, and GCS with ETag differential change detection (`S3StorageConnector`).
  - GitHub repository markdown docs, issues, and pull request sync with `since` cursor tracking (`GitHubConnector`).
  - Slack channel history and thread aggregation connector with timestamp cursor tracking (`SlackConnector`).
- [x] **Custom Ingestion Pipeline SDK:** Standardized `BaseConnector` lifecycle, `BaseDocumentParser`, `@register_connector` decorator for dynamic third-party extensions, and `GET /v1/admin/connectors/manifests`.
- [x] **Platform Battery No. 23 Registration:** Cataloged `cdc_community_connectors` in `BatteryService` under `SYSTEM_EXTENSIBILITY`.
- [x] **Decoupled Client SDKs Updated:** Added connector management methods to `@prat3010/retriever-client` and `retriever-python`.

### Milestone 112: Production Helm Charts (v1.2.0-alpha1) — **Consolidated (`Operator Simulator Retired`)**
- [x] **Official Production Helm 3 Chart:** Configurable Helm chart in `deploy/helm/retriever/` orchestrating multi-replica FastAPI pods, Next.js Web Studio, HPA v2, Ingress with cert-manager TLS, PostgreSQL 16 + pgvector StatefulSet, and Redis 7. *(The in-memory Kubernetes Operator simulator & `/v1/admin/operator/*` routes were purged in Remediation Phase `R2.2`.)*

### Milestone 113: Multimodal Vision GraphRAG & Schematic Ingestion (v1.3.0-alpha1) — **Completed**
- [x] **Platform Battery No. 25 Registration:** Cataloged `multimodal_vision_graphrag` in `BatteryService` under `COMPUTATION_GRAPH`.
- [x] **Architectural Schematic Parsing Engine:** Pure domain `SchematicExtractor` parsing SVG XML layouts, binary image headers, flow patterns, and directional connectors with protocols.
- [x] **Normalized Coordinate Geometry:** `BoundingBox` validation ensuring strict $[0.0, 1.0]$ bounds, IoU math, and architectural ontology classification (`api_gateway`, `database`, `microservice`, `queue`, `client_app`, `cache`, `storage`, `auth_service`).
- [x] **Cross-Modal Knowledge Graph Traversal:** Multi-hop graph search linking visual layout components to textual documentation chunks with verifiable visual citations (`[Schematic: ... | Box: ... | "..."]`).
- [x] **FastAPI Multimodal Endpoints:** Mounted `/v1/tenants/{tenantId}/vision/schematic/extract`, `/extract-text`, `/graph/query`, `/schematics/{documentId}`, and `/v1/graph/multimodal/status`.
- [x] **Decoupled SDKs Extended:** Added full Vision GraphRAG API parity to `@prat3010/retriever-client` (npm) and `retriever-python` (PyPI).
- [x] **Control Plane Visual Lightbox:** Integrated visual citation badges and responsive `<Portal>` bounding-box inspection lightbox in `ChatPanel.tsx` with Design System 2.0 theme parity.

### Milestone 114: Voice Streaming Stack — **Retired (`R2.1`)**
- In-process `WhisperTranscriptionAdapter` / `SpeechSynthesisAdapter` / `/voice/*` routes and tables (`voice_sessions`, `voice_turns`) were removed in Remediation Phase `R2.1` to enforce Zero-Toy authenticity (production voice integrations belong in dedicated live telephony/WebRTC pipelines rather than simulated audio frames).

### Milestone 118: Signed Merkle Vector Attestation & Verifiable Grounding (v1.8.0-alpha1) — **Completed**
- [x] **Platform Battery No. 21 Registration:** Cataloged `signed_merkle_attestation` in `BatteryService` under `SAFETY_DEFENSE`.
- [x] **Deterministic Binary Merkle Trees:** Canonical SHA-256 Merkle DAG construction with odd-leaf duplicate padding and leaf commitments persisted in PostgreSQL RLS tables (`merkle_document_roots`).
- [x] **Sub-Millisecond Inclusion Proofs:** Generated authenticated inclusion proof paths ($\pi_i$) allowing logarithmic verification without revealing sibling or leaf plaintext text.
- [x] **Ed25519-Signed Grounding Certificates:** Asymmetric digital signatures (`ATTESTATION_AUTHORITY_SEED`, fail-closed in production) persisted in `grounding_certificates` (PostgreSQL FORCE RLS).
- [x] **FastAPI REST Endpoints:** Mounted `/v1/attestation/health`, `/v1/attestation/verify`, and tenant-authenticated `/v1/tenants/{tenantId}/attestation/{merkle-root,proof/chunk,attest,certificates}` endpoints.
- [x] **Decoupled API Client SDKs Extended:** Added full Merkle root, chunk proof, attestation, and verification API parity to `@prat3010/retriever-client` (npm) and `retriever-python` (PyPI).

### Milestone 119: Enterprise Identity Federation (SAML 2.0 / SCIM 2.0 Directory Sync) & RB-VAC (v1.9.0-alpha1) — **Completed**
- [x] **Platform Battery No. 27 Registration:** Cataloged `enterprise_identity_federation` in `BatteryService` under `SAFETY_DEFENSE`.
- [x] **SAML 2.0 Identity Provider Federation:** Cryptographically verified XML signature validation (X.509 SHA-256), SP/IdP Entity ID mapping, ACS assertion consuming, replay protection via monotonic assertion ID caching, and dynamic SP metadata generation (`GET /v1/tenants/{tenantId}/identity/saml/metadata`).
- [x] **RFC 7643 / 7644 SCIM 2.0 Directory Engine:** Enterprise identity lifecycle state machine supporting bearer-authenticated User and Group provisioning, filtering (`userName eq "..."`), RFC 7644 JSON-PATCH operations (`add`, `remove`, `replace`), and stateful de-provisioning.
- [x] **Role-Based Vector Access Control (RB-VAC):** Sub-millisecond pre-retrieval mathematical set intersection ($C_{\text{chunk}} \cap G_{\text{user}} \neq \emptyset$) pruning unauthorized vector chunks before LLM synthesis and emitting audit telemetry (`RbVacPrunedTelemetry`).
- [x] **FastAPI REST Endpoints:** Mounted 19 endpoints across SAML configuration/metadata/ACS, SCIM Users/Groups/ServiceConfiguration, and RB-VAC evaluation simulations (`POST /v1/tenants/{tenantId}/identity/rbvac/simulate`).
- [x] **Decoupled API Client SDKs Extended:** Added SAML, SCIM, and RB-VAC methods to `@prat3010/retriever-client` (npm) and `retriever-python` (PyPI).
- [ ] **Control Plane SaaS Studio Panel:** Backend SAML/SCIM/RB-VAC APIs and Admin Studio `tenant-compliance.tsx` governance are live; a dedicated `IdentityFederationPanel` tab in `Prateek_website` `/rag/app` remains planned.

### Milestone 120 / 122 / 123: Retired Theatrical Subsystems (`R2.6`, `R2.7`, `R2.9`)
- **Retired & Purged:** In-memory `ContinuousTuningAdapter` (`M120`), `BenchmarkGatekeeperAdapter` (`M122`), `MultiAgentSwarmQuorumEngine` (`M109`), `GoTPlannerAdapter` (`M123`), and `DurableWorkflowAdapter` (`M95`) were deleted in Remediation Phase `R2` (`s1t2u3v4w5x6`). Authentic core subsystems preserved and hardened in Postgres RLS include `SqlTenantLoraRepository` + `ContrastiveTrainer` (`R3.2`), `EvalRunService` (`R3.10`), `MultiAgentConsensusEngine` (`M48`), `CognitiveMemoryEngine` (`M108` `768`-dim `R3.7`), and `DAGWorkflowExecutor` (`M126` `R3.11`).

### Milestone 124: Agent-Native Enterprise Modernization & Resilient Dual-Channel Architecture (v2.3.0-alpha1) — **Completed**
- [x] **PostgreSQL Persistence for Cognitive Memory:** `CognitiveMemoryEngine` wired cleanly to `PgCognitiveMemoryRepository` and `768`-dim embeddings with PostgreSQL RLS isolation (`R3.7`).
- [x] **Dual-Channel Concurrent Retrieval Fan-Out:** Upgraded `HybridSearchService._fan_out_search` and strategy resolution to execute full-corpus keyword retrieval (`search_keywords`) whenever `enable_hybrid` or `enable_bm25` is active, fusing dense HNSW and keyword BM25/FTS candidates via RRF and convex mixture.
- [x] **Dynamic LLM Consensus Synthesis:** `MultiAgentConsensusEngine` (`M48`) drives structured critique & consensus synthesis over `/v1/tenants/{tenantId}/consensus/generate`.
- [x] **Lexical & Opt-In ONNX MaxSim Engine:** Deterministic bigram Dice lexical MaxSim (`BatchColbertMaxSimEngine`) with vectorized NumPy `ENABLE_NEURAL_COLBERT=true` FastEmbed opt-in (`R3.1`).
- [x] **Resilient Embedding Adapter with Circuit Breaker:** Implemented `ResilientEmbeddingAdapter` with stateful circuit breaker (`CLOSED` $\to$ `OPEN` $\to$ `HALF_OPEN`) and cooldown timers.

---

## 🔮 Upcoming Horizons: Closing the Ecosystem & Adoption Gaps (2026–2027)

Following an architectural and community reality check against viral open-source ecosystems (LangChain, LlamaIndex, Dify, Danswer/Onyx), the following upcoming milestones are targeted to systematically eliminate ecosystem gaps while preserving our strict Hexagonal boundary invariants:

### Milestone 125: Turn-Key Enterprise SaaS Connectors & Document-Level ACL Inheritance (v2.3.0) — **Completed (2026-09-23)**
- [x] **Google Workspace Connector (Drive & Docs):** High-throughput recursive folder tree crawler supporting Service Accounts and User OAuth 2.0 PKCE, automated plain-text doc export, permissions ACL extraction (`allowed_users`, `allowed_groups`, `is_public`), and incremental delta tokens (`modifiedTime` cursor) for real-time document synchronization.
- [x] **Notion Enterprise Workspace Connector:** Recursive page and database block extractor with table block (`table`, `table_row`) rendering to Markdown AST tables, subpage crawling, and incremental delta updates (`last_edited_time` cursor filter).
- [x] **Atlassian Confluence & Jira Knowledge Sync:** Dual connector for Confluence Cloud (CQL spaces, pages, XHTML macro conversion to clean Markdown, and read restrictions extraction) and Jira Cloud (JQL issues, sprint threads, status/priority/assignee/reporter metadata, and comments) with incremental modified cursors.
- [x] **Microsoft 365 (SharePoint & OneDrive):** Enterprise Microsoft Graph API v1.0 delta crawler (`/root/delta`) with Azure AD client credentials, `@odata.deltaLink` change tracking, and Azure AD user/security group ACL mapping.
- [x] **Document-Level Access Control List (ACL) Inheritance & Pre-Retrieval Enforcement:** Propagated `allowed_users`, `allowed_groups`, and `is_public` directly into PostgreSQL `document_chunks.meta_data`. Updated `build_filter_clause`, `vector_repository`, `keyword_repository`, and `HybridSearchService` with JSONB array containment (`?` and `?|`) with tenant admin bypass, ensuring search queries filter unauthorized chunks prior to LLM synthesis.
- [x] **Platform Battery No. 23 Registration:** Registered `enterprise_saas_connectors_acl` in `BatteryService` under `SYSTEM_EXTENSIBILITY` with full parameter metadata and zero-toy verification.

### Milestone 126: Visual DAG Workflow Canvas & Agentic Graph Composer (v2.4.0) — **Completed (2026-09-24)**
- [x] **Interactive Visual Workflow Studio in `apps/web`:** React 19 / Next.js 16 SVG-powered interactive canvas (`visual-dag-canvas.tsx`) in the Retriever Admin Dashboard with pan/zoom viewport navigation, draggable typed nodes, cubic Bézier spline connectors with directional arrowheads, real-time node parameter inspector drawer, and step-level telemetry.
- [x] **Declarative Workflow Compiler & Kahn's Cycle Detection:** Built `DAGWorkflowCompiler` implementing Kahn's topological sort algorithm, cycle isolation with explicit `CyclicWorkflowError` raising, level-based parallel stage partitioning for concurrent sub-branch execution, and variable input-output contract verification.
- [x] **Real-Time Step-by-Step Execution Stepper & Token Cost Attribution:** Built `DAGWorkflowExecutor` supporting concurrent topological stage execution, authentic node actions (input, hybrid retrieval, regex PII guardrails, context compression, string template prompts, LLM synthesis, faithfulness evaluator, conditional router), and step-level token cost attribution ($/token rate tables).
- [x] **Pre-Configured Enterprise Template Library:** Integrated 4 production templates into `src/domain/workflow/templates.py`:
  1. *Legal Document & Contract Analyzer* (`tpl_legal_analyzer`)
  2. *Customer Support & FAQ Copilot* (`tpl_customer_support`)
  3. *Technical Codebase Assistant* (`tpl_codebase_assistant`)
  4. *Multimodal Schematic Inspector* (`tpl_multimodal_inspector`)
- [x] **FastAPI REST Endpoints:** Mounted 4 tenant-scoped endpoints under `/v1/tenants/{tenantId}/workflows/dag/*` covering compilation, execution, and enterprise template inspection.
- [x] **Platform Battery No. 32 Registration:** Registered `visual_dag_workflow_composer` in `BatteryService` under `SYSTEM_EXTENSIBILITY` with full parameter metadata, health check endpoint, and zero-toy verification.

### Milestone 128: System 1 Fast-Path Decision Plane & TypeSafe Jev Integration (v2.6.0) — **Completed (2026-09-27)**
- [x] **Platform Battery No. 33 Registration:** Registered `system_one_fast_decision_plane` in `BatteryService` under `ML_INTELLIGENCE` with non-autoregressive parameterization, zero-toy verification, and sub-100ms latency profile.
- [x] **Resilient Async Jev Decision Client:** Built `JevClient` with stateful circuit breaker (`CLOSED` $\to$ `OPEN` $\to$ `HALF_OPEN`), EWMA latency tracking, and multi-tenant `X-Tenant-ID` isolation headers.
- [x] **Sub-100ms Query Intent Classifier:** Built `JevQueryIntentAdapter` implementing `QueryIntentClassifier`, parallelizing `top_k`, `enable_hybrid`, `enable_reranking`, and `enable_web_search` decisions in a single non-autoregressive pass, dropping pre-search latency from ~1,400ms to ~80ms.
- [x] **Sub-150ms Corrective RAG (CRAG) Candidate Evaluator:** Built `JevCorrectiveRetrievalAdapter` implementing `CorrectiveRetrievalProvider`, providing calibrated confidence scoring and instant web search trigger on ambiguous/incorrect chunks without autoregressive token overhead.
- [x] **Zero-Toy Resilient Cascades & Fallbacks:** Seamless failover to `LLMQueryIntentAdapter`, `LLMCorrectiveRetrievalAdapter`, and local scoring heuristics when `JEV_API_KEY` is unconfigured or during network outages.
- [x] **Automated Verification:** 10 automated unit and integration tests passing in `apps/api/tests/test_system_one_jev_decision.py`.

### Milestone 129: Tenant AI Persona Engine & Enterprise Governance Policy Lock (v2.7.0) — **Completed (2026-09-28)**
- [x] **Self-Service Tenant Prompt REST API:** Implemented `GET /v1/tenants/{tenantId}/prompts/default` and `PUT /v1/tenants/{tenantId}/prompts/default` allowing tenant API keys to inspect and customize master system instructions.
- [x] **Enterprise Governance Policy Lock (`is_locked: bool`):** Added `is_locked` boolean column to `prompt_templates` via Alembic migration (`p1q2r3s4t5u6_add_is_locked_to_prompt_templates.py`) and updated `SqlPromptTemplateRegistry`.
- [x] **Centralized Administrative Authority:** Cluster administrators can toggle policy lock via `/v1/admin/prompts` and Admin Web Studio; tenant mutations under lock return `HTTP 403 Forbidden` (`detail="Master system prompt is locked by cluster administrator policy."`).
- [x] **Automated Verification:** Verified across 5 Pytest suites (`test_tenant_prompt_governance.py`), 42 admin API tests, zero-toy invariant check, and clean Ruff linting.

### Milestone 130: Instant Cloud Playground & Multi-Region Sandbox Hub (v2.8.0) — **Planned**
- [ ] **Ephemeral 1-Click Sandbox Tenants:** Instant, zero-sign-up 30-minute sandbox tenants with pre-ingested demo corpora (Kubernetes docs, SEC 10-K filings, ArXiv papers) for instant browser testing before local cloning.
- [ ] **Interactive Rate-Limited REST & REPL Playground:** Interactive Swagger UI + Web Chat with instant API key generation and live cURL generation.
- [ ] **Community Leaderboard & Hallucination Benchmark Hub:** Public benchmark showcasing empirical latency, NDCG, and faithfulness scores comparing Retriever against LangChain and Pinecone.

---

## 📚 Technical Documentation Hub

- 🏛️ **Architecture & ADRs:** [`docs/architecture.md`](docs/architecture.md) • [`docs/decisions/`](docs/decisions/)
- 🔌 **REST & SSE API Reference:** [`docs/api/`](docs/api/) (266 OpenAPI paths / 306 operations across 34 routers + WebSocket & static widget routes)
- 🔒 **Enterprise Security Whitepaper:** [`docs/security/ENTERPRISE_RAG_SECURITY_WHITEPAPER.md`](docs/security/ENTERPRISE_RAG_SECURITY_WHITEPAPER.md)
- 📜 **Grounding & Attestation Feature Guide:** [`docs/features/signed-merkle-attestation.md`](docs/features/signed-merkle-attestation.md)
- 🛡️ **Enterprise Identity Federation & RB-VAC Feature Guide:** [`docs/features/enterprise-identity-federation.md`](docs/features/enterprise-identity-federation.md)
- 🔌 **Enterprise SaaS Connectors & ACL Feature Guide:** [`docs/features/enterprise-saas-connectors-acl.md`](docs/features/enterprise-saas-connectors-acl.md)
- 🎨 **Visual DAG Workflow Canvas Feature Guide:** [`docs/features/visual-dag-workflow-canvas.md`](docs/features/visual-dag-workflow-canvas.md)
- ⚡ **System 1 Fast-Path Decision Plane Feature Guide:** [`docs/features/system-one-fast-decision-plane.md`](docs/features/system-one-fast-decision-plane.md)
- 🚀 **Production Deployment Guides:** [`docs/infrastructure/DEPLOYMENT.md`](docs/infrastructure/DEPLOYMENT.md)
- 🤝 **Contributing Guidelines:** [`CONTRIBUTING.md`](CONTRIBUTING.md)

---

## **Related Architecture & Cross-References**

- [Master Cross-Platform Roadmap (SSoT)](../Prateek_website/docs/archive/UNIFIED_MASTER_ROADMAP.md)
- [Project Health & Test Status](docs/operations/PROJECT_STATUS.md)
- [RAG App Studio PRD](../Prateek_website/docs/24_RAG_App_Studio_PRD.md)
- [Client Dashboard & SaaS Studio Roadmap](../Prateek_website/docs/archive/CLIENT_DASHBOARD_ROADMAP.md)
- [Technical Debt Ledger](docs/operations/TECH_DEBT.md)