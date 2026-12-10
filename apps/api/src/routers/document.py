"""Document management routes."""

import hashlib
import hmac
import json
import logging
import os
import re
import time
import uuid
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

from fastapi import (
    APIRouter,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    Response,
    Security,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse

from src.adapters.api.security import verify_scopes, verify_tenant_isolation
from src.adapters.cache.config_cache import redis_client
from src.adapters.telemetry.rate_limiter_dep import rate_limit
from src.config import settings
from src.container import (
    config_service,
    dispatcher,
    document_repository,
    inference_orchestrator,
    ingest_file_sync,
    local_storage,
    quota_service,
)
from src.domain.abstractions.inference import ChatMessage, InferenceRequest
from src.domain.abstractions.ingestion import Document
from src.schemas.document import (
    DocumentResponse,
    ExtractRequest,
    ExtractResponse,
    RawDocumentRequest,
    RawDocumentResponse,
)

router = APIRouter(tags=["Documents"])


async def _check_idempotency(tenantId: str, key: str) -> dict | None:
    if redis_client is None:
        return None
    redis_key = f"idempotency:{tenantId}:{key}"
    cached = await redis_client.get(redis_key)
    if cached:
        return json.loads(cached)
    return None


async def _cache_idempotency(tenantId: str, key: str, payload: dict) -> None:
    if redis_client is None:
        return
    redis_key = f"idempotency:{tenantId}:{key}"
    await redis_client.setex(redis_key, 86400, json.dumps(payload))


@router.post(
    "/v1/tenants/{tenantId}/documents",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["document:write"]),
        Depends(rate_limit(scope="ingest", max_requests=20)),
    ],
)
async def upload_document(
    tenantId: str,
    response: Response,
    file: UploadFile = File(...),
    collection_id: str | None = Query(None, alias="collectionId"),
    x_idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
) -> dict:
    """Upload and schedule document text chunking extraction pipeline."""
    if x_idempotency_key:
        cached = await _check_idempotency(tenantId, x_idempotency_key)
        if cached:
            return cached

    # Reject oversized uploads before reading them into memory (defense in depth:
    # the post-read check below covers clients that omit Content-Length).
    if file.size is not None and file.size > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {settings.MAX_UPLOAD_BYTES} bytes.",
        )

    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {settings.MAX_UPLOAD_BYTES} bytes.",
        )
    file_hash = hashlib.sha256(content).hexdigest()

    # Quota Verification (Hard 402 exception / Soft Warning header)
    tenant_config = await config_service.get_tenant_config(tenantId)
    soft_warning = await quota_service.check_storage_quota(
        tenant_id=tenantId,
        new_file_size=len(content),
        config=tenant_config,
    )
    if soft_warning:
        response.headers["X-Quota-Warning"] = soft_warning

    existing = await document_repository.find_by_hash(tenantId, file_hash)
    if existing:
        response_payload = {
            "documentId": existing.document_id,
            "collectionId": existing.collection_id,
            "status": "pending",
            "fileHash": file_hash,
            "createdAt": existing.created_at,
        }
        if x_idempotency_key:
            await _cache_idempotency(tenantId, x_idempotency_key, response_payload)
        return response_payload

    storage_path = await local_storage.save_file(tenantId, file.filename, content)

    # Reserve ingestion capacity before the document row exists so a saturated
    # Lite-mode queue returns 503 without leaving an orphan PENDING document.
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
        collection_id=collection_id,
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

    response_payload = {
        "documentId": str(doc_id),
        "collectionId": collection_id,
        "status": "pending",
        "fileHash": file_hash,
        "createdAt": doc.created_at,
    }

    if x_idempotency_key:
        await _cache_idempotency(tenantId, x_idempotency_key, response_payload)

    return response_payload


@router.get(
    "/v1/tenants/{tenantId}/documents",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["document:read"]),
    ],
)
async def list_documents(
    tenantId: str,
    limit: int | None = None,
    cursor: str | None = None,
    collection_id: str | None = Query(None, alias="collectionId"),
) -> Any:
    """List all ingestion records belonging to the tenant."""
    if limit is not None or cursor is not None:
        limit_val = limit if limit is not None else 50
        items, next_cursor, has_more = await document_repository.list_documents_cursor(
            tenantId, limit=limit_val, cursor=cursor
        )
        return {
            "items": [
                DocumentResponse(
                    documentId=doc.document_id,
                    collectionId=doc.collection_id,
                    filename=doc.filename,
                    fileSize=doc.file_size,
                    mimeType=doc.mime_type,
                    status=doc.status,
                    createdAt=doc.created_at,
                    updatedAt=doc.updated_at,
                )
                for doc in items
            ],
            "pagination": {
                "nextCursor": next_cursor,
                "limit": limit_val,
                "hasMore": has_more,
            },
        }
    else:
        documents = await document_repository.list_documents(
            tenantId, collection_id=collection_id
        )
        return [
            DocumentResponse(
                documentId=doc.document_id,
                collectionId=doc.collection_id,
                filename=doc.filename,
                fileSize=doc.file_size,
                mimeType=doc.mime_type,
                status=doc.status,
                createdAt=doc.created_at,
                updatedAt=doc.updated_at,
            )
            for doc in documents
        ]


@router.get(
    "/v1/tenants/{tenantId}/documents/{documentId}",
    status_code=status.HTTP_200_OK,
    response_model=DocumentResponse,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["document:read"]),
    ],
)
async def get_document(tenantId: str, documentId: str) -> DocumentResponse:
    """Retrieve document metadata processing pipeline status."""
    d = await document_repository.get_document(tenantId, documentId)
    if not d:
        raise HTTPException(status_code=404, detail="Document not found.")
    return DocumentResponse(
        documentId=d.document_id,
        filename=d.filename,
        fileSize=d.file_size,
        mimeType=d.mime_type,
        status=d.status,
        createdAt=d.created_at,
        updatedAt=d.updated_at,
    )


@router.delete(
    "/v1/tenants/{tenantId}/documents/{documentId}",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["document:delete"]),
    ],
)
async def delete_document(tenantId: str, documentId: str) -> dict[str, str]:
    """Delete document source file, cascade chunks, and mark records deleted."""
    d = await document_repository.get_document(tenantId, documentId)
    if not d:
        raise HTTPException(status_code=404, detail="Document not found.")

    # Guard: immutable system contract documents cannot be deleted by clients
    if any(
        tag in (d.tags or [])
        for tag in ["is_system", "system", "locked", "contract_baseline"]
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="System baseline contract documents cannot be deleted.",
        )

    storage_path = await document_repository.soft_delete(tenantId, documentId)
    if storage_path is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    await local_storage.delete_file(storage_path)
    return {"status": "deleted", "documentId": documentId}


@router.post(
    "/v1/tenants/{tenantId}/documents/{documentId}/extract",
    status_code=status.HTTP_200_OK,
    response_model=ExtractResponse,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["document:read"]),
    ],
)
async def extract_document(
    tenantId: str,
    documentId: str,
    payload: ExtractRequest,
) -> ExtractResponse:
    """Extract structured data from a document using a JSON schema."""
    chunks = await document_repository.get_document_chunks(tenantId, documentId)
    if not chunks:
        raise HTTPException(status_code=404, detail="Document not found.")

    full_text = "\n".join(c.content for c in chunks)

    messages = [
        ChatMessage(
            role="system",
            content=f"Extract structured data from the document according to this JSON schema: {payload.json_schema}. Return ONLY valid JSON.",
        ),
        ChatMessage(role="user", content=full_text),
    ]

    config: dict[str, Any] = {"model": payload.model} if payload.model else {}
    response = await inference_orchestrator.llm.generate(
        InferenceRequest(
            messages=messages, temperature=0.1, json_schema=payload.json_schema
        ),
        config,
    )
    try:
        data = json.loads(response.content)
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=422, detail="LLM returned invalid JSON") from e

    return ExtractResponse(
        data=data,
        provider=response.finish_reason,
        model=payload.model or "default",
        inputTokens=response.usage.input_tokens,
        outputTokens=response.usage.output_tokens,
    )


@router.get(
    "/v1/tenants/{tenantId}/documents/{documentId}/download-url",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["document:read"]),
    ],
)
async def get_document_download_url(
    tenantId: str,
    documentId: str,
    expiry: int = 300,
) -> Any:
    """Retrieve a temporary, secure presigned download URL for a document (Client scope)."""
    doc = await document_repository.get_document(tenantId, documentId)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    try:
        download_url = await local_storage.generate_presigned_url(
            doc.storage_path, expiry_seconds=expiry
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to generate download URL: {e!s}"
        ) from e

    return {
        "documentId": documentId,
        "filename": doc.filename,
        "downloadUrl": download_url,
        "expiresInSeconds": expiry,
    }


@router.get(
    "/v1/local-downloads/{tenantId}/{filename}",
    status_code=status.HTTP_200_OK,
)
async def serve_local_download(
    tenantId: str,
    filename: str,
    expires: int,
    signature: str,
) -> Any:
    """Securely serve local document files after validating temporary HMAC signature (Local dev only)."""
    # 0. Validate path segments before any signing or filesystem access to prevent
    # path traversal outside the storage directory.
    if (
        not tenantId
        or "/" in tenantId
        or "\\" in tenantId
        or "\x00" in tenantId
        or tenantId in (".", "..")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid tenantId."
        )
    if (
        not filename
        or "\x00" in filename
        or "\\" in filename
        or filename != os.path.basename(filename)
        or filename in (".", "..")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename."
        )

    # 1. Check expiration
    if int(time.time()) > expires:
        raise HTTPException(
            status_code=status.HTTP_410_GONE, detail="This download link has expired."
        )

    # 2. Verify signature
    relative_path = f"{tenantId}/{filename}"
    secret_key = settings.STORAGE_HMAC_KEY.encode()
    msg = f"{relative_path}:{expires}".encode()
    expected_sig = hmac.new(secret_key, msg=msg, digestmod=hashlib.sha256).hexdigest()

    if not hmac.compare_digest(signature, expected_sig):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Invalid signature."
        )

    # 3. Serve file from local storage directory
    if not hasattr(local_storage, "storage_dir"):
        raise HTTPException(
            status_code=500,
            detail="Local downloads are only supported in local storage mode.",
        )

    file_path = os.path.join(local_storage.storage_dir, tenantId, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found on disk.")

    return FileResponse(
        file_path, media_type="application/octet-stream", filename=filename
    )


@router.post(
    "/v1/tenants/{tenantId}/documents/raw",
    status_code=status.HTTP_201_CREATED,
    response_model=RawDocumentResponse,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["document:write"]),
        Depends(rate_limit(scope="ingest", max_requests=30)),
    ],
)
async def ingest_raw_document(
    tenantId: str,
    payload: RawDocumentRequest,
) -> RawDocumentResponse:
    """Ingest raw text/markdown document directly (for Chrome Extension & Slack clippers)."""
    clean_title = re.sub(r"[^\w\-\.]", "_", payload.title).strip("_")
    if not clean_title:
        clean_title = f"clip_{int(time.time())}"
    ext = ".md" if "markdown" in payload.mime_type else ".txt"
    if not clean_title.endswith((".md", ".txt")):
        clean_title += ext

    content_bytes = payload.content.encode("utf-8")
    file_hash = hashlib.sha256(content_bytes).hexdigest()
    tags = list(payload.tags)
    if payload.source_url:
        tags.append(f"url:{payload.source_url}")

    existing = await document_repository.find_by_hash(tenantId, file_hash)
    if existing:
        return RawDocumentResponse(
            document_id=existing.document_id,
            filename=existing.filename,
            chunk_count=0,
            status="EXISTING",
            message="Document content already indexed; returning the existing document.",
        )

    document_id = str(uuid.uuid4())
    result = await ingest_file_sync(
        tenant_id=tenantId,
        document_id=document_id,
        filename=clean_title,
        content_bytes=content_bytes,
        file_hash=file_hash,
        mime_type=payload.mime_type,
        tags=tags,
    )

    return RawDocumentResponse(
        document_id=result.document_id,
        filename=clean_title,
        chunk_count=result.chunk_count,
        status="PROCESSED",
        message=f"Successfully ingested and indexed {result.chunk_count} vector chunks.",
    )
