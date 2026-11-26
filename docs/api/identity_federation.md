---
id: Retriever_API_v1_identity_federation
title: "API Specification: Enterprise Identity Federation & RB-VAC (/v1/identity, /v1/scim/v2)"
tier: 4_api_gateway
platform: retriever
tags:
  - api/identity
  - security/saml2
  - directory/scim2
  - access-control/rb-vac
  - platform/retriever
blast_radius: CRITICAL
security_auth: SCIM_BEARER_OR_ADMIN
---

# API Specification: Enterprise Identity Federation & RB-VAC (Battery #27)

> **Authoritative REST API specification for SAML 2.0 SSO assertion consumer & metadata generation, RFC 7643/7644 SCIM 2.0 directory provisioning, and pre-retrieval Role-Based Vector Access Control (RB-VAC) simulation (`apps/api/src/routers/identity_federation.py`).**

---

## 1. Endpoints Overview (19 Routes)

### Health & SCIM 2.0 Discovery
| Method | Path | Description | Status |
|:---|:---|:---|:---|
| `GET` | `/v1/identity/health` | Battery `#27` operational health probe | `200` |
| `GET` | `/v1/scim/v2/Schemas` | RFC 7643 SCIM supported schemas | `200` |
| `GET` | `/v1/scim/v2/ServiceProviderConfig` | RFC 7644 SCIM service provider configuration | `200` |

### SAML 2.0 Identity Provider Federation
| Method | Path | Description | Status |
|:---|:---|:---|:---|
| `GET` | `/v1/tenants/{tenant_id}/identity/saml/config` | Fetch tenant SAML 2.0 IdP configuration | `200`, `422` |
| `POST` | `/v1/tenants/{tenant_id}/identity/saml/config` | Configure tenant SAML 2.0 IdP (`SamlIdpConfig`) | `200`, `422` |
| `GET` | `/v1/tenants/{tenant_id}/identity/saml/metadata` | Generate SAML 2.0 Service Provider (SP) metadata XML | `200`, `422` |
| `POST` | `/v1/tenants/{tenant_id}/identity/saml/acs` | SAML 2.0 Assertion Consumer Service (`SamlAcsRequest`) | `200`, `422` |
| `POST` | `/v1/tenants/{tenant_id}/identity/scim/token` | Generate or rotate SCIM 2.0 Bearer authorization token | `200`, `422` |

### SCIM 2.0 Users & Groups Provisioning (`/v1/scim/v2/tenants/{tenant_id}`)
| Method | Path | Description | Status |
|:---|:---|:---|:---|
| `GET` | `/v1/scim/v2/tenants/{tenant_id}/Users` | List SCIM users (`?startIndex=&count=&filter=`) | `200`, `422` |
| `POST` | `/v1/scim/v2/tenants/{tenant_id}/Users` | Provision SCIM user | `201`, `422` |
| `GET` | `/v1/scim/v2/tenants/{tenant_id}/Users/{user_id}` | Fetch SCIM user by ID | `200`, `422` |
| `PATCH` | `/v1/scim/v2/tenants/{tenant_id}/Users/{user_id}` | Patch SCIM user (`ScimPatchRequest`) | `200`, `422` |
| `DELETE` | `/v1/scim/v2/tenants/{tenant_id}/Users/{user_id}` | Delete / de-provision SCIM user | `204`, `422` |
| `GET` | `/v1/scim/v2/tenants/{tenant_id}/Groups` | List SCIM groups (`?startIndex=&count=`) | `200`, `422` |
| `POST` | `/v1/scim/v2/tenants/{tenant_id}/Groups` | Create SCIM group | `201`, `422` |
| `GET` | `/v1/scim/v2/tenants/{tenant_id}/Groups/{group_id}` | Fetch SCIM group by ID | `200`, `422` |
| `PATCH` | `/v1/scim/v2/tenants/{tenant_id}/Groups/{group_id}` | Patch SCIM group members (`ScimPatchRequest`) | `200`, `422` |
| `DELETE` | `/v1/scim/v2/tenants/{tenant_id}/Groups/{group_id}` | Delete SCIM group | `204`, `422` |

### Pre-Retrieval RB-VAC Simulation
| Method | Path | Description | Status |
|:---|:---|:---|:---|
| `POST` | `/v1/tenants/{tenant_id}/identity/rbvac/simulate` | Simulate Role-Based Vector Access Control pruning (`RbVacSimulateRequest`) | `200`, `422` |

---

## 2. Detailed Schemas

- `SamlIdpConfig`: `tenant_id`, `idp_entity_id`, `sso_url`, `idp_x509_cert` (required), plus optional `sp_entity_id`, `acs_url`, `attribute_mapping`, `default_groups`, `enabled`.
- `SamlAcsRequest`: `saml_response` (required XML assertion signed by IdP certificate).
- `ScimPatchRequest`: `schemas`, `Operations` (`add`, `remove`, `replace`).
- `RbVacSimulateRequest`: `user_id`, `email`, `security_groups`, `candidates` (`RbVacCandidateChunk[]` with `acl_groups` & `classification`).

---

## Related Architecture & Cross-References

- [Enterprise Identity Federation Feature Guide](../features/enterprise-identity-federation.md)
- [Authentication API](auth.md)
