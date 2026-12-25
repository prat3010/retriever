import hashlib
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from src.adapters.database.connection import tenant_session
from src.adapters.database.models import ApiKeyDb, TenantDb
from src.config import settings
from src.domain.abstractions.config import SecuritySettings
from src.domain.abstractions.exceptions import AuthenticationError
from src.domain.abstractions.identity import (
    ApiKeyMetadata,
    IdentityProvider,
    UserContext,
)

_TOKEN_CACHE_TTL_SECONDS = 60.0
_token_cache: dict[str, tuple[float, datetime | None, UserContext]] = {}


def invalidate_tenant_token_cache(tenant_id: str) -> None:
    """Drop cached token contexts for a tenant (e.g. after suspension)."""
    stale_hashes = [
        key_hash
        for key_hash, (_, _, ctx) in _token_cache.items()
        if ctx.tenant_id == tenant_id
    ]
    for key_hash in stale_hashes:
        _token_cache.pop(key_hash, None)


def default_api_key_expiration_days() -> int:
    """Return the platform default finite key lifetime in days."""
    return SecuritySettings().api_key_expiration_days


class SqlIdentityProvider(IdentityProvider):
    async def validate_token(self, token: str) -> UserContext:
        """Validate API key token, returning UserContext payload.

        Args:
            token: Raw Bearer API key token.

        Raises:
            AuthenticationError: If the token is invalid, expired, or inactive.
        """
        # Hashing raw key matching SHA-256 standard (ADR-001)
        key_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        now_mono = time.monotonic()
        if settings.ENVIRONMENT != "testing" and key_hash in _token_cache:
            cached_at, cached_expires, cached_ctx = _token_cache[key_hash]
            if (now_mono - cached_at) < _TOKEN_CACHE_TTL_SECONDS:
                if cached_expires is None or datetime.now(UTC) <= cached_expires:
                    return cached_ctx
                _token_cache.pop(key_hash, None)
            else:
                _token_cache.pop(key_hash, None)

        # Query requires bypassing RLS since tenant is not yet resolved
        async with tenant_session(bypass_rls=True) as session:
            stmt = (
                select(ApiKeyDb, TenantDb.status.label("tenant_status"))
                .join(TenantDb, ApiKeyDb.tenant_id == TenantDb.tenant_id)
                .where(ApiKeyDb.key_hash == key_hash)
            )
            result = await session.execute(stmt)
            row = result.first()

            if not row:
                raise AuthenticationError(
                    "Invalid, inactive, or suspended API key token."
                )

            db_key = row[0] if hasattr(row, "__getitem__") else row
            tenant_status = (
                row[1]
                if hasattr(row, "__getitem__") and len(row) > 1
                else getattr(db_key, "tenant_status", "active")
            )

            if getattr(db_key, "status", None) == "quarantined":
                raise AuthenticationError(
                    "API key token is quarantined due to anomalous activity. Contact platform administrator."
                )

            if getattr(db_key, "status", None) != "active":
                raise AuthenticationError(
                    "Invalid, inactive, or suspended API key token."
                )

            if tenant_status != "active":
                raise AuthenticationError(
                    "Invalid, inactive, or suspended API key token."
                )

            # Validate expiration timestamp
            expires_at: datetime | None = db_key.expires_at
            if expires_at:
                now = datetime.now(UTC)
                # Convert db_key.expires_at to timezone-aware UTC if it is naive
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=UTC)
                if now > expires_at:
                    raise AuthenticationError("API key token has expired.")

            roles = ["admin"] if db_key.role == "admin" else ["client"]
            db_scopes = getattr(db_key, "scopes", None)
            if db_key.role == "admin":
                scopes = ["admin:*"]
            elif db_scopes and isinstance(db_scopes, list):
                scopes = db_scopes
            else:
                scopes = [
                    "document:write",
                    "document:read",
                    "search:read",
                    "chat:write",
                ]

            ctx = UserContext(
                user_id="",
                tenant_id=str(db_key.tenant_id),
                roles=roles,
                scopes=scopes,
                key_id=str(db_key.key_id),
            )
            if settings.ENVIRONMENT != "testing":
                _token_cache[key_hash] = (now_mono, expires_at, ctx)
            return ctx

    async def create_api_key(
        self,
        tenant_id: str,
        name: str,
        expires_in_days: int | None = None,
        role: str = "client",
    ) -> tuple[str, ApiKeyMetadata]:
        """Generate a new API key, hash it, save to DB, and return (raw_key, metadata)."""
        # Prefix format: ret_live_<random>
        random_prefix = secrets.token_urlsafe(8)
        prefix = f"ret_live_{random_prefix}"
        secret_part = secrets.token_urlsafe(24)
        raw_key = f"{prefix}.{secret_part}"

        key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        key_id = uuid.uuid4()

        expires_at: datetime | None = None
        effective_days = (
            expires_in_days
            if expires_in_days is not None
            else default_api_key_expiration_days()
        )
        if effective_days and effective_days > 0:
            expires_at = datetime.now(UTC) + timedelta(days=effective_days)

        async with tenant_session(tenant_id=tenant_id) as session:
            db_key = ApiKeyDb(
                key_id=key_id,
                tenant_id=uuid.UUID(tenant_id),
                name=name,
                prefix=prefix,
                key_hash=key_hash,
                role=role,
                status="active",
                expires_at=expires_at,
            )
            session.add(db_key)
            await session.flush()

            metadata = ApiKeyMetadata(
                key_id=str(db_key.key_id),
                tenant_id=str(db_key.tenant_id),
                name=db_key.name,
                prefix=db_key.prefix,
                role=db_key.role,
                status=db_key.status,
                created_at=db_key.created_at.isoformat(),
                expires_at=db_key.expires_at.isoformat() if db_key.expires_at else None,
            )
            return raw_key, metadata

    async def revoke_api_key(self, tenant_id: str, key_id: str) -> bool:
        """Revoke API key metadata, rendering it inactive. Returns True if found and revoked."""
        async with tenant_session(tenant_id=tenant_id) as session:
            stmt = select(ApiKeyDb).where(
                ApiKeyDb.key_id == uuid.UUID(key_id),
                ApiKeyDb.tenant_id == uuid.UUID(tenant_id),
            )
            result = await session.execute(stmt)
            db_key = result.scalar_one_or_none()

            if not db_key:
                return False

            db_key.status = "inactive"
            await session.flush()
            if db_key.key_hash:
                _token_cache.pop(db_key.key_hash, None)
            return True

    async def revoke_api_key_by_hash(self, key_hash: str) -> bool:
        """Revoke an API key by its SHA-256 hash. Bypasses RLS."""
        async with tenant_session(bypass_rls=True) as session:
            stmt = select(ApiKeyDb).where(ApiKeyDb.key_hash == key_hash)
            result = await session.execute(stmt)
            db_key = result.scalar_one_or_none()
            if not db_key:
                return False
            db_key.status = "inactive"
            await session.flush()
            _token_cache.pop(key_hash, None)
            return True

    async def list_api_keys(self, tenant_id: str) -> list[ApiKeyMetadata]:
        """List all API keys for a tenant."""
        async with tenant_session(tenant_id=tenant_id) as session:
            stmt = select(ApiKeyDb).where(ApiKeyDb.tenant_id == uuid.UUID(tenant_id))
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [
                ApiKeyMetadata(
                    key_id=str(r.key_id),
                    tenant_id=str(r.tenant_id),
                    name=r.name,
                    prefix=r.prefix,
                    role=r.role,
                    status=r.status,
                    created_at=r.created_at.isoformat(),
                    expires_at=r.expires_at.isoformat() if r.expires_at else None,
                )
                for r in rows
            ]
