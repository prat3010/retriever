"""Admin API endpoint tests.

Verifies all admin endpoints under /v1/admin/:
- Tenant CRUD (list, get, deactivate)
- User management (list, create with conflict)
- API key management (list, create, revoke with 404)
- Config management (get, update)
- Document listing
- Prompt templates CRUD + preview
- Audit log listing
"""

import uuid
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.config import settings
from src.domain.abstractions.exceptions import PromptTemplateNotFoundError
from src.domain.abstractions.identity import UserInfo
from src.domain.abstractions.inference import PromptTemplate
from src.domain.abstractions.tenant import Tenant
from src.main import app

client = TestClient(app)

ADMIN_KEY = settings.ADMIN_MASTER_KEY
auth_header = {"X-Admin-Master-Key": ADMIN_KEY}


@pytest.fixture
def tenant_id() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def key_id() -> str:
    return str(uuid.uuid4())


def test_admin_master_key_required() -> None:
    """Verify admin endpoints reject requests without X-Admin-Master-Key."""
    response = client.get("/v1/admin/tenants")
    assert response.status_code == 401
    assert "Missing administrative master key" in response.text


# ── Tenant Endpoints ──────────────────────────────────────────────────────────


@patch("src.main.tenant_registry.list_tenants", autospec=True)
def test_admin_list_tenants(mock_list) -> None:
    """GET /v1/admin/tenants returns paginated tenant list."""
    mock_list.return_value = (
        [
            Tenant(
                tenant_id="t1",
                name="Test",
                status="active",
                tier="standard",
                created_at="2026-01-01T00:00:00",
            )
        ],
        1,
    )
    response = client.get("/v1/admin/tenants", headers=auth_header)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["tenantId"] == "t1"
    assert body["items"][0]["createdAt"] == "2026-01-01T00:00:00"


@patch("src.main.tenant_registry.list_tenants", autospec=True)
def test_admin_list_tenants_empty(mock_list) -> None:
    """GET /v1/admin/tenants returns empty list when no tenants."""
    mock_list.return_value = ([], 0)
    response = client.get("/v1/admin/tenants", headers=auth_header)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 0
    assert body["items"] == []


@patch("src.main.tenant_registry.get_tenant", autospec=True)
def test_admin_get_tenant(mock_get, tenant_id) -> None:
    """GET /v1/admin/tenants/{id} returns tenant details."""
    mock_get.return_value = Tenant(
        tenant_id=tenant_id,
        name="Test",
        status="active",
        tier="standard",
        created_at="2026-01-01T00:00:00",
    )
    response = client.get(f"/v1/admin/tenants/{tenant_id}", headers=auth_header)
    assert response.status_code == 200
    body = response.json()
    assert body["tenantId"] == tenant_id
    assert body["createdAt"] == "2026-01-01T00:00:00"


@patch("src.main.tenant_registry.get_tenant", autospec=True)
def test_admin_get_tenant_not_found(mock_get) -> None:
    """GET /v1/admin/tenants/{id} returns 404 when tenant missing."""
    mock_get.return_value = None
    response = client.get(f"/v1/admin/tenants/{uuid.uuid4()}", headers=auth_header)
    assert response.status_code == 404


@patch("src.main.tenant_registry.deactivate_tenant", autospec=True)
def test_admin_deactivate_tenant(mock_deactivate, tenant_id) -> None:
    """DELETE /v1/admin/tenants/{id} deactivates and returns status."""
    mock_deactivate.return_value = True
    response = client.delete(f"/v1/admin/tenants/{tenant_id}", headers=auth_header)
    assert response.status_code == 200
    assert response.json() == {"status": "deactivated", "tenantId": tenant_id}


@patch("src.main.tenant_registry.deactivate_tenant", autospec=True)
def test_admin_deactivate_tenant_not_found(mock_deactivate) -> None:
    """DELETE /v1/admin/tenants/{id} returns 404 for missing tenant."""
    mock_deactivate.return_value = False
    response = client.delete(f"/v1/admin/tenants/{uuid.uuid4()}", headers=auth_header)
    assert response.status_code == 404


# ── User Endpoints ────────────────────────────────────────────────────────────


@patch("src.main.user_repository.list_users", autospec=True)
def test_admin_list_users(mock_list, tenant_id) -> None:
    """GET /v1/admin/tenants/{id}/users returns user list."""
    mock_list.return_value = [
        UserInfo(
            user_id="u1",
            tenant_id=tenant_id,
            external_id="ext1",
            display_name="Alice",
            is_active=True,
            created_at="2026-01-01T00:00:00",
        )
    ]
    response = client.get(
        f"/v1/admin/tenants/{tenant_id}/users",
        headers=auth_header,
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["userId"] == "u1"


@patch("src.main.user_repository.create_user", autospec=True)
def test_admin_create_user(mock_create, tenant_id) -> None:
    """POST /v1/admin/tenants/{id}/users creates and returns 201."""
    mock_create.return_value = UserInfo(
        user_id="u1",
        tenant_id=tenant_id,
        external_id="new_ext",
        display_name="Bob",
        is_active=True,
        created_at="2026-01-01T00:00:00",
    )
    response = client.post(
        f"/v1/admin/tenants/{tenant_id}/users",
        json={"external_id": "new_ext", "display_name": "Bob"},
        headers=auth_header,
    )
    assert response.status_code == 201
    assert response.json()["userId"] == "u1"


@patch("src.main.user_repository.create_user", autospec=True)
def test_admin_create_user_duplicate(mock_create, tenant_id) -> None:
    """POST /v1/admin/tenants/{id}/users returns 409 on duplicate external_id."""
    mock_create.side_effect = ValueError(
        "User with external_id 'dup' already exists in tenant"
    )
    response = client.post(
        f"/v1/admin/tenants/{tenant_id}/users",
        json={"external_id": "dup"},
        headers=auth_header,
    )
    assert response.status_code == 409


# ── API Key Endpoints ─────────────────────────────────────────────────────────


@patch("src.main.identity_provider.list_api_keys", autospec=True)
def test_admin_list_api_keys(mock_list, tenant_id) -> None:
    """GET /v1/admin/tenants/{id}/api-keys returns key list."""
    from src.domain.abstractions.identity import ApiKeyMetadata

    mock_list.return_value = [
        ApiKeyMetadata(
            key_id="k1",
            tenant_id=tenant_id,
            name="my-key",
            prefix="ret_live_abc",
            role="client",
            status="active",
            created_at="2026-01-01T00:00:00",
        )
    ]
    response = client.get(
        f"/v1/admin/tenants/{tenant_id}/api-keys",
        headers=auth_header,
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["keyId"] == "k1"
    assert body[0]["role"] == "client"


def test_admin_create_api_key_invalid_name(tenant_id) -> None:
    response = client.post(
        f"/v1/admin/tenants/{tenant_id}/api-keys",
        json={"name": "x", "role": "client"},
        headers=auth_header,
    )
    assert response.status_code == 422


@patch("src.main.identity_provider.create_api_key", autospec=True)
def test_admin_create_api_key(mock_create, tenant_id) -> None:
    """POST /v1/admin/tenants/{id}/api-keys creates and returns 201."""
    from src.domain.abstractions.identity import ApiKeyMetadata

    mock_create.return_value = (
        "ret_live_abc.secret123",
        ApiKeyMetadata(
            key_id="k1",
            tenant_id=tenant_id,
            name="new-key",
            prefix="ret_live_abc",
            role="admin",
            status="active",
            created_at="2026-01-01T00:00:00",
        ),
    )
    response = client.post(
        f"/v1/admin/tenants/{tenant_id}/api-keys",
        json={"name": "new-key", "role": "admin"},
        headers=auth_header,
    )
    assert response.status_code == 201
    body = response.json()
    assert body["keyId"] == "k1"
    assert body["role"] == "admin"


@patch("src.main.identity_provider.revoke_api_key", autospec=True)
def test_admin_revoke_api_key(mock_revoke, tenant_id, key_id) -> None:
    """DELETE /v1/admin/tenants/{id}/api-keys/{keyId} revokes and returns status."""
    mock_revoke.return_value = True
    response = client.delete(
        f"/v1/admin/tenants/{tenant_id}/api-keys/{key_id}",
        headers=auth_header,
    )
    assert response.status_code == 200
    assert response.json() == {"status": "revoked", "keyId": key_id}


@patch("src.main.identity_provider.revoke_api_key", autospec=True)
def test_admin_revoke_api_key_not_found(mock_revoke, tenant_id) -> None:
    """DELETE returns 404 when API key not found."""
    mock_revoke.return_value = False
    response = client.delete(
        f"/v1/admin/tenants/{tenant_id}/api-keys/{uuid.uuid4()}",
        headers=auth_header,
    )
    assert response.status_code == 404


# ── Config Endpoints ──────────────────────────────────────────────────────────


@patch("src.main.config_service.get_tenant_config", autospec=True)
def test_admin_get_tenant_config(mock_get, tenant_id) -> None:
    """GET /v1/admin/tenants/{id}/config returns config."""
    from src.domain.abstractions.config import TenantConfiguration

    mock_get.return_value = TenantConfiguration(tenant_id=tenant_id)
    response = client.get(
        f"/v1/admin/tenants/{tenant_id}/config",
        headers=auth_header,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["tenant_id"] == tenant_id  # snake_case in response model


@patch("src.main.config_service.update_tenant_config", autospec=True)
def test_admin_update_tenant_config(mock_update, tenant_id) -> None:
    """PUT /v1/admin/tenants/{id}/config updates and returns status."""
    mock_update.return_value = None
    response = client.put(
        f"/v1/admin/tenants/{tenant_id}/config",
        json={"tenantId": tenant_id, "activeModel": "claude-3"},
        headers=auth_header,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "updated"


# ── Document Endpoints ─────────────────────────────────────────────────────


@patch("src.main.document_repository.list_documents", new_callable=AsyncMock)
def test_admin_list_documents(mock_list, tenant_id) -> None:
    """GET /v1/admin/tenants/{id}/documents returns document list."""
    from src.domain.abstractions.ingestion import Document

    now = datetime.now()
    mock_list.return_value = [
        Document(
            document_id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            filename="report.pdf",
            file_size=2048,
            mime_type="application/pdf",
            status="completed",
            created_at=now.isoformat(),
            updated_at=now.isoformat(),
            file_hash="abc",
            storage_path="/tmp/doc",
        )
    ]
    response = client.get(
        f"/v1/admin/tenants/{tenant_id}/documents", headers=auth_header
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["filename"] == "report.pdf"
    assert body[0]["fileSize"] == 2048
    assert body[0]["status"] == "completed"


@patch("src.main.document_repository.list_documents", new_callable=AsyncMock)
def test_admin_list_documents_empty(mock_list, tenant_id) -> None:
    """GET /v1/admin/tenants/{id}/documents returns empty list."""
    mock_list.return_value = []
    response = client.get(
        f"/v1/admin/tenants/{tenant_id}/documents", headers=auth_header
    )
    assert response.status_code == 200
    assert response.json() == []


@patch("src.adapters.ingestion.dispatcher.dispatch_ingestion", new_callable=AsyncMock)
@patch("src.adapters.ingestion.dispatcher.reserve_ingestion_slot")
@patch("src.main.document_repository.create_document", new_callable=AsyncMock)
@patch("src.main.local_storage.save_file", new_callable=AsyncMock)
@patch("src.main.document_repository.find_by_hash", new_callable=AsyncMock)
def test_admin_upload_document(
    mock_find, mock_save, mock_create, mock_reserve, mock_dispatch, tenant_id
) -> None:
    """POST /v1/admin/tenants/{id}/documents uploads file and kicks off Celery task."""
    mock_find.return_value = None
    mock_save.return_value = "/tmp/fake_storage/report.pdf"

    file_content = b"fake PDF file content"
    files = {"file": ("report.pdf", file_content, "application/pdf")}

    response = client.post(
        f"/v1/admin/tenants/{tenant_id}/documents", headers=auth_header, files=files
    )

    assert response.status_code == 202
    body = response.json()
    assert "documentId" in body
    assert body["status"] == "pending"
    assert "fileHash" in body

    mock_find.assert_called_once_with(tenant_id, mock_find.call_args[0][1])
    mock_save.assert_called_once_with(tenant_id, "report.pdf", file_content)
    mock_create.assert_called_once()
    mock_dispatch.assert_awaited_once()
    dispatch_kwargs = mock_dispatch.await_args.kwargs
    assert dispatch_kwargs["document_id"] == body["documentId"]
    assert dispatch_kwargs["tenant_id"] == tenant_id
    assert dispatch_kwargs["storage_path"] == "/tmp/fake_storage/report.pdf"
    assert dispatch_kwargs["mime_type"] == "application/pdf"


@patch("src.main.local_storage.delete_file", new_callable=AsyncMock)
@patch("src.main.document_repository.soft_delete", new_callable=AsyncMock)
def test_admin_delete_document(mock_delete_db, mock_delete_storage, tenant_id) -> None:
    """DELETE /v1/admin/tenants/{id}/documents/{doc_id} deletes document from DB and storage."""
    doc_id = str(uuid.uuid4())
    mock_delete_db.return_value = "/tmp/fake_storage/report.pdf"

    response = client.delete(
        f"/v1/admin/tenants/{tenant_id}/documents/{doc_id}", headers=auth_header
    )

    assert response.status_code == 200
    assert response.json() == {"status": "deleted", "documentId": doc_id}

    mock_delete_db.assert_called_once_with(tenant_id, doc_id)
    mock_delete_storage.assert_called_once_with("/tmp/fake_storage/report.pdf")


@patch("src.main.document_repository.soft_delete", new_callable=AsyncMock)
def test_admin_delete_document_not_found(mock_delete_db, tenant_id) -> None:
    """DELETE /v1/admin/tenants/{id}/documents/{doc_id} returns 404 if document doesn't exist."""
    doc_id = str(uuid.uuid4())
    mock_delete_db.return_value = None

    response = client.delete(
        f"/v1/admin/tenants/{tenant_id}/documents/{doc_id}", headers=auth_header
    )

    assert response.status_code == 404
    assert "Document not found" in response.text


@patch("src.adapters.database.admin_repository.tenant_session")
def test_admin_platform_stats(mock_session_ctx) -> None:
    """GET /v1/admin/platform/stats returns aggregated platform statistics."""
    mock_session = AsyncMock()
    mock_session_ctx.return_value.__aenter__.return_value = mock_session

    mock_scalar = MagicMock()
    mock_scalar.scalar.return_value = 5
    mock_session.execute.return_value = mock_scalar

    response = client.get("/v1/admin/platform/stats", headers=auth_header)
    assert response.status_code == 200
    body = response.json()
    assert "tenants" in body
    assert body["tenants"]["total"] == 5
    assert body["documents"]["total"] == 5
    assert body["chunks"]["total"] == 5


@patch("src.routers.admin_telemetry.admin_repository.get_platform_stats", new_callable=AsyncMock)
@patch("src.main.os.path.exists")
@patch("shutil.rmtree")
@patch("src.adapters.database.admin_repository.tenant_session")
def test_admin_platform_reset(
    mock_session_ctx, mock_rmtree, mock_exists, mock_stats
) -> None:
    """POST /v1/admin/platform/reset clears all non-system tenants and storage files."""
    mock_stats.return_value = {"tenants": 1, "documents": 2, "chunks": 3}
    mock_session = AsyncMock()
    mock_session_ctx.return_value.__aenter__.return_value = mock_session

    mock_result = MagicMock()
    mock_session.execute.return_value = mock_result
    fake_tenant = SimpleNamespace(
        tenant_id=uuid.UUID("11111111-1111-1111-1111-111111111111")
    )
    mock_result.scalars.return_value.all.return_value = [fake_tenant]
    mock_exists.return_value = True

    response = client.post(
        "/v1/admin/platform/reset",
        headers=auth_header,
        json={"confirm": "RESET"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "success"
    assert response.json()["rowCountsBefore"]["chunks"] == 3

    mock_session.delete.assert_called_once_with(fake_tenant)
    mock_rmtree.assert_called()


@patch("src.routers.admin_telemetry.admin_repository.reset_platform", new_callable=AsyncMock)
def test_admin_platform_reset_requires_confirmation(mock_reset) -> None:
    """A reset request without confirm=RESET must be rejected."""
    response = client.post(
        "/v1/admin/platform/reset",
        headers=auth_header,
        json={"confirm": "definitely-not-reset"},
    )

    assert response.status_code == 400
    assert "RESET" in response.json()["detail"]
    mock_reset.assert_not_awaited()


# ── Prompt Template Endpoints ──────────────────────────────────────────────


@patch("src.main.template_registry.list_templates", autospec=True)
def test_admin_list_prompts(mock_list, tenant_id) -> None:
    """GET /v1/admin/tenants/{id}/prompts returns prompt list."""
    mock_list.return_value = [
        PromptTemplate(
            name="qa", content="Answer the question.", is_system_prompt=True
        ),
        PromptTemplate(name="chat", content="Chat with user.", is_system_prompt=False),
    ]
    response = client.get(
        f"/v1/admin/tenants/{tenant_id}/prompts",
        headers=auth_header,
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 2
    assert body[0]["name"] == "qa"
    assert body[0]["isSystemPrompt"] is True


@patch("src.main.template_registry.list_templates", autospec=True)
def test_admin_list_prompts_empty(mock_list, tenant_id) -> None:
    """GET /v1/admin/tenants/{id}/prompts returns empty list."""
    mock_list.return_value = []
    response = client.get(
        f"/v1/admin/tenants/{tenant_id}/prompts",
        headers=auth_header,
    )
    assert response.status_code == 200
    assert response.json() == []


@patch("src.main.template_registry.get_template", autospec=True)
@patch("src.main.template_registry.save_template", autospec=True)
def test_admin_create_prompt(mock_save, mock_get, tenant_id) -> None:
    """POST /v1/admin/tenants/{id}/prompts creates and returns 201."""
    mock_get.return_value = None
    response = client.post(
        f"/v1/admin/tenants/{tenant_id}/prompts",
        json={
            "name": "my-prompt",
            "content": "Hello {name}",
            "is_system_prompt": False,
        },
        headers=auth_header,
    )
    assert response.status_code == 201
    assert response.json() == {"name": "my-prompt", "status": "created"}
    mock_save.assert_awaited_once()


@patch("src.main.template_registry.get_template", autospec=True)
def test_admin_create_prompt_duplicate(mock_get, tenant_id) -> None:
    """POST /v1/admin/tenants/{id}/prompts returns 409 on duplicate name."""
    mock_get.return_value = PromptTemplate(name="dup", content="exists")
    response = client.post(
        f"/v1/admin/tenants/{tenant_id}/prompts",
        json={"name": "dup", "content": "anything"},
        headers=auth_header,
    )
    assert response.status_code == 409


@patch("src.main.template_registry.get_template", autospec=True)
def test_admin_get_prompt(mock_get, tenant_id) -> None:
    """GET /v1/admin/tenants/{id}/prompts/{name} returns prompt."""
    mock_get.return_value = PromptTemplate(
        name="greeting",
        content="Hi {name}!",
        is_system_prompt=False,
    )
    response = client.get(
        f"/v1/admin/tenants/{tenant_id}/prompts/greeting",
        headers=auth_header,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "greeting"
    assert body["content"] == "Hi {name}!"
    assert body["isSystemPrompt"] is False


@patch("src.main.template_registry.get_template", autospec=True)
def test_admin_get_prompt_not_found(mock_get, tenant_id) -> None:
    """GET /v1/admin/tenants/{id}/prompts/{name} returns 404."""
    mock_get.return_value = None
    response = client.get(
        f"/v1/admin/tenants/{tenant_id}/prompts/missing",
        headers=auth_header,
    )
    assert response.status_code == 404


@patch("src.main.template_registry.get_template", autospec=True)
@patch("src.main.template_registry.save_template", autospec=True)
def test_admin_update_prompt(mock_save, mock_get, tenant_id) -> None:
    """PUT /v1/admin/tenants/{id}/prompts/{name} updates and returns status."""
    mock_get.return_value = PromptTemplate(name="old", content="old")
    response = client.put(
        f"/v1/admin/tenants/{tenant_id}/prompts/old",
        json={"name": "old", "content": "new content", "is_system_prompt": False},
        headers=auth_header,
    )
    assert response.status_code == 200
    assert response.json() == {"name": "old", "status": "updated"}
    mock_save.assert_awaited_once()


@patch("src.main.template_registry.get_template", autospec=True)
def test_admin_update_prompt_not_found(mock_get, tenant_id) -> None:
    """PUT /v1/admin/tenants/{id}/prompts/{name} returns 404."""
    mock_get.return_value = None
    response = client.put(
        f"/v1/admin/tenants/{tenant_id}/prompts/missing",
        json={"name": "missing", "content": "nope"},
        headers=auth_header,
    )
    assert response.status_code == 404


@patch("src.main.template_registry.delete_template", autospec=True)
def test_admin_delete_prompt(mock_delete, tenant_id) -> None:
    """DELETE /v1/admin/tenants/{id}/prompts/{name} deletes and returns status."""
    mock_delete.return_value = True
    response = client.delete(
        f"/v1/admin/tenants/{tenant_id}/prompts/to-delete",
        headers=auth_header,
    )
    assert response.status_code == 200
    assert response.json() == {"name": "to-delete", "status": "deleted"}


@patch("src.main.template_registry.delete_template", autospec=True)
def test_admin_delete_prompt_not_found(mock_delete, tenant_id) -> None:
    """DELETE /v1/admin/tenants/{id}/prompts/{name} returns 404."""
    mock_delete.return_value = False
    response = client.delete(
        f"/v1/admin/tenants/{tenant_id}/prompts/missing",
        headers=auth_header,
    )
    assert response.status_code == 404


@patch("src.main.inference_orchestrator.prompt_builder.build_messages", autospec=True)
def test_admin_preview_prompt(mock_build, tenant_id) -> None:
    """POST /v1/admin/tenants/{id}/prompts/preview returns rendered messages."""
    mock_build.return_value = [
        SimpleNamespace(role="system", content="You are a helpful assistant."),
        SimpleNamespace(role="user", content="What is Paris?"),
    ]
    response = client.post(
        f"/v1/admin/tenants/{tenant_id}/prompts/preview",
        json={"name": "default", "query": "What is Paris?"},
        headers=auth_header,
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["messages"]) == 2
    assert body["messages"][0]["role"] == "system"
    assert body["messages"][1]["content"] == "What is Paris?"


@patch("src.main.inference_orchestrator.prompt_builder.build_messages", autospec=True)
def test_admin_preview_prompt_not_found(mock_build, tenant_id) -> None:
    """POST /v1/admin/tenants/{id}/prompts/preview returns 404 for missing template."""
    mock_build.side_effect = PromptTemplateNotFoundError(tenant_id, "missing")
    response = client.post(
        f"/v1/admin/tenants/{tenant_id}/prompts/preview",
        json={"name": "missing", "query": "hello"},
        headers=auth_header,
    )
    assert response.status_code == 404


# ── Audit Log Endpoints ────────────────────────────────────────────────────


@patch("src.main.audit_logger.list")
def test_admin_list_audit_logs(mock_list, tenant_id) -> None:
    """GET /v1/admin/audit-logs returns paginated audit entries."""
    mock_list.return_value = (
        [
            {
                "logId": "l1",
                "tenantId": tenant_id,
                "action": "tenant.created",
                "details": "Tenant created",
                "createdAt": "2026-01-01T00:00:00",
            }
        ],
        1,
    )
    response = client.get("/v1/admin/audit-logs", headers=auth_header)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["action"] == "tenant.created"


@patch("src.main.audit_logger.list")
def test_admin_list_audit_logs_empty(mock_list, tenant_id) -> None:
    """GET /v1/admin/audit-logs returns empty list."""
    mock_list.return_value = ([], 0)
    response = client.get("/v1/admin/audit-logs", headers=auth_header)
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0}


@patch("src.main.audit_logger.list")
def test_admin_list_audit_logs_filtered(mock_list, tenant_id) -> None:
    """GET /v1/admin/audit-logs passes query params to repository."""
    mock_list.return_value = ([], 0)
    client.get(
        f"/v1/admin/audit-logs?tenantId={tenant_id}&action=tenant.created&limit=10&offset=5",
        headers=auth_header,
    )
    mock_list.assert_awaited_once_with(
        tenant_id=tenant_id,
        action="tenant.created",
        limit=10,
        offset=5,
    )


@patch("src.scripts.ingest_self.main", new_callable=AsyncMock)
def test_admin_reindex_codebase_success(mock_ingest_main) -> None:
    """POST /v1/admin/tenants/{id}/reindex succeeds with 202 for System Tenant."""
    system_tenant = "00000000-0000-0000-0000-000000000000"
    response = client.post(
        f"/v1/admin/tenants/{system_tenant}/reindex",
        headers=auth_header,
    )
    assert response.status_code == 202
    assert response.json()["status"] == "accepted"


def test_admin_reindex_codebase_invalid_tenant() -> None:
    """POST /v1/admin/tenants/{id}/reindex returns 400 for non-system tenant."""
    other_tenant = "11111111-1111-1111-1111-111111111111"
    response = client.post(
        f"/v1/admin/tenants/{other_tenant}/reindex",
        headers=auth_header,
    )
    assert response.status_code == 400
    assert "only supported for the System Tenant" in response.json()["detail"]


def test_admin_reindex_codebase_unauthorized() -> None:
    """POST /v1/admin/tenants/{id}/reindex returns 401 without admin auth."""
    system_tenant = "00000000-0000-0000-0000-000000000000"
    response = client.post(
        f"/v1/admin/tenants/{system_tenant}/reindex",
    )
    assert response.status_code == 401


@patch("src.routers.admin_tenants.session_repo.list_sessions", new_callable=AsyncMock)
def test_admin_list_chat_sessions(mock_list, tenant_id: str) -> None:
    """GET /v1/admin/tenants/{id}/chat/sessions returns sessions summary."""
    from src.domain.abstractions.inference import ChatSessionSummary

    mock_list.return_value = [
        ChatSessionSummary(
            session_id="sess-123",
            tenant_id=tenant_id,
            created_at="2026-10-24T12:00:00",
            message_count=4,
            first_message_snippet="Hello scoping copilot",
            last_message_snippet="Here is your blueprint",
        )
    ]
    response = client.get(
        f"/v1/admin/tenants/{tenant_id}/chat/sessions",
        headers=auth_header,
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["session_id"] == "sess-123"
    assert data[0]["message_count"] == 4


@patch("src.routers.admin_tenants.session_repo.get_messages", new_callable=AsyncMock)
def test_admin_get_chat_session_messages(mock_msgs, tenant_id: str) -> None:
    """GET /v1/admin/tenants/{id}/chat/sessions/{sessionId}/messages returns message list."""
    from src.domain.abstractions.inference import ChatMessage

    mock_msgs.return_value = [
        ChatMessage(role="user", content="I need a SaaS platform", created_at="2026-10-24T12:00:00"),
        ChatMessage(role="assistant", content="We recommend Full-Stack SaaS MVP", created_at="2026-10-24T12:00:05"),
    ]
    response = client.get(
        f"/v1/admin/tenants/{tenant_id}/chat/sessions/sess-123/messages",
        headers=auth_header,
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["role"] == "user"
    assert data[0]["created_at"] == "2026-10-24T12:00:00"
    assert data[1]["role"] == "assistant"
    assert data[1]["created_at"] == "2026-10-24T12:00:05"


@patch("src.routers.admin_tenants.session_repo.get_messages", new_callable=AsyncMock)
def test_admin_get_chat_session_messages_invalid_uuid(mock_msgs, tenant_id: str) -> None:
    """GET /v1/admin/tenants/{id}/chat/sessions/{sessionId}/messages returns 400 on ValueError."""
    mock_msgs.side_effect = ValueError("badly formed hexadecimal UUID string")
    response = client.get(
        f"/v1/admin/tenants/{tenant_id}/chat/sessions/not-a-uuid/messages",
        headers=auth_header,
    )
    assert response.status_code == 400
    assert "Invalid tenant or session ID format" in response.json()["detail"]

