/**
 * @prat3010/retriever-client
 * Official TypeScript & JavaScript client SDK for Retriever Enterprise Cognitive Engine (v1.0.0).
 * Platform Batteries Included:
 * Hybrid Search, ColBERT MaxSim, GraphRAG, NeMo Guardrails, RLM Python REPL,
 * Universal MCP Server, ReAct Tool Loops, Cognitive Memory & Swarm Quorum.
 */

export interface RetrieverClientConfig {
  apiKey: string;
  baseUrl: string;
  tenantId: string;
  userId?: string;
}

export interface MetadataFilter {
  field: string;
  operator: "eq" | "neq" | "in" | "gt" | "gte" | "lt" | "lte" | "exists" | "contains" | "regex";
  value: any;
}

export interface SearchOptions {
  limit?: number;
  enableQueryRewriting?: boolean;
  enableHybrid?: boolean;
  strategy?: string;
  hybridAlpha?: number;
  enableLoraAdapter?: boolean;
  rerankerEngine?: "cohere" | "colbert" | "none";
  enableColbertRerank?: boolean;
  filters?: MetadataFilter[];
  tags?: string[];
}

export interface SearchResultItem {
  chunkId: string;
  documentId: string;
  content: string;
  score: number;
  metadata: Record<string, any>;
}

export interface SearchResponse {
  results: SearchResultItem[];
  total: number;
  latency_ms: number;
  strategy_used: string;
  cached: boolean;
}

export interface ChatOptions {
  xLlmKey?: string;
  stream?: boolean;
  filters?: MetadataFilter[];
  tags?: string[];
  enableQueryRewriting?: boolean;
  enableHybrid?: boolean;
  enableColbertRerank?: boolean;
  enableMemoryGuidance?: boolean;
}

export interface ReActEvent {
  type: "thought" | "tool_call_start" | "tool_call_done" | "token" | "final_answer" | "error";
  content?: string;
  tool_name?: string;
  arguments?: Record<string, any>;
  result?: any;
  step?: number;
  timestamp?: string;
}

export interface CognitiveMemoryNode {
  memory_id: string;
  tenant_id: string;
  category: "episodic" | "procedural" | "factual";
  content: string;
  retention_score: number;
  stability: number;
  created_at: string;
}

export interface McpToolDefinition {
  name: string;
  description: string;
  parameters: Record<string, any>;
  category: string;
}

export interface DocumentResponse {
  documentId: string;
  filename: string;
  fileSize: number;
  mimeType: string;
  status: string;
  createdAt: string;
  updatedAt: string;
}

export interface ConnectorManifest {
  connector_type: string;
  name: string;
  description: string;
  icon: string;
  supports_incremental: boolean;
  required_parameters: string[];
  optional_parameters: Record<string, any>;
}

export interface ConnectorConfig {
  id: string;
  name: string;
  connector_type: string;
  status: "idle" | "syncing" | "failed" | "disabled";
  sync_interval_minutes: number;
  configuration: Record<string, any>;
  last_sync_at?: string;
  created_at?: string;
  updated_at?: string;
}

export interface CreateConnectorPayload {
  name: string;
  connector_type: string;
  sync_interval_minutes?: number;
  configuration?: Record<string, any>;
}

export interface ConnectorSyncResponse {
  connectorId: string;
  status: string;
  documentsDiscovered: number;
  documentsIngested: number;
  durationMs: number;
  message: string;
}

// ── Multimodal Vision GraphRAG Types (Battery #25) ──────────────────────────

export interface VisionBoundingBox {
  ymin: number;
  xmin: number;
  ymax: number;
  xmax: number;
  confidence?: number;
}

export interface VisualElement {
  element_id: string;
  label: string;
  element_type: string;
  bounding_box: VisionBoundingBox;
  confidence: number;
  properties?: Record<string, any>;
}

export interface VisualConnector {
  connector_id: string;
  source_element_id: string;
  target_element_id: string;
  label: string;
  directionality: string;
  protocol?: string;
  confidence: number;
}

export interface SchematicDiagram {
  diagram_id: string;
  filename: string;
  document_id?: string;
  page_number: number;
  width: number;
  height: number;
  elements: VisualElement[];
  connectors: VisualConnector[];
  summary: string;
  metadata?: Record<string, any>;
}

export interface MultimodalGraphNode {
  id: string;
  label: string;
  node_type: string;
  element_type?: string;
  bounding_box?: VisionBoundingBox;
  diagram_id?: string;
  document_id?: string;
  metadata?: Record<string, any>;
}

export interface MultimodalGraphEdge {
  source: string;
  target: string;
  relation: string;
  protocol?: string;
  is_cross_modal: boolean;
  confidence: number;
}

export interface MultimodalGraphResponse {
  root_entity: string;
  nodes: MultimodalGraphNode[];
  edges: MultimodalGraphEdge[];
  cross_modal_links_count: number;
  triples_count: number;
  metadata?: Record<string, any>;
}

export class RetrieverClient {
  public readonly apiKey: string;
  public readonly baseUrl: string;
  public readonly tenantId: string;
  public readonly userId?: string;

  constructor(config: RetrieverClientConfig) {
    if (!config.apiKey) throw new Error("RetrieverClient requires an apiKey.");
    if (!config.baseUrl) throw new Error("RetrieverClient requires a baseUrl.");
    if (!config.tenantId) throw new Error("RetrieverClient requires a tenantId.");

    this.apiKey = config.apiKey;
    this.baseUrl = config.baseUrl.replace(/\/+$/, "");
    this.tenantId = config.tenantId;
    this.userId = config.userId;
  }

  private getHeaders(customHeaders: Record<string, string> = {}): Record<string, string> {
    const headers: Record<string, string> = {
      "X-API-Key": this.apiKey,
      "Authorization": `Bearer ${this.apiKey}`,
      ...customHeaders,
    };
    if (this.userId) {
      headers["X-User-ID"] = this.userId;
    }
    return headers;
  }

  private async request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const url = `${this.baseUrl}${path}`;
    const headers = this.getHeaders(
      (options.headers as Record<string, string>) || { "Content-Type": "application/json" }
    );

    const response = await fetch(url, { ...options, headers });
    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(`Retriever API Error ${response.status}: ${errorText}`);
    }
    return response.json();
  }

  // ── Core Retrieval & Search (Batteries #1, #2, #3) ──────────────────────────

  async search(query: string, options: SearchOptions = {}): Promise<SearchResponse> {
    const payload = {
      query,
      limit: options.limit ?? 10,
      enable_query_rewriting: options.enableQueryRewriting ?? true,
      enable_hybrid: options.enableHybrid ?? true,
      strategy: options.strategy ?? "hybrid",
      hybrid_alpha: options.hybridAlpha ?? 0.7,
      enable_lora_adapter: options.enableLoraAdapter ?? false,
      reranker_engine: options.rerankerEngine ?? (options.enableColbertRerank ? "colbert" : "cohere"),
      filters: options.filters,
      tags: options.tags,
    };

    return this.request<SearchResponse>(`/v1/tenants/${this.tenantId}/search`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  // ── Document Ingestion & Management (Battery #4) ───────────────────────────

  async uploadDocument(
    fileData: any,
    filename: string,
    mimeType: string = "application/octet-stream"
  ): Promise<DocumentResponse> {
    const formData = new FormData();
    if (typeof Blob !== "undefined" && fileData instanceof Blob) {
      formData.append("file", fileData, filename);
    } else {
      formData.append("file", fileData, filename);
    }

    const url = `${this.baseUrl}/v1/tenants/${this.tenantId}/documents`;
    const headers = this.getHeaders();
    const response = await fetch(url, {
      method: "POST",
      headers,
      body: formData,
    });

    if (!response.ok) {
      throw new Error(`Document upload failed with status ${response.status}: ${await response.text()}`);
    }
    return response.json();
  }

  async listDocuments(limit: number = 50): Promise<DocumentResponse[]> {
    return this.request<DocumentResponse[]>(`/v1/tenants/${this.tenantId}/documents?limit=${limit}`);
  }

  async deleteDocument(documentId: string): Promise<{ success: boolean; document_id: string }> {
    return this.request<{ success: boolean; document_id: string }>(
      `/v1/tenants/${this.tenantId}/documents/${documentId}`,
      { method: "DELETE" }
    );
  }

  // ── Autonomous Multi-Turn ReAct Reasoning Loop (Battery #20) ───────────────

  async *streamReActChat(
    sessionId: string,
    message: string,
    options: ChatOptions = {}
  ): AsyncGenerator<ReActEvent, void, unknown> {
    const url = `${this.baseUrl}/v1/tenants/${this.tenantId}/chat/sessions/${sessionId}/messages`;
    const payload = {
      content: message,
      stream: true,
      agentic_mode: true,
      enable_memory_guidance: options.enableMemoryGuidance ?? true,
      filters: options.filters,
      tags: options.tags,
    };

    const headers = this.getHeaders({
      "Content-Type": "application/json",
      "Accept": "text/event-stream",
    });
    if (options.xLlmKey) {
      headers["X-LLM-Key"] = options.xLlmKey;
    }

    const response = await fetch(url, {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
    });

    if (!response.ok || !response.body) {
      throw new Error(`ReAct stream failed with status ${response.status}: ${await response.text()}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";

      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed || !trimmed.startsWith("data:")) continue;

        const dataStr = trimmed.replace(/^data:\s*/, "");
        if (dataStr === "[DONE]") return;

        try {
          const parsed = JSON.parse(dataStr);
          yield parsed as ReActEvent;
        } catch {
          yield { type: "token", content: dataStr };
        }
      }
    }
  }

  // ── Cognitive Agent Memory Consolidation (Battery #21) ─────────────────────

  async queryCognitiveMemory(query: string, limit: number = 5): Promise<CognitiveMemoryNode[]> {
    const params = new URLSearchParams({ query, limit: String(limit) });
    const raw = await this.request<any[]>(
      `/v1/tenants/${encodeURIComponent(this.tenantId)}/memory/nodes?${params.toString()}`
    );
    return (Array.isArray(raw) ? raw : []).map((node) => ({
      memory_id: node.memory_id ?? node.id ?? "",
      tenant_id: node.tenant_id ?? this.tenantId,
      category: node.category ?? (node.memory_type === "semantic" ? "factual" : node.memory_type ?? "episodic"),
      content: node.content ?? node.distilled_insight ?? "",
      retention_score: node.retention_score ?? node.importance_score ?? 0.5,
      stability: node.stability ?? node.stability_score ?? 1.0,
      created_at: String(node.created_at ?? ""),
    }));
  }

  async synthesizeMemoryExperience(
    sessionId: string,
    query: string = "Session experience consolidation"
  ): Promise<{ node_id?: string; status: string; distilled_insight?: string }> {
    return this.request<{ node_id?: string; status: string; distilled_insight?: string }>(
      `/v1/tenants/${encodeURIComponent(this.tenantId)}/memory/consolidate`,
      {
        method: "POST",
        body: JSON.stringify({
          tenant_id: this.tenantId,
          session_id: sessionId,
          query,
        }),
      }
    );
  }

  // ── Universal Model Context Protocol (MCP) Server (Battery #19) ────────────

  async listMcpTools(): Promise<McpToolDefinition[]> {
    const res = await this.request<{ tools: McpToolDefinition[] }>("/v1/mcp/tools");
    return res.tools;
  }

  async callMcpTool(name: string, argumentsPayload: Record<string, any> = {}): Promise<any> {
    return this.request<any>("/v1/mcp/messages", {
      method: "POST",
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: "mcp-call-1",
        method: "tools/call",
        params: { name, arguments: argumentsPayload },
      }),
    });
  }

  // ── Recursive Language Model (RLM) Code Execution (Battery #5) ─────────────

  async executeRlmCode(prompt: string, maxDepth: number = 3): Promise<any> {
    return this.request<any>(
      `/v1/tenants/${encodeURIComponent(this.tenantId)}/rlm/analyze`,
      {
        method: "POST",
        body: JSON.stringify({ tenant_id: this.tenantId, prompt, max_depth: maxDepth }),
      }
    );
  }

  // ── Community Connectors & CDC Pipeline (Battery #23) ──────────────────────

  async listConnectorManifests(): Promise<ConnectorManifest[]> {
    const res = await this.request<{ manifests: ConnectorManifest[]; total: number }>(
      "/v1/admin/connectors/manifests"
    );
    return res.manifests;
  }

  async listConnectors(): Promise<ConnectorConfig[]> {
    return this.request<ConnectorConfig[]>(`/v1/admin/tenants/${this.tenantId}/connectors`);
  }

  async createConnector(payload: CreateConnectorPayload): Promise<ConnectorConfig> {
    return this.request<ConnectorConfig>(`/v1/admin/tenants/${this.tenantId}/connectors`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async triggerConnectorSync(connectorId: string): Promise<ConnectorSyncResponse> {
    return this.request<ConnectorSyncResponse>(
      `/v1/admin/tenants/${this.tenantId}/connectors/${connectorId}/sync`,
      {
        method: "POST",
      }
    );
  }

  // ── Multimodal Vision GraphRAG & Schematic Ingestion (Battery #25) ─────────

  async extractSchematicText(
    content: string,
    filename: string = "architecture.svg",
    documentId?: string
  ): Promise<SchematicDiagram> {
    return this.request<SchematicDiagram>(
      `/v1/tenants/${this.tenantId}/vision/schematic/extract-text`,
      {
        method: "POST",
        body: JSON.stringify({ content, filename, document_id: documentId }),
      }
    );
  }

  async queryMultimodalGraph(
    entityQuery: string,
    maxHops: number = 2
  ): Promise<MultimodalGraphResponse> {
    return this.request<MultimodalGraphResponse>(
      `/v1/tenants/${this.tenantId}/vision/graph/query`,
      {
        method: "POST",
        body: JSON.stringify({
          tenant_id: this.tenantId,
          entity_query: entityQuery,
          max_hops: maxHops,
          include_visual_boxes: true,
        }),
      }
    );
  }

  async getDocumentSchematics(documentId: string): Promise<{ document_id: string; total_triples: number; triples: any[] }> {
    return this.request<{ document_id: string; total_triples: number; triples: any[] }>(
      `/v1/tenants/${this.tenantId}/vision/schematics/${documentId}`
    );
  }

  async getMultimodalVisionStatus(): Promise<{ battery_id: string; status: string; version: string; milestone: string }> {
    return this.request<{ battery_id: string; status: string; version: string; milestone: string }>(
      "/v1/graph/multimodal/status"
    );
  }

  // --- Signed Merkle Vector Attestation & Grounding (M118) ---

  async getAttestationHealth(): Promise<Record<string, any>> {
    return this.request<Record<string, any>>("/v1/attestation/health");
  }

  async computeDocumentMerkleRoot(documentId: string, chunks: Record<string, any>[] = []): Promise<DocumentMerkleRoot> {
    return this.request<DocumentMerkleRoot>(`/v1/tenants/${encodeURIComponent(this.tenantId)}/attestation/merkle-root/${encodeURIComponent(documentId)}`, {
      method: "POST",
      body: JSON.stringify({ chunks }),
    });
  }

  async getChunkInclusionProof(chunkId: string, documentId: string, chunks: Record<string, any>[] = []): Promise<ChunkMerkleProof> {
    return this.request<ChunkMerkleProof>(`/v1/tenants/${encodeURIComponent(this.tenantId)}/attestation/proof/chunk/${encodeURIComponent(chunkId)}`, {
      method: "POST",
      body: JSON.stringify({ document_id: documentId, chunks }),
    });
  }

  async issueGroundingCertificate(payload: IssueCertificatePayload): Promise<GroundingCertificate> {
    return this.request<GroundingCertificate>(`/v1/tenants/${encodeURIComponent(this.tenantId)}/attestation/attest`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async verifyGroundingCertificate(payload: VerifyCertificatePayload): Promise<GroundingVerificationResult> {
    return this.request<GroundingVerificationResult>("/v1/attestation/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async listGroundingCertificates(limit = 50): Promise<GroundingCertificate[]> {
    return this.request<GroundingCertificate[]>(`/v1/tenants/${encodeURIComponent(this.tenantId)}/attestation/certificates?limit=${limit}`);
  }

  // --- Enterprise Identity Federation & RB-VAC (M119, Battery #27) ---

  async getSamlConfig(): Promise<SamlIdpConfig> {
    return this.request<SamlIdpConfig>(`/v1/tenants/${encodeURIComponent(this.tenantId)}/identity/saml/config`);
  }

  async configureSamlIdp(config: Partial<SamlIdpConfig>): Promise<SamlIdpConfig> {
    return this.request<SamlIdpConfig>(`/v1/tenants/${encodeURIComponent(this.tenantId)}/identity/saml/config`, {
      method: "POST",
      body: JSON.stringify(config),
    });
  }

  async getSpMetadataXml(): Promise<string> {
    const res = await fetch(`${this.baseUrl}/v1/tenants/${encodeURIComponent(this.tenantId)}/identity/saml/metadata`, {
      headers: { "X-API-Key": this.apiKey },
    });
    return res.text();
  }

  async validateSamlAcs(samlResponseB64: string): Promise<SamlAssertionPayload> {
    return this.request<SamlAssertionPayload>(`/v1/tenants/${encodeURIComponent(this.tenantId)}/identity/saml/acs`, {
      method: "POST",
      body: JSON.stringify({ saml_response: samlResponseB64 }),
    });
  }

  async generateScimToken(): Promise<{ tenant_id: string; token: string; token_type: string }> {
    return this.request<{ tenant_id: string; token: string; token_type: string }>(
      `/v1/tenants/${encodeURIComponent(this.tenantId)}/identity/scim/token`,
      { method: "POST" }
    );
  }

  async listScimUsers(startIndex = 1, count = 20, filter?: string): Promise<ScimListResponse<ScimUser>> {
    const params = new URLSearchParams({ startIndex: String(startIndex), count: String(count) });
    if (filter) params.set("filter", filter);
    return this.request<ScimListResponse<ScimUser>>(`/v1/scim/v2/tenants/${encodeURIComponent(this.tenantId)}/Users?${params.toString()}`);
  }

  async createScimUser(user: Record<string, any>): Promise<ScimUser> {
    return this.request<ScimUser>(`/v1/scim/v2/tenants/${encodeURIComponent(this.tenantId)}/Users`, {
      method: "POST",
      body: JSON.stringify(user),
    });
  }

  async patchScimUser(userId: string, operations: any[]): Promise<ScimUser> {
    return this.request<ScimUser>(`/v1/scim/v2/tenants/${encodeURIComponent(this.tenantId)}/Users/${encodeURIComponent(userId)}`, {
      method: "PATCH",
      body: JSON.stringify({ Operations: operations }),
    });
  }

  async deleteScimUser(userId: string): Promise<void> {
    await this.request(`/v1/scim/v2/tenants/${encodeURIComponent(this.tenantId)}/Users/${encodeURIComponent(userId)}`, {
      method: "DELETE",
    });
  }

  async listScimGroups(startIndex = 1, count = 20): Promise<ScimListResponse<ScimGroup>> {
    return this.request<ScimListResponse<ScimGroup>>(
      `/v1/scim/v2/tenants/${encodeURIComponent(this.tenantId)}/Groups?startIndex=${startIndex}&count=${count}`
    );
  }

  async createScimGroup(group: Record<string, any>): Promise<ScimGroup> {
    return this.request<ScimGroup>(`/v1/scim/v2/tenants/${encodeURIComponent(this.tenantId)}/Groups`, {
      method: "POST",
      body: JSON.stringify(group),
    });
  }

  async simulateRbVac(
    userId: string,
    email: string,
    securityGroups: string[],
    candidates: RbVacCandidateChunk[] = []
  ): Promise<RbVacSimulationResult> {
    return this.request<RbVacSimulationResult>(`/v1/tenants/${encodeURIComponent(this.tenantId)}/identity/rbvac/simulate`, {
      method: "POST",
      body: JSON.stringify({ user_id: userId, email, security_groups: securityGroups, candidates }),
    });
  }
}

// --- Zero-Knowledge Proof (ZKP) Vector Attestation Types (M118) ---

export interface MerkleProofStep {
  sibling_hash: string;
  direction: "left" | "right";
}

export interface ChunkMerkleProof {
  chunk_id: string;
  chunk_index: number;
  leaf_hash: string;
  merkle_path: MerkleProofStep[];
  document_root: string;
}

export interface ChunkCommitment {
  chunk_id: string;
  chunk_index: number;
  leaf_hash: string;
  merkle_proof: MerkleProofStep[];
  similarity_score?: number;
}

export interface DocumentMerkleRoot {
  document_id: string;
  tenant_id: string;
  root_hash: string;
  chunk_count: number;
  tree_depth: number;
  computed_at: number;
}

export interface GroundingCertificate {
  certificate_id: string;
  tenant_id: string;
  document_id: string;
  document_merkle_root: string;
  query_hash: string;
  response_hash: string;
  similarity_bound: number;
  chunk_commitments: ChunkCommitment[];
  issued_at: number;
  expires_at?: number | null;
  authority_public_key: string;
  attestation_signature: string;
}

export interface GroundingVerificationResult {
  status:
    | "verified"
    | "root_mismatch"
    | "proof_invalid"
    | "query_mismatch"
    | "response_mismatch"
    | "signature_invalid"
    | "certificate_expired";
  is_valid: boolean;
  details: string;
  verified_at: number;
  checked_leaf_count: number;
  merkle_root_matched: boolean;
  signature_valid: boolean;
  query_match: boolean;
  response_match: boolean;
  execution_time_ms: number;
}

export interface IssueCertificatePayload {
  document_id: string;
  query: string;
  response: string;
  cited_chunks: Record<string, any>[];
  all_document_chunks: Record<string, any>[];
  similarity_bound?: number;
  ttl_seconds?: number;
}

export interface VerifyCertificatePayload {
  certificate: GroundingCertificate;
  query?: string;
  response?: string;
  expected_document_root?: string;
}

export interface SamlIdpConfig {
  tenant_id: string;
  idp_entity_id: string;
  sso_url: string;
  idp_x509_cert: string;
  sp_entity_id?: string;
  acs_url?: string;
  attribute_mapping?: Record<string, string>;
  default_groups?: string[];
  enabled?: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface SamlAssertionPayload {
  tenant_id: string;
  name_id: string;
  session_index: string;
  attributes: Record<string, any>;
  security_groups: string[];
  issuer: string;
  issue_instant: string;
  valid_until: string;
  is_verified: boolean;
}

export interface ScimMeta {
  resourceType: string;
  created: string;
  lastModified: string;
  location?: string;
  version?: string;
}

export interface ScimEmail {
  value: string;
  primary?: boolean;
  type?: string;
}

export interface ScimUser {
  schemas?: string[];
  id: string;
  externalId?: string | null;
  userName: string;
  displayName?: string | null;
  active: boolean;
  emails?: ScimEmail[];
  groups?: Array<Record<string, string>>;
  meta?: ScimMeta;
}

export interface ScimGroupMember {
  value: string;
  display?: string | null;
  ref?: string | null;
}

export interface ScimGroup {
  schemas?: string[];
  id: string;
  displayName: string;
  members: ScimGroupMember[];
  meta?: ScimMeta;
}

export interface ScimListResponse<T> {
  schemas: string[];
  totalResults: number;
  startIndex: number;
  itemsPerPage: number;
  Resources: T[];
}

export interface RbVacCandidateChunk {
  chunk_id: string;
  document_id: string;
  content: string;
  score: number;
  acl_groups: string[];
  classification: string;
}

export interface RbVacPrunedTelemetry {
  chunk_id: string;
  document_id: string;
  required_acl_groups: string[];
  user_groups: string[];
  similarity_score: number;
  reason: string;
}

export interface RbVacSimulationResult {
  tenant_id: string;
  user_id: string;
  user_groups: string[];
  total_candidates: number;
  allowed_candidates: RbVacCandidateChunk[];
  pruned_telemetry: RbVacPrunedTelemetry[];
  execution_time_ms: number;
}

// --- Continuous DPO / ORPO Preference Fine-Tuning Types (M120) ---

export type TuningObjective = "dpo" | "orpo" | "kto";
export type TuningJobStatus = "collecting" | "queued" | "training" | "evaluating" | "completed" | "failed" | "rolled_back";

export interface PreferencePair {
  pair_id: string;
  tenant_id: string;
  prompt: string;
  winning_response: string;
  losing_response: string;
  source_message_id?: string | null;
  feedback_rating: number;
  tags: string[];
  is_verified: boolean;
  created_at: string;
}

export interface PreferenceListResponse {
  items: PreferencePair[];
  total: number;
  limit: number;
  offset: number;
}

export interface TuningHyperparameters {
  learning_rate: number;
  beta: number;
  lambda_orpo: number;
  lora_r: number;
  lora_alpha: number;
  batch_size: number;
  epochs: number;
  auto_trigger_threshold: number;
  eval_split_ratio: number;
}

export interface TuningLossStep {
  step: number;
  epoch: number;
  train_loss: number;
  reward_margin: number;
  accuracy: number;
  odds_ratio: number;
}

export interface EvaluationGateResult {
  passed: boolean;
  validation_accuracy: number;
  avg_reward_margin: number;
  validation_loss: number;
  total_eval_pairs: number;
  recommendation: string;
}

export interface ContinuousTuningConfig {
  tenant_id: string;
  objective: TuningObjective;
  base_model: string;
  active_adapter_id?: string | null;
  auto_train_enabled: boolean;
  hyperparameters: TuningHyperparameters;
  total_pairs_harvested: number;
  active_pairs_in_buffer: number;
}

export interface TuningJob {
  job_id: string;
  tenant_id: string;
  objective: TuningObjective;
  status: TuningJobStatus;
  base_model: string;
  output_adapter_id: string;
  dataset_size: number;
  hyperparameters: TuningHyperparameters;
  loss_history: TuningLossStep[];
  evaluation?: EvaluationGateResult | null;
  created_at: string;
  completed_at?: string | null;
  error_message?: string | null;
}

export interface TuningMathSimulationResult {
  prompt: string;
  beta: number;
  lambda_orpo: number;
  pi_theta_win_prob: number;
  pi_ref_win_prob: number;
  pi_theta_lose_prob: number;
  pi_ref_lose_prob: number;
  dpo_reward_w: number;
  dpo_reward_l: number;
  dpo_reward_margin: number;
  dpo_loss: number;
  orpo_odds_w: number;
  orpo_odds_l: number;
  orpo_odds_ratio: number;
  orpo_loss: number;
}



