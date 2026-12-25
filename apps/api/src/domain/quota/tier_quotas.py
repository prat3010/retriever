"""Server-side plan tier to resource quota mapping.

Quota tiers mirror the public plan limits shown in the website telemetry
(starter/standard, pro/premium, business/enterprise). Keeping the mapping in
the engine ensures direct API callers cannot bypass plan limits by skipping
the website UI.
"""

from src.domain.abstractions.config import TenantQuotaSettings

_MIB = 1024 * 1024
_GIB = 1024 * _MIB

_TIER_QUOTAS: dict[str, dict[str, int | float]] = {
    # Starter / Standard / Free trial
    "starter": {
        "max_documents": 1_000,
        "max_storage_bytes": 100 * _MIB,
        "max_monthly_tokens": 250_000,
        "max_daily_requests": 1_000,
        "soft_limit_percentage": 80.0,
    },
    # Pro / Premium / Growth
    "pro": {
        "max_documents": 10_000,
        "max_storage_bytes": 2 * _GIB,
        "max_monthly_tokens": 1_500_000,
        "max_daily_requests": 5_000,
        "soft_limit_percentage": 80.0,
    },
    # Business / Enterprise
    "business": {
        "max_documents": 50_000,
        "max_storage_bytes": 10 * _GIB,
        "max_monthly_tokens": 10_000_000,
        "max_daily_requests": 20_000,
        "soft_limit_percentage": 80.0,
    },
}

_TIER_ALIASES: dict[str, str] = {
    "standard": "starter",
    "free": "starter",
    "trial": "starter",
    "premium": "pro",
    "growth": "pro",
    "enterprise": "business",
}


def normalize_tier(tier: str | None) -> str:
    """Normalize plan and engine tier aliases to a canonical pricing tier."""
    normalized = (tier or "standard").strip().lower()
    for suffix in ("_inr", "_usd"):
        if normalized.endswith(suffix):
            normalized = normalized[: -len(suffix)]
    normalized = _TIER_ALIASES.get(normalized, normalized)
    if normalized not in _TIER_QUOTAS:
        return "starter"
    return normalized


def quota_settings_for_tier(tier: str | None) -> TenantQuotaSettings:
    """Return a fresh, fully-populated quota settings object for a tier."""
    canonical = normalize_tier(tier)
    return TenantQuotaSettings(**_TIER_QUOTAS[canonical])


def has_quota_limits(quota_settings: TenantQuotaSettings | None) -> bool:
    """Return True when at least one hard quota limit is configured."""
    if not isinstance(quota_settings, TenantQuotaSettings):
        return False
    return any(
        value is not None
        for value in (
            quota_settings.max_documents,
            quota_settings.max_storage_bytes,
            quota_settings.max_monthly_tokens,
            quota_settings.max_daily_requests,
        )
    )
