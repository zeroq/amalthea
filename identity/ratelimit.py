"""Login rate limiting utilities.

Provides IP-based and username-based rate limiting for authentication endpoints.
Uses Django's cache framework (Redis in production, locmem in dev).
"""

from __future__ import annotations

import ipaddress
from typing import Any, cast

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest


# Configuration (settings override for tests/ops)
def _login_max_attempts() -> int:
    return int(
        getattr(settings, "LOGIN_RATE_LIMIT_ATTEMPTS", getattr(settings, "LOGIN_MAX_ATTEMPTS", 5))
    )


def _login_window() -> int:
    return int(getattr(settings, "LOGIN_RATE_LIMIT_WINDOW", getattr(settings, "LOGIN_WINDOW", 900)))


def _login_lockout_window() -> int:
    return int(
        getattr(
            settings,
            "LOGIN_RATE_LIMIT_LOCKOUT",
            getattr(settings, "LOGIN_LOCKOUT_WINDOW", 900),
        )
    )


LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCKOUT_WINDOW = 300  # 5 minutes
LOGIN_WINDOW = 900  # 15 minutes


def _trusted_proxy_count() -> int:
    return max(0, int(getattr(settings, "AMALTHEA_TRUSTED_PROXY_COUNT", 0)))


def _normalize_ip(value: str) -> str | None:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def _get_client_ip(request: HttpRequest) -> str:
    """Extract client IP from request.

    Legacy UI behavior is preserved for existing callers: trust the first
    X-Forwarded-For value when present. API login uses
    ``get_login_client_ip()`` which follows the configured proxy-trust policy.
    """
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return str(x_forwarded_for).split(",")[0].strip()
    return str(request.META.get("REMOTE_ADDR", "unknown"))


def get_login_client_ip(request: HttpRequest) -> str:
    """Return the effective client IP for API login lockout.

    Default (trusted proxy count 0): ignore X-Forwarded-For and use REMOTE_ADDR.
    When trusted proxies are configured, validate the XFF chain and use the
    right-most untrusted hop. On short/invalid chains, fall back to REMOTE_ADDR.
    """
    remote = str(request.META.get("REMOTE_ADDR", "") or "").strip() or "unknown"
    remote_norm = _normalize_ip(remote) or remote
    trusted = _trusted_proxy_count()
    if trusted <= 0:
        return remote_norm

    raw_xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if not raw_xff:
        return remote_norm
    parts = [part.strip() for part in str(raw_xff).split(",") if part.strip()]
    if len(parts) < trusted + 1:
        return remote_norm
    # Right-most untrusted hop is the element just before the trusted-proxy suffix.
    candidate = parts[-(trusted + 1)]
    return _normalize_ip(candidate) or remote_norm


def _make_keys(request: HttpRequest, username: str | None = None) -> tuple[str, str | None]:
    """Generate cache keys for IP and optional username (legacy UI path)."""
    ip = _get_client_ip(request)
    ip_key = f"login_fail:ip:{ip}"
    user_key = f"login_fail:user:{username}" if username else None
    return ip_key, user_key


def _get_attempts(key: str) -> int:
    """Get current failed attempt count for a key."""
    return int(cache.get(key, 0))


def _cache_incr(key: str, timeout: int) -> int:
    """Atomically increment a counter key, creating it with timeout if missing."""
    if cache.add(key, 0, timeout):
        # Key was created.
        pass
    try:
        return int(cache.incr(key))
    except ValueError:
        cache.set(key, 1, timeout)
        return 1


def _increment_attempts(key: str) -> int:
    """Increment and return failed attempt count for a key."""
    return _cache_incr(key, _login_window())


def _clear_attempts(key: str) -> None:
    """Clear failed attempts for a key."""
    cache.delete(key)


def _is_locked_out(request: HttpRequest, username: str | None = None) -> tuple[bool, int]:
    """Check if IP or username is locked out.

    Returns (is_locked, retry_after_seconds).
    """
    ip_key, user_key = _make_keys(request, username)

    # Check IP lockout
    ip_attempts = _get_attempts(ip_key)
    if ip_attempts >= _login_max_attempts():
        ttl = _get_cache_ttl(ip_key)
        return True, max(ttl, 1)

    # Check username lockout
    if user_key:
        user_attempts = _get_attempts(user_key)
        if user_attempts >= _login_max_attempts():
            ttl = _get_cache_ttl(user_key)
            return True, max(ttl, 1)

    return False, 0


def _get_cache_ttl(key: str) -> int:
    """Get TTL for a cache key, with fallback for LocMemCache which doesn't support ttl()."""
    try:
        return int(cast("Any", cache).ttl(key))
    except AttributeError:
        # LocMemCache doesn't support ttl(), fall back to window duration
        return _login_window()


def record_failed_login(request: HttpRequest, username: str | None = None) -> None:
    """Record a failed login attempt for IP and optional username."""
    ip_key, user_key = _make_keys(request, username)
    _increment_attempts(ip_key)
    if user_key:
        _increment_attempts(user_key)


def record_successful_login(request: HttpRequest, username: str | None = None) -> None:
    """Clear failed login counters on successful login."""
    ip_key, user_key = _make_keys(request, username)
    _clear_attempts(ip_key)
    if user_key:
        _clear_attempts(user_key)


def check_login_rate_limit(request: HttpRequest, username: str | None = None) -> tuple[bool, int]:
    """Check if login should be rate limited.

    Returns (is_allowed, retry_after_seconds).
    """
    is_locked, retry_after = _is_locked_out(request, username)
    return not is_locked, retry_after


# ---------------------------------------------------------------------------
# API login lockout (S3) — composite username+IP key, separate lockout TTL.
# ---------------------------------------------------------------------------

_SENTINEL_USERNAME = "__missing__"


def _normalize_login_identifier(identifier: str | None) -> str:
    raw = (identifier or "").strip()
    if not raw:
        return _SENTINEL_USERNAME
    # Bound length to avoid cache-key abuse; casefold for stable bucketing.
    return raw.casefold()[:150]


def _api_login_keys(request: HttpRequest, identifier: str | None) -> tuple[str, str]:
    username = _normalize_login_identifier(identifier)
    ip = get_login_client_ip(request)
    base = f"login:api:{username}:{ip}"
    return f"{base}:count", f"{base}:lock"


def check_api_login_lockout(request: HttpRequest, identifier: str | None) -> tuple[bool, int]:
    """Return (is_locked, retry_after_seconds) for API login."""
    count_key, lock_key = _api_login_keys(request, identifier)
    locked = cache.get(lock_key)
    if locked:
        retry_after = _login_lockout_window()
        try:
            ttl = int(cast("Any", cache).ttl(lock_key))
            if ttl > 0:
                retry_after = ttl
        except AttributeError:
            pass
        return True, max(retry_after, 1)

    # Defensive: if counter already reached threshold but lock key is missing,
    # restore lock key.
    if _get_attempts(count_key) >= _login_max_attempts():
        retry_after = _login_lockout_window()
        cache.add(lock_key, 1, retry_after)
        try:
            ttl = int(cast("Any", cache).ttl(lock_key))
            if ttl > 0:
                retry_after = ttl
        except AttributeError:
            pass
        return True, max(retry_after, 1)
    return False, 0


def record_api_login_failure(request: HttpRequest, identifier: str | None) -> tuple[bool, int]:
    """Record a failed API login attempt.

    Returns (is_locked, retry_after_seconds) for the *resulting* state.
    """
    count_key, lock_key = _api_login_keys(request, identifier)
    count = _cache_incr(count_key, _login_window())
    max_attempts = _login_max_attempts()
    if count >= max_attempts:
        lockout = _login_lockout_window()
        # Ensure lock key exists for the full lockout duration.
        if not cache.add(lock_key, 1, lockout):
            # Keep existing lock; do not shorten/extend unpredictably.
            pass
        retry_after = lockout
        try:
            ttl = int(cast("Any", cache).ttl(lock_key))
            if ttl > 0:
                retry_after = ttl
        except AttributeError:
            pass
        return True, max(retry_after, 1)
    return False, 0


def record_api_login_success(request: HttpRequest, identifier: str | None) -> None:
    """Clear API login failure/lockout state after a successful login."""
    count_key, lock_key = _api_login_keys(request, identifier)
    cache.delete(count_key)
    cache.delete(lock_key)
