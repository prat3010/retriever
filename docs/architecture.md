# System Architecture Design Blueprint: Retriever Platform

---

## Operating Modes

Retriever runs in three explicit modes, selected with `DEPLOYMENT_MODE=lite|standard|full|auto`. `auto` chooses a mode from physical RAM and CPU cores; an explicit mode is authoritative and ignores per-component environment overrides.

| Mode | Processes | Required | Optional | Typical host |
|---|---|---|---|---|
| `lite` | one API process | PostgreSQL 16 + pgvector, Ollama (`nomic-embed-text`), local filesystem | — | 1 vCPU / 1 GB RAM |
| `standard` | API + one Celery worker | Lite stack + Redis (broker/cache) | Neo4j, S3/MinIO | 2 vCPU / 4 GB RAM |
| `full` | API + multiple workers + beat | Standard stack | Neo4j, S3/MinIO, managed Redis | 4+ vCPU / 8+ GB RAM |

There is **no RabbitMQ dependency**. Celery uses Redis as its broker. Redis, Celery, Neo4j, and S3 are optional accelerators/enhancements; the API remains functional without them. Ingestion always has a bounded in-process fallback, so documents are never silently left `PENDING`. `GET /health/capabilities` reports the detected mode and the reason each optional component is enabled or disabled.

---


## Part I: Logical Architecture

Part I defines the conceptual models, bounded contexts, domain dependencies, interface ports, and logical data flow paths of the Retriever platform. These designs are technology-neutral and MUST remain valid regardless of the physical deployment environment.

---

### 1. Architectural System Overview

The core architecture of Retriever is based on the **Ports and Adapters (Hexagonal)** model. The central application contains the core domain logic, completely isolated from communication frameworks, database systems, third-party libraries, and execution runtimes.

By maintaining a strict hexagonal boundary, we ensure that changes in external infrastructure (such as moving from a cloud-hosted vector database to a self-hosted vector database cluster) do not require a single line of modification to the business rules. The application core exposes formal "Ports" (Interfaces). External systems connect to these ports using "Adapters".

```
                                  PORTS & ADAPTERS ARCHITECTURE
               
               +-------------------------------------------------------------+
               |                       Adapters Layer                        |
               |                                                             |
               |   +-------------+      +-------------+      +-----------+   |
               |   |   FastAPI   |      |  Next.js    |      | CLI Tool  |   |
               |   +-------------+      +-------------+      +-----------+   |
               +----------|--------------------|-------------------|---------+
                          |                    |                   |
                          | (HTTP/SSE)         | (JSON/RPC)        | (Exec)
                          v                    v                   v
               +-------------------------------------------------------------+
               |                         Ports Layer                         |
               |                                                             |
               |     [IngestionPort]  [RetrievalPort]  [InferencePort]       |
               +-----------------------------|-------------------------------+
                                             |
                                             v
               +-------------------------------------------------------------+
               |                          Core Domain                        |
               |                                                             |
               |    +------------+      +------------+      +------------+   |
               |    | Ingestion  |      | Retrieval  |      | Inference  |   |
               |    |   Logic    |      |   Logic    |      |   Logic    |   |
               |    +------------+      +------------+      +------------+   |
               |          |                   |                   |          |
               |          +-------------------+-------------------+          |
               |                              |                              |
               |                              v                              |
               |                     [Identity Boundary]                     |
               +------------------------------|------------------------------+
                                              |
                                              v
               +-------------------------------------------------------------+
               |                  Infrastructure Ports                       |
               |                                                             |
               |    [VectorPort]      [IdentityPort]     [CognitivePort]     |
               +-----------------------------|-------------------------------+
                                             |
                                             v
               +-------------------------------------------------------------+
               |                  Infrastructure Adapters                    |
               |                                                             |
               |   +-------------+      +-------------+      +-----------+   |
               |   |  pgvector   |      | SqlIdentity  |     |OpenAI/Cohere|  |
               |   +-------------+      +-------------+      +-----------+   |
               +-------------------------------------------------------------+
```

---

### 2. Bounded Contexts & Domain Dependency Map

Retriever is organized into five isolated bounded contexts, each owning its models, rules, and logic boundaries.

#### 2.1 Bounded Context Definitions

```mermaid
classDiagram
    class Tenant {
        +UUID tenantId
        +String status
        +String tier
        +TenantConfig configuration
    }
    class Document {
        +UUID documentId
        +UUID tenantId
        +String fileName
        +String fileHash
        +String storagePath
        +String mimeType
        +DateTime createdAt
    }
    class Chunk {
        +UUID chunkId
        +UUID documentId
        +UUID tenantId
        +String content
        +Integer tokenCount
        +Integer sequenceOrder
        +Map metadata
        +UUID parentChunkId
    }
    class ChatSession {
        +UUID sessionId
        +UUID tenantId
        +DateTime createdAt
        +List messages
    }
    class VectorRecord {
        +UUID chunkId
        +List~Float~ embedding
        +UUID tenantId
        +Map payload
    }

    Tenant "1" *-- "many" Document : owns
    Document "1" *-- "many" Chunk : decomposed into
    Chunk "0..1" <-- "many" Chunk : hierarchy (parent-child)
    Chunk "1" -- "1" VectorRecord : materialized as
    Tenant "1" *-- "many" ChatSession : maintains
```

*   **Ingestion Bounded Context (`domain.ingestion`):** Transforms binary data payloads (e.g., PDF, DOCX, HTML streams) into structured plaintext schemas. This context MUST remain isolated from indexing systems.
    *   *Key Entities:* `Document` (Entity), `FileHash` (Value Object).
*   **Knowledge Bounded Context (`domain.knowledge`):** Manages structural models of text chunks, embedding associations, tag assignments, parent-child relationships, and hierarchical structures.
    *   *Key Entities:* `Chunk` (Entity), `Embedding` (Value Object), `ChunkTree` (Value Object).
*   **Retrieval Bounded Context (`domain.retrieval`):** Merges vector similarity results and sparse keyword search queries. It executes metadata filtering, semantic matching, and reranking.
    *   *Key Entities:* `SearchQuery` (Value Object), `QueryResult` (Value Object).
*   **Inference Bounded Context (`domain.inference`):** Coordinates interactions with cognitive engines. It handles conversation history compression, prompt packaging, system prompt injection, tool calling orchestration, and token calculation.
    *   *Key Entities:* `ChatSession` (Entity), `ChatMessage` (Value Object), `PromptTemplate` (Value Object).
*   **Identity Bounded Context (`domain.identity`):** Enforces tenancy rules, resolves API keys, and validates access levels.
    *   *Key Entities:* `Tenant` (Entity), `UserContext` (Value Object).

#### 2.2 Bounded Context Dependency Map
To prevent architectural drift and maintain logical isolation, we enforce a strict dependency hierarchy between the core domains:

```mermaid
graph TD
    subgraph CoreDomains["Bounded Context Boundaries"]
        Identity["domain.identity"]
        Ingestion["domain.ingestion"]
        Knowledge["domain.knowledge"]
        Retrieval["domain.retrieval"]
        Inference["domain.inference"]
    end

    %% Dependency flows
    Ingestion -->|Resolves Tenant Identity| Identity
    Knowledge -->|References Document References| Ingestion
    Retrieval -->|Queries Chunk Schemas| Knowledge
    Inference -->|Requests Grounded Context| Retrieval

    %% Constraints Style
    classDef readOnly fill:#ffe6e6,stroke:#f85149,stroke-width:2px;
    classDef independent fill:#e6f2ff,stroke:#0066cc,stroke-width:2px;
    class Retrieval readOnly;
    class Identity independent;
```

The dependency relationships MUST comply with these rules:
1.  **Identity Bounded Context (`domain.identity`) MUST Remain Independent:** It MUST NOT import models or refer to logic from any other bounded context.
2.  **Ingestion Bounded Context (`domain.ingestion`) MAY Depend on Identity:** It resolves tenant details during document uploads to verify quotas and access.
3.  **Knowledge Bounded Context (`domain.knowledge`) MAY Depend on Ingestion:** Chunks are derived from, and link directly to, Document entities owned by Ingestion.
4.  **Retrieval Bounded Context (`domain.retrieval`) MAY Depend on Knowledge:** Retrieval query services search over Chunk indices managed by Knowledge.
5.  **Inference Bounded Context (`domain.inference`) MAY Depend on Retrieval:** Inference requires Retrieval ports to fetch grounding contexts for prompt assembly.
6.  **Retrieval MUST Remain Read-Only:** Retrieval MUST NOT perform write operations on Knowledge or Ingestion states.
7.  **Inference MUST NOT Directly Modify Knowledge:** All modifications to chunk indexing states MUST route through core commands in the Knowledge context.
8.  **Cross-Context Communication SHOULD Occur Through Ports or Domain Events** rather than direct implementation coupling.

---

### 3. Ports & Adapters (Hexagonal) Architecture Contracts

No third-party SDK or infrastructure library may leak into the core domains. Decoupling is enforced by mapping ports to adapters.

```
       +-----------------------------------------------------------------+
       |                         Core Domain                             |
       |                                                                 |
       |  [LlmProvider Port]   [VectorDatabasePort]   [StorageProvider]  |
       +----------|----------------------|----------------------|--------+
                  |                      |                      |
  ================|======================|======================|========= Dependency Boundary
                  v                      v                      v
        +-----------------------------------------------------------------+
        |                       Adapters Layer                            |
        |                                                                 |
        |  +---------------------------+   +-------------------+          |
        |  | RoutingLLMProvider        |   | PgVectorSearch    |          |
        |  |  - OpenAILLMAdapter       |   +-------------------+          |
        |  |  - AnthropicLLMAdapter    |   +-------------------+          |
        |  +---------------------------+   | Local / S3Storage |          |
        |  +---------------------------+   +-------------------+          |
        |  | CohereRerankerAdapter    |                                  |
        |  +---------------------------+                                  |
        |  +----------------------------+                                 |
        |  | RedisTenantConfigCache     |                                 |
        |  +----------------------------+                                 |
        +-----------------------------------------------------------------+
```

#### 3.1 Cognitive Service Interface (`domain.abstractions.inference`)
```typescript
export interface ChatMessage {
  readonly role: 'system' | 'user' | 'assistant' | 'tool';
  readonly content: string;
  readonly name?: string;
  readonly toolCalls?: readonly ToolCall[];
  readonly images?: readonly Record<string, any>[];
}

export interface ToolCall {
  readonly id: string;
  readonly type: 'function';
  readonly function: {
    readonly name: string;
    readonly arguments: string;
  };
}

export interface InferenceRequest {
  readonly messages: readonly ChatMessage[];
  readonly temperature: number;
  readonly maxTokens?: number;
  readonly jsonSchema?: Record<string, any>;
  readonly tools?: readonly Record<string, any>[];
}

export interface InferenceResponse {
  readonly content: string;
  readonly usage: {
    readonly inputTokens: number;
    readonly outputTokens: number;
    readonly totalTokens: number;
  };
  readonly finishReason: 'stop' | 'length' | 'tool_calls' | 'content_filter';
}

export interface LlmProvider {
  generate(request: InferenceRequest, configuration: Record<string, any>): Promise<InferenceResponse>;
  generateStream(request: InferenceRequest, configuration: Record<string, any>): AsyncIterable<string>;
}
```

#### 3.2 Vector Store Interface (`domain.abstractions.retrieval`)
```typescript
export interface VectorEntity {
  readonly id: string;
  readonly vector: readonly number[];
  readonly payload: Record<string, any>;
  readonly tenantId: string;
}

export interface VectorQuery {
  readonly vector: readonly number[];
  readonly limit: number;
  readonly tenantId: string;
  readonly filters?: Record<string, any>;
  readonly minSimilarityScore?: number;
}

export interface VectorDatabaseProvider {
  upsertVectors(collection: string, entities: readonly VectorEntity[]): Promise<void>;
  searchVectors(collection: string, query: VectorQuery): Promise<readonly VectorEntity[]>;
  deleteVectors(collection: string, ids: readonly string[]): Promise<void>;
  createCollectionIfMissing(collection: string, dimensions: number): Promise<void>;
}
```

#### 3.3 File Storage Interface (`domain.abstractions.ingestion`)
```typescript
export interface FileUploadRequest {
  readonly path: string;
  readonly content: Buffer;
  readonly contentType: string;
  readonly tenantId: string;
}

export interface StorageProvider {
  uploadFile(request: FileUploadRequest): Promise<string>;
  downloadFile(path: string, tenantId: string): Promise<Buffer>;
  deleteFile(path: string, tenantId: string): Promise<void>;
  getPresignedUrl(path: string, tenantId: string, ttlSeconds: number): Promise<string>;
}
```

#### 3.4 Identity & Access Interface (`domain.abstractions.identity`)
```typescript
export interface TenantIdentity {
  readonly tenantId: string;
  readonly status: 'active' | 'suspended' | 'terminated';
  readonly tier: 'standard' | 'enterprise';
  readonly allowedModels: readonly string[];
}

export interface UserContext {
  readonly userId: string;
  readonly tenantId: string;
  readonly roles: readonly string[];
  readonly scopes: readonly string[];
}

export interface IdentityProvider {
  validateToken(token: string): Promise<UserContext>;
  getTenantContext(tenantId: string): Promise<TenantIdentity>;
}
```

#### 3.5 Cognitive Memory & Graph-of-Thoughts Persistence Interfaces
```typescript
export interface CognitiveMemoryNode {
  readonly id: string;
  readonly tenantId: string;
  readonly memoryType: 'episodic' | 'semantic' | 'procedural';
  readonly query: string;
  readonly distilledInsight: string;
  readonly toolChain: readonly string[];
  readonly success: boolean;
  readonly importanceScore: number;
  readonly stabilityScore: number;
  readonly lastAccessedAt: number;
  readonly accessCount: number;
  readonly embedding?: readonly number[];
  readonly metadata: Record<string, any>;
}

export interface CognitiveMemoryRepositoryProtocol {
  saveNode(node: CognitiveMemoryNode): Promise<void>;
  getNodes(tenantId: string, memoryType?: string): Promise<readonly CognitiveMemoryNode[]>;
  deleteNode(tenantId: string, nodeId: string): Promise<boolean>;
  updateAccess(tenantId: string, nodeId: string, stability: number, accessedAt: number, count: number): Promise<void>;
}

export interface GoTThoughtNode {
  readonly id: string;
  readonly tenantId: string;
  readonly graphId: string;
  readonly prompt: string;
  readonly content: string;
  readonly thoughtType: 'root' | 'generation' | 'refinement' | 'aggregation' | 'pruned';
  readonly status: 'pending' | 'evaluating' | 'exploring' | 'scored' | 'pruned' | 'converged';
  readonly score: number;
  readonly parentIds: readonly string[];
  readonly childIds: readonly string[];
  readonly isOptimalPath: boolean;
}

export interface GoTRepositoryProtocol {
  saveGraph(graph: any): Promise<void>;
  getGraph(tenantId: string, graphId: string): Promise<any | null>;
  saveThought(thought: GoTThoughtNode): Promise<void>;
  getThoughts(tenantId: string, graphId: string): Promise<readonly GoTThoughtNode[]>;
}
```

---

### 4. CQRS Read/Write Path Separation

To optimize system resource usage and ensure performance budgets are met, Retriever implements Command Query Responsibility Segregation (CQRS). The write path is optimized for consistency, validation, and metadata extraction, while the read path is optimized for minimal latency.

```
                      CQRS DATA PATH ARCHITECTURE
                      
   [WRITE PATH - COMMANDS]
   User Action -> Ingest API -> DB: Ingestion Job -> Worker -> Parsers -> Chunking -> Vectorizing -> Vector DB & relational store
   
   [READ PATH - QUERIES]
   User Action -> Query API -> Parallel Search (Vector + BM25) -> Reranking -> Prompt Assembly -> LLM Output -> Validator -> Client Stream (SSE)
```

#### 4.1 Write Path (Commands Pipeline)
1.  **Ingestion Request:** Client issues `UploadDocumentCommand` containing file streams and metadata.
2.  **Validation:** API Gateway checks tenant authentication and storage quotas. The command is recorded in the relational database with status `PENDING`.
3.  **Event Broadcast:** The system publishes a `DocumentUploadedEvent` containing storage endpoints and tenant context.
4.  **Parsing (Asynchronous Worker):** Workers parse the document inside sandbox containers, generating normalized text and layout indexes.
5.  **Chunking & Indexing:** The system runs tenant-specific chunking guidelines (e.g., semantic splits or fixed sliding windows) to write `Chunk` entities to the relational store.
6.  **Vectorization:** Embeddings are generated for new chunks and saved to the vector database.
7.  **Finalize:** The document status transitions to `INDEXED`, and the system publishes `DocumentIndexedEvent`.

#### 4.2 Read Path (Queries Pipeline)
1.  **Inquiry Request:** Client issues `ResolveQuery` via HTTP/SSE.
2.  **Context Resolution:** The API resolves the active tenant's `TenantConfig` dynamically from database cache memory.
3.  **True Dual-Channel Concurrent Query Execution:**
    *   **Vector Search Port:** The query is vectorized via the resilient embedding adapter, executing parallel similarity search on the pgvector HNSW index.
    *   **Keyword Search Port:** The query is concurrently fanned out to PostgreSQL full-text search (`tsvector`/`tsquery`) across the complete document corpus.
4.  **Merging & Late-Interaction Reranking:**
    *   The retrieval engine fuses candidate streams via Reciprocal Rank Fusion (RRF) and convex hybrid scoring ($\alpha \in [0, 1]$).
    *   Candidates are routed to the **Neural ColBERT ONNX Engine** (`NeuralColbertEngine`) for token-level MaxSim late-interaction scoring, boosting exact technical terms and acronyms before cross-encoder reranking.
5.  **Prompt Construction:** The system merges the top candidates into prompt templates resolved from the tenant configuration registry.
6.  **Model Dispatch:** The prompt is dispatched to the active `LlmProvider` adapter.
7.  **Stream Validation:** Generations stream via Server-Sent Events (SSE). The validation engine checks citations and JSON formatting constraints on the fly.

---

### 5. Detailed System Data Flows

#### 5.1 Ingestion & Indexing Flow (Write Path)

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant API as Ingest API (serving)
    participant Auth as Auth & Identity (domain.identity)
    participant Storage as File Storage Adapter
    participant Dispatcher as Ingestion Dispatcher
    participant Worker as Celery Worker (optional)
    participant Parser as Sandbox Parser Adapter
    participant DB as Relational Database Adapter
    participant VectorDB as Vector Database Adapter

    rect rgb(240, 240, 240)
        Note over Client, API: Phase 1: Ingestion API Ingress (Synchronous)
        Client->>API: POST /v1/tenants/{tenantId}/documents (Binary Stream, Metadata)
        API->>Auth: Validate Request Context (Token)
        Auth-->>API: UserContext (TenantId, scopes)
        
        API->>DB: Check File Hash Idempotency
        DB-->>API: Unique / Duplicate Status
        
        API->>Storage: uploadFile(Path, Content, TenantId)
        Storage-->>API: File Storage URL
        
        API->>DB: insertDocument(DocumentEntity: PENDING)
        DB-->>API: DocumentId
    end

    rect rgb(225, 235, 245)
        Note over API, Dispatcher: Phase 2: Worker Handoff (Celery or inline)
        API->>Dispatcher: submit ingestion (Celery if reachable)
        alt Celery worker reachable
            Dispatcher->>Worker: enqueue task
        else Lite mode or broker unavailable
            Dispatcher->>Dispatcher: run bounded inline ingestion
        end
        API-->>Client: HTTP 202 Accepted (DocumentId, Status: PENDING)
    end

    rect rgb(240, 240, 240)
        Note over Dispatcher, VectorDB: Phase 3: Document Processing
        Dispatcher->>Worker: consume ingestion task
        Worker->>Storage: downloadFile(Storage URL)
        Storage-->>Worker: Binary Content
        
        Worker->>Parser: parseBinary(Binary Content)
        Note over Worker,Parser: Parser runs inside isolated container sandboxes.
        Parser-->>Worker: ExtractedDocument (Raw Text, structural tags)
        
        Worker->>Worker: executeChunkingStrategy(Text, ChunkSize, Overlap)
        Worker->>DB: insertDocumentChunks(List[ChunkEntity])
        DB-->>Worker: List[ChunkIds]
        
        Worker->>Worker: generateEmbeddings(List[ChunkText])
        
        Worker->>VectorDB: upsertVectors(Collection, List[VectorEntity])
        VectorDB-->>Worker: Success
        
        Worker->>DB: updateDocumentStatus(DocumentId, Status: INDEXED)
        Worker->>Dispatcher: mark complete (or record FAILED + reason)
    end
```

#### 5.2 Retrieval & Inference Generation Flow (Read Path)

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant API as Query API (serving)
    participant Auth as Auth & Identity (domain.identity)
    participant Cache as Metadata Cache Adapter
    participant Retrieval as Retrieval Domain (domain.retrieval)
    participant VectorDB as Vector Database Adapter
    participant DB as Relational Database Adapter
    participant Inference as Inference Domain (domain.inference)
    participant Cognitive as Cognitive Model Adapter

    rect rgb(240, 240, 240)
        Note over Client, Cache: Phase 1: Authentication & Configuration Dynamic Setup
        Client->>API: POST /v1/tenants/{tenantId}/search (Query, filters)
        API->>Auth: Validate Token & Scope
        Auth-->>API: UserContext (TenantId)

        API->>Cache: fetchTenantConfig(TenantId)
        Cache-->>API: TenantConfig (active model, temperature, prompts, chunk limits)
    end

    rect rgb(225, 235, 245)
        Note over API, Retrieval: Phase 2: Dynamic Parallel Context Retrieval
        API->>Retrieval: retrieveContext(Query, TenantId, TenantConfig)
        
        par Vector Database Search
            Retrieval->>VectorDB: searchVectors(Query Vector, Limit, Filters)
            VectorDB-->>Retrieval: Vector candidates
        and Relational Database Keyword Search
            Retrieval->>DB: searchKeywordIndex(Query Text, Limit, Filters)
            DB-->>Retrieval: Sparse candidates
        end
        
        Retrieval->>Retrieval: applyReciprocalRankFusion(Vector candidates, Sparse candidates)
        Retrieval->>Retrieval: applyRerankerModel(Candidates list)
        Retrieval-->>API: List[ChunkEntities]
    end

    rect rgb(240, 240, 240)
        Note over API, Client: Phase 3: Context Compilation & Generative Inference Streaming
        API->>Inference: compileContextPayload(Query, List[ChunkEntities], TenantConfig)
        Inference->>Inference: packContextWindow(PromptTemplate, MessagesHistory, Chunks)
        Inference-->>API: InferenceRequest (SystemPrompt, FormattedContext)

        API->>Cognitive: generateStream(InferenceRequest)
        
        loop Stream Tokens (Asynchronous Token Push)
            Cognitive-->>API: Token / Delta Output
            API->>API: runStreamingOutputValidation(Token payload)
            Note over API: Verifies citations, validates schemas, redacts PII.
            API-->>Client: SSE Event (token)
        end
        
        Cognitive-->>API: Completion Done Event
        API->>DB: recordInferenceLog(InferenceLogEntity)
        API-->>Client: SSE Event (done)
    end
```

---

### 6. Configuration-as-Data (CAD) Flow

To keep the platform headless and customizable, all tenant-specific behaviors are stored as structured configuration in the database. Prompt templates, LLM routes, chunk sizes, and retrieval weights are resolved dynamically at runtime.

```mermaid
sequenceDiagram
    autonumber
    Client Request->>API Gateway: POST /v1/tenants/{tenantId}/chat/sessions/{sessionId}/messages (Headers: API Key)
    API Gateway->>Identity Domain: validateToken(API Key)
    Identity Domain-->>API Gateway: UserContext (TenantId: T-800)
    
    API Gateway->>DB Cache: fetchActiveConfig(TenantId: T-800)
    Note over DB Cache: Checks Redis. If missed, queries Postgres Tenant Config registry.
    DB Cache-->>API Gateway: TenantConfig (ActiveModel: Claude-3-5, Temperature: 0.2, SystemPromptId: SP-99)
    
    API Gateway->>DB Cache: fetchPromptTemplate(PromptId: SP-99)
    DB Cache-->>API Gateway: Raw Template String
    
    API Gateway->>API Gateway: Resolve Prompt Placeholders
    API Gateway->>LlmProvider Port: generateStream(InferencePayload, TenantConfig)
```

---

### 7. Extension Points & Platform Contracts

Retriever is designed as an extensible platform. Custom integrations MUST connect to the core through the following Ports. Implementation details are decoupled from the application domain.

| Extension Name | Port Contract Interface | Primary Responsibility |
|---|---|---|
| **Parser Plugin** | `IngestionParser` | Decodes custom binary file formats into normalized plaintext payloads. |
| **OCR Plugin** | `OcrExtractor` | Extracts text layouts from layout images when parsing documents. |
| **Embedding Provider** | `EmbeddingsService` | Maps plaintext blocks to numeric vectors using specific cognitive models. |
| **Vector Store Provider** | `VectorDatabaseProvider` | Manages vector persistence, indexing, metadata filtering, and semantic query matching. |
| **LLM Provider** | `LlmProvider` | Orchestrates generation API completions and real-time Server-Sent Event streaming. |
| **Authentication Provider** | `IdentityProvider` | Decodes JWTs or API keys, resolving tenant identities and request scopes. |
| **Storage Provider** | `DocumentStorage` | Manages raw document storage and handles presigned URL generation. |
| **Tool Provider** | `ExternalToolExecutor` | Executes actions requested by agentic inference loops (e.g., fetching weather, running APIs). |
| **Guardrail Provider** | `SafetyGuardrail` | Inspects input queries (block injections) and checks outputs (redact PII). |
| **Reranker Provider** | `ContextReranker` | Re-orders retrieved candidates based on cross-encoder similarity scoring. |
| **Citation Validator** | `CitationValidator` | Verifies that claims in generated tokens match source chunk identifiers. |
| **Domain Event Consumer** | `DomainEventHandler` | Subscribes to transaction events on the message bus (e.g., generating alerts). |
| **Evaluation Pipeline** | `ContextEvaluator` | Computes faithfulness, answer relevance, and context recall scores. |
| **Telemetry Exporter** | `TelemetryExporter` | Forwards performance spans, token usages, and logs to external targets. |

---
---

## Part II: Physical & Deployment Architecture

Part II defines the physical components, folder structures, deployment topologies, multi-tenancy mappings, and operational telemetry designs required to deploy and run the platform.

---

### 8. Monorepo Folder & Package Structure

Retriever is structured as a monorepo to maintain strong typing across client-server boundaries while isolating build environments:

```
/Users/prateeksharma/Developer/retriever/
├── apps/
│   ├── api/                     # API Serving Node (FastAPI implementation example)
│   │   ├── src/
│   │   │   ├── domain/          # Hexagonal Application Core (Logical Domains)
│   │   │   │   ├── abstractions/ # Port interfaces (contracts between layers)
│   │   │   │   ├── config/       # Configuration-as-Data service
│   │   │   │   ├── identity/     # Tenant isolation, auth, and credential validation
│   │   │   │   ├── ingestion/    # Document upload and validation
│   │   │   │   ├── knowledge/    # Chunking and text indexing logic
│   │   │   │   ├── retrieval/    # Hybrid search and reranking
│   │   │   │   ├── inference/    # Prompt templating, citation, SSE pipelines
│   │   │   │   └── guardrails/   # Input guardrails, PII redaction
│   │   │   ├── adapters/        # Database, LLM, storage, guardrails adapters (Physical)
│   │   │   │   └── guardrails/   # LLM safety guard (imports openai)
│   │   │   ├── schemas/         # Pydantic DTOs (7 files)
│   │   │   ├── routers/         # Route handlers (health, admin, tenant, document, search, chat)
│   │   │   ├── container.py     # Container class with _build/reset/override + module aliases
│   │   │   └── main.py          # API entrypoint (~133 lines)
│   │   ├── pyproject.toml
│   │   └── uv.lock
│   │
│   └── web/                     # Admin Dashboard (Next.js)
│       ├── src/
│       │   └── app/             # Web Router layouts and pages
│       ├── package.json
│       └── tsconfig.json
│
├── workers/                     # Celery background workers (async ingestion)
│
├── packages/
│   └── processing-core/         # Shared processing primitives (PDF parse, chunk, embed)
│
├── docs/
│   ├── constitution/            # Master Vision and engineering rules
│   │   └── master-vision.md
│   ├── decisions/               # Architecture Decision Records
│   └── architecture.md          # Canonical Architectural Blueprint
```

---

### 9. Multi-Tenancy Mappings & Security Architecture

#### 9.1 Tenant Isolation Levels
Retriever supports three runtime isolation levels, configured in the platform registry:
1.  **Logical Isolation:** All tenant records reside in shared tables. PostgreSQL Row-Level Security (RLS) is enabled on all tables. Queries MUST execute through a transaction context setting `app.current_tenant_id`.
2.  **Schema Isolation:** Each tenant is assigned a distinct logical database schema (e.g., `tenant_a`, `tenant_b`). The database adapter switches the connection search path dynamically per request.
3.  **Physical Isolation:** Enterprise tenants utilize distinct database connection strings. The infrastructure router maps incoming request headers to dedicated database instances.

```
       TENANT DATA ISOLATION PATTERNS
       
       1. LOGICAL ISOLATION (Shared DB, RLS Protection)
          API Client (Tenant: A) -> Set Tenant Context Variable -> Postgres (RLS checks TenantId = Context)
          
       2. SCHEMA ISOLATION (Shared DB, Isolated Logical Schemas)
          API Client (Tenant: B) -> Select Tenant Schema Context -> Postgres (Executes queries inside schema_tenant_b)
          
       3. PHYSICAL ISOLATION (Distinct Database Instances)
          API Client (Tenant: C) -> Route Connection String -> Dedicated Postgres Cluster (Tenant C)
```

#### 9.2 Context Middleware & Breach Kill-Switch
*   **Context Injection:** Authentication middleware resolves the validated `TenantId` from the incoming token and injects it into a thread-safe local execution context.
*   **Isolation Assertions:** Database adapters MUST check that the target query parameters contain a tenant ID filter matching the authenticated request context.
*   **The Tenancy Breach Kill-Switch:** If the database adapter detects a tenant ID mismatch between the request context and the retrieved records, it MUST trigger the security protocol:
    1.  Terminate the active database connection pool.
    2.  Log a Severity-1 security incident.
    3.  Revoke the API keys associated with the caller.
    4.  Return a generic `403 Forbidden` response to the client.

---

### 10. Background Processing & Ingestion Topology

Ingestion is one operation with three execution paths. The API always records the document, then the dispatcher chooses a path based on deployment mode and runtime health:

1. **Celery worker (Standard/Full, or Lite with `WORKERS_ENABLED=true`)** — Redis-backed task queue with retries, acks-late, and a dead-letter path. This is the preferred accelerator.
2. **Bounded inline executor (Lite default)** — a fixed-size in-process pool runs the same `ingest_file_sync` engine. Saturation returns `503 ingestion_saturated` instead of queueing unbounded work.
3. **Failure state** — any unhandled ingestion error marks the document `FAILED` with `failure_reason`, clears partial chunks/vectors/graph triples, and purges the semantic cache. Documents are never left silently `PENDING`.

```mermaid
graph LR
    subgraph API["API Ingestion"]
        Endpoint["Upload Endpoint"]
        Dispatcher["Ingestion Dispatcher"]
    end

    subgraph Celery["Celery + Redis (optional)"]
        Queue["Task Queue"]
        Worker["retriever-worker"]
    end

    subgraph Inline["Lite Fallback"]
        Executor["Bounded Inline Executor"]
    end

    DB[("PostgreSQL + pgvector")]

    Endpoint -->|1. insert PENDING| DB
    Endpoint -->|2. dispatch| Dispatcher
    Dispatcher -->|Celery reachable| Queue
    Queue --> Worker
    Dispatcher -->|otherwise| Executor
    Worker -->|shared ingest_file_sync| DB
    Executor -->|shared ingest_file_sync| DB
    Worker -->|FAILED + failure_reason| DB
    Executor -->|FAILED + failure_reason| DB
```

*   **One canonical engine:** `ingest_file_sync` is the only ingestion implementation; Celery tasks and the inline executor both delegate to it.
*   **No RabbitMQ requirement:** The Celery broker is Redis. `pika`/AMQP is not part of the supported topology.
*   **Mode-aware startup:** Celery workers and beat start only when `DEPLOYMENT_MODE` and the host capacity allow them. In Lite mode, maintenance jobs run in-process under a PostgreSQL advisory lock.
*   **Backpressure is explicit:** Inline ingestion has a fixed concurrency ceiling and rejects excess work rather than exhausting the API process.

---

### 11. Deployment Topology & Performance Budgets

Retriever is designed to be deployed on a single VPS for the free/startup tier, with Supabase providing managed Postgres. This matches the current production deployment on Oracle Cloud free tier.

```
                          CURRENT PRODUCTION TOPOLOGY
                              (Oracle Cloud Free Tier)

    ┌─────────────────────┐     ┌──────────────────────────────────────────┐
    │  End Users          │     │         Oracle Cloud VPS                 │
    │  (Browser / Mobile) │     │     VM.Standard.E2.1.Micro (1 GB RAM)    │
    └─────────┬───────────┘     │     Ubuntu 24.04, 1 OCPU, 0.48 Gbps     │
              │                 │                                          │
              ▼                 │  ┌────────────────────────────────────┐  │
    ┌──────────────────┐        │  │          Nginx (port 443)          │  │
    │   Vercel (CDN)   │        │  │  Reverse proxy, SSL termination   │  │
    │   apps/web       │        │  │  Let's Encrypt (certbot)           │  │
    │   admin.rag.     │        │  └──────────────┬─────────────────────┘  │
    │   retriever.run     │        │                 │                        │
    └────────┬──────────┘       │                 ▼                        │
             │                  │  ┌────────────────────────────────────┐  │
             │  HTTPS           │  │     systemd: retriever-api.service  │  │
             │  localhost:8000  │  │  Uvicorn (127.0.0.1:8000)          │  │
             ▼                  │  │  FastAPI app                        │  │
    ┌──────────────────┐        │  └────────────────────────────────────┘  │
    │   GoDaddy DNS    │        │                                          │
    │   A record →     │        │  ┌────────────────────────────────────┐  │
    │   YOUR_SERVER_IP │        │  │     systemd: ollama.service         │  │
    └──────────────────┘        │  │  Native (not Docker)               │  │
                                │  │  Model: nomic-embed-text (274 MB)  │  │
                                │  │  Listens on 127.0.0.1:11434        │  │
                                │  └────────────────────────────────────┘  │
                                └──────────────────────────────────────────┘
                                              │
                                              │  TCP (asyncpg with SSL)
                                              ▼
                                ┌──────────────────────────────────────────┐
                                │       Supabase (Managed Postgres)        │
                                │  pgvector, RLS, connection pooler        │
                                │  PostgreSQL 15                            │
                                └──────────────────────────────────────────┘
```

The API and embedding model run on the same VPS — acceptable for the free tier with low traffic. The database stays external on Supabase to avoid the 1 GB RAM limit.

Key differences from an ideal K8s topology:
| Component | Ideal (K8s) | Current (Oracle Free Tier) |
|---|---|---|
| API serving | Horizontal pod autoscaling | Single uvicorn process, systemd-managed |
| Embeddings | Dedicated GPU node | Ollama on same VPS, CPU only |
| Database | Managed PostgreSQL cluster | Supabase (external, managed) |
| File storage | S3/MinIO | Local filesystem (S3 adapter exists but unused) |
| Queue | Redis + Celery workers | Inline bounded executor (Lite) or Celery (Standard/Full) |
| Caching | Redis cluster | In-memory limiter/config cache (Lite) or Redis (Standard/Full) |

#### 11.1 Deployment Architecture Rules (Ideal)
*   **Stateless Container Scaling:** API Pods and Workers MUST run in stateless configurations, scaling horizontally based on CPU utilization and request queues.
*   **Sandboxed Parsing Pods:** Worker pods parsing documents MUST execute in restricted sandbox environments. These sandboxes MUST block all egress traffic to prevent unauthorized data transmission.
*   **Current Reality:** The Oracle VPS runs all services on a single host. Ollama runs natively (not containerized). No horizontal scaling. No queue. Acceptable for low-traffic free tier. For production scale, add a second VPS for the API and transition to managed queue + S3.

#### 11.2 Performance Budget Rules
Every component in the query pipeline is allocated a latency budget, monitored through tracing.

| Execution Layer | Latency Target | Telemetry Span Name |
|---|---|---|
| Network & Request Routing | <= 20ms | `ingress.routing` |
| Authentication & Identity Validation | <= 30ms | `auth.tenant_resolve` |
| Parallel Vector & Sparse DB Search | <= 100ms | `retrieval.db_search` |
| RRF Context Fusion & Reranking | <= 50ms | `retrieval.reranking` |
| Inference Prep & System Prompt Compile | <= 100ms | `inference.prompt_compile` |
| LLM Time-To-First-Token | <= 500ms | `cognitive.llm_stream_start` |

---

### 12. Scalability & Telemetry Considerations

#### 12.1 Observability & Telemetry Tracing
To trace requests across asynchronous queues and LLM API completions:
*   **Trace Context Propagation:** API endpoints MUST generate a unique trace ID and inject it into the request headers. This trace ID MUST be propagated across messaging queues and external adapter calls.
*   **Structured Instrumentation:** Telemetry spans MUST record:
    *   Vector database similarity search score profiles.
    *   Tokenizer performance metrics and token usage tallies.
    *   Reranker confidence indices.
    *   Cognitive provider response times.
*   **OpenTelemetry Exports:** Spans MUST export to OpenTelemetry collectors, allowing integration with observability platforms (e.g., Datadog, Prometheus, or Jaeger).
*   **Error Tracking:** Sentry is initialized in the API and Celery worker processes (via `worker_process_init` signal) for exception grouping, release tracking, and breadcrumbs. Sentry integrates with OpenTelemetry so traces and errors appear in one view. Configured via `SENTRY_DSN`; skipped when DSN is empty. Parser sandbox containers are excluded from Sentry to maintain zero-egress security.

#### 12.2 Scalability Bottlenecks & Caching Architecture
*   **SSE Connection Management:** High concurrent streaming loads exhaust API server thread pools. The gateway MUST route SSE connections through asynchronous network workers, decoupling request threads from stream lifecycles.
*   **Caching Strategy:** The caching layer uses a multi-tier structure:
    *   **L1 In-Memory Cache:** Active tenant configurations and compiled prompts are cached in memory (e.g., Redis) with short TTLs (1 hour), minimizing relational database requests.
    *   **L2 Similarity Cache:** Search query vectors are matched against a cache of previous query coordinates. If an incoming query is semantically identical to a cached query (e.g., similarity > 0.99), the system returns cached retrieval results, avoiding redundant database lookups.

---
---

## Part III: Governance, Resilience, & Traceability

Part III documents resilience parameters, retry policies, system recovery procedures, and traces how architectural decisions comply with the Engineering Constitution.

---

### 13. Resilience & Failure Architecture

This section documents the expected behavior, retry strategies, and recovery procedures for major failure scenarios within Retriever's distributed topology.

| Failure Scenario | Expected System Behavior | Retry Strategy & Backoff | Circuit Breaker & Fallback | User-Visible Response | Recovery Process |
|---|---|---|---|---|---|
| **Parser Failure** | The worker halts binary processing, catches the exception, and marks the document status as `FAILED`. | Do NOT retry document syntax errors. Retry network timeout parser calls up to 3 times (linear 5s backoff). | Fall back to clean plaintext layout parsing. Skip OCR extraction if visual engines crash. | Ingestion interface displays status `Failed` with details. | User must resolve formatting issues and upload the document again. |
| **Embedding Generation Failure** | Indexing worker flags chunk state as `UNINDEXED`. Chunk text remains cached in DB. | Retry up to 5 times (exponential backoff starting at 2s with jitter). | Fall back to secondary configured embedding provider adapter (e.g., local backup engine). | Document remains in state `INDEXING`. Retrieval matches skip this chunk. | Background task reconciler periodically retries `UNINDEXED` chunks. |
| **Vector DB Outage** | Similarity searches raise network exceptions. Retrieval domain falls back to text. | Retry connection pool up to 3 times (1s backoff). | Break circuit. Fall back to sparse text keyword search inside relational database. | Searches execute successfully but with reduced semantic quality (degraded mode). | Alerts generated. Vector cluster is restarted; missing vectors are rebuilt from chunk store. |
| **Relational DB Outage** | Connection pools fail to acquire database transactions. Core API throws `503`. | Retry pool connection up to 5 times (exponential backoff). | Open circuit breaker. Severe write path; reject incoming commands. | API returns HTTP `503 Service Unavailable`. SSE streams report `SYSTEM_ERROR`. | Primary database fails over to read-replica or multi-region standby cluster. |
| **Message Broker Outage** | Ingest API fails to publish `DocumentUploadedEvent` task triggers. | Retry socket connection up to 5 times. | Cache events in primary database event log. Process logs using database triggers. | Ingest API accepts uploads but indexes do not process (stuck in `PENDING`). | Broker is restarted; ingestion workers consume events from database reconciler logs. |
| **LLM Outage / Timeout** | Client completion streams block. Inference engine raises network exception. | Retry once if timeout occurs. Do NOT retry on rate-limits (HTTP 429). | Break circuit. Route completion request to fallback model adapter. | Completion streams display fallback model tag or close stream with error. | Automatic model router updates latency weights dynamically. |
| **Worker Node Crash** | Parsing or indexing process crashes mid-task. | Task message is returned to the queue via acknowledgement failure. | Celery/Redis re-queues the task to another worker; in Lite mode the document is marked `FAILED` with a reason. | Document remains in state `INDEXING` or `PENDING` longer than average. | Container orchestration restarts the worker; the maintenance reconciler re-queues stalled documents. |
| **Duplicate Event Delivery** | Duplicate task messages are received by the event queue. | Discard event if document hash exists in database. | Handled via unique index constraint on `FileHash` parameter. | Document processes normally. No duplicate chunk entities are written. | None required. Deduplication logic handles duplicates silently. |
| **Retry Exhaustion** | Background indexing tasks fail repeatedly and exhaust retry attempts. | Halt processing. | Move task parameters from Queue to Dead Letter Queue (DLQ). | Document transitions from `INDEXING` state to `FAILED`. | Administrators review DLQ error dumps manually and trigger re-vectorization. |

---

### 14. Traceability Map (Mapping to the Engineering Constitution)

To guarantee alignment, this architecture design maps directly back to the [Engineering Constitution](constitution/master-vision.md).

| Architectural Pattern / Design Choice | Target Section of the Constitution | Rationale and Verification Method |
|---|---|---|
| Hexagonal application core architecture | Section 6.1 (Architectural Philosophy) | Core domains (`ingestion`, `knowledge`, `retrieval`, `inference`) interact with external databases and providers only through abstract ports, ensuring the platform remains provider-agnostic. |
| Ingestion parsing sandboxing | Section 8.1 (Ingestion, Knowledge, and Retrieval Engine) & Section 17.3 (Rule 15) | Binary parsing operations run inside isolated containers to prevent processing exploits from compromising main serving APIs. |
| CQRS Read/Write isolation | Section 6.4 (Command Query Responsibility Segregation (CQRS)) | Separate ingestion worker pipelines (Write path) from parallel retrieval engines (Read path), protecting search latency budgets. |
| Dynamic configuration cache | Section 9.1 (Configuration Philosophy) | All prompt strings and model routes are resolved dynamically from database tables based on tenant ID context. Hardcoded prompts are prohibited. |
| PostgreSQL RLS mapping | Section 14.1 (Tenant Isolation Models) | Logical data tables utilize PostgreSQL Row-Level Security policies to prevent cross-tenant access. |
| Tenancy Kill-Switch adapter validation | Section 17.1 (The Tenancy Breach Kill-Switch) | Database and vector store adapters verify the request tenant context against retrieved records. Any mismatch terminates the database connection. |
| OpenTelemetry trace tracking | Section 17.3 (Rule 8) | Trace IDs are generated at the API ingress and propagated across background queues and LLM client adapters to track performance. |
| Manual validation hooks | Section 8.4 (Model Routing, Guardrails, & Tool Execution) | The Inference engine pauses tool executions and registers verification tokens in the database, waiting for user approval. |

---

## 15. Client Integration Model

### 15.1 How Frontends Connect

Retriever is a headless RAG engine. Every client frontend — coaching portal, CA assistant, legal tool — connects through the same simple contract:

```
Client Frontend (Next.js, React, mobile app, etc.)
  │
  │  POST /v1/tenants/{tenantId}/chat/sessions
  │  Headers:
  │    Authorization: Bearer ret_live_<random>.<secret>
  │    X-User-ID: <uuid>
  │    Content-Type: application/json
  │
  ▼
Retriever API
  ├── 1. Validate API key → resolve tenant_id, scope (admin | client)
  ├── 2. Set RLS context: app.current_tenant_id = tenant_id
  ├── 3. If client-scoped key: set app.current_user_id from X-User-ID
  ├── 4. Execute RAG pipeline (retrieve → rerank → prompt → LLM → stream)
  └── 5. Return SSE stream or JSON response
```

### 15.2 Authentication & Authorization

| Credential | Who carries it | What it grants |
|---|---|---|
| **Admin API Key** | Admin dashboard | Full CRUD across all tenants. Bypasses user filter. Can manage configs, prompts, keys. |
| **Client API Key** | Client frontend | Scoped to one tenant. `X-User-ID` header filters chat data. Cannot access other tenants. |
| **`X-User-ID` header** | Client frontend (passed per-request) | Identifies which user within the tenant is acting. The frontend is responsible for authenticating its own users. Retriever never creates or verifies user accounts. |

### 15.3 Data Isolation Boundaries

| Data | Scoped By | Accessible By |
|---|---|---|
| Documents, chunks, configs, prompts | `tenant_id` | All users within the client tenant + admin |
| Chat sessions, messages, inference logs | `tenant_id` + `user_id` | Only the owning user + admin (bypasses user filter) |
| API keys, tenant metadata | `tenant_id` (admin: all) | Admin sees all; client sees own |

### 15.4 Per-Client LLK Key Resolution

LLM API keys are resolved in the following priority (first match wins):

1. **Request header** `X-LLM-Key` — frontend override (for advanced clients who bring their own key)
2. **Tenant config** `llm_api_key` — stored encrypted in DB, configured via admin API
3. **Environment variable** `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` — deployment-wide fallback

This means a coaching portal can use the coaching institute's own OpenAI key, while the admin dashboard uses the platform key, and an advanced client can override per-request. All without code changes.

---

## 16. Current Production Topology (As Deployed)

This section documents the actual production deployment as it exists today, as opposed to the ideal K8s topology in §11.

### 16.1 Infrastructure

| Component | Provider | Spec | Cost |
|---|---|---|---|
| VPS | Oracle Cloud Free Tier | VM.Standard.E2.1.Micro (1 OCPU, 1 GB RAM, 0.48 Gbps, x86) | $0/mo |
| Domain | GoDaddy | `localhost:8000` A record → `YOUR_SERVER_IP` | ~$15/yr |
| SSL | Let's Encrypt (certbot) | Auto-renewing, Nginx termination | $0 |
| Database | Supabase (free tier) | PostgreSQL 15, pgvector, 500 MB, connection pooler | $0/mo |
| Frontend CDN | Vercel (Hobby) | `retriever-ivory.vercel.app` | $0/mo |
| Embedding model | Ollama (self-hosted) | `nomic-embed-text` (274 MB), CPU-only, `127.0.0.1:11434` | $0/mo |
| LLM provider | OpenAI or Gemini (BYOK) | `gpt-4o-mini` via tenant config, key from server `.env` | Pay-as-you-go |

### 16.2 Processes on Oracle VPS

```
ubuntu@YOUR_SERVER_IP
├── systemd: retriever-api.service
│   └── uvicorn src.main:app --host 127.0.0.1 --port 8000 --workers 1
├── systemd: ollama.service
│   └── ollama serve (native, not Docker)
└── systemd: nginx.service
    └── reverse proxy 443 → 127.0.0.1:8000
```

### 16.3 SSH Access

```bash
ssh -i ~/.ssh/oracle_rsa ubuntu@YOUR_SERVER_IP
```

### 16.4 Deploy Process

```bash
# On Oracle VPS:
cd /opt/retriever
git pull origin main
sudo systemctl restart retriever-api.service
sudo journalctl -u retriever-api.service -f  # tail logs
```

### 16.5 Environment

Server `.env` at `/opt/retriever/.env` contains:
- `DATABASE_URL` (Supabase pooler connection string with asyncpg+SSL)
- `OLLAMA_BASE_URL=http://127.0.0.1:11434`
- `OPENAI_API_KEY` / `GEMINI_API_KEY` (LLM provider keys)
- `ENVIRONMENT=production`
- `KEY_ENCRYPTION_KEY` (for AES-256-GCM of tenant LLM keys)
- `CORS_ORIGINS=*` (for admin dashboard & client web apps)
- `LOG_LEVEL=info`

### 16.6 Admin Dashboard

A separate Next.js app at `apps/web/` provides a browser-based admin interface for platform management. Deployed on Vercel:

- **URL:** `http://localhost:3000`
- **Source:** `apps/web/` in this repo
- **Vercel root directory:** `apps/web`
- **Environment variable:** `NEXT_PUBLIC_API_URL=http://localhost:8000`
- **Login:** Admin Master Key (from server `.env` `ADMIN_MASTER_KEY`)
- **Stack:** Next.js App Router, shadcn/ui, Tailwind CSS, TanStack React Query, Zustand

### 16.8 Known Limitations / Technical Debt (Standalone 1GB RAM Minimal VPS Setup)

> [!NOTE]
> For multi-container deployments, Celery worker queues (`retriever-worker`) and Redis are fully containerized in [`docker-compose.yml`](../docker-compose.yml). The limitations below describe the minimal $0/month single-process VPS topology where workers are disabled due to 1GB RAM memory limits.

| Issue | Impact | Fix |
|---|---|---|
| Single uvicorn worker | No concurrency — one request blocks others | Deploy with gunicorn + multiple workers, or add second VPS |
| Standalone VPS: In-process Redis/Celery disabled | Large PDF ingestion runs synchronously in single-process mode | Spin up `retriever-worker` container via Docker Compose (requires >= 2GB RAM) |
| LLM keys on `.env` | Rotation is a manual SSH + restart | Use tenant-config LLM keys (encrypted in DB) instead of env var fallback |
| No monitoring | No alerts for downtime, key expiry, or disk space | Add UptimeRobot + Sentry + disk usage cron |
| Backups depend on host install | `scripts/backup-db.sh` is canonical (02:00 UTC) but only runs when cron/systemd installs it | Run `deploy/setup_production_ops.sh` and verify the backup timer |
| Local filesystem storage | Not durable; lost on VPS failure | Configure S3/MinIO adapter (exists in code, unused) |

### 16.8 Quick Reference

```bash
# Health check
curl http://localhost:8000/health

# Search test
curl -X POST http://localhost:8000/v1/tenants/00000000-0000-0000-0000-000000000001/search \
  -H "X-API-Key: ret_live_sample_api_key_000000000000000000000000" \
  -H "Content-Type: application/json" \
  -d '{"query": "test", "top_k": 3}'

# Chat test (requires active LLM key)
curl -X POST http://localhost:8000/v1/tenants/00000000-0000-0000-0000-000000000001/chat/sessions \
  -H "X-API-Key: ret_live_sample_api_key_000000000000000000000000" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "a8b819bb-61bb-450b-9662-62bd06b188d3"}'

# Tail logs
ssh -i ~/.ssh/oracle_rsa ubuntu@YOUR_SERVER_IP "sudo journalctl -u retriever-api.service -n 50 -f"

# Restart API
ssh -i ~/.ssh/oracle_rsa ubuntu@YOUR_SERVER_IP "sudo systemctl restart retriever-api.service"
```

### 16.9 Provider Provisioning Checklist (LLM Keys)

When adding a new LLM provider key:

1. Add the key to `/opt/retriever/.env` on Oracle VPS:
   ```
   GEMINI_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   ```
2. Restart the API: `sudo systemctl restart retriever-api.service`
3. Update tenant AI provider config via admin API:
   ```
   PUT /v1/admin/tenants/{tenantId}/config
    {"ai_provider": {"provider": "openrouter", "model": "openai/gpt-4o"}}
   ```
4. Verify chat works: create a session, send a message, confirm SSE stream.
5. Set up quota monitoring (not yet automated — check provider dashboard periodically).

---

## **Related Architecture & Cross-References**

- [Engineering Constitution](constitution/master-vision.md)
- [Physical System Design & Endpoints](implementation/system-design.md)
- [Engineering Standards & Boundaries](engineering/engineering-playbook.md)
- [Engineering Milestones Roadmap](../ROADMAP.md)