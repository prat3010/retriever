# 🗺️ Retriever — Open-Source Product & Architectural Roadmap

> **The un-bloated, Hexagonal alternative to LangChain + Pinecone + LiteLLM + Celery.**  
> *Strict PostgreSQL Row-Level Security, ColBERT MaxSim reranking, GraphRAG, NeMo Guardrails, scale-to-zero vLLM serving, and sovereign edge sync.*

---

## ⚡ Current Status: Enterprise Production Ready (v2.7.0)

Retriever has completed **129 foundational engineering milestones** spanning core retrieval, multi-tenant isolation, cognitive agentic loops, non-autoregressive decision planes, and enterprise persona governance across 150 automated test suites.

👉 **Looking for granular historical milestone logs (M1–M109)?**  
See our exhaustive 100+ milestone engineering record: [`docs/engineering/MILESTONES_HISTORY.md`](docs/engineering/MILESTONES_HISTORY.md).

---

## 🔋 The 33 Platform Batteries Matrix

All 33 batteries are wired through strict Hexagonal dependency injection. Grounded in our **Authentic Engineering & Zero-Toy Policy**, every battery is a verified, production-ready system backed by authentic PostgreSQL 16 + pgvector, Celery async queues, Docling OCR, and local Ollama embeddings:

| Battery # | Battery Identifier | Category | Architectural Foundation | Status |
|:---:|:---|:---|:---|:---:|
| **1** | `bm25_sparse_retrieval` | Core Retrieval | True dual-channel concurrent full-text search with English stemming, GIN indexing & Okapi BM25 Stage-2 ranking | ✅ Production |
| **2** | `pgvector_hnsw_dense` | Core Retrieval | pgvector HNSW cosine indexing with dynamic dimensionality (768, 1536, 3072) and RRF fusion | ✅ Production |
| **3** | `colbert_maxsim_reranker` | Late Interaction | ONNX FastEmbed neural late-interaction (`colbert-ir/colbertv2.0`) & MaxSim matrix scoring with term fallback | ✅ Production |
| **4** | `docling_layout_ocr` | Multimodal Ingestion | Vision layout parsing, markdown table reconstruction, bounding-box citations | ✅ Production |
| **5** | `rlm_python_repl` | Code Execution | Recursive Language Model document synthesis with sandboxed Python REPL | ✅ Production |
| **6** | `graphrag_hdbscan_clustering` | Graph Reasoning | HDBSCAN semantic community detection and dual-engine GraphRAG summarization | ✅ Production |
| **7** | `neo4j_cypher_graph` | Knowledge Graph | Enterprise Cypher graph engine with hardware-sensed fallback to PostgreSQL CTEs | ✅ Production |
| **8** | `isolation_forest_sentinel` | ML Operations | Scikit-Learn unsupervised behavioral profiling with automated token-quarantine | ✅ Production |
| **9** | `quantile_effort_regressor` | ML Operations | Gradient boosted quantile regressors ($P_{10}, P_{50}, P_{90}$) for software effort | ✅ Production |
| **10** | `kmeans_persona_classifier` | ML Operations | Unsupervised KMeans buyer intent clustering with conversion propensity | ✅ Production |
| **11** | `token_shield_rate_limiter` | Rate Limiting | Distributed Redis sliding-window token throttling with resilient SSE reconnections | ✅ Production |
| **12** | `llama_guard_safety_rails` | LLM Safety | Llama Guard 3 prompt injection filtering and zero-trust PII redaction | ✅ Production |
| **13** | `longllmlingua_compression` | Token Optimization | Perplexity-directed prompt compression removing up to 70% of filler tokens | ✅ Production |
| **14** | `nemo_conversational_guardrails`| Conversational Safety| NVIDIA NeMo Colang multi-turn topical moderation and jailbreak prevention | ✅ Production |
| **15** | `durable_workflow_engine` | Asynchronous Workflows| Step-memoized fault-tolerant checkpoint state machines with automatic backoff | ✅ Production |
| **16** | `serverless_gpu_vllm` | ML Serving | Scale-to-zero serverless vLLM with dynamic multi-tenant LoRA tensor swapping | ✅ Production |
| **17** | `sovereign_edge_sync` | Edge Distribution | Embedded SQLite 3 FTS5, binary float32 BLOB vectors & differential delta CRDT | ✅ Production |
| **18** | `sovereign_edge_voice` | Multimodal Voice | Full-duplex WebRTC, local Whisper ASR, RMS/ZCR VAD & streaming neural TTS | ✅ Production |
| **19** | `universal_mcp_server` | Tool Protocols | JSON-RPC 2.0 & SSE Model Context Protocol server exposing all platform batteries | ✅ Production |
| **20** | `react_execution_loop` | Agentic Workflows | Autonomous multi-turn ReAct reasoning loop with self-healing error recovery | ✅ Production |
| **21** | `cognitive_agent_memory` | Agent Memory | PostgreSQL RLS persistence (`cognitive_memories`), pgvector index, Ebbinghaus decay & write-through cache | ✅ Production |
| **22** | `multi_agent_swarm_quorum` | Multi-Agent Systems | Multi-Model Dialectic Debate DAG & Weighted Quorum Voting cross-verification | ✅ Production |
| **23** | `cdc_community_connectors` | System Extensibility | Relational PostgreSQL/MySQL high-watermark CDC, S3/R2 watchers & GitHub/Slack | ✅ Production |
| **24** | `kubernetes_native_operator` | System Extensibility | Level-triggered state reconciler, RetrieverCluster CRD OpenAPI v3 & Helm 3 | ✅ Production |
| **25** | `multimodal_vision_graphrag` | Computation Graph | Architectural schematic parsing, normalized bounding-box coordinates & cross-modal GraphRAG | ✅ Production |
| **26** | `zkp_vector_attestation` | Safety & Defense | Deterministic binary Merkle trees & Ed25519-signed Grounding Certificates (Tamper-Proof Audit Chain) | ✅ Production |
| **27** | `enterprise_identity_federation` | Safety & Defense | SAML 2.0 IdP SSO + RFC 7644 SCIM 2.0 Directory Sync & Pre-Retrieval RB-VAC Pruning | ✅ Production |
| **28** | `continuous_preference_tuning` | ML Intelligence | Continuous user feedback harvesting, DPO / ORPO preference optimization & LoRA rollback | ✅ Production |
| **29** | `autonomous_benchmark_gatekeeper` | ML Intelligence | Empirical NDCG/MRR/Faithfulness evaluation, Two-Sample Welch's t-test regression gating | ✅ Production |
| **30** | `hierarchical_memory_got_planner` | Computation Graph | Non-linear DAG reasoning with dynamic LLM generation, PostgreSQL RLS persistence, Kahn's sort & 3-tier memory | ✅ Production |
| **31** | `enterprise_saas_connectors_acl` | System Extensibility | Recursive Folder & Block Tree Crawlers + Atlassian XHTML/Markdown & Microsoft Graph Delta Stream + JSONB Array Containment (?|) ACL Filtering | ✅ Production |
| **32** | `visual_dag_workflow_composer` | System Extensibility | Declarative DAG Compilation + Kahn's Topological Sort Cycle Detection + Step-Level Streaming Event Bus & Cost Attribution | ✅ Production |
| **33** | `system_one_fast_decision_plane` | ML Intelligence | Non-Autoregressive Typed State Evaluation & Calibrated Confidence Scoring (TypeSafe Jev Engine) | ✅ Production |

---

## 🚀 Active Open-Source Releases & Roadmap (2026+)

### Milestone 110: Public Open-Source Launch (v1.0.0-rc1) — **Completed**
- [x] **Public GitHub Repositories:** Both [`retriever`](https://github.com/prat3010/retriever) and [`Prateek_website`](https://github.com/prat3010/Prateek_website) published public with Apache 2.0 open-source licensing.
- [x] **1-Line Quickstart Script:** `curl -fsSL https://get.retriever.run | bash` with automated environment sensing (Apple Silicon MPS / NVIDIA CUDA / CPU) and 1-click Docker Compose launch.
- [x] **Decoupled API Client SDKs:** Standalone `@prat3010/retriever-client` on npm (TypeScript/ESM/CJS) and `retriever-python` on PyPI (Sync/Async) covering all 33 canonical platform batteries.
- [x] **Hacker News & X Launch:** Complete 33-battery open-source collateral, release notes, and community benchmarks.

### Milestone 111: Community Connectors Ecosystem (v1.1.0-alpha1) — **Completed**
- [x] **Enterprise Data Connectors:**
  - PostgreSQL & MySQL high-watermark Change-Data-Capture (CDC) connector with chronological watermark cursor tracking (`DatabaseCdcConnector`).
  - S3-compatible cloud object storage watcher for AWS S3, Cloudflare R2, MinIO, and GCS with ETag differential change detection (`S3StorageConnector`).
  - GitHub repository markdown docs, issues, and pull request sync with `since` cursor tracking (`GitHubConnector`).
  - Slack channel history and thread aggregation connector with timestamp cursor tracking (`SlackConnector`).
- [x] **Custom Ingestion Pipeline SDK:** Standardized `BaseConnector` lifecycle, `BaseDocumentParser`, `@register_connector` decorator for dynamic third-party extensions, and `GET /v1/admin/connectors/manifests`.
- [x] **Platform Battery No. 23 Registration:** Cataloged `cdc_community_connectors` in `BatteryService` under `SYSTEM_EXTENSIBILITY`.
- [x] **Decoupled Client SDKs Updated:** Added connector management methods to `@prat3010/retriever-client` and `retriever-python`.

### Milestone 112: Kubernetes Native Operator & Helm Charts (v1.2.0-alpha1) — **Completed**
- [x] **Official Production Helm 3 Chart:** Highly configurable Helm chart in `deploy/helm/retriever/` orchestrating multi-replica FastAPI pods, Next.js Web Studio, HPA v2, Ingress with cert-manager TLS, PostgreSQL 16 + pgvector StatefulSet, and Redis 7.
- [x] **Kubernetes Custom Resource Definition (CRD):** `RetrieverCluster` (`retriever.run/v1alpha1`) with comprehensive OpenAPI v3 schema validation, subresources (`status`, `scale`), and `kubectl get rc` printer columns.
- [x] **Level-Triggered Cluster Reconciler:** Hexagonal reconciler managing state transitions (`Pending` $\rightarrow$ `Provisioning` $\rightarrow$ `Running`), rolling upgrades on image tag changes, GPU accelerator node affinity/tolerations, and automated database backup jobs.
- [x] **Platform Battery No. 24 Registration:** Cataloged `kubernetes_native_operator` in `BatteryService` under `SYSTEM_EXTENSIBILITY`.
- [x] **Admin Cluster Management APIs:** `GET /v1/admin/operator/status`, `GET /v1/admin/operator/clusters`, `POST /v1/admin/operator/reconcile`, and `POST /v1/admin/operator/clusters/{cluster_name}/backup`.

### Milestone 113: Multimodal Vision GraphRAG & Schematic Ingestion (v1.3.0-alpha1) — **Completed**
- [x] **Platform Battery No. 25 Registration:** Cataloged `multimodal_vision_graphrag` in `BatteryService` under `COMPUTATION_GRAPH`.
- [x] **Architectural Schematic Parsing Engine:** Pure domain `SchematicExtractor` parsing SVG XML layouts, binary image headers, flow patterns, and directional connectors with protocols.
- [x] **Normalized Coordinate Geometry:** `BoundingBox` validation ensuring strict $[0.0, 1.0]$ bounds, IoU math, and architectural ontology classification (`api_gateway`, `database`, `microservice`, `queue`, `client_app`, `cache`, `storage`, `auth_service`).
- [x] **Cross-Modal Knowledge Graph Traversal:** Multi-hop graph search linking visual layout components to textual documentation chunks with verifiable visual citations (`[Schematic: ... | Box: ... | "..."]`).
- [x] **FastAPI Multimodal Endpoints:** Mounted `/v1/tenants/{tenantId}/vision/schematic/extract`, `/extract-text`, `/graph/query`, `/schematics/{documentId}`, and `/v1/graph/multimodal/status`.
- [x] **Decoupled SDKs Extended:** Added full Vision GraphRAG API parity to `@prat3010/retriever-client` (npm) and `retriever-python` (PyPI).
- [x] **Control Plane Visual Lightbox:** Integrated visual citation badges and responsive `<Portal>` bounding-box inspection lightbox in `ChatPanel.tsx` with Design System 2.0 theme parity.

### Milestone 114: Real-time Audio Streaming & Low-Latency Full-Duplex WebRTC Voice Agent (v1.4.0-alpha1) — **Completed**
- [x] **Ultra-Low Latency Streaming Audio Pipeline:** Bi-directional full-duplex WebSocket streaming endpoint (`/v1/tenants/{tenantId}/voice/stream/{sessionId}`) with sub-300ms Time-to-First-Audio-Byte (TTFAB) and zero-cloud audio egress.
- [x] **Continuous 20ms PCM16 Ingestion & VAD Endpointing:** Real-time RMS & ZCR voice activity detection and automatic speech endpointing (400ms silence threshold) eliminating manual click-to-stop.
- [x] **Conversational Barge-In / Interruption Engine:** Instant cancellation of server-side synthesis tasks upon user speech detection ($\ge 3$ frames = 60ms) emitting an `interrupted` event and resetting state to `LISTENING`.
- [x] **Decoupled Client SDKs Updated:** Exported `createVoiceStream` and full event typing (`onSessionReady`, `onVadState`, `onTranscript`, `onAgentAudioChunk`, `onInterrupted`, `onTurnComplete`) in `@prat3010/retriever-client` and `retriever-python`.
- [x] **Admin Dashboard Voice Cockpit (`apps/web`):** Delivered sovereign edge voice console at `apps/web/src/app/(dashboard)/voice/page.tsx` backed by `/v1/tenants/{tenantId}/voice/*` and `/v1/admin/voice/telemetry` (note: `Prateek_website/src/app/rag/app/page.tsx` currently mounts 13 core client tabs without a standalone `VoiceStudioPanel.tsx`).

### Milestone 118: Cryptographic Grounding & Tamper-Proof Audit Chain (v1.8.0-alpha1) — **Completed**
- [x] **Platform Battery No. 26 Registration:** Cataloged `zkp_vector_attestation` in `BatteryService` under `SAFETY_DEFENSE`.
- [x] **Deterministic Binary Merkle Trees:** Implemented canonical SHA-256 Merkle DAG construction with odd-leaf duplicate padding and leaf commitments ($h_i = \text{SHA256}(\text{tenant} \mathbin{\Vert} \text{doc} \mathbin{\Vert} i \mathbin{\Vert} \text{chunk\_sha256})$).
- [x] **Sub-Millisecond Inclusion Proofs:** Generated authenticated inclusion proof paths ($\pi_i$) allowing instant logarithmic verification without revealing sibling or leaf plaintext text.
- [x] **Ed25519-Signed Grounding Certificates:** Asymmetric digital signatures binding query turns, response hashes, similarity bounds, and Merkle root commitments into immutable tokens.
- [x] **Public Verification Endpoint:** Mounted `POST /v1/zkp/verify` allowing independent auditors to verify grounding validity without authentication or confidential text disclosure.
- [x] **FastAPI REST Endpoints:** Mounted `/v1/zkp/health`, `/v1/tenants/{tenantId}/zkp/merkle-root/{documentId}`, `/v1/tenants/{tenantId}/zkp/proof/chunk/{chunkId}`, `/v1/tenants/{tenantId}/zkp/attest`, and `/v1/tenants/{tenantId}/zkp/certificates`.
- [x] **Decoupled API Client SDKs Extended:** Added full Merkle root, chunk proof, attestation, and verification API parity to `@prat3010/retriever-client` (npm) and `retriever-python` (PyPI).
- [ ] **Control Plane SaaS Studio Panel:** Backend APIs and SDK methods are live; a dedicated `ZkpAttestationPanel` tab in `Prateek_website` `/rag/app` (currently 13 active tabs) remains planned.

### Milestone 119: Enterprise Identity Federation (SAML 2.0 / SCIM 2.0 Directory Sync) & RB-VAC (v1.9.0-alpha1) — **Completed**
- [x] **Platform Battery No. 27 Registration:** Cataloged `enterprise_identity_federation` in `BatteryService` under `SAFETY_DEFENSE`.
- [x] **SAML 2.0 Identity Provider Federation:** Cryptographically verified XML signature validation (X.509 SHA-256), SP/IdP Entity ID mapping, ACS assertion consuming, replay protection via monotonic assertion ID caching, and dynamic SP metadata generation (`GET /v1/tenants/{tenantId}/identity/saml/metadata`).
- [x] **RFC 7643 / 7644 SCIM 2.0 Directory Engine:** Enterprise identity lifecycle state machine supporting bearer-authenticated User and Group provisioning, filtering (`userName eq "..."`), RFC 7644 JSON-PATCH operations (`add`, `remove`, `replace`), and stateful de-provisioning.
- [x] **Role-Based Vector Access Control (RB-VAC):** Sub-millisecond pre-retrieval mathematical set intersection ($C_{\text{chunk}} \cap G_{\text{user}} \neq \emptyset$) pruning unauthorized vector chunks before LLM synthesis and emitting audit telemetry (`RbVacPrunedTelemetry`).
- [x] **FastAPI REST Endpoints:** Mounted 19 endpoints across SAML configuration/metadata/ACS, SCIM Users/Groups/ServiceConfiguration, and RB-VAC evaluation simulations (`POST /v1/tenants/{tenantId}/identity/rbvac/simulate`).
- [x] **Decoupled API Client SDKs Extended:** Added SAML, SCIM, and RB-VAC methods to `@prat3010/retriever-client` (npm) and `retriever-python` (PyPI).
- [ ] **Control Plane SaaS Studio Panel:** Backend SAML/SCIM/RB-VAC APIs and Admin Studio `tenant-compliance.tsx` governance are live; a dedicated `IdentityFederationPanel` tab in `Prateek_website` `/rag/app` remains planned.

### Milestone 120: Automated Continuous DPO / ORPO Model Fine-Tuning Pipeline (v1.9.0-alpha2) — **Completed**
- [x] **Platform Battery No. 28 Registration:** Cataloged `continuous_preference_tuning` in `BatteryService` under `ML_INTELLIGENCE`.
- [x] **Continuous Preference Harvesting:** Ingest pairwise feedback $(x, y_w, y_l)$ from real user chat interactions (👍/👎), ratings, and explicit corrections with prompt deduplication and buffer threshold auto-dispatch.
- [x] **Authentic Mathematical Alignment Engines:** Bradley-Terry Direct Preference Optimization (DPO, temperature $\beta$) and monolithic reference-free Odds Ratio Preference Optimization (ORPO, regularization $\lambda_{ORPO}$).
- [x] **State Machine & Validation Gating:** Complete continuous lifecycle (`COLLECTING` $\to$ `QUEUED` $\to$ `TRAINING` $\to$ `EVALUATING` $\to$ `COMPLETED`) with automated held-out validation gating (accuracy $\ge 0.75$).
- [x] **LoRA Adapter Governance & Hot Rollback:** Parameter-efficient LoRA adapter versioning with zero-downtime hot promotion and 1-click atomic rollback to prior checkpoints.
- [x] **FastAPI REST Endpoints:** Mounted 12 REST endpoints across tuning config, preference buffer, job lifecycle, adapter promotion, rollback, and mathematical simulation (`POST /v1/tuning/math/simulate`).
- [x] **Decoupled API Client SDKs Extended:** Added full tuning config, pair harvesting, job trigger, adapter rollback, and math simulation parity to `@prat3010/retriever-client` (npm) and `retriever-python` (PyPI).
- [ ] **Control Plane SaaS Studio Panel:** Backend tuning APIs and Admin Studio (`tenant-lora.tsx`) LoRA visibility are live; a dedicated `ContinuousTuningPanel` tab in `Prateek_website` `/rag/app` remains planned.

### Milestone 122: Autonomous Continuous Benchmark & Regression Gatekeeper (v2.1.0-alpha1) — **Completed**
- [x] **Platform Battery No. 29 Registration:** Cataloged `autonomous_benchmark_gatekeeper` in `BatteryService` under `ML_INTELLIGENCE`.
- [x] **Authentic IR & RAG Triad Metrics:** Authentic implementation of NDCG@K ($2^{rel}-1$ gain), MRR@K, Recall@K, Precision@K, Faithfulness token-overlap claim grounding, Answer Relevancy, and latency percentiles (P50, P95, P99).
- [x] **Two-Sample Welch's t-Test Hypothesis Testing:** Evaluates candidate vs baseline metric distributions without assuming equal variance, computing Welch-Satterthwaite degrees of freedom ($\nu$) and two-tailed Student's $t$ $p$-values.
- [x] **Autonomous Gatekeeper Policy & Automated Rollback:** Evaluates candidates against configurable tenant policies (`max_latency_p95_increase_pct`, `max_ndcg_drop_abs`, `max_faithfulness_drop_abs`, `significance_alpha`), emitting `PASSED_CLEAN`, `WARNING_DEGRADED`, or `REJECTED_REGRESSION` verdicts and triggering automated deployment rollbacks.
- [x] **FastAPI REST Endpoints:** Mounted 8 endpoints under `/v1/benchmarks/*` and `/v1/tenants/{tenant_id}/benchmarks/*` for suites, runs, gate evaluation, and mathematical simulation.
- [x] **Decoupled API Client SDKs Extended:** Added full benchmark suite, run, gate evaluation, and math simulation methods to `@prat3010/retriever-client` (npm) and `retriever-python` (PyPI).
- [ ] **Control Plane SaaS Studio Panel:** Backend benchmark gatekeeper APIs and Admin Studio evaluation panels are live; a dedicated `ContinuousBenchmarkPanel` tab in `Prateek_website` `/rag/app` remains planned.

### Milestone 123: Hierarchical Memory Augmentation with Graph-of-Thoughts (GoT) Planning (v2.2.0-alpha1) — **Completed**
- [x] **Platform Battery No. 30 Registration:** Cataloged `hierarchical_memory_got_planner` in `BatteryService` under `COMPUTATION_GRAPH`.
- [x] **Directed Acyclic Graph (DAG) Reasoning Engine:** Non-linear cognitive planning allowing multi-parent thought aggregation ($M \to 1$), recursive thought refinement ($1 \to 1$), exploratory generation ($1 \to N$), and heuristic pruning below confidence $\tau_{\text{prune}}$.
- [x] **Topological Sort & Dynamic Programming Optimal Path:** Kahn's topological sorting algorithm enforcing acyclicity and memoized DP calculating the globally optimal reasoning path from root origin to converged synthesis.
- [x] **3-Tier Hierarchical Memory Architecture:** Partitioned memory model spanning transient L1 Scratchpad buffer, decaying L2 Episodic memory parameterized by Hermann Ebbinghaus's exponential forgetting curve ($R(t) = e^{-t/S}$), and consolidated L3 Semantic persistent memory graphs.
- [x] **Cognitive Graph Distillation:** Distills converged reasoning DAGs into contracted semantic knowledge nodes with empirical contraction ratio reporting ($C = 1 - |V_{\text{distilled}}| / |V_{\text{raw}}|$).
- [x] **FastAPI REST Endpoints:** Mounted 9 REST endpoints under `/v1/got/*` and `/v1/tenants/{tenantId}/got/*` covering plan CRUD, transformations, autonomous execution loops, memory inspection, distillation, and simulation.
- [x] **Decoupled API Client SDKs Extended:** Added full GoT plan, step, aggregate, execution, memory, distillation, and simulation parity to `@prat3010/retriever-client` (npm) and `retriever-python` (PyPI).
- [ ] **Control Plane SaaS Studio Panel:** Backend GoT APIs and Admin Studio (`tenant-cognitive-lab.tsx`) are live; a dedicated `GotPlanningPanel` tab in `Prateek_website` `/rag/app` remains planned.


### Milestone 124: Agent-Native Enterprise Modernization & Resilient Dual-Channel Architecture (v2.3.0-alpha1) — **Completed**
- [x] **PostgreSQL Persistence for Cognitive Memory & GoT Planning:** Added `CognitiveMemoryDb`, `GoTGraphDb`, and `GoTThoughtDb` models with UUID tenant relations, pgvector HNSW cosine index, JSONB metadata, and database-level Row-Level Security (`app.current_tenant`). Created Alembic migration `o1p2q3r4s5t6`.
- [x] **Repository Adapters & Write-Through Caching:** Built `PgCognitiveMemoryRepository` and `PgGoTRepository` conforming to domain protocols. Wired write-through persistence and lazy tenant store hydration into `CognitiveMemoryEngine` and `GoTPlannerAdapter`.
- [x] **Dual-Channel Concurrent Retrieval Fan-Out:** Upgraded `HybridSearchService._fan_out_search` and strategy resolution to execute full-corpus keyword retrieval (`search_keywords`) whenever `enable_hybrid` or `enable_bm25` is active, seamlessly fusing dense HNSW and keyword BM25/FTS candidates via Reciprocal Rank Fusion (RRF) and convex mixture.
- [x] **Dynamic LLM Generation for GoT & Swarm Quorum:** Upgraded GoT successor thought generation (`_generate_successors`) and Swarm Quorum opening/critique turns to execute dynamic structured LLM inference via `InferenceRequest`, with automatic hallucination detection and transparent fallback to deterministic domain templates.
- [x] **Neural ColBERT ONNX Late-Interaction Engine:** Built `NeuralColbertEngine` with FastEmbed token-level late interaction (`colbert-ir/colbertv2.0`), matrix-level MaxSim dot products, candidate reranking, and technical term MaxSim fallback.
- [x] **Resilient Embedding Adapter with Circuit Breaker:** Implemented `ResilientEmbeddingAdapter` with stateful circuit breaker (`CLOSED` $\to$ `OPEN` $\to$ `HALF_OPEN`), cooldown timers, and `DeterministicLocalEmbedder` feature hashing projection for zero-crash in-process failover during Ollama warmup or network outages.
- [x] **Automated Verification Suites:** 28 automated tests passing across 6 new test suites (`test_cognitive_memory_persistence.py`, `test_got_dynamic_planning.py`, `test_swarm_dynamic_debate.py`, `test_dual_channel_retrieval.py`, `test_colbert_onnx.py`, `test_resilient_embedder.py`).

---

## 🔮 Upcoming Horizons: Closing the Ecosystem & Adoption Gaps (2026–2027)

Following an architectural and community reality check against viral open-source ecosystems (LangChain, LlamaIndex, Dify, Danswer/Onyx), the following upcoming milestones are targeted to systematically eliminate ecosystem gaps while preserving our strict Hexagonal boundary invariants:

### Milestone 125: Turn-Key Enterprise SaaS Connectors & Document-Level ACL Inheritance (v2.3.0) — **Completed (2026-09-23)**
- [x] **Google Workspace Connector (Drive & Docs):** High-throughput recursive folder tree crawler supporting Service Accounts and User OAuth 2.0 PKCE, automated plain-text doc export, permissions ACL extraction (`allowed_users`, `allowed_groups`, `is_public`), and incremental delta tokens (`modifiedTime` cursor) for real-time document synchronization.
- [x] **Notion Enterprise Workspace Connector:** Recursive page and database block extractor with table block (`table`, `table_row`) rendering to Markdown AST tables, subpage crawling, and incremental delta updates (`last_edited_time` cursor filter).
- [x] **Atlassian Confluence & Jira Knowledge Sync:** Dual connector for Confluence Cloud (CQL spaces, pages, XHTML macro conversion to clean Markdown, and read restrictions extraction) and Jira Cloud (JQL issues, sprint threads, status/priority/assignee/reporter metadata, and comments) with incremental modified cursors.
- [x] **Microsoft 365 (SharePoint & OneDrive):** Enterprise Microsoft Graph API v1.0 delta crawler (`/root/delta`) with Azure AD client credentials, `@odata.deltaLink` change tracking, and Azure AD user/security group ACL mapping.
- [x] **Document-Level Access Control List (ACL) Inheritance & Pre-Retrieval Enforcement:** Propagated `allowed_users`, `allowed_groups`, and `is_public` directly into PostgreSQL `document_chunks.meta_data`. Updated `build_filter_clause`, `vector_repository`, `keyword_repository`, `splade_sparse_adapter`, and `HybridSearchService` with JSONB array containment (`?` and `?|`) with tenant admin bypass, ensuring search queries filter unauthorized chunks prior to LLM synthesis.
- [x] **Platform Battery No. 31 Registration:** Registered `enterprise_saas_connectors_acl` in `BatteryService` under `SYSTEM_EXTENSIBILITY` with full parameter metadata and zero-toy verification.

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
- 📜 **Grounding & Attestation Feature Guide:** [`docs/features/zkp-vector-attestation.md`](docs/features/zkp-vector-attestation.md)
- 🛡️ **Enterprise Identity Federation & RB-VAC Feature Guide:** [`docs/features/enterprise-identity-federation.md`](docs/features/enterprise-identity-federation.md)
- 🧠 **Continuous DPO / ORPO Tuning Feature Guide:** [`docs/features/continuous-preference-tuning.md`](docs/features/continuous-preference-tuning.md)
- 🎯 **Autonomous Continuous Benchmark Feature Guide:** [`docs/features/autonomous-benchmark-gatekeeper.md`](docs/features/autonomous-benchmark-gatekeeper.md)
- 🕸️ **Hierarchical Memory & GoT Planning Feature Guide:** [`docs/features/hierarchical-memory-got-planning.md`](docs/features/hierarchical-memory-got-planning.md)
- 🔌 **Enterprise SaaS Connectors & ACL Feature Guide:** [`docs/features/enterprise-saas-connectors-acl.md`](docs/features/enterprise-saas-connectors-acl.md)
- 🎨 **Visual DAG Workflow Canvas Feature Guide:** [`docs/features/visual-dag-workflow-canvas.md`](docs/features/visual-dag-workflow-canvas.md)
- ⚡ **System 1 Fast-Path Decision Plane Feature Guide:** [`docs/features/system-one-fast-decision-plane.md`](docs/features/system-one-fast-decision-plane.md)
- 🚀 **Production Deployment Guides:** [`docs/infrastructure/DEPLOYMENT.md`](docs/infrastructure/DEPLOYMENT.md)
- 🤝 **Contributing Guidelines:** [`CONTRIBUTING.md`](CONTRIBUTING.md)

---

## **Related Architecture & Cross-References**

- [Master Cross-Platform Roadmap (SSoT)](../Prateek_website/docs/UNIFIED_MASTER_ROADMAP.md)
- [Project Health & Test Status](docs/operations/PROJECT_STATUS.md)
- [RAG App Studio PRD](../Prateek_website/docs/24_RAG_App_Studio_PRD.md)
- [Client Dashboard & SaaS Studio Roadmap](../Prateek_website/docs/CLIENT_DASHBOARD_ROADMAP.md)
- [Technical Debt Ledger](docs/operations/TECH_DEBT.md)
