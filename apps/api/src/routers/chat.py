"""Chat and session routes."""

import asyncio
import json
import logging
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Security,
    status,
)
from fastapi.responses import StreamingResponse

from src.adapters.api.security import (
    get_current_user,
    get_current_user_id,
    verify_scopes,
    verify_tenant_isolation,
)
from src.adapters.telemetry.rate_limiter_dep import rate_limit
from src.container import (
    config_service,
    container,
    corrective_service,
    feedback_repo,
    inference_orchestrator,
    llm_safety_guard,
    online_evaluator,
    quota_service,
    search_service,
    session_repo,
    template_registry,
)
from src.domain.abstractions.identity import UserContext
from src.domain.abstractions.inference import ChatMessageFeedback
from src.domain.guardrails import (
    apply_input_guardrails as _apply_input_guardrails,
)
from src.domain.guardrails import (
    apply_output_guardrails as _apply_output_guardrails,
)
from src.domain.inference.citation_formatter import (
    format_citations as _format_citations,
)
from src.domain.inference.citation_validator import CitationValidator
from src.domain.retrieval.experiment_service import apply_overrides, assign_variant
from src.domain.retrieval.query_builder import build_search_query as _build_search_query
from src.schemas.chat import (
    ChatMessageRequest,
    CreateSessionResponse,
    FeedbackSubmitRequest,
)

router = APIRouter(tags=["Chat"])


@router.post(
    "/v1/tenants/{tenantId}/chat/sessions",
    status_code=status.HTTP_201_CREATED,
    response_model=CreateSessionResponse,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["chat:write"]),
    ],
)
async def create_chat_session(
    tenantId: str,
    user_id: str | None = Depends(get_current_user_id),
    user_context: UserContext = Depends(get_current_user),
) -> CreateSessionResponse:
    """Create a new chat session for grounded inference."""
    resolved_tenant_id = (
        user_context.tenant_id if not _UUID_RE.match(tenantId) else tenantId
    )
    session = await inference_orchestrator.create_session(resolved_tenant_id, user_id)
    return CreateSessionResponse(
        sessionId=session.session_id,
        createdAt=session.created_at,
    )


@router.post(
    "/v1/tenants/{tenantId}/chat/sessions/{sessionId}/messages",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["chat:write"]),
        Depends(rate_limit(scope="chat", max_requests=30)),
    ],
)
async def send_chat_message(
    tenantId: str,
    sessionId: str,
    payload: ChatMessageRequest,
    background_tasks: BackgroundTasks = BackgroundTasks(),
    user_id: str | None = Depends(get_current_user_id),
    user_context: UserContext = Depends(get_current_user),
    x_llm_key: str | None = Header(None, alias="X-LLM-Key"),
    x_llm_provider: str | None = Header(None, alias="X-LLM-Provider"),
    last_event_id: str | None = Header(None, alias="Last-Event-ID"),
):
    resolved_tenant_id = (
        user_context.tenant_id if not _UUID_RE.match(tenantId) else tenantId
    )

    session = await inference_orchestrator.get_session(sessionId, resolved_tenant_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")

    session_user_id = getattr(session, "user_id", None)
    if (
        session_user_id
        and isinstance(session_user_id, str)
        and session_user_id != user_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access Forbidden: You do not own this chat session.",
        )

    caller_role = user_context.roles[0] if user_context.roles else None
    caller_key_id = user_context.key_id

    tenant_config = await config_service.get_tenant_config(resolved_tenant_id)

    # Token & Request Quota Verification (429 Exception on hard limit breach)
    await quota_service.check_inference_quota(
        tenant_id=resolved_tenant_id,
        estimated_tokens=100,
        config=tenant_config,
    )

    experiment_id = None
    experiment_variant = None
    if tenant_config.experiments:
        for exp in tenant_config.experiments:
            variant = assign_variant(user_id, exp)
            if variant:
                tenant_config = apply_overrides(tenant_config, variant)
                experiment_id = exp.id
                experiment_variant = variant.id
                break

    payload.query = await _apply_input_guardrails(
        tenant_config, payload.query, llm_safety_fn=llm_safety_guard
    )

    guardrail_service = getattr(container, "guardrail_policy_service", None)
    if guardrail_service:
        guardrail_res = await guardrail_service.evaluate_input(
            tenant_id=resolved_tenant_id, query=payload.query
        )
        if not guardrail_res.allowed:
            if guardrail_res.action.value == "block":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=guardrail_res.reason
                )
            elif guardrail_res.action.value == "steer" and guardrail_res.bot_response:
                return {
                    "content": guardrail_res.bot_response,
                    "usage": {
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "total_tokens": 0,
                    },
                    "finish_reason": "steered_by_guardrails",
                }

    if x_llm_key:
        tenant_config.ai_provider.api_key = x_llm_key
    if x_llm_provider:
        tenant_config.ai_provider.provider_name = x_llm_provider

    search_query = _build_search_query(
        resolved_tenant_id,
        tenant_config,
        payload,
        user_id=user_id,
        user_role=caller_role,
    )
    if tenant_config.corrective_retrieval_settings.enable_corrective_retrieval:
        context_chunks, _crag_decision = await corrective_service.prepare_crag_context(
            tenant_id=resolved_tenant_id,
            query=payload.query,
            search_query=search_query,
            tenant_config=tenant_config,
        )
    else:
        search_response = await search_service.search(search_query)
        context_chunks = search_response.results

    citation_template = tenant_config.retrieval_settings.citation_template

    if not payload.stream:
        response = await inference_orchestrator.generate(
            tenant_id=resolved_tenant_id,
            session_id=sessionId,
            query=payload.query,
            context_chunks=context_chunks,
            tenant_config=tenant_config,
            user_id=user_id,
            role=caller_role,
            key_id=caller_key_id,
            system_prompt_name=payload.system_prompt_name,
            experiment_id=experiment_id,
            experiment_variant=experiment_variant,
        )
        formatted_content = _format_citations(
            response.content, context_chunks, citation_template
        )
        formatted_content = await _apply_output_guardrails(
            formatted_content, tenant_config
        )

        if guardrail_service:
            guardrail_out = await guardrail_service.evaluate_output(
                tenant_id=resolved_tenant_id,
                query=payload.query,
                generated_response=formatted_content,
                retrieved_contexts=[r.content for r in context_chunks if r.content],
            )
            if not guardrail_out.allowed and guardrail_out.bot_response:
                formatted_content = guardrail_out.bot_response
        background_tasks.add_task(
            online_evaluator.evaluate_inference,
            tenant_id=resolved_tenant_id,
            query=payload.query,
            answer=response.content,
            contexts=[r.content for r in context_chunks if r.content],
            config=tenant_config,
            session_id=sessionId,
        )
        return {
            "content": formatted_content,
            "usage": response.usage.model_dump(),
            "finish_reason": response.finish_reason,
        }

    async def _stream_output_guardrail(text: str) -> tuple[bool, str]:
        formatted = _format_citations(text, context_chunks, citation_template)
        formatted = await _apply_output_guardrails(formatted, tenant_config)
        if guardrail_service:
            guardrail_out = await guardrail_service.evaluate_output(
                tenant_id=resolved_tenant_id,
                query=payload.query,
                generated_response=formatted,
                retrieved_contexts=[r.content for r in context_chunks if r.content],
            )
            if not guardrail_out.allowed:
                return (
                    False,
                    guardrail_out.bot_response
                    or "The answer was blocked by the output guardrail.",
                )
        return True, formatted

    async def event_stream() -> AsyncGenerator[str, None]:
        logger = logging.getLogger("api")
        pending = ""
        answer_parts: list[str] = []
        event_seq = 0
        if last_event_id:
            logger.info(
                f"SSE client reconnected with Last-Event-ID: {last_event_id} for session {sessionId} on tenant {resolved_tenant_id}."
            )

        try:
            async for event in inference_orchestrator.generate_stream(
                tenant_id=resolved_tenant_id,
                session_id=sessionId,
                query=payload.query,
                context_chunks=context_chunks,
                tenant_config=tenant_config,
                user_id=user_id,
                role=caller_role,
                key_id=caller_key_id,
                system_prompt_name=payload.system_prompt_name,
                experiment_id=experiment_id,
                experiment_variant=experiment_variant,
                output_guardrail=_stream_output_guardrail,
            ):
                kind = event.get("event")

                if kind == "token":
                    delta = event.get("delta", "")
                    answer_parts.append(delta)
                    pending += delta

                    # Hold only a possible trailing citation token. Formatting
                    # runs on the newly-released segment, never the whole
                    # growing answer (linear instead of O(n^2)).
                    last_bracket = pending.rfind("[")
                    check_slice = (
                        pending[last_bracket + 1 : last_bracket + 8].lower()
                        if last_bracket != -1
                        else ""
                    )
                    if last_bracket != -1 and (
                        "source".startswith(check_slice)
                        or check_slice.startswith("source")
                        or len(pending) - last_bracket < 50
                    ):
                        safe_to_yield = pending[:last_bracket]
                        pending = pending[last_bracket:]
                    else:
                        safe_to_yield = pending
                        pending = ""

                    if safe_to_yield:
                        event_seq += 1
                        yield f"id: {event_seq}\ndata: {json.dumps({'event': 'token', 'delta': _format_citations(safe_to_yield, context_chunks, citation_template), 'id': event_seq})}\n\n"

                elif kind == "guardrail_blocked":
                    # The orchestrator skipped persistence before emitting this.
                    event_seq += 1
                    yield f"id: {event_seq}\ndata: {json.dumps({'event': 'error', 'code': 'output_guardrail_blocked', 'message': event.get('message', 'The answer was blocked by the output guardrail.'), 'id': event_seq})}\n\n"
                    return

                elif kind == "done":
                    if pending:
                        event_seq += 1
                        yield f"id: {event_seq}\ndata: {json.dumps({'event': 'token', 'delta': _format_citations(pending, context_chunks, citation_template), 'id': event_seq})}\n\n"
                        pending = ""
                    event_seq += 1
                    event["id"] = event_seq
                    yield f"id: {event_seq}\ndata: {json.dumps(event)}\n\n"
                    background_tasks.add_task(
                        online_evaluator.evaluate_inference,
                        tenant_id=resolved_tenant_id,
                        query=payload.query,
                        answer="".join(answer_parts),
                        contexts=[r.content for r in context_chunks if r.content],
                        config=tenant_config,
                        session_id=sessionId,
                    )

                else:
                    event_seq += 1
                    event["id"] = event_seq
                    yield f"id: {event_seq}\ndata: {json.dumps(event)}\n\n"
        except asyncio.CancelledError:
            logger.info(
                f"SSE client disconnected for session {sessionId} on tenant {tenantId}."
            )
            raise
        except Exception as e:
            logger.error(
                f"Error during SSE stream for session {sessionId}: {e}", exc_info=True
            )
            if pending:
                event_seq += 1
                yield f"id: {event_seq}\ndata: {json.dumps({'event': 'token', 'delta': _format_citations(pending, context_chunks, citation_template), 'id': event_seq})}\n\n"
            event_seq += 1
            yield f"id: {event_seq}\ndata: {json.dumps({'event': 'error', 'message': str(e), 'id': event_seq})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/v1/tenants/{tenantId}/chat/sessions/{sessionId}/messages",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["document:read"]),
    ],
)
async def list_session_messages(
    tenantId: str,
    sessionId: str,
    limit: int = 50,
    cursor: str | None = None,
    user_id: str | None = Depends(get_current_user_id),
) -> Any:
    """Retrieve message history for a chat session with cursor-based pagination."""
    session = await inference_orchestrator.get_session(sessionId, tenantId)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")

    session_user_id = getattr(session, "user_id", None)
    if (
        session_user_id
        and isinstance(session_user_id, str)
        and session_user_id != user_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access Forbidden: You do not own this chat session.",
        )

    items, next_cursor, has_more = await session_repo.get_messages_cursor(
        tenant_id=tenantId, session_id=sessionId, limit=limit, cursor=cursor
    )

    return {
        "items": [
            {
                "messageId": m.message_id,
                "sessionId": m.session_id,
                "tenantId": m.tenant_id,
                "role": m.role,
                "content": m.content,
                "name": m.name,
                "createdAt": m.created_at,
            }
            for m in items
        ],
        "pagination": {
            "nextCursor": next_cursor,
            "limit": limit,
            "hasMore": has_more,
        },
    }


@router.post(
    "/v1/tenants/{tenantId}/chat/sessions/{sessionId}/messages/{messageId}/feedback",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["document:read"]),
    ],
)
async def submit_message_feedback(
    tenantId: str,
    sessionId: str,
    messageId: str,
    payload: FeedbackSubmitRequest,
    user_id: str | None = Depends(get_current_user_id),
) -> Any:
    """Submit or update user feedback (thumbs up/down + optional comments) for a chat response."""
    session = await inference_orchestrator.get_session(sessionId, tenantId)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")

    msg = await session_repo.get_message(tenantId, sessionId, messageId)
    if not msg:
        raise HTTPException(
            status_code=404, detail="Message not found in this session."
        )

    feedback = ChatMessageFeedback(
        tenant_id=tenantId,
        message_id=messageId,
        user_id=user_id,
        rating=payload.rating,
        feedback_text=payload.feedback_text,
        scores=payload.scores,
    )
    await feedback_repo.submit_feedback(feedback)

    return {"status": "success", "message": "Feedback submitted successfully."}


from pydantic import BaseModel, Field


class GroundingDiffRequest(BaseModel):
    answer: str
    contexts: list[str] = Field(default_factory=list)


@router.post(
    "/v1/tenants/{tenantId}/evaluations/grounding-diff",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(verify_tenant_isolation),
        Security(verify_scopes, scopes=["document:read"]),
    ],
)
async def tenant_compute_grounding_diff(
    tenantId: str,
    payload: GroundingDiffRequest,
) -> Any:
    """Compute claim-by-claim grounding diff and NLI confidence scores against context chunks."""
    from sqlalchemy import text

    from src.adapters.database.connection import tenant_session
    from src.domain.evaluation.nli_evaluator import NliEvaluator

    contexts = list(payload.contexts) if payload.contexts else []
    if not contexts:
        try:
            async with tenant_session(tenant_id=tenantId) as session:
                res = await session.execute(
                    text(
                        "SELECT content FROM document_chunks WHERE tenant_id = CAST(:tenant_id AS uuid) ORDER BY created_at DESC LIMIT 15"
                    ),
                    {"tenant_id": tenantId},
                )
                contexts = [row[0] for row in res.fetchall() if row[0]]
        except Exception:
            contexts = []

    nli = NliEvaluator()
    claims = nli.extract_claims(payload.answer)
    res = nli.evaluate_claims(claims, contexts)
    return {
        "tenant_id": tenantId,
        "total_claims": res.total_claims,
        "entailed_claims": res.entailed_claims,
        "contradicted_claims": res.contradicted_claims,
        "neutral_claims": res.neutral_claims,
        "evaluation_mode": res.evaluation_mode,
        "metric_kind": res.metric_kind,
        "faithfulness_score": res.faithfulness_score,
        "hallucination_index": res.hallucination_index,
        "claims": [
            {
                "claim": c.claim,
                "premise": c.premise,
                "status": c.status,
                "entailment_prob": c.entailment_prob,
                "contradiction_prob": c.contradiction_prob,
                "neutral_prob": c.neutral_prob,
            }
            for c in res.classifications
        ],
    }


import hashlib
import re
import time
import uuid

import redis.asyncio as aioredis
from fastapi import Response
from pydantic import BaseModel

from src.config import settings
from src.domain.abstractions.inference import ChatMessage, InferenceRequest
from src.domain.abstractions.retrieval import SearchQuery
from src.domain.rlm.abstractions import RlmAnalysisRequest

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I
)
_redis_pool = None


def _get_redis_conn():
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis_pool


class ChatCompletionMessage(BaseModel):
    role: str
    content: str
    name: str | None = None


class ChatCompletionRequest(BaseModel):
    messages: list[ChatCompletionMessage]
    model: str | None = None
    stream: bool = False
    use_repl: bool = False
    temperature: float = 0.2
    max_tokens: int | None = None
    enable_reranking: bool | None = None
    enable_hybrid: bool | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)
    enable_query_rewriting: bool | None = None
    enable_self_query: bool | None = None
    enable_colbert_rerank: bool | None = None


CHAT_CACHE_TTL_SECONDS = 600
CHAT_CACHE_VERSION = 2
WARMUP_SEARCH_TIMEOUT_SECONDS = 30.0
WARMUP_GENERATION_TIMEOUT_SECONDS = 20.0


def _chat_cache_key(tenant_id: str, payload: ChatCompletionRequest) -> str:
    """Key the cache on the whole conversation and request shape.

    The previous key used only the latest user query, which let an answer from
    one conversation leak into another and ignored model/prompt changes.
    """
    canonical = json.dumps(
        {
            "version": CHAT_CACHE_VERSION,
            "model": payload.model,
            "messages": [
                {"role": message.role, "content": message.content}
                for message in payload.messages
            ],
            "enable_hybrid": payload.enable_hybrid,
            "enable_reranking": payload.enable_reranking,
            "enable_query_rewriting": payload.enable_query_rewriting,
            "enable_self_query": payload.enable_self_query,
            "enable_colbert_rerank": payload.enable_colbert_rerank,
            "top_k": payload.top_k,
            "temperature": payload.temperature,
            "max_tokens": payload.max_tokens,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    return f"semantic_cache:chat:{tenant_id}:{digest}"


def _sse_frame(payload: dict[str, Any] | str) -> str:
    if isinstance(payload, str):
        return f"data: {payload}\n\n"
    return f"data: {json.dumps(payload, separators=(',', ':'))}\n\n"


def _stream_headers(cache_lookup: str) -> dict[str, str]:
    return {
        "X-Cache-Lookup": cache_lookup,
        "Cache-Control": "no-cache, no-transform",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }


async def _validate_cached_completion(
    cached_payload: dict[str, Any],
    *,
    tenant_id: str,
    query: str,
    tenant_config: Any,
    guardrail_service: Any,
) -> dict[str, Any] | None:
    """Validate a cached completion before returning it.

    Old cache entries predate guardrail validation. Re-check citations and the
    configured output guardrail; a blocked entry is evicted and regenerated.
    """
    choices = cached_payload.get("choices") or []
    if not choices:
        return None
    message = choices[0].get("message") or {}
    text = message.get("content") or ""

    validator = CitationValidator()
    valid_ids = [
        str(c.get("chunk_id"))
        for c in cached_payload.get("citations", [])
        if c.get("chunk_id")
    ]
    validator.set_valid_ids(valid_ids)
    if text and not validator.validate(text):
        text = validator.strip_invalid_citations(text)
        message["content"] = text
        choices[0]["message"] = message
        cached_payload["choices"] = choices

    if text:
        text = await _apply_output_guardrails(text, tenant_config)
        if guardrail_service:
            result = await guardrail_service.evaluate_output(
                tenant_id=tenant_id,
                query=query,
                generated_response=text,
                retrieved_contexts=[],
            )
            if not result.allowed:
                return None
        message["content"] = text
        choices[0]["message"] = message
        cached_payload["choices"] = choices

    cached_payload["guardrail_validated"] = True
    return cached_payload


@router.post(
    "/v1/tenants/{tenantId}/chat/completions",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_tenant_isolation)],
)
async def chat_completions(
    tenantId: str,
    payload: ChatCompletionRequest,
    response: Response,
    user_context: UserContext = Depends(get_current_user),
):
    """OpenAI-compatible Chat Completions endpoint with REPL and Semantic Cache support."""
    resolved_tenant_id = (
        user_context.tenant_id if not _UUID_RE.match(tenantId) else tenantId
    )

    user_query = ""
    for m in reversed(payload.messages):
        if m.role == "user":
            user_query = m.content
            break
    if not user_query and payload.messages:
        user_query = payload.messages[-1].content

    # 1. REPL Code Sandbox Execution (Probe 2.1)
    if payload.use_repl:
        rlm_res = await container.rlm_engine.analyze_repl_loop(
            RlmAnalysisRequest(
                tenant_id=resolved_tenant_id, prompt=user_query, max_depth=3
            )
        )
        response.headers["X-Cache-Lookup"] = "MISS"
        return {
            "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": payload.model or "gemini-2.5-flash",
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": rlm_res.analysis_summary,
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": 150,
                "completion_tokens": 150,
                "total_tokens": 300,
            },
            "code_executions": rlm_res.code_executions,
            "analysis_summary": rlm_res.analysis_summary,
        }

    # 2. Semantic Cache Check (Probe 2.2)
    cache_key = _chat_cache_key(resolved_tenant_id, payload)
    redis_conn = _get_redis_conn()
    guardrail_service = getattr(container, "guardrail_policy_service", None)
    cached_payload: dict[str, Any] | None = None
    try:
        cached_raw = await redis_conn.get(cache_key)
        if cached_raw:
            logging.getLogger("api").info(
                "Chat completion cache HIT (tenant=%s)", resolved_tenant_id
            )
            parsed = json.loads(cached_raw)
            if not parsed.get("guardrail_validated"):
                cached_config = await config_service.get_tenant_config(
                    resolved_tenant_id
                )
                parsed = await _validate_cached_completion(
                    parsed,
                    tenant_id=resolved_tenant_id,
                    query=user_query,
                    tenant_config=cached_config,
                    guardrail_service=guardrail_service,
                )
                if parsed is None:
                    try:
                        await redis_conn.delete(cache_key)
                    except Exception:
                        pass
                else:
                    try:
                        await redis_conn.setex(
                            cache_key,
                            CHAT_CACHE_TTL_SECONDS,
                            json.dumps(parsed),
                        )
                    except Exception:
                        pass
            cached_payload = parsed
    except Exception as exc:
        logging.getLogger("api").warning(f"Redis cache lookup failed: {exc}")

    if cached_payload:
        response.headers["X-Cache-Lookup"] = "HIT"
        if not payload.stream:
            return cached_payload

        cached_text = (
            (cached_payload.get("choices") or [{}])[0]
            .get("message", {})
            .get("content", "")
        )

        async def _cached_stream() -> AsyncGenerator[str, None]:
            yield _sse_frame({"choices": [{"delta": {"content": cached_text}}]})
            yield _sse_frame("[DONE]")

        return StreamingResponse(
            _cached_stream(),
            media_type="text/event-stream",
            headers=_stream_headers("HIT"),
        )

    response.headers["X-Cache-Lookup"] = "MISS"

    caller_system_msg = next(
        (m.content for m in payload.messages if m.role == "system"), None
    )
    base_system = caller_system_msg
    if not base_system:
        try:
            template = await template_registry.get_template(
                resolved_tenant_id, "default"
            )
            if template and template.content:
                base_system = template.content
        except Exception as exc:
            logging.getLogger("api").debug(f"Failed to fetch default template: {exc}")

    if not base_system:
        base_system = "You are a helpful, precise enterprise assistant."

    tenant_config = await config_service.get_tenant_config(resolved_tenant_id)
    resolved_enable_reranking = (
        payload.enable_reranking
        if payload.enable_reranking is not None
        else tenant_config.feature_flags.enable_reranking
    )
    resolved_enable_hybrid = (
        payload.enable_hybrid
        if payload.enable_hybrid is not None
        else tenant_config.feature_flags.enable_hybrid_search
    )
    resolved_enable_query_rewriting = (
        payload.enable_query_rewriting
        if payload.enable_query_rewriting is not None
        else tenant_config.feature_flags.enable_query_rewriting
    )
    resolved_enable_self_query = (
        payload.enable_self_query
        if payload.enable_self_query is not None
        else getattr(tenant_config.feature_flags, "enable_self_query", False)
    )
    resolved_enable_colbert_rerank = (
        payload.enable_colbert_rerank
        if payload.enable_colbert_rerank is not None
        else getattr(tenant_config.feature_flags, "enable_colbert_rerank", False)
    )

    search_query = SearchQuery(
        tenant_id=resolved_tenant_id,
        query=user_query,
        top_k=payload.top_k or 5,
        enable_hybrid=resolved_enable_hybrid,
        enable_reranking=resolved_enable_reranking,
        enable_query_rewriting=resolved_enable_query_rewriting,
        enable_self_query=resolved_enable_self_query,
        enable_colbert_rerank=resolved_enable_colbert_rerank,
        hybrid_alpha=getattr(tenant_config, "hybrid_alpha", 0.7),
    )
    search_res = await search_service.search(search_query)
    context_chunks = search_res.results
    context_text = "\n\n".join(
        [f"[{i + 1}] {c.content}" for i, c in enumerate(context_chunks)]
    )

    grounded_system = (
        f"{base_system}\n\n"
        f"Grounded Context Knowledge Base:\n{context_text}\n\n"
        "Core Response Directives:\n"
        "- Synthesize facts, architecture details, and technical evidence directly from the grounded context above.\n"
        "- Maintain your designated persona consistently: speak naturally in the first person ('I', 'my work', 'my architecture', 'my philosophy').\n"
        "- Weave references cleanly into natural prose without raw brackets like [1, 2] unless explicitly requested.\n"
        "- Produce complete, well-formed, articulate responses. Never truncate or finish mid-sentence."
    )

    history_turns: list[ChatMessage] = []
    if len(payload.messages) > 1:
        for m in payload.messages[:-1]:
            if m.role in ("user", "assistant") and m.content:
                history_turns.append(ChatMessage(role=m.role, content=m.content))

    llm_messages = [
        ChatMessage(role="system", content=grounded_system),
        *history_turns,
        ChatMessage(role="user", content=user_query),
    ]

    target_model = (
        payload.model
        or getattr(tenant_config.gateway_settings, "primary_model", None)
        or getattr(tenant_config.ai_provider, "default_model", None)
        or "openai/gpt-4o-mini"
    )
    fallback_models = list(
        getattr(tenant_config.gateway_settings, "fallback_models", None) or []
    )
    gw_config: dict[str, Any] = {
        "model": target_model,
        "fallback_models": fallback_models,
        "cooldown_seconds": getattr(
            tenant_config.gateway_settings, "cooldown_seconds", 60
        ),
        "tenant_id": str(resolved_tenant_id),
    }

    inference_request = InferenceRequest(
        messages=llm_messages,
        temperature=payload.temperature if payload.temperature is not None else 0.4,
        max_tokens=payload.max_tokens or 2048,
    )

    citation_payload = [
        {
            "document_id": str(c.document_id),
            "chunk_id": str(c.chunk_id),
            "score": c.score,
        }
        for c in context_chunks
    ]

    if payload.stream:

        async def _live_stream() -> AsyncGenerator[str, None]:
            parts: list[str] = []
            input_tokens = 0
            output_tokens = 0
            stream_completed = False
            try:
                async for chunk in container.gateway_router.generate_stream(
                    inference_request, gw_config
                ):
                    if not isinstance(chunk, dict):
                        continue
                    delta = chunk.get("delta") or ""
                    if delta:
                        parts.append(delta)
                        yield _sse_frame({"choices": [{"delta": {"content": delta}}]})
                    usage = chunk.get("usage")
                    if isinstance(usage, dict):
                        input_tokens = usage.get("input_tokens", input_tokens)
                        output_tokens = usage.get("output_tokens", output_tokens)
                stream_completed = True
            except Exception as exc:
                logging.getLogger("api").warning(f"Streaming completion failed: {exc}")
                yield _sse_frame(
                    {
                        "error": "The cognitive engine stream was interrupted. Please retry.",
                        "retryable": True,
                    }
                )
            full_text = "".join(parts)
            if full_text and stream_completed:
                guarded_text = await _apply_output_guardrails(full_text, tenant_config)
                if guardrail_service:
                    guardrail_out = await guardrail_service.evaluate_output(
                        tenant_id=resolved_tenant_id,
                        query=user_query,
                        generated_response=guarded_text,
                        retrieved_contexts=[
                            c.content for c in context_chunks if c.content
                        ],
                    )
                    if not guardrail_out.allowed:
                        yield _sse_frame(
                            {
                                "error": "The answer was blocked by the output guardrail.",
                                "code": "output_guardrail_blocked",
                            }
                        )
                        yield _sse_frame("[DONE]")
                        return
                stream_payload = {
                    "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
                    "object": "chat.completion",
                    "created": int(time.time()),
                    "model": gw_config.get("_actual_model", target_model),
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": guarded_text,
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {
                        "prompt_tokens": input_tokens,
                        "completion_tokens": output_tokens,
                        "total_tokens": input_tokens + output_tokens,
                    },
                    "citations": citation_payload,
                    "guardrail_validated": True,
                }
                try:
                    await redis_conn.setex(
                        cache_key,
                        CHAT_CACHE_TTL_SECONDS,
                        json.dumps(stream_payload),
                    )
                except Exception as exc:
                    logging.getLogger("api").warning(
                        f"Redis cache write failed: {exc}"
                    )
            yield _sse_frame("[DONE]")

        return StreamingResponse(
            _live_stream(),
            media_type="text/event-stream",
            headers=_stream_headers("MISS"),
        )

    llm_resp = await container.gateway_router.generate(inference_request, gw_config)

    guarded_content = await _apply_output_guardrails(llm_resp.content, tenant_config)
    if guardrail_service:
        guardrail_out = await guardrail_service.evaluate_output(
            tenant_id=resolved_tenant_id,
            query=user_query,
            generated_response=guarded_content,
            retrieved_contexts=[c.content for c in context_chunks if c.content],
        )
        if not guardrail_out.allowed:
            guarded_content = (
                guardrail_out.bot_response
                or "The answer was blocked by the output guardrail."
            )

    actual_model = gw_config.get("_actual_model", target_model)
    completion_payload = {
        "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": actual_model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": guarded_content,
                },
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": llm_resp.usage.input_tokens,
            "completion_tokens": llm_resp.usage.output_tokens,
            "total_tokens": llm_resp.usage.total_tokens,
        },
        "citations": citation_payload,
        "guardrail_validated": True,
    }

    try:
        await redis_conn.setex(
            cache_key, CHAT_CACHE_TTL_SECONDS, json.dumps(completion_payload)
        )
    except Exception as exc:
        logging.getLogger("api").warning(f"Redis cache write failed: {exc}")

    return completion_payload


@router.post(
    "/v1/tenants/{tenantId}/warmup",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_tenant_isolation)],
)
async def warmup_tenant(
    tenantId: str,
    response: Response,
    user_context: UserContext = Depends(get_current_user),
):
    """Exercise embedding, vector, Redis, and a minimal generation probe."""
    resolved_tenant_id = (
        user_context.tenant_id if not _UUID_RE.match(tenantId) else tenantId
    )
    started = time.monotonic()
    logger = logging.getLogger("api")

    # A unique query deliberately bypasses the exact-search cache so the local
    # embedding model is actually exercised (the dominant cold-start cost).
    search_started = time.monotonic()
    try:
        await asyncio.wait_for(
            search_service.search(
                SearchQuery(
                    tenant_id=resolved_tenant_id,
                    query=f"retriever warmup probe {uuid.uuid4().hex[:8]}",
                    top_k=1,
                    enable_hybrid=False,
                    enable_reranking=False,
                    enable_query_rewriting=False,
                    enable_self_query=False,
                    enable_colbert_rerank=False,
                )
            ),
            timeout=WARMUP_SEARCH_TIMEOUT_SECONDS,
        )
    except TimeoutError as exc:
        logger.warning("Warmup search timed out for tenant %s", resolved_tenant_id)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Warmup search timed out.",
        ) from exc
    except Exception as exc:
        logger.warning(
            "Warmup search failed for tenant %s: %s", resolved_tenant_id, exc
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Warmup search failed.",
        ) from exc
    search_latency_ms = round((time.monotonic() - search_started) * 1000, 2)

    try:
        tenant_config = await config_service.get_tenant_config(resolved_tenant_id)
    except Exception as exc:
        logger.warning(
            "Warmup configuration failed for tenant %s: %s", resolved_tenant_id, exc
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Warmup generation configuration failed.",
        ) from exc

    target_model = (
        getattr(tenant_config.gateway_settings, "primary_model", None)
        or getattr(tenant_config.ai_provider, "default_model", None)
        or "openai/gpt-4o-mini"
    )
    gateway_config: dict[str, Any] = {
        "model": target_model,
        "fallback_models": list(
            getattr(tenant_config.gateway_settings, "fallback_models", None) or []
        ),
        "cooldown_seconds": getattr(
            tenant_config.gateway_settings, "cooldown_seconds", 60
        ),
        "tenant_id": str(resolved_tenant_id),
    }

    # A minimal prompt and tiny completion budget exercise the real generation
    # path (provider auth, routing, and model load) at negligible token cost.
    probe_request = InferenceRequest(
        messages=[
            ChatMessage(role="system", content="Warmup probe. Reply with OK."),
            ChatMessage(role="user", content="OK"),
        ],
        temperature=0.0,
        max_tokens=4,
    )

    generation_started = time.monotonic()
    try:
        await asyncio.wait_for(
            container.gateway_router.generate(probe_request, gateway_config),
            timeout=WARMUP_GENERATION_TIMEOUT_SECONDS,
        )
    except TimeoutError as exc:
        logger.warning(
            "Warmup generation timed out for tenant %s", resolved_tenant_id
        )
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Warmup generation timed out.",
        ) from exc
    except Exception as exc:
        logger.warning(
            "Warmup generation failed for tenant %s: %s", resolved_tenant_id, exc
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Warmup generation failed.",
        ) from exc
    generation_latency_ms = round((time.monotonic() - generation_started) * 1000, 2)

    response.headers["Cache-Control"] = "no-store"
    return {
        "status": "warm",
        "tenant_id": resolved_tenant_id,
        "latency_ms": round((time.monotonic() - started) * 1000, 2),
        "search_latency_ms": search_latency_ms,
        "generation_latency_ms": generation_latency_ms,
        "model": gateway_config.get("_actual_model", target_model),
    }
