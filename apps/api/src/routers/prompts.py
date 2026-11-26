"""FastAPI Router for Tenant Prompt Template Governance.

Preserves versioned prompt template routing under `/v1/tenants/{tenantId}/prompts`;
all template CRUD is backed by `SqlPromptTemplateRegistry` in `routers/tenant.py` and
`routers/admin.py`.
"""

from fastapi import APIRouter, Depends

from src.adapters.api.security import verify_admin_key

router = APIRouter(
    prefix="/v1/tenants/{tenantId}/prompts",
    tags=["prompts"],
    dependencies=[Depends(verify_admin_key)],
)
