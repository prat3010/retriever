---
id: Retriever_API_v1_zkp
title: "API Specification: Cryptographic Grounding & Audit Chain (/v1/zkp)"
tier: 4_api_gateway
platform: retriever
tags:
  - api/zkp
  - security/merkle-ed25519
  - platform/retriever
blast_radius: MEDIUM
security_auth: TENANT_BEARER_AND_PUBLIC_VERIFY
---

# API Specification: Cryptographic Grounding & Tamper-Proof Audit Chain (Battery #26)

> **Authoritative REST API specification for SHA-256 deterministic document Merkle roots, chunk inclusion proofs, Ed25519-signed grounding certificates, and public auditor verification (`apps/api/src/routers/zkp.py`).**

---

## 1. Endpoints Overview

| Method | Path | Description | Status |
|:---|:---|:---|:---|
| `GET` | `/v1/zkp/health` | Battery `#26` cryptographic grounding health probe | `200` |
| `POST` | `/v1/zkp/verify` | Public verification of signed grounding certificate (`VerifyCertificateRequest`) | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/zkp/merkle-root/{documentId}` | Compute deterministic SHA-256 Merkle root (`ComputeMerkleRootRequest`) | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/zkp/proof/chunk/{chunkId}` | Generate Merkle inclusion proof (`GenerateChunkProofRequest`) | `200`, `422` |
| `POST` | `/v1/tenants/{tenantId}/zkp/attest` | Issue Ed25519-signed grounding certificate (`IssueCertificateRequest`) | `200`, `422` |
| `GET` | `/v1/tenants/{tenantId}/zkp/certificates` | List recent grounding certificates (`?limit=`) | `200`, `422` |

---

## 2. Payload Schemas

- `POST /v1/zkp/verify` (`VerifyCertificateRequest`): `certificate` (required), `query`, `response`, `expected_document_root`.
- `POST /v1/tenants/{tenantId}/zkp/merkle-root/{documentId}` (`ComputeMerkleRootRequest`): `chunks`.
- `POST /v1/tenants/{tenantId}/zkp/proof/chunk/{chunkId}` (`GenerateChunkProofRequest`): `document_id` (required), `chunks`.
- `POST /v1/tenants/{tenantId}/zkp/attest` (`IssueCertificateRequest`): `document_id` (required), `query` (required), `response` (required), `cited_chunks`, `all_document_chunks`, `similarity_bound`, `ttl_seconds`.

---

## Related Architecture & Cross-References

- [Signed Merkle Attestation Feature Guide](../features/signed-merkle-attestation.md)
- [Admin Compliance & Grounding](admin.md)
