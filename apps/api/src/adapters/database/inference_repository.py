"""Inference Database Repositories.

Implements ChatSessionRepository, PromptTemplateRegistry, and
InferenceLogWriter ports using SQLAlchemy ORM with RLS enforcement.
"""

import time
import uuid
from datetime import datetime

from sqlalchemy import select

from src.adapters.database.connection import tenant_session
from src.adapters.database.models import (
    ChatMessageDb,
    ChatSessionDb,
    InferenceLogDb,
    PromptTemplateDb,
)
from src.adapters.database.pagination import decode_cursor, encode_cursor
from src.domain.abstractions.inference import (
    ChatMessage,
    ChatMessageInfo,
    ChatSessionInfo,
    ChatSessionRepository,
    ChatSessionSummary,
    InferenceLog,
    InferenceLogWriter,
    PromptTemplate,
    PromptTemplateRegistry,
    ToolCall,
)


class SqlPromptTemplateRegistry(PromptTemplateRegistry):
    """SQLAlchemy-backed prompt template registry with short-TTL caching."""

    def __init__(self, ttl_seconds: float = 60.0) -> None:
        self._ttl_seconds = ttl_seconds
        self._cache: dict[tuple[str, str], tuple[float, PromptTemplate | None]] = {}

    async def get_template(
        self, tenant_id: str, name: str, bypass_rls: bool = False
    ) -> PromptTemplate | None:
        cache_key = (tenant_id, name)
        cached = self._cache.get(cache_key)
        if cached is not None and (time.monotonic() - cached[0]) < self._ttl_seconds:
            return cached[1]
        async with tenant_session(
            tenant_id=tenant_id, bypass_rls=bypass_rls
        ) as session:
            stmt = select(PromptTemplateDb).where(
                PromptTemplateDb.tenant_id == uuid.UUID(tenant_id),
                PromptTemplateDb.name == name,
            )
            result = await session.execute(stmt)
            row = result.scalar_one_or_none()
            tpl = (
                PromptTemplate(
                    prompt_id=str(row.prompt_id),
                    tenant_id=str(row.tenant_id),
                    name=row.name,
                    content=row.content,
                    is_system_prompt=row.is_system_prompt,
                    is_locked=getattr(row, "is_locked", False),
                )
                if row
                else None
            )
            self._cache[cache_key] = (time.monotonic(), tpl)
            return tpl

    async def save_template(
        self, tenant_id: str, template: PromptTemplate, bypass_rls: bool = False
    ) -> None:
        async with tenant_session(
            tenant_id=tenant_id, bypass_rls=bypass_rls
        ) as session:
            stmt = select(PromptTemplateDb).where(
                PromptTemplateDb.tenant_id == uuid.UUID(tenant_id),
                PromptTemplateDb.name == template.name,
            )
            result = await session.execute(stmt)
            row = result.scalar_one_or_none()
            if row:
                row.content = template.content
                row.is_system_prompt = template.is_system_prompt
                if hasattr(template, "is_locked") and template.is_locked is not None:
                    row.is_locked = template.is_locked
            else:
                session.add(
                    PromptTemplateDb(
                        tenant_id=uuid.UUID(tenant_id),
                        name=template.name,
                        content=template.content,
                        is_system_prompt=template.is_system_prompt,
                        is_locked=template.is_locked,
                    )
                )
            await session.flush()
            self._cache.pop((tenant_id, template.name), None)

    async def list_templates(
        self, tenant_id: str, bypass_rls: bool = False
    ) -> list[PromptTemplate]:
        async with tenant_session(
            tenant_id=tenant_id, bypass_rls=bypass_rls
        ) as session:
            stmt = (
                select(PromptTemplateDb)
                .where(
                    PromptTemplateDb.tenant_id == uuid.UUID(tenant_id),
                )
                .order_by(PromptTemplateDb.name)
            )
            result = await session.execute(stmt)
            return [
                PromptTemplate(
                    prompt_id=str(row.prompt_id),
                    tenant_id=str(row.tenant_id),
                    name=row.name,
                    content=row.content,
                    is_system_prompt=row.is_system_prompt,
                    is_locked=getattr(row, "is_locked", False),
                )
                for row in result.scalars().all()
            ]

    async def delete_template(
        self, tenant_id: str, name: str, bypass_rls: bool = False
    ) -> bool:
        async with tenant_session(
            tenant_id=tenant_id, bypass_rls=bypass_rls
        ) as session:
            stmt = select(PromptTemplateDb).where(
                PromptTemplateDb.tenant_id == uuid.UUID(tenant_id),
                PromptTemplateDb.name == name,
            )
            result = await session.execute(stmt)
            row = result.scalar_one_or_none()
            if not row:
                return False
            await session.delete(row)
            await session.flush()
            self._cache.pop((tenant_id, name), None)
            return True


class SqlChatSessionRepository(ChatSessionRepository):
    """SQLAlchemy-backed chat session and message repository."""

    async def create_session(
        self, tenant_id: str, user_id: str | None = None
    ) -> ChatSessionInfo:
        session_id = uuid.uuid4()
        if not user_id or user_id in (
            "00000000-0000-0000-0000-000000000001",
            "guest-demo",
        ):
            user_uuid = None
        else:
            try:
                user_uuid = uuid.UUID(user_id)
            except ValueError:
                user_uuid = None
        async with tenant_session(tenant_id=tenant_id) as session:
            db_session = ChatSessionDb(
                session_id=session_id,
                tenant_id=uuid.UUID(tenant_id),
                user_id=user_uuid,
            )
            session.add(db_session)
            try:
                await session.flush()
            except Exception:
                # Fallback if user_uuid is not found in users table
                await session.rollback()
                db_session = ChatSessionDb(
                    session_id=session_id,
                    tenant_id=uuid.UUID(tenant_id),
                    user_id=None,
                )
                session.add(db_session)
                await session.flush()

            return ChatSessionInfo(
                session_id=str(db_session.session_id),
                tenant_id=str(db_session.tenant_id),
                user_id=str(db_session.user_id) if db_session.user_id else None,
                created_at=db_session.created_at.isoformat(),
            )

    async def get_session(
        self, session_id: str, tenant_id: str
    ) -> ChatSessionInfo | None:
        async with tenant_session(tenant_id=tenant_id) as session:
            stmt = select(ChatSessionDb).where(
                ChatSessionDb.session_id == uuid.UUID(session_id),
                ChatSessionDb.tenant_id == uuid.UUID(tenant_id),
            )
            result = await session.execute(stmt)
            row = result.scalar_one_or_none()
            if not row:
                return None
            return ChatSessionInfo(
                session_id=str(row.session_id),
                tenant_id=str(row.tenant_id),
                user_id=str(row.user_id) if row.user_id else None,
                created_at=row.created_at.isoformat(),
            )

    async def list_sessions(
        self, tenant_id: str, limit: int = 50, offset: int = 0
    ) -> list[ChatSessionSummary]:
        async with tenant_session(tenant_id=tenant_id, bypass_rls=True) as session:
            stmt = (
                select(ChatSessionDb)
                .where(ChatSessionDb.tenant_id == uuid.UUID(tenant_id))
                .order_by(ChatSessionDb.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            result = await session.execute(stmt)
            sessions = result.scalars().all()
            if not sessions:
                return []

            session_ids = [s.session_id for s in sessions]
            msg_stmt = (
                select(ChatMessageDb)
                .where(
                    ChatMessageDb.tenant_id == uuid.UUID(tenant_id),
                    ChatMessageDb.session_id.in_(session_ids),
                )
                .order_by(ChatMessageDb.created_at.asc())
            )
            msg_res = await session.execute(msg_stmt)
            all_msgs = msg_res.scalars().all()

            session_msgs: dict[uuid.UUID, list[ChatMessageDb]] = {
                sid: [] for sid in session_ids
            }
            for m in all_msgs:
                if m.session_id in session_msgs:
                    session_msgs[m.session_id].append(m)

            summaries: list[ChatSessionSummary] = []
            for s in sessions:
                msgs = session_msgs.get(s.session_id, [])
                first_snip = msgs[0].content[:120] if msgs else None
                last_snip = msgs[-1].content[:120] if msgs else None
                updated_at_iso = (
                    msgs[-1].created_at.isoformat()
                    if msgs and msgs[-1].created_at
                    else s.created_at.isoformat()
                )
                summaries.append(
                    ChatSessionSummary(
                        session_id=str(s.session_id),
                        tenant_id=str(s.tenant_id),
                        user_id=str(s.user_id) if s.user_id else None,
                        created_at=s.created_at.isoformat(),
                        updated_at=updated_at_iso,
                        message_count=len(msgs),
                        first_message_snippet=first_snip,
                        last_message_snippet=last_snip,
                    )
                )
            return summaries

    async def add_message(
        self,
        tenant_id: str,
        session_id: str,
        message: ChatMessage,
        user_id: str | None = None,
    ) -> None:
        user_uuid = uuid.UUID(user_id) if user_id else None
        async with tenant_session(tenant_id=tenant_id) as session:
            session.add(
                ChatMessageDb(
                    session_id=uuid.UUID(session_id),
                    tenant_id=uuid.UUID(tenant_id),
                    user_id=user_uuid,
                    role=message.role,
                    content=message.content,
                    name=message.name,
                    tool_calls=(
                        [tc.model_dump() for tc in message.tool_calls]
                        if message.tool_calls
                        else None
                    ),
                )
            )
            await session.flush()

    async def get_messages(self, tenant_id: str, session_id: str) -> list[ChatMessage]:
        async with tenant_session(tenant_id=tenant_id) as session:
            stmt = (
                select(ChatMessageDb)
                .where(
                    ChatMessageDb.session_id == uuid.UUID(session_id),
                    ChatMessageDb.tenant_id == uuid.UUID(tenant_id),
                )
                .order_by(ChatMessageDb.created_at)
            )
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [
                ChatMessage(
                    role=row.role,
                    content=row.content,
                    name=row.name,
                    tool_calls=[ToolCall(**tc) for tc in row.tool_calls]
                    if row.tool_calls
                    else [],
                    created_at=row.created_at.isoformat() if row.created_at else None,
                )
                for row in rows
            ]

    async def get_messages_cursor(
        self,
        tenant_id: str,
        session_id: str,
        limit: int = 50,
        cursor: str | None = None,
    ) -> tuple[list[ChatMessageInfo], str | None, bool]:
        """Retrieve messages for a session using cursor-based pagination."""
        async with tenant_session(tenant_id=tenant_id) as session:
            stmt = select(ChatMessageDb).where(
                ChatMessageDb.session_id == uuid.UUID(session_id),
                ChatMessageDb.tenant_id == uuid.UUID(tenant_id),
            )

            if cursor:
                try:
                    cursor_time, cursor_id = decode_cursor(cursor)
                    stmt = stmt.where(
                        (ChatMessageDb.created_at < cursor_time)
                        | (
                            (ChatMessageDb.created_at == cursor_time)
                            & (ChatMessageDb.message_id < cursor_id)
                        )
                    )
                except ValueError:
                    pass

            stmt = stmt.order_by(
                ChatMessageDb.created_at.desc(), ChatMessageDb.message_id.desc()
            ).limit(limit + 1)
            result = await session.execute(stmt)
            rows = result.scalars().all()

            has_more = len(rows) > limit
            if has_more:
                rows = rows[:limit]

            rows_chrono = list(reversed(rows))

            items = [
                ChatMessageInfo(
                    message_id=str(row.message_id),
                    session_id=str(row.session_id),
                    tenant_id=str(row.tenant_id),
                    role=row.role,
                    content=row.content,
                    name=row.name,
                    created_at=row.created_at.isoformat() if row.created_at else "",
                )
                for row in rows_chrono
            ]

            next_cursor = None
            if has_more and rows:
                last_fetched = rows[-1]
                next_cursor = encode_cursor(
                    last_fetched.created_at, last_fetched.message_id
                )

            return items, next_cursor, has_more

    async def get_message(
        self, tenant_id: str, session_id: str, message_id: str
    ) -> ChatMessageInfo | None:
        async with tenant_session(tenant_id=tenant_id) as session:
            stmt = select(ChatMessageDb).where(
                ChatMessageDb.tenant_id == uuid.UUID(tenant_id),
                ChatMessageDb.session_id == uuid.UUID(session_id),
                ChatMessageDb.message_id == uuid.UUID(message_id),
            )
            result = await session.execute(stmt)
            row = result.scalar_one_or_none()
            if not row:
                return None
            return ChatMessageInfo(
                message_id=str(row.message_id),
                session_id=str(row.session_id),
                tenant_id=str(row.tenant_id),
                role=row.role,
                content=row.content,
                name=row.name,
                created_at=row.created_at.isoformat() if row.created_at else "",
            )


class SqlInferenceLogWriter(InferenceLogWriter):
    """SQLAlchemy-backed inference log persister."""

    async def write_log(self, log: InferenceLog) -> None:
        async with tenant_session(tenant_id=log.tenant_id) as session:
            session.add(
                InferenceLogDb(
                    tenant_id=uuid.UUID(log.tenant_id),
                    session_id=uuid.UUID(log.session_id) if log.session_id else None,
                    user_id=uuid.UUID(log.user_id) if log.user_id else None,
                    role=log.role,
                    key_id=uuid.UUID(log.key_id) if log.key_id else None,
                    model_used=log.model_used,
                    input_tokens=log.input_tokens,
                    output_tokens=log.output_tokens,
                    latency_ms=log.latency_ms,
                    cost_usd=log.cost_usd,
                    notes=log.notes,
                )
            )
            await session.flush()

    async def get_recent_logs(
        self, window_start: datetime, tenant_id: str | None = None
    ) -> list[InferenceLogDb]:
        """Fetch recent inference logs since window_start optionally filtered by tenant."""
        from sqlalchemy import select

        async with tenant_session(tenant_id=tenant_id, bypass_rls=True) as session:
            stmt = select(InferenceLogDb).where(
                InferenceLogDb.created_at >= window_start
            )
            if tenant_id:
                stmt = stmt.where(InferenceLogDb.tenant_id == uuid.UUID(tenant_id))
            stmt = stmt.order_by(InferenceLogDb.created_at.desc())
            result = await session.execute(stmt)
            return list(result.scalars().all())
