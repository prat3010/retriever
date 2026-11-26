---
id: Retriever_API_v1_vision
title: "API Specification: Multimodal Vision GraphRAG (/v1/tenants/{tenantId}/vision)"
tier: 4_api_gateway
platform: retriever
tags:
  - api/vision
  - multimodal/schematics
  - graph/spatial
  - platform/retriever
blast_radius: MEDIUM
security_auth: BEARER_OR_ADMIN
---

# API Specification: Multimodal Vision GraphRAG (Battery #25)

> **Authoritative REST API specification for architectural schematic extraction (SVG/diagram layout + bounding boxes), cross-modal knowledge graph queries, and per-document schematic triple inspection (`apps/api/src/routers/vision.py`).**

---

## 1. Endpoints Overview

| Method | Path | Description | Status |
|:---|:---|:---|:---|
| `GET` | `/v1/graph/multimodal/status` | Battery `#25` multimodal parser & graph readiness | `200` |
| `POST` | `/v1/tenants/{tenantId}/vision/schematic/extract` | Upload binary/SVG schematic (`multipart/form-data`, `?documentId=`) | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/vision/schematic/extract-text` | Extract schematic components from raw SVG/text payload | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/vision/graph/query` | Query multimodal visual + textual knowledge graph | `200`, `422` |
| `GET` | `/v1/tenants/{tenantId}/vision/schematics/{documentId}` | Retrieve extracted schematic triples and bounding boxes | `200`, `422` |

---

## 2. Request Schemas

- `POST /v1/tenants/{tenantId}/vision/schematic/extract-text` (`ExtractSchematicTextRequest`): `content` (required), `filename`, `document_id`.
- `POST /v1/tenants/{tenantId}/vision/graph/query` (`MultimodalGraphQueryRequest`): `tenant_id` (required), `entity_query` (required), `max_hops`, `include_visual_boxes`, `element_types`.

---

## Related Architecture & Cross-References

- [Search API](search.md)
- [Admin Control Plane API](admin.md)
