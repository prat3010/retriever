---
id: Retriever_API_v1_mcp
title: "API Specification: Universal Model Context Protocol Server (/v1/mcp)"
tier: 4_api_gateway
platform: retriever
tags:
  - api/mcp
  - protocol/json-rpc
  - ide/cursor-claude
  - platform/retriever
blast_radius: MEDIUM
security_auth: QUERY_TOKEN_OR_BEARER
---

# API Specification: Universal Model Context Protocol Server (Battery #19)

> **Authoritative specification for Retriever's JSON-RPC 2.0 + Server-Sent Events Model Context Protocol (MCP) server used by Cursor, Claude Desktop, and external AI coding agents (`apps/api/src/routers/mcp.py`).**

---

## 1. Endpoints Overview

| Method | Path | Query Parameters | Description | Status |
|:---|:---|:---|:---|:---|
| `GET` | `/v1/mcp/sse` | `sessionId`, `token` | Open MCP SSE transport stream | `200`, `422` |
| `POST` | `/v1/mcp/messages` | `sessionId`, `token` | Dispatch MCP JSON-RPC 2.0 request (`McpJsonRpcRequest`) | `200`, `422` |
| `GET` | `/v1/mcp/config` | `tenant_id`, `token` | Generate ready-to-paste IDE MCP client config | `200`, `422` |
| `GET` | `/v1/mcp/tools` | `tenant_id`, `token` | List registered MCP tools and JSON schemas | `200`, `422` |
| `POST` | `/v1/mcp/test-tool` | `token` | Probe/execute a single MCP tool (`ToolTestProbeRequest`) | `200`, `422` |

---

## 2. Payload Schemas

### `POST /v1/mcp/messages` (`McpJsonRpcRequest`)
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "retriever_hybrid_search",
    "arguments": {
      "query": "PostgreSQL RLS enforcement"
    }
  }
}
```

### `POST /v1/mcp/test-tool` (`ToolTestProbeRequest`)
- `tool_name` (`string`, required): Target MCP tool identifier.
- `arguments` (`object`, optional): Tool input dictionary.

---

## Related Architecture & Cross-References

- [Agentic ReAct Workflows API](agentic.md)
- [Integrations & Embed API](integrations.md)
