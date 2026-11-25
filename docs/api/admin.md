---
id: Retriever_API_v1_admin
title: "API Specification: Master Admin Gateway & Control Plane (/v1/admin)"
tier: 4_api_gateway
platform: retriever
tags:
  - api/admin
  - control-plane
  - security/rbac
  - platform/retriever
blast_radius: CRITICAL
security_auth: BEARER_JWT
invariants:
  - "Admin routes MUST strictly require role='admin' or role='owner' in JWT claims."
  - "Audit log entries MUST be generated for every mutation across tenant configs, prompts, and keys."
---

# API Specification: Master Admin Gateway & Control Plane (`/v1/admin`)

#api #admin #controlplane #tenancy #evaluation #prompts #retriever

> **Authoritative specification for the 12-domain master admin gateway covering tenants, users, API keys, prompt templates, A/B experiments, semantic cache management, GraphRAG inspection, and online evaluation testbeds.**

---

## 1. Admin Control Plane Matrix

The `/v1/admin` gateway serves as the centralized orchestration backend for multi-tenant administration:

```mermaid
graph TD
    Admin[Platform Admin / Operator] -->|Bearer Admin JWT| Gateway[/v1/admin Gateway]
    
    Gateway --> T[Tenants & Workspaces]
    Gateway --> K[API Key Lifecycle]
    Gateway --> P[Prompt Templates & A/B Experiments]
    Gateway --> C[Connectors & Sync Pipelines]
    Gateway --> S[Semantic Cache Purge & Metrics]
    Gateway --> G[GraphRAG Entity Inspector]
    Gateway --> E[Evaluation & Faithfulness Benchmarks]
    Gateway --> M[Self-Memory & Epistemic Stores]
```

---

## 2. Admin API Endpoints

### 2.1 List All Tenants & Workspace Health

- **HTTP Method:** `GET`
- **Path:** `/v1/admin/tenants`
- **Query Parameters:** `status` (`active`, `suspended`, `trial`), `limit`, `offset`
- **Response Schema (`200 OK`):**
```json
{
  "totalTenants": 14,
  "tenants": [
    {
      "tenantId": "c9a28c30-e34d-4871-bc01-e9451d6c8b09",
      "name": "Enterprise Workspace",
      "slug": "demo_tenant",
      "plan": "enterprise",
      "documentCount": 142,
      "totalTokens": 892000,
      "status": "active",
      "createdAt": "2026-08-01T00:00:00Z"
    }
  ]
}
```

---

### 2.2 Purge Semantic Similarity Cache

Purges exact and cosine-similarity semantic caches for a tenant or globally.

- **HTTP Method:** `POST`
- **Path:** `/v1/tenants/{tenantId}/cache/purge`
- **Request Body:**
```json
{
  "reason": "Knowledge base updated with new Q3 guidelines",
  "scope": "all"
}
```
- **Response Schema (`200 OK`):**
```json
{
  "status": "success",
  "purgedKeys": 412,
  "timestamp": "2026-08-25T05:37:00Z"
}
```

---

### 2.3 Inspect GraphRAG Entities & Triples

- **HTTP Method:** `GET`
- **Paths:**
  - `GET /v1/admin/tenants/{tenantId}/graph` — Graph summary
  - `POST /v1/admin/tenants/{tenantId}/graph/query` — `GraphQueryRequest` (`entity`, `query`, `max_hops`)
  - `DELETE /v1/admin/tenants/{tenantId}/graph/triples/{tripleId}` — Delete triple by ID
- **Query Parameters:** `entity_type` (e.g. `PERSON`, `ORGANIZATION`, `TECH_STACK`), `limit`
- **Response Schema (`200 OK`):**
```json
{
  "tenantId": "c9a28c30-e34d-4871-bc01-e9451d6c8b09",
  "entityCount": 84,
  "entities": [
    {
      "entityId": "ent_01",
      "name": "Next.js 16",
      "type": "FRAMEWORK",
      "degree": 12,
      "linkedTriples": 18
    },
    {
      "entityId": "ent_02",
      "name": "Supabase pgvector",
      "type": "DATABASE",
      "degree": 8,
      "linkedTriples": 11
    }
  ]
}
```

---

### 2.4 Prompt Template Administration & Enterprise Governance Lock

Cluster administrators can create, update, and toggle the `isLocked` flag on prompt templates across any tenant or global scope.

- **HTTP Method:** `GET` / `POST` / `PUT`
- **Paths:**
  - `GET /v1/admin/tenants/{tenantId}/prompts`: List all prompt templates for the tenant with `isLocked` status.
  - `POST /v1/admin/tenants/{tenantId}/prompts`: Create template with `{ name, content, isLocked? }`.
  - `PUT /v1/admin/tenants/{tenantId}/prompts/{name}`: Update template or toggle lock state with `{ content, isLocked? }`.
- **Authentication:** `Bearer <ADMIN_JWT>` or `X-Admin-Master-Key: <KEY>`
- **Response Schema (`200 OK` for GET):**
```json
{
  "prompts": [
    {
      "name": "default",
      "tenantId": "c9a28c30-e34d-4871-bc01-e9451d6c8b09",
      "content": "You are a helpful, accurate AI assistant...",
      "isSystemPrompt": true,
      "isLocked": true,
      "createdAt": "2026-08-25T05:37:00Z"
    }
  ]
}
```

---

## 3. Error Responses & Status Codes

| Status Code | Code | Reason / Description |
|:---|:---|:---|
| `401 Unauthorized` | `INVALID_AUTH` | Missing Bearer token or invalid admin credentials. |
| `403 Forbidden` | `ADMIN_ROLE_REQUIRED` | Authenticated user is not an administrator. |
| `404 Not Found` | `TENANT_NOT_FOUND` | Specified tenant ID does not exist. |

---

### 2.5 Complete Admin Control Plane Endpoint Reference

All routes below live in `apps/api/src/routers/admin.py` (except where delegated to specialized routers) and enforce `X-Admin-Master-Key` unless noted otherwise:

#### Platform, Auth, Telemetry, Regions & Backups
| Method | Path | Params / Request Body | Status |
|:---|:---|:---|:---|
| `GET` | `/v1/admin/verify-key` | Verify `X-Admin-Master-Key` | `200`, `422` |
| `GET` | `/v1/admin/platform/stats` | Global tenant, document, and query counts | `200`, `422` |
| `GET` | `/v1/admin/platform/batteries` | Active Platform Batteries matrix (`1–33`) | `200`, `422` |
| `POST` | `/v1/admin/platform/reset` | Query: `include_system_tenant` | `200`, `422` |
| `GET` | `/v1/admin/platform/regions` | Multi-region replica health & config | `200`, `422` |
| `GET` | `/v1/admin/platform/regions/preview` | Query: `country` | `200`, `422` |
| `POST` | `/v1/admin/platform/regions/probe` | Measure region latencies | `200`, `422` |
| `GET` | `/v1/admin/platform/backups` | List available platform snapshots | `200`, `422` |
| `POST` | `/v1/admin/platform/backups/trigger` | Optional `BackupTriggerRequest` | `200`, `422` |
| `POST` | `/v1/admin/platform/backups/restore` | `RestoreRequest` (`snapshot_id`, `dry_run`, etc.) | `200`, `422` |
| `GET` | `/v1/admin/audit-logs` | Query: `tenantId`, `action`, `limit`, `offset` | `200`, `422` |
| `GET` | `/v1/admin/telemetry/anomalies` | Query: `tenant_id`, `risk_level`, `status`, `limit`, `offset` | `200`, `422` |
| `POST` | `/v1/admin/telemetry/anomalies/scan` | Optional JSON object | `200`, `422` |
| `POST` | `/v1/admin/telemetry/anomalies/{anomaly_id}/resolve` | Optional JSON object | `200`, `422` |
| `GET` | `/v1/admin/telemetry/trace-context` | Active OpenTelemetry trace context | `200`, `422` |
| `POST` | `/v1/admin/api-keys/{key_id}/quarantine` | Body object (Isolation Forest / manual quarantine) | `200`, `422` |
| `POST` | `/v1/admin/api-keys/{key_id}/unquarantine` | Restore quarantined API key | `200`, `422` |
| `GET` | `/v1/admin/storage/internal/{path}` | Header: `x-internal-key` | `200`, `422` |
| `POST` | `/v1/admin/eval/nli` | `NliEvaluateRequest` (`claims`, `contexts`) | `200`, `422` |
| `POST` | `/v1/admin/eval/slm-judge` | `SlmJudgeRequest` (`query`, `answer`, `contexts`) | `200`, `422` |
| `GET` | `/v1/admin/compliance/verify/{certificateId}` | Public verification of compliance certificate | `200`, `422` |

#### Tenant Lifecycle, Keys, Config, Users & Compliance
| Method | Path | Params / Request Body | Status |
|:---|:---|:---|:---|
| `GET` | `/v1/admin/tenants/{tenantId}` | Fetch tenant metadata | `200`, `422` |
| `PATCH` | `/v1/admin/tenants/{tenantId}` | `TenantUpdateRequest` (`tier`, `is_active`) | `200`, `422` |
| `DELETE` | `/v1/admin/tenants/{tenantId}` | Deactivate tenant | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/config` | Read tenant Configuration-as-Data | `200`, `422` |
| `PUT` | `/v1/admin/tenants/{tenantId}/config` | `TenantConfiguration` | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/config/apply-preset` | `ApplyPresetRequest` (`preset`) | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/api-keys` | List tenant API keys | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/api-keys` | `CreateApiKeyRequest` | `201`, `422` |
| `DELETE` | `/v1/admin/tenants/{tenantId}/api-keys/{keyId}` | Revoke tenant API key | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/users` | List tenant end users | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/users` | `CreateUserRequest` (`external_id`, `display_name`) | `201`, `422` |
| `DELETE` | `/v1/admin/tenants/{tenantId}/users/{userId}` | Delete tenant user | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/chat/sessions` | Query: `limit`, `offset` | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/chat/sessions/{sessionId}/messages` | List messages in session | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/alerts/history` | Alert dispatch log | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/alerts/test` | `TestAlertRequest` (`channel`, `webhook_url`) | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/telemetry/live` | Live tenant telemetry snapshot | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/compliance/anonymize` | `AnonymizeRequest` | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/compliance/certificates` | List GDPR/DPDP purge certificates | `200`, `422` |
| `DELETE` | `/v1/admin/tenants/{tenantId}/compliance/documents/{documentId}` | Hard purge document + audit proof | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/compliance/forget` | GDPR right-to-be-forgotten purge | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/compliance/run-retention-purge` | Query: `retention_days` | `200`, `422` |

#### Documents, GraphRAG, LoRA, Prompts, Evaluation & Experiments
| Method | Path | Params / Request Body | Status |
|:---|:---|:---|:---|
| `GET` | `/v1/admin/tenants/{tenantId}/documents` | List tenant documents | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/documents` | `multipart/form-data` async upload | `202`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/documents/upload` | `multipart/form-data` sync ingest | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/documents/ingest` | `multipart/form-data` sync ingest alias | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/documents/chunk-preview` | `ChunkPreviewRequest` | `200`, `422` |
| `DELETE` | `/v1/admin/tenants/{tenantId}/documents/{documentId}` | Soft-delete document & vectors | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/documents/{documentId}/download` | Presigned URL metadata | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/documents/{documentId}/file` | Stream document bytes | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/documents/{documentId}/process` | Query: `targetEngine` | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/reindex` | Trigger tenant vector/graph reindex | `202`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/graph/capabilities` | Active GraphRAG engine & Cypher capabilities | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/graph/communities` | List HDBSCAN/Leiden communities | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/graph/communities/detect` | `CommunityDetectRequest` | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/graph/engine` | `GraphEngineSwitchRequest` (`engine`) | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/lora/adapters` | List admin LoRA adapters | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/lora/train` | `LoraTrainRequest` | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/lora/adapters/{adapterId}/activate` | Activate admin LoRA adapter | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/prompts/{name}` | Fetch prompt template by name | `200`, `422` |
| `DELETE` | `/v1/admin/tenants/{tenantId}/prompts/{name}` | Delete prompt template | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/prompts/preview` | `PreviewPromptRequest` (`name`, `query`, `context`) | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/datasets/synthesize` | `SynthesizeDatasetRequest` | `201`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/eval-datasets` | List evaluation datasets | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/eval-datasets` | `CreateEvalDatasetRequest` | `201`, `422` |
| `DELETE` | `/v1/admin/tenants/{tenantId}/eval-datasets/{datasetId}` | Delete evaluation dataset | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/eval-datasets/{datasetId}/import` | `BulkImportQuestionsRequest` | `201`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/eval-datasets/{datasetId}/questions` | List dataset questions | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/eval-datasets/{datasetId}/questions` | `AddEvalQuestionRequest` | `201`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/eval-datasets/{datasetId}/run` | Trigger evaluation run | `202`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/eval-runs` | List evaluation runs | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/eval-runs/{runId}` | Get evaluation run status | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/eval-runs/{runId}/results` | Get per-question run results | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/eval/regression-gate` | `RegressionGateRequest` | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/eval/self-tune` | `TriggerSelfTuneRequest` (`apply_changes`) | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/evaluation/grounding-diff` | `AdminGroundingDiffRequest` | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/evaluation/online/logs` | Query: `limit`, `offset` | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/evaluation/online/logs/{evalId}` | Single online evaluation log | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/evaluation/online/summary` | Online faithfulness/relevancy summary | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/feedback/analytics` | Thumbs up/down analytics summary | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/experiments` | List A/B experiments | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/experiments` | `CreateExperimentRequest` | `201`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/experiments/{experimentId}` | Inspect A/B experiment | `200`, `422` |
| `PUT` | `/v1/admin/tenants/{tenantId}/experiments/{experimentId}` | `UpdateExperimentRequest` | `200`, `422` |
| `DELETE` | `/v1/admin/tenants/{tenantId}/experiments/{experimentId}` | Delete A/B experiment | `200`, `422` |
| `GET` | `/v1/admin/tenants/{tenantId}/experiments/{experimentId}/metrics` | Variant conversion/rating metrics | `200`, `422` |
| `POST` | `/v1/admin/tenants/{tenantId}/experiments/{experimentId}/status` | `UpdateExperimentStatusRequest` | `200`, `422` |

---

## 🔗 Related Architecture & Cross-References
- [Tenant Provisioning Specification](tenant.md)
- [GraphRAG Cognitive Deep-Dive](../cognitive/graphrag.md)
- [Evaluation & Hallucinations](../cognitive/evaluation_and_hallucinations.md)
