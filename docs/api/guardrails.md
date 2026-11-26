---
id: Retriever_API_v1_guardrails
title: "API Specification: NeMo Conversational Guardrails & Safety (/v1/guardrails)"
tier: 4_api_gateway
platform: retriever
tags:
  - api/guardrails
  - safety/nemo
  - moderation/colang
  - platform/retriever
blast_radius: CRITICAL
security_auth: ADMIN_OR_BEARER
---

# API Specification: NeMo Conversational Guardrails & Safety (Battery #14)

> **Authoritative REST API specification for programmable NeMo Colang conversational guardrails, multi-turn topical moderation, PII redaction, competitor shield policies, and safety telemetry (`apps/api/src/routers/guardrails.py`).**

---

## 1. Safety & Guardrail Architecture

```mermaid
graph LR
    User["User Query"] -->|validate-input| InputRails["Input Rails<br/>(Jailbreak / Prompt Injection / Topic Check)"]
    InputRails -->|Blocked| Fallback["Deterministic Safe Fallback"]
    InputRails -->|Allowed| Rag["Hybrid Retrieval + Grounded LLM"]
    Rag -->|validate-output| OutputRails["Output Rails<br/>(PII Redaction / Competitor Shield / Grounding)"]
    OutputRails --> SafeResp["Audited Response"]
```

---

## 2. API Endpoints Overview

| Method | Path | Auth | Description | Status |
|:---|:---|:---|:---|:---|
| `GET` | `/v1/guardrails/overview` | `X-Admin-Master-Key` | Platform-wide guardrail engine summary | `200`, `422` |
| `GET` | `/v1/guardrails/templates` | Public | Built-in Colang guardrail policy templates | `200` |
| `GET` | `/v1/tenants/{tenantId}/guardrails/config` | Tenant Auth | Fetch tenant Colang & safety settings | `200`, `422` |
| `PUT` | `/v1/tenants/{tenantId}/guardrails/config` | `X-Admin-Master-Key` | Update tenant guardrail configuration | `200`, `422` |
| `GET` | `/v1/tenants/{tenantId}/guardrails/telemetry` | Tenant Auth | Blocked turn metrics and violation breakdown | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/guardrails/test-flow` | Tenant Auth | Dry-run query against active or custom Colang | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/guardrails/validate-input` | Tenant Auth | Evaluate query input rails before inference | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/guardrails/validate-output` | Tenant Auth | Evaluate generated output against context & policies | `200`, `422` |

---

## 3. Detailed Endpoint Contracts

### 3.1 Global Overview & Templates

- `GET /v1/guardrails/overview` — Requires `X-Admin-Master-Key`.
- `GET /v1/guardrails/templates` — Returns starter Colang templates.

### 3.2 Update Tenant Guardrails Configuration

- **HTTP Method:** `PUT`
- **Path:** `/v1/tenants/{tenantId}/guardrails/config`
- **Request Body (`UpdateGuardrailsConfigPayload`):**
  - `mode`, `colang_script`, `rules`, `pii_redaction_enabled`, `competitor_shield_enabled`, `competitor_names`, `brand_tone`, `grounding_threshold`, `fallback_response`.

### 3.3 Validate Input (`POST /v1/tenants/{tenantId}/guardrails/validate-input`)

- **Request Body (`ValidateInputPayload`):** `query` (`string`, required), `conversation_history` (`array`, optional).

### 3.4 Validate Output (`POST /v1/tenants/{tenantId}/guardrails/validate-output`)

- **Request Body (`ValidateOutputPayload`):** `query` (`string`, required), `generated_response` (`string`, required), `retrieved_contexts` (`string[]`, optional).

### 3.5 Dry-Run Colang Flow (`POST /v1/tenants/{tenantId}/guardrails/test-flow`)

- **Request Body (`TestFlowPayload`):** `query` (`string`, required), `custom_colang` (`string`, optional).

### 3.6 Inspect Configuration & Telemetry

- `GET /v1/tenants/{tenantId}/guardrails/config`
- `GET /v1/tenants/{tenantId}/guardrails/telemetry`

---

## Related Architecture & Cross-References

- [ADR-016: NeMo Conversational Guardrails](../decisions/016-nemo-conversational-guardrails.md)
- [Security & Context Compression API](security_compression.md)
