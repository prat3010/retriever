---
id: Retriever_API_v1_pricing
title: "API Specification: Dynamic Pricing & Catalog Engine (/v1/config/pricing)"
tier: 4_api_gateway
platform: retriever
tags:
  - api/pricing
  - catalog/plans
  - platform/retriever
blast_radius: LOW
security_auth: PUBLIC_READ_ADMIN_WRITE
---

# API Specification: Dynamic Pricing & Catalog Engine

> **Authoritative specification for public SaaS tier discovery and admin pricing catalog updates (`apps/api/src/routers/pricing.py`).**

---

## 1. Default Pricing Catalog Tiers

| Plan Name | INR Monthly | USD Monthly | Workspaces | Document Quota | Monthly Queries |
|:---|:---|:---|:---|:---|:---|
| **Starter** | ₹1,999 | $29 | 1 | 20 docs (~50MB) | 1,000 |
| **Pro** | ₹5,999 | $79 | 5 | 100 docs (~500MB) | 5,000 |
| **Business** | ₹14,999 | $199 | Unlimited | 500 docs (~2.5GB) | 20,000 |

---

## 2. API Endpoints

### 2.1 Get Public Pricing Config

- **HTTP Method:** `GET`
- **Path:** `/v1/config/pricing`
- **Authentication:** Public (no API key required)
- **Responses:** `200 OK` (returns `inr` and `usd` plan blocks from `ConfigurationDb` or `DEFAULT_PRICING`).

### 2.2 Update Pricing Config (Admin)

- **HTTP Method:** `PUT`
- **Path:** `/v1/admin/config/pricing`
- **Authentication:** `X-Admin-Master-Key: <ADMIN_MASTER_KEY>`
- **Request Body (`UpdatePricingRequest`):**
  - `pricing` (`object`, required): Complete INR and USD pricing JSON map.
- **Responses:** `200 OK`, `422 Unprocessable Entity`

---

## Related Architecture & Cross-References

- [Commercial Payments API](payments.md)
- [Admin Control Plane API](admin.md)
