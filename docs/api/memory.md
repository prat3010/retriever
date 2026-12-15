---
id: Retriever_API_v1_memory
title: "API Specification: Cognitive Agent Memory (/v1/tenants/{tenantId}/memory)"
tier: 4_api_gateway
platform: retriever
tags:
  - api/memory
  - cognitive/ebbinghaus
  - persistence/pgvector-rls
  - platform/retriever
blast_radius: MEDIUM
security_auth: ADMIN_MASTER_KEY
---

# API Specification: Cognitive Agent Memory Consolidation (Battery #21)

> **Authoritative REST API specification for PostgreSQL RLS-persisted episodic/semantic memory consolidation, Ebbinghaus decay pruning, and experience-guided retrieval (`apps/api/src/routers/memory.py`).**

---

## 1. Endpoints Overview

| Method | Path | Description | Status |
|:---|:---|:---|:---|
| `GET` | `/v1/tenants/{tenantId}/memory/stats` | Tenant memory tier counts & decay telemetry | `200`, `422` |
| `GET` | `/v1/tenants/{tenantId}/memory/nodes` | List/search memory nodes (`?type=&query=&limit=`) | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/memory/guidance` | Retrieve past experience guidance (`GuidanceQueryRequest`) | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/memory/consolidate` | Consolidate execution trace into memory (`ConsolidationRequest`) | `201`, `422` |
| `POST` | `/v1/tenants/{tenantId}/memory/prune` | Prune decayed memories below retention (`PruneRequest`) | `200`, `422` |
| `DELETE` | `/v1/tenants/{tenantId}/memory/nodes/{nodeId}` | Delete specific memory node | `200`, `422` |

---

## 2. Detailed Schemas

All routes require `X-Admin-Master-Key`.

- `GuidanceQueryRequest`: `query` (required), `limit`, `min_similarity`.
- `ConsolidationRequest`: `tenant_id` (required), `session_id`, `query` (required), `turns`, `final_answer`, `success`.
- `PruneRequest`: `min_retention` (`float`, optional).

---

## Related Architecture & Cross-References

- [Cognitive Agent Memory Feature Guide](../features/cognitive-agent-memory.md)
- [ADR-0027: Cognitive Agent Memory Consolidation](../decisions/0027-cognitive-agent-memory-consolidation.md)
