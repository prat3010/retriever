---
id: Retriever_API_v1_tenant
title: "API Specification: Tenant Workspaces & Configuration-as-Data (/v1/tenants)"
tier: 4_api_gateway
platform: retriever
tags:
  - api/tenant
  - multi-tenancy
  - configuration-as-data
  - platform/retriever
blast_radius: HIGH
security_auth: BEARER_JWT
invariants:
  - "Tenant slugs MUST be lowercase alphanumeric with hyphens/underscores."
  - "LLM API keys provided in tenant config MUST be verified via live probe before persistence."
---

# API Specification: Tenant Workspaces & Configuration-as-Data (`/v1/tenants`)

#api #tenant #cad #config #multitenancy #retriever

> **Authoritative specification for tenant workspace lifecycle, Configuration-as-Data (CAD) schemas, dynamic LLM provider binding, and live API key validation probes.**

---

## 1. Overview & CAD Schema

Retriever implements a Configuration-as-Data (CAD) architecture where every tenant workspace maintains an isolated configuration profile specifying default LLM providers, temperature, chunking strategies, and retrieval thresholds.

```mermaid
classDiagram
    class TenantWorkspace {
        +UUID tenant_id
        +string name
        +string slug
        +string plan
        +TenantConfig config
        +datetime created_at
    }
    class TenantConfig {
        +string default_model
        +float default_temperature
        +int max_context_tokens
        +bool enable_semantic_cache
        +bool enable_guardrails
        +LLMCredentials credentials
    }
    class LLMCredentials {
        +string openai_api_key
        +string gemini_api_key
        +string anthropic_api_key
    }
    TenantWorkspace *-- TenantConfig
    TenantConfig *-- LLMCredentials
```

---

## 2. API Endpoints

### 2.1 Provision Tenant Workspace

- **HTTP Method:** `POST`
- **Path:** `/v1/tenants`
- **Authentication:** `Bearer <TOKEN>`
- **Request Body:**
```json
{
  "name": "Enterprise Client Workspace",
  "slug": "enterprise_client",
  "plan": "pro",
  "config": {
    "defaultModel": "gpt-4o",
    "defaultTemperature": 0.3,
    "maxContextTokens": 4096,
    "enableSemanticCache": true,
    "enableGuardrails": true
  }
}
```

#### Response Schema (`201 Created`)
```json
{
  "tenantId": "c9a28c30-e34d-4871-bc01-e9451d6c8b09",
  "name": "Enterprise Client Workspace",
  "slug": "enterprise_client",
  "plan": "pro",
  "status": "active",
  "createdAt": "2026-08-25T05:38:00Z"
}
```

---

### 2.2 Validate External LLM API Key Probe

Tests a user-provided LLM API key against the provider's upstream health API before saving.

- **HTTP Method:** `POST`
- **Path:** `/v1/config/validate-key`
- **Request Body:**
```json
{
  "provider": "openai",
  "apiKey": "sk-proj-abc123xyz..."
}
```
- **Response Schema (`200 OK`):**
```json
{
  "status": "valid",
  "provider": "openai",
  "availableModels": ["gpt-4o", "gpt-4o-mini", "text-embedding-3-small"],
  "latencyMs": 182
}
```

---

### 2.3 Fetch Default Master System Prompt

Retrieves the active master system prompt template for the tenant workspace.

- **HTTP Method:** `GET`
- **Path:** `/v1/tenants/{tenantId}/prompts/default`
- **Authentication:** Tenant Bearer API Key (`ret_live_...`) or Admin Master Key
- **Response Schema (`200 OK`):**
```json
{
  "name": "default",
  "content": "You are a helpful, accurate AI assistant. Answer user questions strictly based on the provided context.",
  "isSystemPrompt": true,
  "isLocked": false
}
```

---

### 2.4 Update Default Master System Prompt & Enterprise Governance Lock

Updates the master system prompt for the tenant workspace. If the prompt has been locked by a cluster administrator via the Admin Studio (`isLocked: true`), any tenant-level update attempt is strictly rejected.

- **HTTP Method:** `PUT`
- **Path:** `/v1/tenants/{tenantId}/prompts/default`
- **Authentication:** Tenant Bearer API Key (`ret_live_...`) or Admin Master Key
- **Request Body:**
```json
{
  "content": "You are an executive enterprise solutions advisor. Your role is to understand the prospect's pain points and guide them toward a discovery demo."
}
```
- **Response Schema (`200 OK`):**
```json
{
  "name": "default",
  "content": "You are an executive enterprise solutions advisor. Your role is to understand the prospect's pain points and guide them toward a discovery demo.",
  "isSystemPrompt": true,
  "isLocked": false
}
```
- **Error Response (`403 Forbidden`):**
```json
{
  "detail": "Master system prompt is locked by cluster administrator policy."
}
```

---

### 2.5 Global & Tenant Configuration Endpoints

| Method | Path | Auth | Request Body / Notes | Status |
|:---|:---|:---|:---|:---|
| `GET` | `/v1/config/global` | `X-Admin-Master-Key` | Retrieve platform global default configuration | `200`, `422` |
| `PUT` | `/v1/config/global` | `X-Admin-Master-Key` | `TenantConfiguration` | `200`, `422` |
| `GET` | `/v1/tenants/{tenantId}/config` | Tenant Auth | Fetch tenant workspace configuration | `200`, `422` |
| `PUT` | `/v1/tenants/{tenantId}/config` | Tenant Auth | `TenantConfiguration` | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/api-keys` | Tenant Auth | `CreateApiKeyRequest` (`name`, `role`, `expires_in_days`) | `201`, `422` |
| `GET` | `/v1/tenants/{tenantId}/batteries` | Tenant Auth | Active Platform Batteries for tenant | `200`, `422` |

### 2.6 Semantic Cache, Analytics, Knowledge Graph & Scoping Endpoints

| Method | Path | Auth | Request Body / Params | Status |
|:---|:---|:---|:---|:---|
| `GET` | `/v1/tenants/{tenantId}/cache/stats` | `X-Admin-Master-Key` | Semantic cache hit/miss stats | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/cache/purge` | `X-Admin-Master-Key` | Flush tenant semantic cache | `200`, `422` |
| `GET` | `/v1/tenants/{tenantId}/clusters/knowledge-gaps` | Tenant Auth | Detect corpus coverage gaps | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/clusters/topics` | Tenant Auth | Optional `TopicClusteringRequest` | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/embeddings/project` | `X-Admin-Master-Key` | Optional `EmbeddingProjectionRequest` | `200`, `422` |
| `GET` | `/v1/tenants/{tenantId}/evaluations/summary` | `X-Admin-Master-Key` | Online evaluation aggregate metrics | `200`, `422` |
| `GET` | `/v1/tenants/{tenantId}/graph` | `X-Admin-Master-Key` | Tenant Knowledge Graph summary | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/graph/query` | `X-Admin-Master-Key` | `GraphQueryRequest` (`entity`, `query`, `max_hops`) | `200`, `422` |
| `DELETE` | `/v1/tenants/{tenantId}/graph/triples/{tripleId}` | `X-Admin-Master-Key` | Remove single graph triple | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/intent/classify` | `X-Admin-Master-Key` | `ClassifyIntentRequest` (`prompt`, `model`) | `200`, `422` |
| `GET` | `/v1/tenants/{tenantId}/telemetry/anomalies` | Tenant Auth | `?risk_level=&status=&limit=&offset=` | `200`, `422` |

---

## 🔗 Related Architecture & Cross-References
- [Auth & Identity Specification](auth.md)
- [Master Admin Gateway & Control Plane](admin.md)
- [Tenant Master Prompt Governance Feature](../features/tenant-master-prompt-governance.md)
- [Database Schemas & RLS](../infrastructure/database_and_schemas.md)
- [TypeScript Client SDK](../integrations/typescript_sdk.md)
