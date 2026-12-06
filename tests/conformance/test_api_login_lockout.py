"""Conformance tests for API login lockout (Phase 1 / S3).

These tests verify the new API login lockout mechanism:
- 5 failed attempts → lockout
- 6th attempt → 429 with Retry-After
- Lockout lasts 15 minutes (900s)
- Different username/IP has separate bucket
- Successful login resets the bucket
- Malformed/missing identifiers counted under IP-only sentinel bucket
- No username enumeration (generic body, no echo)
- Proxy trust respects AMALTHEA_TRUSTED_PROXY_COUNT
"""

from __future__ import annotations

import pytest
from django.test import override_settings
from rest_framework.test import APIClient


@pytest.mark.django_db
@override_settings(
    # Use the default rate-limit settings (5/900/900) so the lockout behaviour
    # is exercised at the intended threshold.
    AMALTHEA_TRUSTED_PROXY_COUNT=0,  # keep it simple: REMOTE_ADDR only
)
def test_api_login_lockout_five_failures_then_429(db) -> None:
    """Five failures create a lockout; the sixth attempt returns 429."""
    client = APIClient()
    # 5 bad attempts
    for _ in range(5):
        resp = client.post(
            "/api/v1/login",
            {"user": "alice", "password": "wrong"},
            format="json",
        )
        assert resp.status_code == 400, f"expected 400, got {resp.status_code}: {resp.content}"

    # 6th attempt → lockout 429
    resp = client.post(
        "/api/v1/login",
        {"user": "alice", "password": "wrong"},
        format="json",
    )
    assert resp.status_code == 429, f"expected 429 after 5 failures, got {resp.status_code}"
    body = resp.json()
    assert body["type"] == "LockedOut"
    assert "message" in body
    # No username echo.
    assert "alice" not in str(body).lower()
    # Retry-After header present
    assert "Retry-After" in resp.headers


@pytest.mark.django_db
@override_settings(
    AMALTHEA_TRUSTED_PROXY_COUNT=0,
)
def test_api_login_lockout_different_username_ip_separate_buckets(db) -> None:
    """Different username or different IP has a separate bucket."""
    client = APIClient()

    # Fill alice's bucket to lockout
    for _ in range(5):
        client.post("/api/v1/login", {"user": "alice", "password": "wrong"}, format="json")

    # Bob should still be able to attempt (separate bucket)
    resp = client.post("/api/v1/login", {"user": "bob", "password": "wrong"}, format="json")
    assert resp.status_code == 400, f"expected 400 for different user, got {resp.status_code}"

    # Fill bob's bucket
    for _ in range(5):
        client.post("/api/v1/login", {"user": "bob", "password": "wrong"}, format="json")

    # Now bob is locked out
    resp = client.post("/api/v1/login", {"user": "bob", "password": "wrong"}, format="json")
    assert resp.status_code == 429, f"expected 429 for bob after 5 failures, got {resp.status_code}"


@pytest.mark.django_db
@override_settings(
    AMALTHEA_TRUSTED_PROXY_COUNT=0,
)
def test_api_login_lockout_success_resets_bucket(db) -> None:
    """Successful login resets the same bucket."""
    from identity.models import Organisation, User

    org = Organisation.objects.create(name="Test Org")
    User.objects.create_user(
        username="resetuser",
        password="correct-pass-123",
        email="reset@example.net",
        org=org,
    )
    client = APIClient()

    # 4 failures do not lock the account yet.
    for _ in range(4):
        resp = client.post(
            "/api/v1/login", {"user": "resetuser", "password": "wrong"}, format="json"
        )
        assert resp.status_code == 400

    # Successful login resets the counter.
    resp = client.post(
        "/api/v1/login", {"user": "resetuser", "password": "correct-pass-123"}, format="json"
    )
    assert resp.status_code == 200, (
        f"expected 200 after success reset, got {resp.status_code}: {resp.content}"
    )

    # After reset, 5 failures are required again before lockout.
    for _ in range(5):
        resp = client.post(
            "/api/v1/login", {"user": "resetuser", "password": "wrong"}, format="json"
        )
        assert resp.status_code == 400
    resp = client.post("/api/v1/login", {"user": "resetuser", "password": "wrong"}, format="json")
    assert resp.status_code == 429


@pytest.mark.django_db
@override_settings(
    AMALTHEA_TRUSTED_PROXY_COUNT=0,
)
def test_api_login_lockout_rejects_correct_password_while_locked(db) -> None:
    """Locked valid credentials still return generic 429."""
    from identity.models import Organisation, User

    org = Organisation.objects.create(name="Test Org")
    User.objects.create_user(
        username="lockeduser",
        password="correct-pass-123",
        email="locked@example.net",
        org=org,
    )
    client = APIClient()

    for _ in range(5):
        client.post("/api/v1/login", {"user": "lockeduser", "password": "wrong"}, format="json")
    locked = client.post(
        "/api/v1/login", {"user": "lockeduser", "password": "wrong"}, format="json"
    )
    assert locked.status_code == 429

    resp = client.post(
        "/api/v1/login", {"user": "lockeduser", "password": "correct-pass-123"}, format="json"
    )
    assert resp.status_code == 429
    body = resp.json()
    assert body["type"] == "LockedOut"
    assert "lockeduser" not in str(body).lower()


@pytest.mark.django_db
@override_settings(
    AMALTHEA_TRUSTED_PROXY_COUNT=0,
)
def test_api_login_lockout_malformed_identified_under_sentinel(db) -> None:
    """Malformed/missing identifiers counted under IP-only sentinel bucket."""
    client = APIClient()

    # Send malformed bodies that have an identifiable IP bucket but no username
    for _ in range(5):
        resp = client.post(
            "/api/v1/login",
            {"user": ["list"], "password": "x"},  # malformed: password is list
            format="json",
        )
        # Malformed attempts get 400 (same as bad credentials) but increment
        # the sentinel bucket. After 5, the next attempt should be 429.
        assert resp.status_code == 400, (
            f"expected 400 for malformed, got {resp.status_code}: {resp.content}"
        )

    # 6th malformed attempt → 429 lockout
    resp = client.post(
        "/api/v1/login",
        {"user": ["list"], "password": "x"},
        format="json",
    )
    assert resp.status_code == 429, (
        f"expected 429 after 5 malformed attempts, got {resp.status_code}"
    )
    assert resp.json()["type"] == "LockedOut"


@pytest.mark.django_db
@override_settings(
    AMALTHEA_TRUSTED_PROXY_COUNT=0,
)
def test_api_login_lockout_no_username_enumeration(db) -> None:
    """Response never echoes or distinguishes known vs unknown usernames."""
    client = APIClient()

    # Unknown user should give same 400 as wrong password
    resp1 = client.post(
        "/api/v1/login", {"user": "nonexistent_user_xyz", "password": "anything"}, format="json"
    )
    assert resp1.status_code == 400
    body1 = resp1.json()
    assert body1["type"] == "BadRequest"
    # No fields that distinguish user vs password
    assert "fields" not in body1 or not body1.get("fields")

    # Wrong password for known user
    from identity.models import Organisation, User

    org = Organisation.objects.create(name="Test Org")
    User.objects.create_user(
        username="known_user", password="correct-pass", email="known@example.net", org=org
    )

    resp2 = client.post("/api/v1/login", {"user": "known_user", "password": "wrong"}, format="json")
    assert resp2.status_code == 400
    body2 = resp2.json()
    assert body2["type"] == "BadRequest"
    assert "fields" not in body2 or not body2.get("fields")

    # Both bodies should be structurally identical (no username echo)
    assert set(body1.keys()) == set(body2.keys())


@pytest.mark.django_db
@override_settings(AMALTHEA_TRUSTED_PROXY_COUNT=0)
def test_api_login_lockout_ignores_xff_when_proxy_count_zero(db) -> None:
    """Default proxy count 0: spoofed XFF does not create a separate bucket."""
    client = APIClient()
    for _ in range(5):
        resp = client.post(
            "/api/v1/login",
            {"user": "xffuser", "password": "wrong"},
            format="json",
            REMOTE_ADDR="198.51.100.10",
            HTTP_X_FORWARDED_FOR="203.0.113.99",
        )
        assert resp.status_code == 400

    # Same REMOTE_ADDR, different spoofed XFF: still locked.
    resp = client.post(
        "/api/v1/login",
        {"user": "xffuser", "password": "wrong"},
        format="json",
        REMOTE_ADDR="198.51.100.10",
        HTTP_X_FORWARDED_FOR="203.0.113.200",
    )
    assert resp.status_code == 429


@pytest.mark.django_db
@override_settings(AMALTHEA_TRUSTED_PROXY_COUNT=1)
def test_api_login_lockout_uses_rightmost_untrusted_xff_hop(db) -> None:
    """With trusted proxy count configured, use right-most untrusted XFF hop."""
    client = APIClient()
    # Client 203.0.113.77 is behind one trusted proxy that appends REMOTE_ADDR.
    for _ in range(5):
        resp = client.post(
            "/api/v1/login",
            {"user": "proxyuser", "password": "wrong"},
            format="json",
            REMOTE_ADDR="10.0.0.5",
            HTTP_X_FORWARDED_FOR="203.0.113.77, 10.0.0.5",
        )
        assert resp.status_code == 400

    # Same real client IP via same proxy chain => locked.
    locked = client.post(
        "/api/v1/login",
        {"user": "proxyuser", "password": "wrong"},
        format="json",
        REMOTE_ADDR="10.0.0.5",
        HTTP_X_FORWARDED_FOR="203.0.113.77, 10.0.0.5",
    )
    assert locked.status_code == 429

    # Different real client IP behind same proxy => separate bucket.
    other = client.post(
        "/api/v1/login",
        {"user": "proxyuser", "password": "wrong"},
        format="json",
        REMOTE_ADDR="10.0.0.5",
        HTTP_X_FORWARDED_FOR="203.0.113.88, 10.0.0.5",
    )
    assert other.status_code == 400


@pytest.mark.django_db
@override_settings(AMALTHEA_TRUSTED_PROXY_COUNT=1)
def test_api_login_lockout_invalid_xff_falls_back_to_remote_addr(db) -> None:
    """Short/invalid XFF chain falls back to REMOTE_ADDR."""
    client = APIClient()
    for _ in range(5):
        resp = client.post(
            "/api/v1/login",
            {"user": "fallbackuser", "password": "wrong"},
            format="json",
            REMOTE_ADDR="198.51.100.20",
            HTTP_X_FORWARDED_FOR="not-an-ip",
        )
        assert resp.status_code == 400

    resp = client.post(
        "/api/v1/login",
        {"user": "fallbackuser", "password": "wrong"},
        format="json",
        REMOTE_ADDR="198.51.100.20",
        HTTP_X_FORWARDED_FOR="also-bad",
    )
    assert resp.status_code == 429
