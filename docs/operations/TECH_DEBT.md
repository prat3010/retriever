# Tech Debt & Future Work

Items identified during audits that were deferred. Fix when
they start blocking you — not before.

## Fixed

| Item | Commit |
|------|--------|
| PostgreSQL RLS persistence for Cognitive Agent Memory (`cognitive_memories`) and Graph-of-Thoughts DAGs (`got_graphs`, `got_thoughts`), true dual-channel concurrent retrieval fan-out (`asyncio.gather`), dynamic LLM dialectic generation for Swarm Quorum & GoT planning, Neural ColBERT ONNX late-interaction token embeddings, and resilient embedder circuit breaker | M124 (v1.3.0-alpha1) |
| Implemented unsupervised `HDBSCAN` + `KMeans` chunk clustering, `c-TF-IDF` topic modeling, and `GET /v1/tenants/{tenantId}/clusters/knowledge-gaps` coverage diagnostics | M81 (v0.66.0) |
| Built zero-downtime release deployment pipeline (`scripts/deploy_release.sh`), atomic symlinks (`/opt/retriever/current`), and instant 1-second automated rollback on health failure (`scripts/rollback.sh`) | M85.7 (DevOps) |
| Implemented multi-tenant Locust concurrent load testing suite (`tests/load/locustfile.py`) and automated latency percentile report generator (`scripts/run_load_benchmark.py`) | M85.10 (Benchmarks) |
| Replaced silent `except Exception: pass` blocks in adapters (`admin_repository.py`, `config_cache.py`, `corrective_retrieval_adapter.py`, `rate_limiter.py`, `python_sandbox_adapter.py`) with structured logging | M85.6 |
| Upgraded Llama Guard 3 adapter with standard prompt tokens, category parsing (S1–S13), and structured security logs | M85.1 |
| Implemented LongLLMLingua entropy/perplexity context compressor adapter with zero-dependency fallback | M85.2 |
| Enforced strict CI security scan gates by removing `continue-on-error: true` in `security.yml` | M85.8 |
| Sanitized helper scripts to eliminate hardcoded fallback admin keys | M85.5 |
| GraphRAG & Dual Knowledge Graph Indexing (`BaseGraphRepository`, `PgGraphRepository`, `Neo4jGraphRepository`, `GraphExtractor`, `/v1/admin/tenants/{tenantId}/graph/capabilities`) created | M37 |
| SaaS Data Connectors Framework (`BaseConnector`, `WebCrawlerConnector`, `MockCloudDriveConnector`, `/v1/admin/tenants/{tenantId}/connectors`) created | M36 |
| A/B Testing Platform (`/v1/admin/tenants/{tenantId}/experiments`) experiment CRUD, status lifecycle, search/chat variant assignment, & metrics aggregation created | M29 |
| `POST /v1/admin/tenants/{tenantId}/documents/chunk-preview` sandbox preview API created with character index offsets (`startCharIdx`/`endCharIdx`) and multi-strategy support | M28 |
| `QuotaService` domain isolation refactored to depend on `QuotaRepository` abstraction port (eliminated DB adapter imports in `src/domain/`) | M26 |
| Multi-workspace `collection_id` column added with compound index `(tenant_id, collection_id)` for high-performance workspace filtering | M27 |
| `API_BASE` constant duplicated in 3 places (api.ts, login/page.tsx, onboard/page.tsx) | M33 |
| `isUuid` accepted short ID formats (`tn_*`, `usr_*`) with no backend support | Reverted |
| `uploadDocument` and `deleteDocument` in `rag-client.ts` bypassed shared `request<T>()` — duplicated fetch + header logic | M33 |
| `sidebar.tsx` logout handler had duplicate cookie-clearing code (already done by `clearKey()`) | M33 |
| `RagInterface.tsx` used `any` types with `eslint-disable` — no shared TypeScript interfaces for SearchResult, DocumentMeta, SearchResponse | M33 |
| `useAllTenants` fetches 1000 records at once — no pagination | M34 |
| No auto-deploy pipeline for Oracle VM — manual SSH deploys required | M34 |
| Gemini default model was `gemini-1.5-flash` (outdated) | M35 |
| Chat container `max-height: 400px` felt cramped on large screens | M35 |
| No server-spec auto-detection for Redis/RabbitMQ/Celery enablement | M35 |
| `main.py` god-file (2,250+ lines) — initial router split: health and admin routes extracted | M33 |
| Onboarding wizard didn't create a user — clients got incomplete credentials (no User ID) | M32 |
| Client login form had production data as defaults (pre-filled tenantId/userId, wrong placeholder) | M32 |
| Users tab didn't show internal User ID for admin copy-to-clipboard | M32 |
| Secrets committed to repo (`.env` with Supabase/OpenAI creds, `apps/web/.env.local` with Vercel OIDC token) | M31 |
| `ADMIN_MASTER_KEY` and `KEY_ENCRYPTION_KEY` have no production guard — crash if defaults used in production | M31 |
| `proxy.ts` only checks if `admin_key` exists, not if it's valid — any non-empty string bypasses redirect | M31 |
| Port 8000 open to public on Oracle VM (bypasses Nginx SSL) | M31 |
| `verify_admin_key` returns 422 instead of 401 | `a6f49a0` |
| `verify_scopes` silently succeeds when used without `Security()` | `a6f49a0` |
| `redact_secrets` truthy check → `is not None` | `a6f49a0` |
| No UUID validation on `X-User-ID` header | `a6f49a0` |
| Streaming `finish_reason` double-yield dead code | `a6f49a0` |
| `backref` → `back_populates` consistency | M10 cleanup |
| `"query:execute"` dead scope removed | M10 cleanup |
| Column width IF EXISTS guards → bare `alter_column` | M10 cleanup |
| `os.getenv()` in domain → injected env_secrets | M10 cleanup |
| Breach kill-switch bypasses `IdentityProvider` port | M10 cleanup |
| No `autospec=True` on mocks (53 patches updated) | `f760f68` |
| Missed error-path tests (7 added) | `f760f68` |
| Shared mutable state in tests (admin_api + ingestion) | `f760f68` |
| Duplicate `index=True` on `ChatSessionDb.user_id` / `ChatMessageDb.user_id` | `f760f68` |
| `SET LOCAL` uses bindparam instead of f-string (PG doesn't support `$N` params in SET) | `f760f68` |
| `greenlet` dependency missing (SQLAlchemy async requirement) | `12c301a` |
| Missing `await` on `generate_presigned_url()` — admin download silently broken | M24 polish |
| 3 migration drifts: `inference_logs.notes`, `semantic_cache` table, `audit_logs` hashes | M24 polish |
| `MagicMock` → `AsyncMock` in presigned URL tests | M24 polish |
| 10 redundant inline imports in `main.py` (`json`×4, `re`, `uuid` — already at module level) | M24 polish |
| Missing module-level imports: `logging`, `datetime.UTC` | M24 polish |
| `upload_document` (73 lines) refactored — extracted `_check_idempotency`/`_cache_idempotency` | M24 polish |
| `rate_limiter.py:acquire` (75 lines) refactored — extracted Lua script constant + result parser | M24 polish |
| Missing return type annotations: `lifespan`, `event_stream`, `admin_download_document_file` | M24 polish |
| `_apply_input_guardrails` (59 lines) split into `_apply_pii_guard` + `_apply_llm_safety_guard` | M24 polish |
| `build_filter_clause` 10-branch if/elif chain replaced with `_OP_TO_SQL` operator dict (60→~35 lines) | M24 polish |
| Duplicate row mappers in `search_similar`/`search_keywords` replaced with shared `rows_to_search_results` | M24 polish |
| `StreamingResponse` + `sqlalchemy.select` moved from inline to module-level imports | M24 polish |
| No local OCR (Tesseract) — pytesseract fallback added | C-4 Sprint 2 |
| First-page-only PDF vision — multi-page vision loop | C-4 Sprint 2 |
| Token budget alert thresholds — `BudgetSettings` + `NotificationProvider` | E-6 Sprint 3 cleanup |
| Vision config not tenant-aware / platform key fallback | M25 cleanup |
| Streaming token telemetry early break (OpenAI & Anthropic) | M25 cleanup |
| SQL injection in PostgreSQL connection manager `tenant_session` | M25 cleanup |
| Lack of automatic batching in `embed_with_retry` | M25 cleanup |
| Plaintext parsing loophole for binary document uploads | M25 cleanup |
| `main.py` inline `from src.adapters.database.connection import tenant_session` in admin router (10+ occurrences) | 0.27.0 |
| `main.py` inline `from src.adapters.database.models import ChatMessageDb` in chat router | 0.27.0 |
| `main.py` inline `from src.adapters.ingestion.sync_ingestion_service import ingest_file_sync` (2 occurrences) | 0.27.0 |
| `main.py` inline `from sqlalchemy import func, select` in admin router | 0.27.0 |
| `main.py` inline `import shutil, os` in `admin_platform_reset` | 0.27.0 |
| Router adapter leaks — routers importing adapters directly instead of through container | 0.27.0 |
| `admin_platform_stats` and `admin_platform_reset` inline SQLAlchemy (230+ lines) in admin router | 0.27.0 |
| `serve_local_download` and `root` route handlers still in `main.py` | 0.27.0 |
| `sentry_sdk` and `get_tracer` inline imports inside lifespan block in `main.py` | 0.27.0 |
| `health.py` circular import via `from src.main import local_storage` | 0.27.0 |
| `isinstance(local_storage, LocalStorage)` in `serve_local_download` (breaks duck-typing for S3) | 0.27.0 |
| Ruff `UP038` (`(X, Y)` → `X | Y`) in test_architecture.py | 0.27.0 |
| Module-level container singletons (no `reset()`/`override()` for testability) | 0.27.0 |
| No inference telemetry logged for admin requests — admin keys had `user_id=NULL` with no role tag | 0.28.0 |
| `UserContext.user_id` always empty string for API key auth — no `key_id` surfaced for attribution | 0.28.0 |

## Architecture

### ~~`main.py` god-file~~ (Fixed in 0.26.0)
**File:** `apps/api/src/main.py`

Full decomposition completed — 2355→170 lines. All routes extracted to 6 `src/routers/` modules. DI wiring moved to `src/container.py`. DTOs moved to `src/schemas/`. Architecture conformance enforced by AST test.

### ~~Module-level container singletons~~ (Fixed in 0.27.0)
**File:** `apps/api/src/container.py`

Module-level singletons refactored into `Container` class with `_build()`, `reset()`, and `override()`. Full backward compat via module-level aliases. Event publisher wired (`RabbitMQEventPublisher` / `NoOpEventPublisher`).

### ~~`DocumentRepository` port~~ (Fixed)
**File:** `apps/api/src/main.py:577-722`

Document CRUD now uses `SqlDocumentRepository` via `DocumentRepository` port
in `domain/abstractions/ingestion.py`, wired into `main.py`.

### ~~`security.py` bypasses `IdentityProvider` port during breach~~ (Fixed in `(this commit)`)
**File:** `apps/api/src/adapters/api/security.py:96-99`

`verify_tenant_isolation` executes `update(ApiKeyDb)` directly instead
of calling `identity_provider.revoke_api_key()`. Changes to key
revocation logic (logging, notifications) added to the provider are
silently missed.

Fix: inject the provider and call it instead.

### ~~`verify_scopes` silently succeeds when used without `Security()`~~ (Fixed in `a6f49a0`)
**File:** `apps/api/src/adapters/api/security.py:115`

If someone writes `Depends(verify_scopes)` instead of
`Security(verify_scopes, scopes=[...])`, scope checks are skipped with
no error. Add a guard:

```python
if not security_scopes.scopes:
    raise HTTPException(500, "verify_scopes used without scopes")
```

### ~~`verify_admin_key` returns 422 instead of 401 when header is missing~~ (Fixed in `a6f49a0`)
**File:** `apps/api/src/adapters/api/security.py:125`

`Header(...)` with ellipsis makes it required — FastAPI returns 422
before the function body runs. Change to `Header(None)` + explicit
`if not x_admin_master_key: raise ...`.

### ~~`os.getenv()` in domain layer~~ (Fixed in `(this commit)`)
**File:** `apps/api/src/domain/config/config_service.py:87`

`ConfigurationService._resolve_env_variables` reads environment
variables from the process. Hexagonal architecture says domain should
be unaware of its execution environment. Inject secrets during
construction instead.

## Test Coverage

### Source files with zero test coverage
| File | Risk |
|------|------|
| `adapters/telemetry/middleware.py` | Observability gaps |
| `adapters/database/setup.py` | Migration/RBAC setup untested |
| All `workers/` files (354 lines) | Async pipeline untested |

### Source files with new test coverage added during M24 polish round
| File | Tests |
|------|-------|
| `adapters/cache/config_cache.py` | 11 |
| `adapters/vector/vector_repository.py` | 4 |
| `adapters/vector/keyword_repository.py` | 4 |
| `adapters/storage/local_storage.py` | 7 |
| `adapters/cognitive/reranker_adapter.py` | 7 |
| `adapters/telemetry/setup.py` | 6 |

## Observability

### Alert history is per-process
**Files:** `apps/api/src/domain/telemetry/alert_service.py`, `apps/api/src/routers/admin_telemetry.py`

`AlertService` stores recent alerts in an in-memory list. They reset on restart and
are not shared across replicas, so `/admin/tenants/{tenantId}/alerts` is a
best-effort view, not an audit log. Add a durable `alert_history` table (tenant,
rule, severity, payload, created_at, acknowledged_at) and write through it if
retained alert history becomes a requirement. Documentation now states the
limitation explicitly in `docs/operations/LEAN_MODE.md`.

## Security

### ~~`verify_scopes` scope `"query:execute"` is never checked~~ (Fixed in `(this commit)`)
**File:** `apps/api/src/adapters/database/identity_repository.py:56`

Client keys are granted `"query:execute"` but no endpoint checks it
(the search endpoint uses `"document:read"`). Remove the dead scope
or enforce it.

### ~~No UUID validation on `X-User-ID` header~~ (Fixed in `a6f49a0`)
**File:** `apps/api/src/adapters/api/security.py:46-61`

Malformed UUID → `uuid.UUID(user_id)` raises `ValueError` → 500.
Add a try/except or validate with a regex before passing downstream.

## M38 Critical Security Remediation

Items from the August 2026 security audit. Tracked in `ROADMAP.md` as **M38**.
All critical code items shipped in **v0.36.0 (2026-08-04)**; one demo-provisioning follow-up remains open.

### ~~Google OAuth provisions sessions from unverified client email~~ (Fixed in v0.36.0)
**File:** `apps/api/src/routers/auth.py:46-69`

`verify_aud=False` (line 58), and if token parsing throws *for any reason* the
endpoint proceeded using the client-supplied `email` from the JSON body. An
attacker posting `{"id_token":"garbage","email":"victim@x.com"}` got a valid
session (JWT + tenant context) for an existing user/tenant, or a freshly
provisioned one. No `ENVIRONMENT` gate. The test suite previously codified this
bypass as intended behavior (`tests/test_google_auth.py`).

*Fixed: issuer/audience/`email_verified` enforcement, dev-only fallback gate,
6 rewritten regression tests (production rejection, claims precedence,
audience/issuer rejection, persisted key).*

### ~~Hardcoded JWT signing secret~~ (Fixed in v0.36.0)
**File:** `apps/api/src/routers/auth.py:149`, `apps/api/src/config.py`

`settings.SECRET_KEY if hasattr(settings, "SECRET_KEY") else "retriever-jwt-secret-key-2026"`
— `SECRET_KEY` was **not defined** in `Settings`, so every session JWT was signed
with the public default key. Anyone could forge an owner-scoped JWT for any tenant.

*Fixed: `SECRET_KEY` added to `Settings` (dev-only default), required non-default
(>=32 chars, no `dev-` prefix) in production via `validate_production_secrets()`,
hardcoded fallback removed.*

### ~~Existing-user branch generates an API key it never persists~~ (Fixed in v0.36.0)
**File:** `apps/api/src/routers/auth.py:97`

If an existing user had no active key, the response contained
`ret_live_{uuid4().hex}` which was never stored — the client received a
useless key silently.

*Fixed: logins now insert the new key's hash atomically before returning it;
old keys remain valid for existing integrations.*

### ~~SQL injection via metadata filter field~~ (Fixed in v0.36.0)
**File:** `apps/api/src/adapters/vector/filter_builder.py:55-63`

`MetadataFilter.field` is an unvalidated free string interpolated directly into
the SQL template via `.format()` (only values are parameterized). Any
authenticated client could inject SQL through `filters[].field` on search and
chat endpoints.

*Fixed: field names whitelisted (`^[A-Za-z0-9_]+$`), unknown operators rejected,
`InvalidFilterError` → 422, 4 injection-payload regression tests.*

### ~~Path traversal + default HMAC key in local file serving~~ (Fixed in v0.36.0)
**Files:** `apps/api/src/routers/document.py:304-335`, `apps/api/src/config.py:142`

`serve_local_download` built `{tenantId}/{filename}` with no traversal check
on the attacker-controlled filename. `STORAGE_HMAC_KEY` defaulted to the public
`"local-storage-presign-key"` and was not validated in production — signatures
could be forged for `../../other-tenant/...` paths, reading arbitrary files.

*Fixed: basename-only validation (rejects separators, `..`, null bytes, `.`),
required non-default `STORAGE_HMAC_KEY` in production, constant-time compare
(already in place), 3 traversal regression tests.*

### ~~Unbounded upload reads file into memory before quota check~~ (Fixed in v0.36.0)
**File:** `apps/api/src/routers/document.py:79`

No size cap; entire file buffered before the storage quota check → memory DoS.

*Fixed: `MAX_UPLOAD_BYTES` (default 10 MiB) enforced before read (via
Content-Length) and after read; oversized uploads → 413.*

### ~~Rate limiting disabled by default~~ (Fixed in v0.36.0)
**File:** `apps/api/src/config.py:134`

`RATE_LIMIT_ENABLED=False`; `rate_limiter_dep` silently no-ops when the limiter
is `None`. No abuse protection on the deployed instance.

*Fixed: loud warning at production startup when disabled; flip
`RATE_LIMIT_ENABLED=true` on the server.*

### ~~RLS missing on eval & graph tables~~ (Fixed in v0.36.0)
**File:** `apps/api/src/adapters/database/setup.py:16-22`

`eval_datasets`, `eval_questions`, `eval_runs`, `eval_run_results`,
`graph_triples` had no row-level policies. Contradicted
`PROJECT_STATUS.md`'s "RLS active on all customer-data tables" claim.

*Fixed: direct tenant_id policies on `eval_datasets`, `eval_runs`,
`graph_triples`; subquery policies on `eval_questions`/`eval_run_results`
through their parent tables.*

*Follow-up (2026-12-11): `graph_triples` existed in the ORM metadata but had no
Alembic migration, so migrated deployments lacked the table entirely. Migration
`w1x2y3z4a5b6` creates it with its indexes and the same tenant RLS policy.*

### ~~Global exception handler leaks full tracebacks to clients~~ (Fixed in v0.36.0)
**File:** `apps/api/src/main.py:99-103`

*Fixed: stack traces logged server-side only; clients receive a generic 500.*

### ~~Guest demo key does not exist in the backend~~ (Fixed in commit db734d2 / ADR 50)
**Files:** `Prateek_website/src/app/rag/guest/[...path]/route.ts`, `docs/runbooks/RUNBOOK_GUEST_RAG_PROXY.md`

Frontend hardcodes `[REDACTED_GUEST_DEMO_KEY]` for the public live demo; no such key exists anywhere in this repo.

*Fixed in ADR 50 / commit `db734d2`: created server-side guest RAG proxy (`/api/rag/guest/*`) with strict operation allowlist, per-IP rate limits, and dedicated server-injected guest user UUID. Removed all browser-exposed keys and hardcoded guest tenant fallbacks.*

### Production `OIDC_AUDIENCE` is a placeholder (open follow-up)
**File:** `/opt/retriever/.env` on the Oracle VM (`localhost:8000`, `YOUR_SERVER_IP`)

Set to `retriever-oidc-audience-placeholder` on 2026-08-04 so the API could
boot after the M38 security gate. Effect: `POST /v1/auth/google` rejects every
real Google ID token in production (audience mismatch) until the real client ID
is set — intentional safe default; API-key auth still works.

**How to fix:** Google Cloud Console → project for Retriever → APIs & Services →
Credentials → copy the **OAuth 2.0 Client ID** (format
`xxxx.apps.googleusercontent.com`) of the web client used by the login page,
then on the server:

```sh
ssh -i ~/.ssh/oracle_rsa ubuntu@YOUR_SERVER_IP
cd /opt/retriever
sed -i 's/^OIDC_AUDIENCE=.*/OIDC_AUDIENCE=<your-client-id>.apps.googleusercontent.com/' .env
sudo systemctl restart retriever-api
```

Verify: `curl -s http://localhost:8000/health/liveness` returns 200, then test
Google login from the frontend. If no Google OAuth app exists yet, create one
with authorized redirect URI `http://localhost:8000/v1/auth/google/callback`
(or whatever the login page uses) before replacing the placeholder.

### `RATE_LIMIT_ENABLED` intentionally off in production (open follow-up)
**File:** `/opt/retriever/.env` on the Oracle VM

Left unset (defaults `False`) because the rate limiter is Redis-backed and the
VM (1 GB RAM) has no Redis — enabling it would 500 every protected endpoint.
The startup warning in `validate_production_secrets` fires until this is
resolved. Re-evaluate if Redis is added or when public SaaS traffic starts.



## Migration / Schema

### Orphan columns in DB (not mapped by ORM)
These columns exist from the initial migration but models were
refactored to remove them. Harmless but untidy.

| Table | Orphan Columns |
|-------|----------------|
| `tenants` | `isolation_level`, `updated_at` |
| `tenant_configs` | `created_at`, `updated_at` |
| `api_keys` | `scopes`, `updated_at` |

Either drop them (if no code reads them) or add them back to the
model. If dropped, preserve data by copying to app-level fields.

### ~~`backref` vs `back_populates` inconsistency~~ (Fixed in `(this commit)`)
**File:** `apps/api/src/adapters/database/models.py:42`

`TenantDb.sessions` uses legacy `backref="tenant"`. Every other
relationship uses the newer `back_populates`. Fix for consistency.

### No `server_default` on many columns
Multiple columns have Python-level defaults but no DB-level
`server_default`. Raw SQL inserts bypassing the ORM get NULL.
Not urgent unless you write raw SQL queries against the DB.

## Product / scale

### ~~Column width IF EXISTS guards~~ (Fixed in `(this commit)`)
`tenants.name`, `api_keys.name`, `api_keys.prefix`, and
`api_keys.key_hash` were widened from 100/16/64 to 255/50/255 in the
model but the migration (`3e9a1b2c4d5f`) only alters them if they're
still at the old width. Once all environments are migrated, remove
the IF EXISTS guards.

### ~~Streaming `finish_reason` double-yield (dead code)~~ (Fixed in `a6f49a0`)
**File:** `apps/api/src/adapters/cognitive/openai_adapter.py:109`

Code yields `{"finish_reason": "stop"}` after the stream loop breaks
on the actual finish reason. Currently never consumed (orchestrator
breaks on the first finish_reason). Either remove it or wire it as a
fallback.

### ~~`redact_secrets` uses truthy check instead of `is not None`~~ (Fixed in `a6f49a0`)
**File:** `apps/api/src/domain/abstractions/config.py:64,66`

`if key:` should be `if key is not None:`. Empty string redaction
gap. Fix when a provider with empty-string API key is added.

## Product / Deferred (M20 & M21)

### Per-message `token_count` on `ChatMessage`
**Files:** `apps/api/src/domain/abstractions/inference.py`, `apps/api/src/adapters/database/models.py`  

`ChatMessage` and `ChatMessageDb` have no `token_count` field. Adding it would enable per-message token accounting in the dashboard. Skipped because `InferenceLog` already tracks total cost — add when a feature needs per-message token display.

### Brave Search adapter
**File:** (none — doesn't exist yet)  

Only `TavilySearchAdapter` is implemented. Brave Search would be useful as a redundancy or cost-saving alternative. Add when Tavily API key is absent or rate limits become a blocker.

### Per-tenant web search API keys
**Files:** `apps/api/src/config.py`, `apps/api/src/adapters/cognitive/tavily_adapter.py`  

Web search API key is platform-level (`TAVILY_API_KEY` env var). No per-tenant override exists. Add when tenants need to bring their own web search credentials.

### Embedding/chunking web results
**File:** `apps/api/src/domain/retrieval/search_service.py`  

Web results are injected as raw text (`` `[Web: Title](https://example.com)\n{content}` ``) without chunking or embedding. This works for shallow fallback but longer web content could exhaust the context window. Add proper chunking + embedding when web results regularly exceed 2k tokens.

### ~~Token budget alert thresholds~~ (Fixed in E-6)
**Files:** `apps/api/src/domain/abstractions/config.py`

No `monthly_token_budget` or `budget_alert_threshold` config fields exist. The Prometheus `COST_SPEND` counter is emitted but not hooked to alerts. Add when a tenant needs spend caps (related to M25).

*Fixed: `BudgetSettings` + `NotificationProvider` port + `LoggingNotificationAdapter` added. In-memory daily/monthly accumulation with threshold crossing alerts in `orchestrator._check_budget()`.*

### Admin dashboard cost charts
**File:** (none — doesn't exist yet)  

`InferenceLog.cost_usd` is recorded but not surfaced in the dashboard. Add cost-per-tenant charts when the admin UX needs billing visibility.

### Web search result citation validation
**File:** `apps/api/src/domain/retrieval/search_service.py`  

Web results use `document_id="__web__"` and fake `chunk_id`s, so `CitationValidator` won't match `[Source: web_...]` citations. The LLM may still reference them but citations won't be verified. Fix by adding web results to the valid IDs set, or by skipping citation check for `__web__` documents.

## Product/Deferred (M22)

### No JSON Schema validation
**File:** `apps/api/src/routers/document.py`  

Extraction endpoint returns the LLM output as-is after `json.loads()`. No server-side JSON Schema validation is performed — the schema is only used as a prompt hint. Add `jsonschema` or `fastapi` built-in validation when extraction reliability needs to be guaranteed.

### No pagination on get_document_chunks
**File:** `apps/api/src/adapters/database/document_repository.py`  

`get_document_chunks` loads all chunks in one query. For documents with 10k+ chunks this could be slow. Add pagination or streaming when documents exceed 500 chunks.

### Anthropic has no native JSON mode
**File:** `apps/api/src/adapters/cognitive/anthropic_adapter.py`  

Anthropic doesn't expose a `response_format={"type": "json_object"}` equivalent. The schema hint in the system prompt is best-effort. Switch to tool-calling (`tool_choice` with a single function) when Anthropic's JSON reliability becomes an issue. Claude 3.5+ models support `anthropic-json` mode via the `text` content block with a `thinking` config — revisit when the SDK stabilizes.

### No extraction streaming
**File:** `apps/api/src/routers/document.py`  

Extraction endpoint returns a blocking JSON response. Add SSE streaming for large document extraction if latency becomes a concern.

## Product/Deferred (M23)

### ~~No local OCR (Tesseract / Baidu PP-OCR)~~ (Fixed in C-4 & M4 Optimization)
**File:** `workers/src/tasks/__init__.py`

Vision extraction formerly used OpenAI vision API only. Added `_ocr_with_rapidocr()` (Baidu PP-OCRv4 via ONNX Runtime) as primary local OCR engine, chained with `_ocr_with_tesseract()` and `_describe_with_vision()`.

*Fixed: `_ocr_with_rapidocr()` (Baidu PP-OCR) + `_ocr_with_tesseract()` chained before vision API, `rapidocr-onnxruntime>=1.3.0` dep added.*

### ~~First-page-only PDF vision~~ (Fixed in C-4)
**File:** `workers/src/tasks/__init__.py` (in `_describe_with_vision`)

For zero-text PDFs, only the first page is described. Long scanned documents will miss later pages. Iterate all pages when multi-page scanned PDFs become a common workload.

*Fixed: removed `break` after first page — all pages are now described and concatenated.*

### No Anthropic vision in worker
**File:** `workers/src/tasks/__init__.py`  

Worker `_describe_with_vision` hard-codes OpenAI. Add Anthropic Claude vision path (`claude-3-5-sonnet`) when the provider config switches away from OpenAI.

### ~~Worker vision config not tenant-aware~~ (Fixed)
**File:** `workers/src/tasks/__init__.py`  

`_describe_with_vision` reads `vision_model` from the document's tenant config but uses `OPENAI_API_KEY` env var. Add per-tenant API key routing when multi-tenant vision use cases emerge.

*Fixed: added _get_decrypted_key helper to resolve tenant-specific keys in tasks.

## Product/Deferred (M28)

### Per-request LLM model selector in chat UI
**Files:** `apps/api/src/schemas/chat.py`, `apps/api/src/routers/chat.py`, `apps/web/src/components/tenant-sandbox.tsx`

Chat always uses `tenant_config.ai_provider.default_model`. Add a `model` field to `ChatMessageRequest`, proxy `GET /v1/models` from OpenRouter (free models only, 24h in-memory cache), and render a `<Select>` dropdown in `tenant-sandbox.tsx`. Orchestrator already reads `model_config.default_model` — just override it in the router when `payload.model` is set. Defer until model switching is needed for demos or multi-model tenants.*

### Cloudflare R2 Cloud Storage Migration
**Files:** `apps/api/src/config.py`, `apps/api/src/container.py`, `apps/api/src/adapters/storage/s3_storage.py`

Storage currently runs on `STORAGE_PROVIDER=local` with Remote HTTP Fallback for laptop-based embedding workflows. Defer Cloudflare R2 integration until payment setup is configured in Cloudflare Dashboard. The `S3Storage` adapter is already fully implemented and verified; migration only requires updating `.env` keys.

## Product / Deferred (Future Extensions)

### ~~External SaaS Connectors Framework~~ (Shipped in M125 / v2.3.0 — Battery No. 31)
**Files:** `apps/api/src/domain/connectors/`, `apps/api/src/routers/connectors.py`

Shipped in Milestone 125 as enterprise SaaS connectors with document sync, webhook triggers, and ACL filtering (Google Drive, Notion, Slack, Confluence, SharePoint, Zendesk).

### ~~GraphRAG & Knowledge Graph Indexing~~ (Shipped in M37 / M113 — Battery No. 25)
**Files:** `apps/api/src/domain/knowledge/graph_store.py`, `apps/api/src/routers/graph.py`

Shipped in Milestone 37 & 113 as GraphRAG entity-relationship extraction, Leiden community clustering, and multi-hop Cypher/vector reasoning.

### ~~Agentic Workflows & Multi-Step Tool Execution~~ (Shipped in M104 / M126 — Battery No. 32)
**Files:** `apps/api/src/domain/workflow/dag_engine.py`, `apps/api/src/routers/workflows.py`

Shipped in Milestone 104 & 126 as visual DAG execution engine, agentic function-calling tools, topological task scheduler, and streaming node states.

### Architectural Boundary Note: Headless End-User Auth
**Files:** `apps/api/src/domain/identity/`

Retriever operates strictly as a headless engine and intentionally delegates end-user authentication/session management to downstream client frontends (passing `X-User-ID`). Ensure documentation explicitly clarifies this design boundary for evaluating developers.


