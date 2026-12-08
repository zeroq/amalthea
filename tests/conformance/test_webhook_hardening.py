"""The webhook receiver as a trust boundary (plan §Phase 4, AC4.1—AC4.8).

These tests are mostly about **refusal and refusal ordering**, because the receiver's job is to
decide what not to trust: an unbounded body, a lying `Content-Length`, a JSON array, a document
nested deep enough to blow the mapping engine's stack, a forged secret, a flood. A receiver that
accepts these quietly is indistinguishable from one that does not exist.

Ordering is asserted as a property, not as an implementation detail: a request that is *both*
oversized and unauthenticated must be refused on size, because the body is never read.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.test import Client, RequestFactory
from django.urls import reverse

from alerts.models import Alert
from identity.models import IngestionToken, Organisation
from ingest.models import IngestionSource
from ingest.views import _throttled, webhook_alerts

PHISHING = {
    "title": "Suspicious inbox rule",
    "severity": 3,
    "sourceRef": "evt-1",
    "event": "mailbox.rule.created",
}


@pytest.fixture
def source(db: None, default_org: Organisation) -> IngestionSource:
    return IngestionSource.objects.create(
        organisation=default_org,
        slug="o365",
        name="Microsoft 365 hook",
        mapping_config={
            "title": "$.title",
            "severity": "$.severity",
            "sourceRef": "$.sourceRef",
            "correlation_key": "$.sourceRef",
        },
    )


@pytest.fixture
def source_token(source: IngestionSource, default_org: Organisation) -> str:
    """Return the plaintext token for `source`."""
    # Create a fresh token with a known secret for each test
    IngestionToken.objects.filter(source=source).delete()
    _new_token, plaintext = IngestionToken.create_token(
        source=source, organisation=default_org, name="test token"
    )
    return plaintext


@pytest.fixture
def locked_source(db: None, default_org: Organisation) -> IngestionSource:
    src = IngestionSource.objects.create(
        organisation=default_org,
        slug="locked",
        name="Secret-protected feed",
        mapping_config={},
    )
    IngestionToken.create_token(source=src, organisation=default_org, name="locked token")
    return src


@pytest.fixture
def locked_token(locked_source: IngestionSource, default_org: Organisation) -> str:
    IngestionToken.objects.filter(source=locked_source).delete()
    _new_token, plaintext = IngestionToken.create_token(
        source=locked_source, organisation=default_org, name="locked token"
    )
    return plaintext


def _post(client: Client, body: Any, **headers: str) -> Any:
    return client.post(
        reverse("alerts-webhook"),
        data=json.dumps(body),
        content_type="application/json",
        **headers,
    )


# --- happy path -----------------------------------------------------------


def test_a_well_formed_post_creates_an_alert(source: IngestionSource, source_token: str) -> None:
    response = _post(Client(), PHISHING, HTTP_AUTHORIZATION=f"Bearer {source_token}")

    assert response.status_code == 201, response.content
    body = response.json()
    assert body["title"] == "Suspicious inbox rule"
    assert body["severity"] == 3
    assert body["created"] is True
    assert body["correlation_key"] == "evt-1", "the configured JSON-path was not honoured"

    alert = Alert.objects.get(pk=body["_id"])
    assert alert.raw_payload == PHISHING, "the raw payload was not stored verbatim"
    assert alert.ingestion_source_id == source.id


def test_a_replay_is_accepted_but_not_re_stored(source: IngestionSource, source_token: str) -> None:
    """AC4.4 — a retry under back-pressure is not an error and does not duplicate the alert."""
    client = Client()
    first = _post(client, PHISHING, HTTP_AUTHORIZATION=f"Bearer {source_token}")
    second = _post(client, PHISHING, HTTP_AUTHORIZATION=f"Bearer {source_token}")

    assert first.status_code == 201
    assert second.status_code == 200, "a replay was reported as an error"
    assert second.json()["created"] is False
    assert second.json()["_id"] == first.json()["_id"]
    assert Alert.objects.count() == 1


def test_the_mapping_config_wins_over_a_literal_key(
    source: IngestionSource, source_token: str
) -> None:
    """A nested path is the whole reason Module A exists, so it must actually be used."""
    source.mapping_config = {"title": "$.detail.summary", "severity": "$.detail.rank"}
    source.save()

    response = _post(
        Client(),
        {"title": "ignored", "detail": {"summary": "real", "rank": 4}},
        HTTP_AUTHORIZATION=f"Bearer {source_token}",
    )

    assert response.status_code == 201
    assert response.json()["title"] == "real"
    assert response.json()["severity"] == 4


def test_a_source_without_a_mapping_still_works_via_literal_keys(
    db: None, default_org: Organisation
) -> None:
    src = IngestionSource.objects.create(
        organisation=default_org, slug="bare", name="Bare", mapping_config={}
    )
    IngestionToken.create_token(source=src, organisation=default_org, name="bare token")
    token = IngestionToken.objects.get(source=src)
    token.delete()
    _new_token, plaintext = IngestionToken.create_token(
        source=src, organisation=default_org, name="bare token"
    )
    response = _post(
        Client(),
        {"title": "literal", "severity": 1, "id": "x-1"},
        HTTP_AUTHORIZATION=f"Bearer {plaintext}",
    )
    assert response.status_code == 201
    assert response.json()["title"] == "literal"


# --- secrets --------------------------------------------------------------


def test_a_missing_token_is_401(source: IngestionSource) -> None:
    response = _post(Client(), {"title": "no token"})
    assert response.status_code == 401
    assert response.json()["type"] == "unauthorized"
    assert Alert.objects.count() == 0


def test_an_invalid_token_is_401(source: IngestionSource) -> None:
    response = _post(Client(), {"title": "wrong"}, HTTP_AUTHORIZATION="Bearer invalid")
    assert response.status_code == 401
    assert response.json()["type"] == "unauthorized"
    assert Alert.objects.count() == 0


def test_a_valid_token_is_accepted(source: IngestionSource, source_token: str) -> None:
    """Guards against the stored digest being compared as if it were the plaintext."""
    response = _post(Client(), {"title": "authed"}, HTTP_AUTHORIZATION=f"Bearer {source_token}")
    assert response.status_code == 201, response.content
    assert Alert.objects.count() == 1


def test_a_legacy_plaintext_secret_still_verifies(db: None, default_org: Organisation) -> None:
    """Rows created before hashing existed hold the secret verbatim; they must keep working."""
    src = IngestionSource.objects.create(
        organisation=default_org,
        slug="legacy",
        name="Legacy",
        webhook_secret_hash="plain-secret",
    )
    # Migrate the legacy secret to a token
    IngestionToken.objects.create(
        source=src,
        organisation=default_org,
        name="Migrated token for legacy",
        prefix="plain-secret"[:12],
        secret_hash="plain-secret",
    )
    response = _post(Client(), {"title": "ok"}, HTTP_AUTHORIZATION="Bearer plain-secret")
    assert response.status_code == 201


def test_a_bearer_token_is_accepted_as_the_secret(
    source: IngestionSource, source_token: str
) -> None:
    response = _post(Client(), {"title": "bearer"}, HTTP_AUTHORIZATION=f"Bearer {source_token}")
    assert response.status_code == 201


# --- size, shape, depth ---------------------------------------------------


def test_an_oversized_declared_length_is_413(source: IngestionSource, source_token: str) -> None:
    response = Client().post(
        reverse("alerts-webhook"),
        data="{}",
        content_type="application/json",
        CONTENT_LENGTH="99999999",
        HTTP_AUTHORIZATION=f"Bearer {source_token}",
    )
    assert response.status_code == 413
    assert response.json()["type"] == "entityTooLarge"


@pytest.mark.parametrize("declared", [None, "10", "0"])
def test_the_body_is_re_measured_and_not_just_the_header(
    source: IngestionSource, source_token: str, settings: Any, declared: str | None
) -> None:
    """The `Content-Length` header is a claim, so the body itself is re-measured.

    This calls the view through `RequestFactory` rather than `Client` on purpose. The test client
    builds a real WSGI environ in which the body length and `CONTENT_LENGTH` agree, so it cannot
    express the two cases that matter:

    * `declared=None` — a chunked request, where no length is announced at all and only the
      re-measured body can refuse it;
    * `declared="10"` — a sender that understates the length to slip under the header check.

    Each is a real way a body arrives larger than it claims, and each is refused by measuring rather
    than by believing the header.
    """
    from django.test import RequestFactory

    settings.WEBHOOK_MAX_BODY_SIZE = 256
    body = json.dumps({"title": "x" * 5000}).encode()

    request = RequestFactory().post(
        reverse("alerts-webhook"),
        data=body,
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {source_token}",
    )
    if declared is None:
        request.META.pop("CONTENT_LENGTH", None)
    else:
        request.META["CONTENT_LENGTH"] = declared

    response = webhook_alerts(request)

    assert response.status_code == 413, response.content
    assert Alert.objects.count() == 0


def test_malformed_json_is_400_with_fields(source: IngestionSource, source_token: str) -> None:
    response = Client().post(
        reverse("alerts-webhook"),
        data="{not json",
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {source_token}",
    )
    assert response.status_code == 400
    assert "body" in response.json()["fields"]
    assert Alert.objects.count() == 0


@pytest.mark.parametrize("body", [[1, 2, 3], '"a string"', "42", "null", "true"])
def test_a_non_object_json_body_is_400(
    source: IngestionSource, source_token: str, body: str
) -> None:
    """Valid JSON that is not an object would otherwise reach `payload.get(...)` and 500."""
    response = Client().post(
        reverse("alerts-webhook"),
        data=body,
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {source_token}",
    )
    assert response.status_code == 400, response.content
    assert response.json()["fields"]["body"]


def test_a_deeply_nested_body_is_400(source: IngestionSource, source_token: str) -> None:
    payload: Any = {"title": "deep"}
    node = payload
    for _ in range(60):
        node["child"] = {}
        node = node["child"]

    response = _post(Client(), payload, HTTP_AUTHORIZATION=f"Bearer {source_token}")
    assert response.status_code == 400
    assert "too deep" in response.json()["fields"]["body"][0]
    assert Alert.objects.count() == 0


def test_a_shallow_body_is_accepted(source: IngestionSource, source_token: str) -> None:
    response = _post(
        Client(),
        {"title": "fine", "nested": {"a": {"b": 1}}},
        HTTP_AUTHORIZATION=f"Bearer {source_token}",
    )
    assert response.status_code == 201


def test_a_non_json_content_type_is_415(source: IngestionSource, source_token: str) -> None:
    response = Client().post(
        reverse("alerts-webhook"),
        data="<xml/>",
        content_type="application/xml",
        HTTP_AUTHORIZATION=f"Bearer {source_token}",
    )
    assert response.status_code == 415


def test_a_malformed_content_length_is_400(source: IngestionSource, source_token: str) -> None:
    response = Client().post(
        reverse("alerts-webhook"),
        data="{}",
        content_type="application/json",
        CONTENT_LENGTH="banana",
        HTTP_AUTHORIZATION=f"Bearer {source_token}",
    )
    assert response.status_code == 400


def test_an_unknown_token_does_not_leak_whether_a_feed_exists(
    source: IngestionSource, source_token: str
) -> None:
    """The route is source-less, so there is no "unknown source" case left to distinguish.

    A stranger's secret and a real token's prefix with a wrong body are the same request now: one
    401, with no existence oracle for an unauthenticated caller to probe.
    """
    stranger = "zzzzzzzzzzzz" + "0" * 20
    assert not source_token.startswith(stranger[:12]), "pick a prefix that matches nothing"
    same_prefix_wrong_body = source_token[:12] + "x" * 20

    for secret in (stranger, same_prefix_wrong_body):
        response = _post(Client(), {"title": "x"}, HTTP_AUTHORIZATION=f"Bearer {secret}")
        assert response.status_code == 401
        assert response.json()["type"] == "unauthorized"
    assert Alert.objects.count() == 0


# --- coercion -------------------------------------------------------------


@pytest.mark.parametrize(
    ("sent", "stored"),
    [("4", 4), (4, 4), (2.9, 2), (None, 2), ("high", 2), (0, 2), (99, 2)],
)
def test_severity_is_coerced_or_defaulted(
    source: IngestionSource, source_token: str, sent: Any, stored: int
) -> None:
    """Out-of-range and unparsable severity falls back to the source default rather than 400-ing.

    A sender with a different severity vocabulary must still be ingestible; refusing the alert
    because its severity scale is unfamiliar loses the alert, which is the expensive mistake here.
    """
    payload = {"title": "sev"} if sent is None else {"title": "sev", "severity": sent}
    response = _post(Client(), payload, HTTP_AUTHORIZATION=f"Bearer {source_token}")
    assert response.status_code == 201, response.content
    assert Alert.objects.get(pk=response.json()["_id"]).severity == stored


def test_a_non_string_title_does_not_500(source: IngestionSource, source_token: str) -> None:
    """`str(title)` on a dict would be fine, but on an object it must not become a traceback."""
    response = _post(
        Client(),
        {"title": {"nested": "value"}},
        HTTP_AUTHORIZATION=f"Bearer {source_token}",
    )
    assert response.status_code == 201
    assert Alert.objects.get(pk=response.json()["_id"]).title == "{'nested': 'value'}"


# --- throttling -----------------------------------------------------------


def test_the_webhook_is_rate_limited(
    source: IngestionSource, source_token: str, settings: Any
) -> None:
    """A single noisy feed must not be able to flood the ingest path.

    `settings.WEBHOOK_RATE_SOURCE_PER_MIN` is read *inside* the view via `settings.X`, so
    `override_settings` takes effect without a reload.
    """
    from django.core.cache import cache

    cache.clear()
    settings.WEBHOOK_RATE_SOURCE_PER_MIN = 3
    settings.WEBHOOK_RATE_IP_PER_MIN = 0  # disable the per-IP counter for this assertion

    client = Client()
    codes = [
        _post(
            client,
            {"title": f"flood {i}", "sourceRef": f"r{i}"},
            HTTP_AUTHORIZATION=f"Bearer {source_token}",
        ).status_code
        for i in range(5)
    ]

    assert codes[:3] == [201, 201, 201]
    assert codes[3] == 429, f"the limit did not engage: {codes}"
    assert Alert.objects.count() == 3, "a throttled request still wrote an alert"
    cache.clear()


def test_throttling_is_per_source_not_global(
    source: IngestionSource, source_token: str, settings: Any, default_org: Organisation
) -> None:
    """One noisy feed must not spend another's budget."""
    from django.core.cache import cache

    cache.clear()
    src2 = IngestionSource.objects.create(
        organisation=default_org, slug="quiet", name="Quiet", mapping_config={}
    )
    IngestionToken.create_token(source=src2, organisation=default_org, name="quiet token")
    token2 = IngestionToken.objects.get(source=src2)
    token2.delete()
    _new_token2, plaintext2 = IngestionToken.create_token(
        source=src2, organisation=default_org, name="quiet token"
    )

    settings.WEBHOOK_RATE_SOURCE_PER_MIN = 2
    settings.WEBHOOK_RATE_IP_PER_MIN = 0

    client = Client()
    for i in range(4):
        _post(
            client,
            {"title": f"n{i}", "sourceRef": f"n{i}"},
            HTTP_AUTHORIZATION=f"Bearer {source_token}",
        )

    assert (
        _post(
            client, {"title": "still fine"}, HTTP_AUTHORIZATION=f"Bearer {plaintext2}"
        ).status_code
        == 201
    ), "one source exhausting its limit blocked a different source"
    cache.clear()


def test_throttling_is_per_ip_not_global(
    source: IngestionSource, source_token: str, settings: Any
) -> None:
    """The per-IP counter (`WEBHOOK_RATE_IP_PER_MIN`, verifier V3) must hold on its own.

    `test_the_webhook_is_rate_limited` disables the per-IP counter to assert only the
    per-source budget; here the per-source budget is lifted so the per-IP key is the only
    thing that can answer 429. Two different `REMOTE_ADDR`s then share neither budget, and a
    single address exhausts its own.
    """
    from django.core.cache import cache

    cache.clear()
    settings.WEBHOOK_RATE_SOURCE_PER_MIN = 0  # disable the per-source counter for this assertion
    settings.WEBHOOK_RATE_IP_PER_MIN = 2

    noisy = Client()
    codes = [
        _post(
            noisy,
            {"title": f"ip {i}", "sourceRef": f"ip{i}"},
            HTTP_AUTHORIZATION=f"Bearer {source_token}",
        ).status_code
        for i in range(4)
    ]
    assert codes[:2] == [201, 201]
    assert codes[2] == 429, f"the per-IP limit did not engage: {codes}"
    assert Alert.objects.count() == 2, "a throttled request still wrote an alert"

    # A second address has its own budget: the 429s above must not have spent it.
    other = Client(REMOTE_ADDR="203.0.113.77")
    assert (
        _post(
            other,
            {"title": "other ip", "sourceRef": "other"},
            HTTP_AUTHORIZATION=f"Bearer {source_token}",
        ).status_code
        == 201
    ), "one address exhausting its limit blocked a different address"
    cache.clear()


def test_preauth_budget_bounds_unauthenticated_floods(
    source: IngestionSource, source_token: str, settings: Any
) -> None:
    """Junk secrets get their own cheap budget before the token table is consulted."""
    cache.clear()
    settings.WEBHOOK_PREAUTH_RATE_IP_PER_MIN = 2
    settings.WEBHOOK_RATE_IP_PER_MIN = 0

    noisy = Client()
    codes = [
        _post(noisy, {"title": "junk"}, HTTP_AUTHORIZATION="Bearer wrong").status_code
        for _ in range(4)
    ]
    assert codes == [401, 401, 429, 429], f"the pre-auth limit did not engage: {codes}"
    assert Alert.objects.count() == 0, "a throttled request still wrote an alert"

    other = Client(REMOTE_ADDR="203.0.113.78")
    assert (
        _post(other, {"title": "real"}, HTTP_AUTHORIZATION=f"Bearer {source_token}").status_code
        == 201
    ), "one address exhausting the pre-auth budget blocked a different address"
    cache.clear()


def test_bad_secrets_do_not_spend_the_post_auth_ip_budget(
    source: IngestionSource, source_token: str, settings: Any
) -> None:
    """The pre-auth budget is distinct: anonymous noise cannot starve a real sender."""
    cache.clear()
    settings.WEBHOOK_PREAUTH_RATE_IP_PER_MIN = 0  # isolate the post-auth counter
    settings.WEBHOOK_RATE_SOURCE_PER_MIN = 0
    settings.WEBHOOK_RATE_IP_PER_MIN = 2

    client = Client()
    for _ in range(10):
        assert _post(client, {"title": "x"}, HTTP_AUTHORIZATION="Bearer wrong").status_code == 401

    assert (
        _post(client, {"title": "real"}, HTTP_AUTHORIZATION=f"Bearer {source_token}").status_code
        == 201
    )
    cache.clear()


def test_the_token_throttle_key_does_not_contain_the_prefix(
    source: IngestionSource, source_token: str, default_org: Organisation
) -> None:
    """The token prefix is a lookup identity, not a cache-key component."""
    from django.core.cache import cache

    cache.clear()
    token = IngestionToken.objects.get(source=source)
    request = RequestFactory().post(
        "/api/v1/alerts/webhook/", HTTP_AUTHORIZATION=f"Bearer {source_token}"
    )
    with mock.patch("ingest.views.cache.add", wraps=cache.add) as add:
        _throttled(request, source, token)

    keys = [str(call.args[0]) for call in add.call_args_list]
    assert keys, "no throttle bucket was touched"
    assert all(token.prefix not in key for key in keys)
    digest = hashlib.sha256(token.prefix.encode("utf-8")).hexdigest()[:16]
    assert any(f"wh:token:{digest}:" in key for key in keys)
    cache.clear()


def test_the_secret_is_checked_before_the_rate_budget_is_spent(
    locked_source: IngestionSource, locked_token: str, settings: Any
) -> None:
    """An unauthenticated flood must not be able to throttle a legitimate sender out.

    Throttling sits after the secret check for exactly this reason; this test would fail if the order
    were swapped, because the bad-secret requests would consume the budget.
    """
    from django.core.cache import cache

    cache.clear()
    settings.WEBHOOK_RATE_SOURCE_PER_MIN = 5
    settings.WEBHOOK_RATE_IP_PER_MIN = 0

    client = Client()
    for _ in range(10):
        assert _post(client, {"title": "x"}, HTTP_AUTHORIZATION="Bearer wrong").status_code == 401

    assert (
        _post(client, {"title": "real"}, HTTP_AUTHORIZATION=f"Bearer {locked_token}").status_code
        == 201
    )
    cache.clear()


@pytest.mark.django_db
def test_webhook_ldt_submapping_selects_config(
    default_org: Organisation,
) -> None:
    """Webhook end-to-end: CrowdStrike-style payload with raw `type: ldt` selects a submapping
    affecting title, severity, correlation key, and observables."""
    from alerts.models import Alert
    from identity.models import IngestionToken
    from ingest.models import IngestionSource

    source = IngestionSource.objects.create(
        organisation=default_org,
        slug="crowdstrike-edr-submap",
        name="Crowdstrike EDR Submap",
        mapping_config={
            "version": 2,
            "submappings": {
                "ldt": {
                    "version": 2,
                    "fields": {
                        "title": {"paths": ["$.name"], "transform": "str"},
                        "severity": {"paths": ["$.severity"], "transform": "severity_score"},
                    },
                    "observables": [
                        {"type": "ip", "paths": ["$.source.ip"]},
                    ],
                },
            },
        },
    )
    # Create a token for the source
    _token, plaintext = IngestionToken.create_token(
        source=source, organisation=default_org, name="edr"
    )

    payload = {
        "name": "HiveCredTheft",
        "severity": 90,
        "type": "ldt",
        "id": "ind:2f1c9a",
        "timestamp": "2026-10-15T15:31:38.403385204Z",
    }

    response = Client().post(
        reverse("alerts-webhook"),
        data=payload,
        content_type="application/json",
        headers={"X-Webhook-Secret": plaintext},
    )
    assert response.status_code == 201, response.content

    alert = Alert.objects.get(owner_org=default_org)
    assert alert.title == "HiveCredTheft"
    assert alert.severity == 4  # 90 → Critical via severity_score
    assert alert.type == "ldt"
    assert alert.source_ref == "ind:2f1c9a"


@pytest.mark.django_db
def test_webhook_typeless_payload_uses_master(
    default_org: Organisation,
) -> None:
    """Webhook end-to-end: typeless payload uses master for all interpreted fields."""
    from alerts.models import Alert
    from identity.models import IngestionToken
    from ingest.models import IngestionSource

    source = IngestionSource.objects.create(
        organisation=default_org,
        slug="bare-feed",
        name="Bare Feed",
        mapping_config={
            "version": 2,
            "submappings": {
                "ldt": {
                    "version": 2,
                    "fields": {
                        "title": {"paths": ["$.name"], "transform": "str"},
                    },
                },
            },
            "fields": {"title": {"paths": ["$.name"]}},
        },
    )
    # Create a token for the source
    _token, plaintext = IngestionToken.create_token(
        source=source, organisation=default_org, name="edr"
    )

    payload = {"name": "Suspicious activity"}  # no "type" key

    response = Client().post(
        reverse("alerts-webhook"),
        data=payload,
        content_type="application/json",
        headers={"X-Webhook-Secret": plaintext},
    )
    assert response.status_code == 201, response.content

    alert = Alert.objects.get(owner_org=default_org)
    # No type key → master config used → title from $.name, severity defaults to 2
    assert alert.title == "Suspicious activity"
    assert alert.severity == 2


def test_mutation_webhook_idempotency(source: IngestionSource, source_token: str) -> None:
    """R11: without get_or_create a replay is no longer idempotent.

    The contract test asserts a replay returns 200 with the same id and leaves one row. Replace the
    lookup with a straight create and the second request violates the unique triple instead — so the
    contract assertion can fail.
    """
    from tests.conformance._behaviour_mutation import behaviour_mutation

    client = Client(raise_request_exception=False)
    first = _post(client, PHISHING, HTTP_AUTHORIZATION=f"Bearer {source_token}")
    assert first.status_code == 201

    def create_only(**kwargs: Any) -> tuple[Alert, bool]:
        defaults = kwargs.pop("defaults", {})
        return Alert.objects.create(**{**kwargs, **defaults}), True

    with behaviour_mutation("ingest.pipeline.Alert.objects.get_or_create", create_only):
        second = _post(client, PHISHING, HTTP_AUTHORIZATION=f"Bearer {source_token}")

    assert second.status_code == 500, "a replay without get_or_create must not be a 200 no-op"
    assert Alert.objects.count() == 1
