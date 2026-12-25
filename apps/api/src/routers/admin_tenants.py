"""Admin API routes."""

import hashlib
import logging
import os
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

logger = logging.getLogger(__name__)

import httpx
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from src.adapters.api.security import verify_admin_key, verify_tenant_or_admin
from src.config import settings
from src.container import (
    audit_logger,
    compliance_certificate_service,
    config_service,
    dispatcher,
    document_repository,
    hard_purge_service,
    inference_orchestrator,
    ingest_file_sync,
    local_storage,
    pii_anonymizer,
    retention_worker,
    search_service,
    session_repo,
    template_registry,
    tenant_registry,
)
from src.domain.abstractions.compliance import (
    ComplianceCertificateDTO,
    ComplianceVerificationResponse,
    MaskingMode,
    PiiCategory,
    PiiRedactionRequest,
)
from src.domain.abstractions.config import TenantConfiguration
from src.domain.abstractions.connector import (
    ConnectorConfig,
    ConnectorSyncState,
)
from src.domain.abstractions.exceptions import PromptTemplateNotFoundError
from src.domain.abstractions.inference import PromptTemplate
from src.domain.abstractions.ingestion import Document
from src.domain.connectors.registry import ConnectorRegistry
from src.domain.ingestion.chunker_factory import ChunkerFactory
from src.schemas.admin import (
    ApplyPresetRequest,
    CreatePromptRequest,
    PreviewPromptRequest,
)
from src.schemas.chunking import (
    ChunkPreviewItem,
    ChunkPreviewRequest,
    ChunkPreviewResponse,
)
from src.schemas.connector import (
    ConnectorManifestResponse,
    ConnectorSyncResponse,
    CreateConnectorRequest,
    UpdateConnectorRequest,
)
from src.schemas.document import DocumentResponse
from src.schemas.tenant import TenantListItem

router = APIRouter()

@router.get(
    "/tenants",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_list_tenants(
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
    cursor: str | None = None,
) -> Any:
    if cursor is not None:
        query_cursor = cursor if cursor != "" else None
        items, next_cursor, has_more = await tenant_registry.list_tenants_cursor(
            search=search, limit=limit, cursor=query_cursor
        )
        return {
            "items": [
                TenantListItem(
                    tenantId=str(t.tenant_id),
                    name=t.name,
                    status=t.status,
                    tier=t.tier,
                    createdAt=t.created_at,
                )
                for t in items
            ],
            "pagination": {
                "nextCursor": next_cursor,
                "limit": limit,
                "hasMore": has_more,
            },
        }
    else:
        tenants, total = await tenant_registry.list_tenants(
            search=search, limit=limit, offset=offset
        )
        return {
            "items": [
                TenantListItem(
                    tenantId=str(t.tenant_id),
                    name=t.name,
                    status=t.status,
                    tier=t.tier,
                    createdAt=t.created_at,
                )
                for t in tenants
            ],
            "total": total,
        }


@router.get(
    "/tenants/{tenantId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_get_tenant(tenantId: str) -> dict:
    tenant = await tenant_registry.get_tenant(tenantId)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found.")
    return {
        "tenantId": str(tenant.tenant_id),
        "name": tenant.name,
        "status": tenant.status,
        "tier": tenant.tier,
        "createdAt": tenant.created_at,
    }


class TenantUpdateRequest(BaseModel):
    tier: str | None = None
    is_active: bool | None = None


@router.patch(
    "/tenants/{tenantId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_update_tenant(tenantId: str, payload: TenantUpdateRequest) -> dict:
    updated = await tenant_registry.update_tenant(
        tenantId, tier=payload.tier, is_active=payload.is_active
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Tenant not found.")
    await config_service.invalidate_tenant_cache(tenantId)
    await audit_logger.write(
        tenantId,
        "tenant.updated",
        f"Tenant updated (tier={updated.tier}, status={updated.status})",
    )
    return {
        "tenantId": str(updated.tenant_id),
        "name": updated.name,
        "status": updated.status,
        "tier": updated.tier,
        "createdAt": updated.created_at,
    }


@router.delete(
    "/tenants/{tenantId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_deactivate_tenant(tenantId: str) -> dict[str, str]:
    found = await tenant_registry.deactivate_tenant(tenantId)
    if not found:
        raise HTTPException(status_code=404, detail="Tenant not found.")
    await audit_logger.write(tenantId, "tenant.deactivated", "Tenant deactivated")
    return {"status": "deactivated", "tenantId": tenantId}


@router.get(
    "/tenants/{tenantId}/documents",
    status_code=status.HTTP_200_OK,
    response_model=list[DocumentResponse],
    dependencies=[Depends(verify_admin_key)],
)
async def admin_list_documents(tenantId: str) -> list[DocumentResponse]:
    docs = await document_repository.list_documents(tenantId, bypass_rls=True)
    return [
        DocumentResponse(
            documentId=d.document_id,
            filename=d.filename,
            fileSize=d.file_size,
            mimeType=d.mime_type,
            status=d.status,
            createdAt=d.created_at,
            updatedAt=d.updated_at,
        )
        for d in docs
    ]


@router.post(
    "/tenants/{tenantId}/documents",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_upload_document(
    tenantId: str,
    file: UploadFile = File(...),
) -> dict:
    content = await file.read()
    file_hash = hashlib.sha256(content).hexdigest()

    existing = await document_repository.find_by_hash(tenantId, file_hash)
    if existing:
        return {
            "documentId": existing.document_id,
            "status": "pending",
            "fileHash": file_hash,
            "createdAt": existing.created_at,
        }

    storage_path = await local_storage.save_file(tenantId, file.filename, content)

    try:
        dispatcher.reserve_ingestion_slot()
    except dispatcher.IngestionSaturatedError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc

    doc_id = str(uuid.uuid4())
    now = datetime.now(UTC).isoformat()
    doc = Document(
        document_id=doc_id,
        tenant_id=tenantId,
        filename=file.filename,
        file_hash=file_hash,
        storage_path=storage_path,
        file_size=len(content),
        mime_type=file.content_type or "application/octet-stream",
        status="PENDING",
        created_at=now,
        updated_at=now,
    )
    try:
        await document_repository.create_document(tenantId, doc)
    except Exception:
        dispatcher.release_ingestion_slot()
        raise

    try:
        await dispatcher.dispatch_ingestion(
            document_id=doc_id,
            tenant_id=tenantId,
            storage_path=storage_path,
            file_content=content,
            filename=file.filename,
            mime_type=file.content_type or "application/octet-stream",
            file_hash=file_hash,
        )
    except dispatcher.IngestionSaturatedError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc

    return {
        "documentId": str(doc_id),
        "status": "pending",
        "fileHash": file_hash,
        "createdAt": doc.created_at,
    }


@router.post(
    "/tenants/{tenantId}/documents/ingest",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_tenant_or_admin)],
)
@router.post(
    "/tenants/{tenantId}/documents/upload",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_tenant_or_admin)],
)
async def admin_ingest_document_sync(
    tenantId: str,
    file: UploadFile = File(...),
) -> dict:
    content = await file.read()
    file_hash = hashlib.sha256(content).hexdigest()
    doc_id = str(uuid.uuid4())

    result = await ingest_file_sync(
        tenant_id=tenantId,
        document_id=doc_id,
        filename=file.filename,
        file_content=content,
        file_hash=file_hash,
        mime_type=file.content_type or "application/octet-stream",
        embedder=search_service.embedder,
    )

    return {
        "documentId": result.document_id,
        "status": "indexed",
        "fileHash": file_hash,
        "chunksIndexed": result.chunk_count,
    }


@router.post(
    "/tenants/{tenantId}/documents/{documentId}/process",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_process_document(
    tenantId: str,
    documentId: str,
    target_engine: Literal["laptop", "oracle", "auto"] = Query(
        "auto", alias="targetEngine"
    ),
) -> dict:
    doc = await document_repository.get_document(tenantId, documentId)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    doc.status = "PROCESSING"
    await document_repository.create_document(tenantId, doc)

    file_content = await local_storage.read_file(doc.storage_path)
    if file_content is None and settings.REMOTE_STORAGE_API_URL:
        try:
            remote_url = f"{settings.REMOTE_STORAGE_API_URL.rstrip('/')}/v1/admin/tenants/{tenantId}/documents/{documentId}/file"
            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.get(
                    remote_url,
                    headers={"X-Admin-Master-Key": settings.ADMIN_MASTER_KEY},
                )
                if res.status_code == 200:
                    file_content = res.content
        except Exception as exc:
            logger.warning(
                f"Remote storage download failed for document '{documentId}' on tenant '{tenantId}': {exc}"
            )

    if file_content is None:
        doc.status = "FAILED"
        await document_repository.create_document(tenantId, doc)
        raise HTTPException(
            status_code=404,
            detail="Document file not found on local disk or remote storage.",
        )

    try:
        result = await ingest_file_sync(
            tenant_id=tenantId,
            document_id=documentId,
            filename=doc.filename,
            file_content=file_content,
            file_hash=doc.file_hash,
            mime_type=doc.mime_type,
            embedder=search_service.embedder,
        )
        doc.status = "INDEXED"
        await document_repository.create_document(tenantId, doc)
        return {
            "documentId": documentId,
            "status": "indexed",
            "chunksIndexed": result.chunk_count,
            "targetEngine": target_engine,
        }
    except Exception as err:
        doc.status = "FAILED"
        await document_repository.create_document(tenantId, doc)
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {err}") from err


@router.delete(
    "/tenants/{tenantId}/documents/{documentId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_delete_document(tenantId: str, documentId: str) -> dict[str, str]:
    storage_path = await document_repository.soft_delete(tenantId, documentId)
    if storage_path is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    await local_storage.delete_file(storage_path)
    return {"status": "deleted", "documentId": documentId}


@router.get(
    "/tenants/{tenantId}/documents/{documentId}/download",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_get_document_download_url(
    tenantId: str, documentId: str
) -> dict[str, str]:
    doc = await document_repository.get_document(tenantId, documentId, bypass_rls=True)
    if not doc or str(doc.tenant_id) != tenantId:
        raise HTTPException(status_code=404, detail="Document not found.")

    if settings.STORAGE_PROVIDER == "s3" and hasattr(
        local_storage, "generate_presigned_url"
    ):
        try:
            url = await local_storage.generate_presigned_url(doc.storage_path)
            return {"downloadUrl": url}
        except Exception as e:
            raise HTTPException(
                status_code=500, detail=f"Failed to generate pre-signed URL: {e!s}"
            ) from e
    else:
        return {
            "downloadUrl": f"/v1/admin/tenants/{tenantId}/documents/{documentId}/file"
        }


@router.get(
    "/tenants/{tenantId}/documents/{documentId}/file",
    dependencies=[Depends(verify_admin_key)],
)
async def admin_download_document_file(tenantId: str, documentId: str) -> FileResponse:
    doc = await document_repository.get_document(tenantId, documentId, bypass_rls=True)
    if not doc or str(doc.tenant_id) != tenantId:
        raise HTTPException(status_code=404, detail="Document not found.")

    if not os.path.exists(doc.storage_path):
        raise HTTPException(
            status_code=404, detail="Physical file not found on local storage."
        )

    return FileResponse(
        path=doc.storage_path,
        filename=doc.filename,
        media_type=doc.mime_type,
    )


@router.get(
    "/tenants/{tenantId}/config",
    status_code=status.HTTP_200_OK,
    response_model=TenantConfiguration,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_get_tenant_config(tenantId: str) -> TenantConfiguration:
    return await config_service.get_tenant_config(tenantId)


@router.put(
    "/tenants/{tenantId}/config",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_update_tenant_config(
    tenantId: str, payload: TenantConfiguration
) -> dict[str, str]:
    await config_service.update_tenant_config(tenantId, payload)
    await audit_logger.write(tenantId, "config.updated", "Tenant configuration updated")
    return {"tenantId": tenantId, "status": "updated"}


@router.post(
    "/tenants/{tenantId}/config/apply-preset",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def apply_industry_preset(
    tenantId: str,
    payload: ApplyPresetRequest,
) -> dict[str, str]:
    from src.domain.config.presets import get_preset_config

    preset_data = get_preset_config(payload.preset)
    if not preset_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Preset '{payload.preset}' not found. Available: legal, hr, medical, finance",
        )

    current_config = await config_service.get_tenant_config(tenantId)
    config_dict = current_config.model_dump()

    def _deep_merge(target: dict, source: dict):
        for k, v in source.items():
            if isinstance(v, dict) and k in target and isinstance(target[k], dict):
                _deep_merge(target[k], v)
            else:
                target[k] = v

    _deep_merge(config_dict, preset_data)

    try:
        updated_config = TenantConfiguration.model_validate(config_dict)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Failed to merge preset: {e!s}",
        ) from e

    await config_service.update_tenant_config(tenantId, updated_config)
    await audit_logger.write(
        tenantId,
        "config.preset_applied",
        f"Preset {payload.preset} applied to configuration",
    )
    return {"tenantId": tenantId, "preset": payload.preset, "status": "applied"}


@router.get(
    "/tenants/{tenantId}/prompts",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_list_prompts(tenantId: str) -> list[dict]:
    templates = await template_registry.list_templates(tenantId, bypass_rls=True)
    return [
        {
            "name": t.name,
            "content": t.content,
            "isSystemPrompt": t.is_system_prompt,
            "isLocked": t.is_locked,
        }
        for t in templates
    ]


@router.post(
    "/tenants/{tenantId}/prompts",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_create_prompt(tenantId: str, payload: CreatePromptRequest) -> dict:
    existing = await template_registry.get_template(
        tenantId, payload.name, bypass_rls=True
    )
    if existing:
        raise HTTPException(status_code=409, detail="Prompt template already exists.")
    template = PromptTemplate(
        tenant_id=tenantId,
        name=payload.name,
        content=payload.content,
        is_system_prompt=payload.is_system_prompt,
        is_locked=payload.is_locked if payload.is_locked is not None else False,
    )
    await template_registry.save_template(tenantId, template, bypass_rls=True)
    return {"name": payload.name, "status": "created"}


@router.get(
    "/tenants/{tenantId}/prompts/{name}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_get_prompt(tenantId: str, name: str) -> dict:
    template = await template_registry.get_template(tenantId, name, bypass_rls=True)
    if not template:
        raise HTTPException(status_code=404, detail="Prompt template not found.")
    return {
        "name": template.name,
        "content": template.content,
        "isSystemPrompt": template.is_system_prompt,
        "isLocked": template.is_locked,
    }


@router.put(
    "/tenants/{tenantId}/prompts/{name}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_update_prompt(
    tenantId: str, name: str, payload: CreatePromptRequest
) -> dict:
    existing = await template_registry.get_template(tenantId, name, bypass_rls=True)
    if not existing:
        raise HTTPException(status_code=404, detail="Prompt template not found.")
    is_locked = payload.is_locked if payload.is_locked is not None else existing.is_locked
    template = PromptTemplate(
        tenant_id=tenantId,
        name=name,
        content=payload.content,
        is_system_prompt=payload.is_system_prompt,
        is_locked=is_locked,
    )
    await template_registry.save_template(tenantId, template, bypass_rls=True)
    return {"name": name, "status": "updated"}


@router.delete(
    "/tenants/{tenantId}/prompts/{name}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_delete_prompt(tenantId: str, name: str) -> dict[str, str]:
    found = await template_registry.delete_template(tenantId, name, bypass_rls=True)
    if not found:
        raise HTTPException(status_code=404, detail="Prompt template not found.")
    return {"name": name, "status": "deleted"}


@router.post(
    "/tenants/{tenantId}/prompts/preview",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_preview_prompt(tenantId: str, payload: PreviewPromptRequest) -> dict:
    try:
        messages = await inference_orchestrator.prompt_builder.build_messages(
            tenant_id=tenantId,
            query=payload.query,
            history=[],
            context_chunks=[
                {
                    "chunk_id": "demo",
                    "content": payload.context or "Sample context for preview.",
                }
            ],
            system_prompt_name=payload.name,
        )
    except PromptTemplateNotFoundError:
        raise HTTPException(
            status_code=404, detail="Prompt template not found."
        ) from None
    return {
        "messages": [{"role": m.role, "content": m.content} for m in messages],
    }


@router.post(
    "/tenants/{tenantId}/reindex",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_reindex_codebase(
    tenantId: str, background_tasks: BackgroundTasks
) -> dict[str, str]:
    if tenantId != "00000000-0000-0000-0000-000000000000":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Codebase reindexing is only supported for the System Tenant (00000000-0000-0000-0000-000000000000).",
        )

    from src.scripts.ingest_self import main as ingest_main

    background_tasks.add_task(ingest_main)

    return {
        "status": "accepted",
        "message": "Codebase reindexing started in the background.",
    }


@router.get(
    "/tenants/{tenantId}/chat/sessions",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_list_chat_sessions(
    tenantId: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> list[dict]:
    try:
        sessions = await session_repo.list_sessions(tenantId, limit=limit, offset=offset)
        return [s.model_dump() for s in sessions]
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid tenant ID format.",
        ) from err


@router.get(
    "/tenants/{tenantId}/chat/sessions/{sessionId}/messages",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_get_chat_session_messages(
    tenantId: str,
    sessionId: str,
) -> list[dict]:
    try:
        msgs = await session_repo.get_messages(tenantId, sessionId)
        return [m.model_dump() for m in msgs]
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid tenant or session ID format.",
        ) from err


class AnonymizeRequest(BaseModel):
    text: str
    types: list[str] | None = None
    categories: list[PiiCategory] | None = None
    masking_mode: MaskingMode = MaskingMode.REDACT
    custom_patterns: list[str] | None = None


@router.delete(
    "/tenants/{tenantId}/compliance/documents/{documentId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_hard_purge_document(tenantId: str, documentId: str) -> Any:
    certificate = await hard_purge_service.purge_document_with_certificate(
        tenant_id=tenantId,
        document_id=documentId,
        requester="admin_system",
        reason="Admin Hard Purge Document",
    )
    return {
        "status": "purged",
        "documentId": documentId,
        "stats": certificate.records_purged,
        "certificate": certificate.model_dump(),
    }


@router.post(
    "/tenants/{tenantId}/compliance/forget",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_forget_tenant(tenantId: str) -> Any:
    certificate = await hard_purge_service.purge_tenant_with_certificate(
        tenant_id=tenantId,
        requester="admin_system",
        reason="GDPR Article 17 Full Tenant Erasure",
    )
    return {
        "status": "tenant_purged",
        "tenantId": tenantId,
        "stats": certificate.records_purged,
        "certificate": certificate.model_dump(),
    }


@router.get(
    "/tenants/{tenantId}/compliance/certificates",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_get_compliance_certificates(
    tenantId: str,
) -> list[ComplianceCertificateDTO]:
    return await hard_purge_service.get_certificates(tenantId)


@router.get(
    "/compliance/verify/{certificateId}",
    status_code=status.HTTP_200_OK,
)
async def verify_compliance_certificate(
    certificateId: str,
) -> ComplianceVerificationResponse:
    cert = await hard_purge_service.get_certificate_by_id(certificateId)
    if not cert:
        return ComplianceVerificationResponse(
            certificate_id=certificateId,
            is_valid=False,
            audit_signature="",
            certificate=None,
            message="Certificate ID not found in compliance ledger.",
        )
    is_valid = compliance_certificate_service.verify_certificate(cert)
    return ComplianceVerificationResponse(
        certificate_id=certificateId,
        is_valid=is_valid,
        audit_signature=cert.sha256_audit_signature,
        certificate=cert,
        message="Cryptographic HMAC-SHA256 signature is authentic and untampered."
        if is_valid
        else "Cryptographic signature mismatch: certificate payload has been tampered.",
    )


@router.post(
    "/tenants/{tenantId}/compliance/anonymize",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_anonymize_text(tenantId: str, payload: AnonymizeRequest) -> Any:
    res = pii_anonymizer.redact(
        PiiRedactionRequest(
            text=payload.text,
            categories=payload.categories,
            masking_mode=payload.masking_mode,
            custom_patterns=payload.custom_patterns,
        )
    )
    return {
        "redacted_text": res.redacted_text,
        "original_length": res.original_length,
        "total_redacted": res.total_redacted,
        "entities_detected": [m.model_dump() for m in res.entities_detected],
    }


@router.post(
    "/tenants/{tenantId}/compliance/run-retention-purge",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_run_retention_purge(
    tenantId: str,
    retention_days: int = Query(default=90, ge=1),
) -> Any:
    res = await retention_worker.scan_and_purge_expired_documents(
        tenantId, retention_days
    )
    return {"status": "completed", "tenantId": tenantId, "result": res}


@router.get("/storage/internal/{path:path}")
async def serve_internal_storage(
    path: str,
    x_internal_key: str = Header(""),
) -> Response:
    if not x_internal_key or x_internal_key != settings.INTERNAL_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Invalid internal key."
        )
    content = await local_storage.read_file(path)
    if content is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="File not found."
        )
    return Response(content=content, media_type="application/octet-stream")


@router.post(
    "/tenants/{tenantId}/documents/chunk-preview",
    status_code=status.HTTP_200_OK,
    response_model=ChunkPreviewResponse,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_chunk_preview(
    tenantId: str,
    payload: ChunkPreviewRequest,
) -> ChunkPreviewResponse:
    """Dry-run sandbox text chunking split preview for auditor inspection."""
    chunker = ChunkerFactory.get_chunker(payload.strategy)
    items_data = chunker.split_text_with_offsets(
        text=payload.text,
        chunk_size=payload.chunk_size,
        chunk_overlap=payload.chunk_overlap,
    )

    items = [
        ChunkPreviewItem(
            chunkIndex=c["chunk_index"],
            content=c["content"],
            tokenCount=c["token_count"],
            charCount=c["char_count"],
            startCharIdx=c["start_char_idx"],
            endCharIdx=c["end_char_idx"],
            metaData=c["meta_data"],
        )
        for c in items_data
    ]

    total_tokens = sum(c.tokenCount for c in items)
    total_chars = len(payload.text)
    avg_tokens = (total_tokens / len(items)) if items else 0.0

    return ChunkPreviewResponse(
        totalChunks=len(items),
        totalTokens=total_tokens,
        totalChars=total_chars,
        avgChunkTokens=round(avg_tokens, 2),
        chunks=items,
    )


@router.get(
    "/connectors/manifests",
    status_code=status.HTTP_200_OK,
    response_model=ConnectorManifestResponse,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_list_connector_manifests() -> ConnectorManifestResponse:
    """Return catalog of all registered connector manifests and schemas."""
    manifests = ConnectorRegistry.list_manifests()
    return ConnectorManifestResponse(manifests=manifests, total=len(manifests))


@router.get(
    "/tenants/{tenantId}/connectors",
    status_code=status.HTTP_200_OK,
    response_model=list[ConnectorConfig],
    dependencies=[Depends(verify_admin_key)],
)
async def admin_list_connectors(tenantId: str) -> list[ConnectorConfig]:
    config = await config_service.get_tenant_config(tenantId)
    return config.connectors or []


@router.post(
    "/tenants/{tenantId}/connectors",
    status_code=status.HTTP_201_CREATED,
    response_model=ConnectorConfig,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_create_connector(
    tenantId: str,
    payload: CreateConnectorRequest,
) -> ConnectorConfig:
    config = await config_service.get_tenant_config(tenantId)
    conn_id = f"conn_{uuid.uuid4().hex[:8]}"
    now = datetime.now(UTC).isoformat()

    new_conn = ConnectorConfig(
        id=conn_id,
        name=payload.name,
        connector_type=payload.connector_type,
        status="idle",
        sync_interval_minutes=payload.sync_interval_minutes,
        configuration=payload.configuration,
        created_at=now,
        updated_at=now,
    )

    if not config.connectors:
        config.connectors = []
    config.connectors.append(new_conn)

    await config_service.update_tenant_config(tenantId, config)
    await audit_logger.write(
        tenantId,
        "connector.created",
        f"Created data connector '{payload.name}' ({conn_id})",
    )
    return new_conn


@router.get(
    "/tenants/{tenantId}/connectors/{connectorId}",
    status_code=status.HTTP_200_OK,
    response_model=ConnectorConfig,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_get_connector(tenantId: str, connectorId: str) -> ConnectorConfig:
    config = await config_service.get_tenant_config(tenantId)
    for conn in config.connectors or []:
        if conn.id == connectorId:
            return conn
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Connector '{connectorId}' not found.",
    )


@router.put(
    "/tenants/{tenantId}/connectors/{connectorId}",
    status_code=status.HTTP_200_OK,
    response_model=ConnectorConfig,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_update_connector(
    tenantId: str,
    connectorId: str,
    payload: UpdateConnectorRequest,
) -> ConnectorConfig:
    config = await config_service.get_tenant_config(tenantId)
    target: ConnectorConfig | None = None
    for conn in config.connectors or []:
        if conn.id == connectorId:
            target = conn
            break

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Connector '{connectorId}' not found.",
        )

    if payload.name is not None:
        target.name = payload.name
    if payload.sync_interval_minutes is not None:
        target.sync_interval_minutes = payload.sync_interval_minutes
    if payload.configuration is not None:
        target.configuration = payload.configuration
    if payload.status is not None:
        target.status = payload.status
    target.updated_at = datetime.now(UTC).isoformat()

    await config_service.update_tenant_config(tenantId, config)
    await audit_logger.write(
        tenantId, "connector.updated", f"Updated connector '{connectorId}'"
    )
    return target


@router.delete(
    "/tenants/{tenantId}/connectors/{connectorId}",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_delete_connector(tenantId: str, connectorId: str) -> dict[str, str]:
    config = await config_service.get_tenant_config(tenantId)
    orig_len = len(config.connectors or [])
    config.connectors = [c for c in (config.connectors or []) if c.id != connectorId]

    if len(config.connectors) == orig_len:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Connector '{connectorId}' not found.",
        )

    await config_service.update_tenant_config(tenantId, config)
    await audit_logger.write(
        tenantId, "connector.deleted", f"Deleted connector '{connectorId}'"
    )
    return {"status": "deleted", "connectorId": connectorId}


@router.post(
    "/tenants/{tenantId}/connectors/{connectorId}/sync",
    status_code=status.HTTP_200_OK,
    response_model=ConnectorSyncResponse,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_trigger_connector_sync(
    tenantId: str,
    connectorId: str,
) -> ConnectorSyncResponse:
    start_time = datetime.now(UTC)
    config = await config_service.get_tenant_config(tenantId)
    target: ConnectorConfig | None = None
    for conn in config.connectors or []:
        if conn.id == connectorId:
            target = conn
            break

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Connector '{connectorId}' not found.",
        )

    target.status = "syncing"
    await config_service.update_tenant_config(tenantId, config)

    try:
        connector = ConnectorRegistry.get_connector(target.connector_type)
        existing_sync_state = target.configuration.get("_sync_state")
        sync_state = (
            ConnectorSyncState(**existing_sync_state)
            if isinstance(existing_sync_state, dict)
            else ConnectorSyncState()
        )
        discovered, new_sync_state = await connector.fetch_incremental(
            target, sync_state
        )
        target.configuration["_sync_state"] = new_sync_state.model_dump()

        ingested_count = 0
        for doc in discovered:
            if doc.is_deleted:
                continue
            doc_metadata = {
                "allowed_users": doc.allowed_users,
                "allowed_groups": doc.allowed_groups,
                "is_public": doc.is_public,
                **doc.metadata,
            }
            await ingest_file_sync(
                tenant_id=tenantId,
                filename=doc.filename,
                content_bytes=doc.content.encode("utf-8"),
                mime_type=doc.mime_type,
                tags=["connector", target.connector_type, target.id],
                doc_metadata=doc_metadata,
            )
            ingested_count += 1

        end_time = datetime.now(UTC)
        duration_ms = (end_time - start_time).total_seconds() * 1000.0

        target.status = "idle"
        target.last_sync_at = end_time.isoformat()
        await config_service.update_tenant_config(tenantId, config)

        await audit_logger.write(
            tenantId,
            "connector.synced",
            f"Synced connector '{connectorId}' (Discovered: {len(discovered)}, Ingested: {ingested_count})",
        )

        return ConnectorSyncResponse(
            connectorId=connectorId,
            status="completed",
            documentsDiscovered=len(discovered),
            documentsIngested=ingested_count,
            durationMs=round(duration_ms, 2),
            message=f"Successfully synced {ingested_count} documents from {target.name}.",
        )
    except Exception as err:
        target.status = "failed"
        await config_service.update_tenant_config(tenantId, config)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Connector sync failed: {err!s}",
        ) from err


