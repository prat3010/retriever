---
id: Retriever_API_v1_workflow_dag
title: "API Specification: Visual DAG Workflow Composer (/v1/tenants/{tenantId}/workflows/dag)"
tier: 4_api_gateway
platform: retriever
tags:
  - api/workflows
  - orchestration/dag
  - platform/retriever
blast_radius: HIGH
security_auth: ADMIN_MASTER_KEY
---

# API Specification: Visual DAG Workflow Composer (Battery #32)

> **Authoritative REST API specification for declarative DAG workflow compilation (Kahn's topological sort + cycle detection), execution with step telemetry, and enterprise starter templates (`apps/api/src/routers/workflow_dag.py`).**

---

## 1. Endpoints Overview

All routes require `X-Admin-Master-Key` and enforce tenant isolation via `{tenantId}`.

| Method | Path | Description | Status |
|:---|:---|:---|:---|
| `POST` | `/v1/tenants/{tenantId}/workflows/dag/compile` | Validate DAG topology & partition parallel execution levels | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/workflows/dag/execute` | Compile and execute DAG workflow (`ExecuteDAGRequest`) | `200`, `422` |
| `GET` | `/v1/tenants/{tenantId}/workflows/dag/templates` | List pre-configured enterprise workflow DAG templates | `200`, `422` |
| `GET` | `/v1/tenants/{tenantId}/workflows/dag/templates/{templateId}` | Retrieve a single workflow DAG template by ID | `200`, `422` |

---

## 2. Schemas

- `WorkflowDAGGraph`: `id` (required), `name` (required), `description`, `tenant_id`, `nodes`, `edges`.
- `ExecuteDAGRequest`: `graph` (`WorkflowDAGGraph`, required), `input_payload` (`object`, optional).

---

## Related Architecture & Cross-References

- [Visual DAG Workflow Canvas Feature Guide](../features/visual-dag-workflow-canvas.md)
