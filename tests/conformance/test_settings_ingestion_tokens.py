"""Conformance tests for the Settings → Sources ingestion-token surface.

Covers PLAN-2026-10-15-settings-sources-ingestion-tokens AC-5..AC-17:

* cross-org invisibility for admins (the owner's hard requirement) — AC-5/AC-16
* show-once plaintext, stored only as a hash, never re-rendered — AC-8/AC-10
* the `secret_hash` never reaches the list page — AC-6
* analyst/viewer are locked out of all four routes — AC-7
* the audit trail records create/revoke without leaking secrets — AC-13/AC-17
* an admin can only ever mint for their own org; a superAdmin must name an
  org (and can target any) — AC-11/AC-12
* the end-to-end loop: mint in the UI → webhook accepted (201, stamped with the
  org) → revoke in the UI → the same secret is now rejected (401) — AC-9/AC-15

PLAN-2026-10-16-token-created-modal (TestModalShowOnce / TestModalJsPins):

* the create-POST success renders the full Sources page (shell + stylesheet
  links), not a bare fragment — AC1
* that page carries the autoopened `token-created-modal` dialog — AC2
* the dialog is `data-modal-static` and no other dialog gains it — AC3/AC7
* the dialog footer has a single Close anchor and no Cancel — AC4
* `GET /settings/sources` is unchanged (no dialog, no plaintext) — AC6
* the plaintext element is unique and confined to the dialog body — AC5
* textual pins on modal.js's Escape guard and the anchor preventDefault — AC8
* rendered pages carry no leaked `{#`/`#}` comment markers (a multi-line `{# #}` is not
  a Django comment and renders as literal text); the repo-wide mechanical guard is
  `test_ui_inline_assets.py::test_no_multiline_inline_comment`

The end-to-end test is the one that proves the feature is real: it is the first
test to exercise the show-once render and the webhook together, and it was the
missing coverage that let a context-name mismatch (an empty plaintext modal)
reach a green suite.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest import mock

import pytest
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from alerts.models import Alert
from identity.models import AuditLog, IngestionToken, Organisation, User
from ingest.models import IngestionSource
from ui.views.ingestion_tokens import _lock_source

# The show-once modal renders `<code id="token-plaintext">{{ plaintext }}</code>`.
_PLAINTEXT_RE = re.compile(r'id="token-plaintext">([^<]+)<')


def _dialog_tag(html: str, modal_id: str) -> str:
    """Return the opening ``<dialog id="…">`` tag so its attributes can be inspected."""
    match = re.search(rf'<dialog id="{re.escape(modal_id)}"[^>]*>', html)
    assert match is not None, f"dialog id={modal_id!r} not found in rendered HTML"
    return match.group(0)


@pytest.fixture(autouse=True)
def _clear_webhook_throttle():
    """The webhook throttle keys partly off REMOTE_ADDR, which every test client shares.

    Clearing the cache keeps these tests independent of the order and count of
    webhook posts made elsewhere in the suite (WEBHOOK_RATE_IP_PER_MIN).
    """
    cache.clear()
    yield
    cache.clear()


def _mk_org(name: str) -> Organisation:
    return Organisation.objects.create(name=name)


def _mk_user(login: str, org: Organisation, role: str = "analyst") -> User:
    return User.objects.create(
        login=login,
        username=login,
        email=f"{login}@example.net",
        org=org,
        role=role,
        is_active=True,
    )


def _ui_client(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


def _mk_source(
    slug: str = "src", name: str = "Source", *, organisation: Organisation | None = None
) -> IngestionSource:
    """Create a feed. ADR-009 made `IngestionSource` org-owned, so it needs an owner.

    Defaults to the default organisation for the (many) callers that only care that *a* feed exists;
    the ones that care about the tenant pass one explicitly.
    """
    if organisation is None:
        organisation = Organisation.objects.get_or_create(
            name=getattr(settings, "AMALTHEA_DEFAULT_ORG_NAME", "Default")
        )[0]
    return IngestionSource.objects.create(slug=slug, name=name, organisation=organisation)


def _create_token_via_ui(
    client: Client,
    *,
    source: IngestionSource,
    name: str,
    organisation: Organisation | None = None,
):
    # The feed is chosen by *name*, not by slug: the webhook URL carries no source, so the source is
    # only the mapping profile the token points at.
    data: dict[str, str] = {"source_name": source.name, "name": name}
    if organisation is not None:
        data["organisation"] = str(organisation.id)
    data["token_create_nonce"] = _token_create_nonce_from(client)
    return client.post(reverse("ui-settings-token-create"), data)


def _token_create_nonce_from(client: Client) -> str:
    body = client.get(reverse("ui-settings-sources")).content.decode()
    match = re.search(r'name="token_create_nonce" value="([^"]+)" form="token-create-form"', body)
    assert match, "token create form did not render a nonce"
    return match.group(1)


def _create_token_via_ui_with_nonce(
    client: Client,
    *,
    source: IngestionSource,
    name: str,
    organisation: Organisation | None = None,
    nonce: str | None = None,
):
    data: dict[str, str] = {"source_name": source.name, "name": name}
    if organisation is not None:
        data["organisation"] = str(organisation.id)
    data["token_create_nonce"] = nonce or _token_create_nonce_from(client)
    return client.post(reverse("ui-settings-token-create"), data)


def _localhost_webhook(client: Client, token: str, *, source_ref: str):
    return client.post(
        "/api/v1/alerts/webhook/",
        data=json.dumps({"title": "Test alert", "sourceRef": source_ref}),
        content_type="application/json",
        HTTP_X_WEBHOOK_SECRET=token,
    )


def _plaintext_from(response) -> str:
    match = _PLAINTEXT_RE.search(response.content.decode())
    assert match, "the show-once response did not render a plaintext token"
    return match.group(1).strip()


class TestShowOnce:
    """AC-8/AC-10 — the secret is shown exactly once, then only ever a hash."""

    def test_show_once_displays_the_plaintext_then_persists_only_a_hash(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source()

        resp = _create_token_via_ui(client, source=source, name="prod")
        assert resp.status_code == 200
        plaintext = _plaintext_from(resp)

        token = IngestionToken.objects.get(name="prod")
        assert token.secret_hash != plaintext
        assert plaintext not in token.secret_hash
        assert token.verify(plaintext) is True
        assert plaintext[:12] == token.prefix

        # The list page (the only other page that renders the token) never shows it again.
        list_body = client.get(reverse("ui-settings-sources")).content.decode()
        assert plaintext not in list_body

    def test_show_once_modal_names_the_concrete_webhook_endpoint(self, db: None) -> None:
        """The modal must show the real endpoint, not an empty string (regression guard)."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source(slug="crowdstrike", name="Crowdstrike")

        body = _create_token_via_ui(client, source=source, name="prod").content.decode()
        assert "/api/v1/alerts/webhook/" in body


class TestHashSecrecy:
    """AC-6 — the stored hash never appears in rendered HTML."""

    def test_secret_hash_is_absent_from_the_list_page(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source(organisation=org)
        token, _ = IngestionToken.create_token(source=source, organisation=org, name="prod")

        body = client.get(reverse("ui-settings-sources")).content.decode()
        assert token.secret_hash not in body
        # Non-vacuous: the token row really is on the page.
        assert token.prefix in body


class TestCrossOrgIsolation:
    """AC-5/AC-16 — an admin of one org can neither see nor revoke another's tokens."""

    def test_admin_list_excludes_other_orgs_tokens(self, db: None) -> None:
        org_a = _mk_org("Org A")
        org_b = _mk_org("Org B")
        admin_a = _mk_user("admin-a", org_a, role="admin")
        # ADR-009: a feed belongs to one org, so the two tenants have one each.
        _mine, _ = IngestionToken.create_token(
            source=_mk_source(organisation=org_a), organisation=org_a, name="org-a-token"
        )
        other, _ = IngestionToken.create_token(
            source=_mk_source(slug="src-b", organisation=org_b),
            organisation=org_b,
            name="org-b-only-token",
        )

        body = _ui_client(admin_a).get(reverse("ui-settings-sources")).content.decode()
        assert "org-a-token" in body, "the non-vacuous half: A's own token is on the page"
        assert "org-b-only-token" not in body
        assert other.prefix not in body
        assert "Org B" not in body

    def test_admin_cannot_revoke_another_orgs_token(self, db: None) -> None:
        org_a = _mk_org("Org A")
        org_b = _mk_org("Org B")
        admin_a = _mk_user("admin-a", org_a, role="admin")
        other, _ = IngestionToken.create_token(
            source=_mk_source(slug="src-b", organisation=org_b), organisation=org_b, name="theirs"
        )

        resp = _ui_client(admin_a).post(
            reverse("ui-settings-token-revoke", kwargs={"token_id": other.id})
        )
        assert resp.status_code == 404
        other.refresh_from_db()
        assert other.revoked_at is None, "a cross-org revoke mutated another tenant's token"


class TestRoleGates:
    """AC-7 — analyst and viewer get a uniform 404 on every route in the surface."""

    @pytest.mark.parametrize("role", ["analyst", "viewer"])
    def test_non_admin_roles_are_locked_out(self, db: None, role: str) -> None:
        org = _mk_org("Org1")
        user = _mk_user(f"user-{role}", org, role=role)
        client = _ui_client(user)
        source = _mk_source(organisation=org)
        token, _ = IngestionToken.create_token(source=source, organisation=org, name="existing")

        assert client.get(reverse("ui-settings")).status_code == 404
        assert client.get(reverse("ui-settings-sources")).status_code == 404
        # ADR-009: the source page is behind the same gate (admin + superAdmin only).
        assert (
            client.get(
                reverse("ui-settings-source-detail", kwargs={"source_id": source.id})
            ).status_code
            == 404
        )
        assert (
            client.post(
                reverse("ui-settings-token-create"),
                {"source_name": source.name, "name": "sneaky"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                reverse("ui-settings-token-revoke", kwargs={"token_id": token.id})
            ).status_code
            == 404
        )
        # And the blocked POST had no side effect.
        assert not IngestionToken.objects.filter(name="sneaky").exists()
        token.refresh_from_db()
        assert token.revoked_at is None


class TestAuditTrail:
    """AC-13/AC-17 — create and revoke are audited, with no secret material."""

    def test_create_and_revoke_are_audited_without_secrets(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source()

        resp = _create_token_via_ui(client, source=source, name="prod")
        plaintext = _plaintext_from(resp)
        token = IngestionToken.objects.get(name="prod")

        created = AuditLog.objects.get(action="ingestion_token.created")
        assert created.actor_id == admin.id
        assert created.target_type == "IngestionToken"
        assert created.target_id == str(token.id)
        assert created.target_org_id == org.id
        assert plaintext not in str(created.__dict__)

        client.post(reverse("ui-settings-token-revoke", kwargs={"token_id": token.id}))

        revoked = AuditLog.objects.get(action="ingestion_token.revoked")
        assert revoked.actor_id == admin.id
        assert revoked.target_type == "IngestionToken"
        assert revoked.target_id == str(token.id)
        assert revoked.target_org_id == org.id
        assert plaintext not in str(revoked.__dict__)


class TestSuperadminOrgHandling:
    """AC-12 — a superAdmin must name an org, and can target any org."""

    def test_superadmin_without_organisation_is_rejected(self, db: None) -> None:
        org = _mk_org("Org1")
        superadmin = _mk_user("super", org, role="superAdmin")
        source = _mk_source()

        resp = _create_token_via_ui(_ui_client(superadmin), source=source, name="prod")
        assert resp.status_code == 302
        assert not IngestionToken.objects.filter(name="prod").exists()

    def test_superadmin_can_mint_for_a_chosen_organisation(self, db: None) -> None:
        org_a = _mk_org("Org A")
        org_b = _mk_org("Org B")
        superadmin = _mk_user("super", org_a, role="superAdmin")
        source = _mk_source()

        resp = _create_token_via_ui(
            _ui_client(superadmin), source=source, name="prod", organisation=org_b
        )
        assert resp.status_code == 200
        assert IngestionToken.objects.get(name="prod").organisation_id == org_b.id

    def test_superadmin_list_shows_tokens_from_every_org(self, db: None) -> None:
        org_a = _mk_org("Org A")
        org_b = _mk_org("Org B")
        superadmin = _mk_user("super", org_a, role="superAdmin")
        IngestionToken.create_token(
            source=_mk_source(organisation=org_a), organisation=org_a, name="token-a"
        )
        IngestionToken.create_token(
            source=_mk_source(slug="src-b", organisation=org_b), organisation=org_b, name="token-b"
        )

        body = _ui_client(superadmin).get(reverse("ui-settings-sources")).content.decode()
        assert "token-a" in body
        assert "token-b" in body
        assert "Org A" in body
        assert "Org B" in body


class TestAdminOrgBinding:
    """AC-11 — an admin's org is taken from the session, never from the POST body."""

    def test_admin_cannot_mint_for_another_org(self, db: None) -> None:
        org_a = _mk_org("Org A")
        org_b = _mk_org("Org B")
        admin_a = _mk_user("admin-a", org_a, role="admin")
        source = _mk_source()

        resp = _create_token_via_ui(
            _ui_client(admin_a), source=source, name="prod", organisation=org_b
        )
        assert resp.status_code == 200
        token = IngestionToken.objects.get(name="prod")
        assert token.organisation_id == org_a.id, "an admin minted a token for another tenant"

    def test_an_admin_cannot_bind_a_token_to_another_orgs_feed(self, db: None) -> None:
        """AC-11 / §10.12-fu4 — a foreign feed name must not produce a foreign-bound token."""
        org_a, org_b = _mk_org("Org A"), _mk_org("Org B")
        admin_a = _mk_user("admin-a", org_a, role="admin")
        foreign_source = _mk_source(slug="foreign", name="Foreign Feed", organisation=org_b)

        resp = _create_token_via_ui(
            _ui_client(admin_a), source=foreign_source, name="prod", organisation=org_b
        )

        assert resp.status_code == 200
        token = IngestionToken.objects.get(name="prod")
        foreign_source.refresh_from_db()
        assert token.organisation_id == org_a.id
        assert token.source.organisation_id == org_a.id
        assert token.source_id != foreign_source.id
        assert not IngestionToken.objects.filter(source=foreign_source).exists()


class TestEndToEnd:
    """AC-9/AC-15 — mint in the UI, use it on the webhook, revoke it, and watch it fail."""

    def test_mint_then_webhook_then_revoke_then_rejected(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source(slug="e2e-src", name="E2E Src")

        # 1. Mint through the UI and read the plaintext off the show-once modal.
        resp = _create_token_via_ui(client, source=source, name="prod")
        assert resp.status_code == 200
        plaintext = _plaintext_from(resp)
        token = IngestionToken.objects.get(name="prod")

        # 2. The freshly-minted secret authenticates a webhook, stamped with the admin's org.
        accepted = _localhost_webhook(client, plaintext, source_ref="e2e-1")
        assert accepted.status_code == 201, accepted.content
        alert = Alert.objects.get(pk=accepted.json()["_id"])
        assert alert.owner_org_id == org.id

        # 3. Revoke the token through the UI.
        revoked = client.post(reverse("ui-settings-token-revoke", kwargs={"token_id": token.id}))
        assert revoked.status_code == 302
        token.refresh_from_db()
        assert token.revoked_at is not None

        # 4. The same secret is now refused.
        rejected = _localhost_webhook(client, plaintext, source_ref="e2e-2")
        assert rejected.status_code == 401
        assert rejected.json()["type"] == "unauthorized"


class TestTokenActivationLifecycle:
    """TODO §10a/§10b — deactivate (reversible pause), activate (resume), delete (inactive only).

    The point of the split: `revoke` is terminal, so pausing a credential used to mean losing it.
    `deactivated_at` adds a pause that a feed can come back from, and a delete that only ever
    touches a token nobody is presenting any more.
    """

    def _mint(self, org: Organisation, admin: User, *, slug: str, name: str = "prod"):
        """Mint through the UI and return `(client, token, plaintext)`.

        The posted source name must equal the seeded slug: the create form binds by
        `slugify(source_name)`, so a generic name like "Source" would be shadowed by a
        freshly-provisioned feed and leave the slug-named row orphaned.
        """
        client = _ui_client(admin)
        resp = _create_token_via_ui(
            client, source=_mk_source(slug=slug, name=slug, organisation=org), name=name
        )
        assert resp.status_code == 200
        return client, IngestionToken.objects.get(name=name), _plaintext_from(resp)

    def test_deactivate_pauses_the_token_and_the_webhook_turns_401(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, token, plaintext = self._mint(org, admin, slug="pause-src")

        assert _localhost_webhook(client, plaintext, source_ref="before").status_code == 201

        resp = client.post(reverse("ui-settings-token-deactivate", kwargs={"token_id": token.id}))
        assert resp.status_code == 302
        token.refresh_from_db()
        assert token.deactivated_at is not None
        assert token.revoked_at is None, "deactivation must not revoke"
        assert AuditLog.objects.filter(action="ingestion_token.deactivated").exists()

        paused = _localhost_webhook(client, plaintext, source_ref="while-paused")
        assert paused.status_code == 401, paused.content
        assert paused.json()["type"] == "unauthorized"

    def test_the_token_is_rejected_at_the_model_layer_too(self, db: None) -> None:
        """The queryset filter is the fast path; `verify()` is the last line of defence."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        _client, token, plaintext = self._mint(org, admin, slug="verify-src")
        token.deactivated_at = timezone.now()
        token.save(update_fields=["deactivated_at"])
        assert token.verify(plaintext) is False

    def test_activate_resumes_the_token_and_the_webhook_accepts_again(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, token, plaintext = self._mint(org, admin, slug="resume-src")
        client.post(reverse("ui-settings-token-deactivate", kwargs={"token_id": token.id}))

        resp = client.post(reverse("ui-settings-token-activate", kwargs={"token_id": token.id}))
        assert resp.status_code == 302
        token.refresh_from_db()
        assert token.deactivated_at is None
        assert AuditLog.objects.filter(action="ingestion_token.activated").exists()

        accepted = _localhost_webhook(client, plaintext, source_ref="after-resume")
        assert accepted.status_code == 201, accepted.content

    def test_activate_refuses_a_revoked_token(self, db: None) -> None:
        """Revocation is terminal: a revoked credential can never come back."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, token, plaintext = self._mint(org, admin, slug="revoked-stays-src")
        client.post(reverse("ui-settings-token-revoke", kwargs={"token_id": token.id}))

        resp = client.post(reverse("ui-settings-token-activate", kwargs={"token_id": token.id}))
        assert resp.status_code == 302
        token.refresh_from_db()
        assert token.revoked_at is not None
        assert token.deactivated_at is None
        assert not AuditLog.objects.filter(action="ingestion_token.activated").exists()
        assert _localhost_webhook(client, plaintext, source_ref="still-dead").status_code == 401

    def test_deactivate_refuses_a_revoked_token(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, token, _plaintext = self._mint(org, admin, slug="revoked-no-pause-src")
        client.post(reverse("ui-settings-token-revoke", kwargs={"token_id": token.id}))

        resp = client.post(reverse("ui-settings-token-deactivate", kwargs={"token_id": token.id}))
        assert resp.status_code == 302
        token.refresh_from_db()
        assert token.deactivated_at is None, "a revoked token has nothing left to pause"

    def test_delete_refuses_an_active_token(self, db: None) -> None:
        """An active credential a live feed presents must be deactivated first."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, token, _plaintext = self._mint(org, admin, slug="active-delete-src")

        resp = client.post(reverse("ui-settings-token-delete", kwargs={"token_id": token.id}))
        assert resp.status_code == 302
        assert IngestionToken.objects.filter(pk=token.pk).exists()
        assert not AuditLog.objects.filter(action="ingestion_token.deleted").exists()

    def test_delete_removes_a_deactivated_token_and_audits_before_the_row_goes(
        self, db: None
    ) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, token, plaintext = self._mint(org, admin, slug="paused-delete-src")
        token_id = token.id
        client.post(reverse("ui-settings-token-deactivate", kwargs={"token_id": token_id}))

        resp = client.post(reverse("ui-settings-token-delete", kwargs={"token_id": token_id}))
        assert resp.status_code == 302
        assert not IngestionToken.objects.filter(pk=token_id).exists()

        deleted = AuditLog.objects.get(action="ingestion_token.deleted")
        assert deleted.actor_id == admin.id
        assert deleted.target_type == "IngestionToken"
        # The id survives the row: the audit is written before `delete()`, not after.
        assert deleted.target_id == str(token_id)
        assert deleted.target_org_id == org.id
        assert plaintext not in str(deleted.__dict__)

    def test_delete_removes_a_revoked_token(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, token, _plaintext = self._mint(org, admin, slug="revoked-delete-src")
        token_id = token.id
        client.post(reverse("ui-settings-token-revoke", kwargs={"token_id": token_id}))

        resp = client.post(reverse("ui-settings-token-delete", kwargs={"token_id": token_id}))
        assert resp.status_code == 302
        assert not IngestionToken.objects.filter(pk=token_id).exists()

    def test_the_status_cell_offers_the_right_control_for_each_state(self, db: None) -> None:
        """The row must not offer an action its state forbids (template/§10a contract)."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, token, _plaintext = self._mint(org, admin, slug="markup-src")

        active = client.get(reverse("ui-settings-sources")).content.decode()
        assert 'data-modal-open="deactivate-token-' in active
        assert 'data-modal-open="revoke-token-' in active
        assert 'data-modal-open="delete-token-' not in active, "an active token is not deletable"

        client.post(reverse("ui-settings-token-deactivate", kwargs={"token_id": token.id}))
        paused = client.get(reverse("ui-settings-sources")).content.decode()
        assert "Deactivated" in paused
        assert reverse("ui-settings-token-activate", kwargs={"token_id": token.id}) in paused
        assert 'data-modal-open="delete-token-' in paused
        assert 'data-modal-open="deactivate-token-' not in paused
        assert 'data-modal-open="revoke-token-' not in paused

        client.post(reverse("ui-settings-token-revoke", kwargs={"token_id": token.id}))
        revoked = client.get(reverse("ui-settings-sources")).content.decode()
        assert "Revoked" in revoked
        assert 'data-modal-open="delete-token-' in revoked
        assert 'data-modal-open="revoke-token-' not in revoked
        assert reverse("ui-settings-token-activate", kwargs={"token_id": token.id}) not in revoked


class TestTokenLifecycleIsolation:
    """§10a/§10b cross-org and role boundaries, mirroring `TestCrossOrgIsolation`/`TestRoleGates`."""

    @pytest.mark.parametrize("action", ["deactivate", "activate", "delete"])
    def test_cross_org_actions_are_404_and_inert(self, db: None, action: str) -> None:
        org_a = _mk_org("Org A")
        org_b = _mk_org("Org B")
        admin_a = _mk_user("admin-a", org_a, role="admin")
        other, _ = IngestionToken.create_token(
            source=_mk_source(slug="src-b", organisation=org_b), organisation=org_b, name="theirs"
        )

        resp = _ui_client(admin_a).post(
            reverse(f"ui-settings-token-{action}", kwargs={"token_id": other.id})
        )
        assert resp.status_code == 404
        other.refresh_from_db()
        assert other.revoked_at is None and other.deactivated_at is None
        assert IngestionToken.objects.filter(pk=other.pk).exists(), f"cross-org {action} deleted it"

    @pytest.mark.parametrize("role", ["analyst", "viewer"])
    @pytest.mark.parametrize("action", ["deactivate", "activate", "delete"])
    def test_non_admin_roles_are_locked_out(self, db: None, role: str, action: str) -> None:
        org = _mk_org("Org1")
        user = _mk_user(f"user-{role}", org, role=role)
        source = _mk_source(organisation=org)
        token, _ = IngestionToken.create_token(source=source, organisation=org, name="existing")
        token.deactivated_at = timezone.now()
        token.save(update_fields=["deactivated_at"])

        resp = _ui_client(user).post(
            reverse(f"ui-settings-token-{action}", kwargs={"token_id": token.id})
        )
        assert resp.status_code == 404
        token.refresh_from_db()
        assert token.deactivated_at is not None
        assert token.revoked_at is None

    def test_superadmin_can_pause_and_delete_another_orgs_token(self, db: None) -> None:
        org_a = _mk_org("Org A")
        org_b = _mk_org("Org B")
        superadmin = _mk_user("super", org_a, role="superAdmin")
        client = _ui_client(superadmin)
        token, _ = IngestionToken.create_token(
            source=_mk_source(slug="src-b", organisation=org_b), organisation=org_b, name="theirs"
        )

        assert (
            client.post(
                reverse("ui-settings-token-deactivate", kwargs={"token_id": token.id})
            ).status_code
            == 302
        )
        token.refresh_from_db()
        assert token.deactivated_at is not None

        assert (
            client.post(
                reverse("ui-settings-token-delete", kwargs={"token_id": token.id})
            ).status_code
            == 302
        )
        assert not IngestionToken.objects.filter(pk=token.pk).exists()
        # It was the feed's only token, so the feed is reaped too — and the row is audited against
        # org B, the feed's tenant, not the actor's own org.
        assert not IngestionSource.objects.filter(slug="src-b").exists()
        assert AuditLog.objects.get(action="ingestion_source.deleted").target_org_id == org_b.id


class TestFeedReapedWithLastToken:
    """§10b follow-up — deleting a feed's last token deletes the feed, and never its alerts.

    A feed exists only to carry credentials. Before this, deleting the final token left an
    `IngestionSource` row that could never receive anything, still advertised on the Sources page.
    The feed now goes with the token whose deletion emptied it; its alerts are kept
    (`Alert.ingestion_source` is `SET_NULL`), so this is not a data-loss action for the evidence a
    feed produced.
    """

    def _mint(self, org: Organisation, admin: User, *, slug: str, name: str = "prod"):
        """Mint through the UI and return `(client, token, plaintext)`.

        The feed is named after its slug on purpose: the create form reuses an existing profile by
        `slugify(source_name)`, so a feed whose name does not slugify back to its slug would be
        shadowed by a second, freshly-provisioned one — and the delete would then reap *that* feed.
        """
        client = _ui_client(admin)
        resp = _create_token_via_ui(
            client, source=_mk_source(slug=slug, name=slug, organisation=org), name=name
        )
        assert resp.status_code == 200
        return client, IngestionToken.objects.get(name=name), _plaintext_from(resp)

    def test_deleting_the_last_token_deletes_the_feed(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, token, _plaintext = self._mint(org, admin, slug="reap-src")
        source_id = token.source_id
        client.post(reverse("ui-settings-token-deactivate", kwargs={"token_id": token.id}))

        resp = client.post(reverse("ui-settings-token-delete", kwargs={"token_id": token.id}))
        assert resp.status_code == 302
        assert not IngestionSource.objects.filter(pk=source_id).exists(), (
            "the feed outlived its last token"
        )
        # The stated goal: gone from the Sources list, not merely unlinked. Asserted on the row's
        # link — the reaping is announced in a flash message that names the feed on the same page.
        detail_url = reverse("ui-settings-source-detail", kwargs={"source_id": source_id})
        list_body = client.get(reverse("ui-sources-list")).content.decode()
        assert f'href="{detail_url}"' not in list_body, (
            "the feed is still listed on the Sources page"
        )

        reaped = AuditLog.objects.get(action="ingestion_source.deleted")
        assert reaped.actor_id == admin.id
        assert reaped.target_type == "IngestionSource"
        assert reaped.target_id == str(source_id)
        assert reaped.target_org_id == org.id

    def test_deleting_a_non_last_token_keeps_the_feed(self, db: None) -> None:
        """A feed with another token is still needed — only the credential goes."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, first, _plaintext = self._mint(org, admin, slug="keep-src", name="first")
        second, _ = IngestionToken.create_token(
            source=first.source, organisation=org, name="second"
        )
        client.post(reverse("ui-settings-token-revoke", kwargs={"token_id": first.id}))

        resp = client.post(reverse("ui-settings-token-delete", kwargs={"token_id": first.id}))
        assert resp.status_code == 302
        assert IngestionSource.objects.filter(pk=first.source_id).exists(), (
            "the feed still had a token"
        )
        assert not AuditLog.objects.filter(action="ingestion_source.deleted").exists()
        assert IngestionToken.objects.filter(pk=second.pk).exists()

    def test_a_revoked_sibling_still_keeps_the_feed(self, db: None) -> None:
        """The rule is "last row", not "last usable token" — a revoked sibling is still a row."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, live, _plaintext = self._mint(org, admin, slug="sibling-src")
        revoked, _ = IngestionToken.create_token(
            source=live.source, organisation=org, name="revoked-sibling"
        )
        revoked.revoked_at = timezone.now()
        revoked.save(update_fields=["revoked_at"])
        client.post(reverse("ui-settings-token-deactivate", kwargs={"token_id": live.id}))

        client.post(reverse("ui-settings-token-delete", kwargs={"token_id": live.id}))
        assert IngestionSource.objects.filter(pk=live.source_id).exists()

    def test_the_feeds_alerts_survive_without_a_feed_link(self, db: None) -> None:
        """The evidence outlives the profile: `SET_NULL` keeps the alert and its raw payload."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, token, plaintext = self._mint(org, admin, slug="alerts-src")
        source_id = token.source_id

        accepted = _localhost_webhook(client, plaintext, source_ref="alerts-1")
        assert accepted.status_code == 201, accepted.content
        alert_id = accepted.json()["_id"]
        assert Alert.objects.get(pk=alert_id).ingestion_source_id == source_id

        client.post(reverse("ui-settings-token-deactivate", kwargs={"token_id": token.id}))
        client.post(reverse("ui-settings-token-delete", kwargs={"token_id": token.id}))
        assert not IngestionSource.objects.filter(pk=source_id).exists()

        alert = Alert.objects.get(pk=alert_id)
        assert alert.ingestion_source_id is None, "the alert lost its feed link"
        assert alert.raw_payload, "the alert's raw payload must survive the feed"

    def test_the_delete_modal_warns_only_when_it_is_the_last_token(self, db: None) -> None:
        """The consequence must be visible *before* the confirm click, and only when it is real."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, first, _plaintext = self._mint(org, admin, slug="warn-src", name="first")
        IngestionToken.create_token(source=first.source, organisation=org, name="second")
        client.post(reverse("ui-settings-token-revoke", kwargs={"token_id": first.id}))

        body = client.get(reverse("ui-settings-sources")).content.decode()
        assert "This is the last token for feed" not in body, (
            "a feed with another token must not warn about deletion"
        )

        # Remove the sibling: `first` is now the feed's last token, so the warning appears.
        IngestionToken.objects.filter(name="second").delete()
        body = client.get(reverse("ui-settings-sources")).content.decode()
        assert "This is the last token for feed" in body
        assert "warn-src" in body

    def test_deleting_one_of_two_tokens_keeps_the_sibling_live(self, db: None) -> None:
        """A shared feed is not reaped while another credential can still present to it."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source(slug="shared-src", name="shared-src", organisation=org)
        first, _first_plaintext = IngestionToken.create_token(
            source=source, organisation=org, name="first"
        )
        _second, second_plaintext = IngestionToken.create_token(
            source=source, organisation=org, name="second"
        )

        client.post(reverse("ui-settings-token-deactivate", kwargs={"token_id": first.id}))
        client.post(reverse("ui-settings-token-delete", kwargs={"token_id": first.id}))

        assert IngestionSource.objects.filter(pk=source.pk).exists()
        assert IngestionToken.objects.filter(source=source, name="first").exists() is False
        assert IngestionToken.objects.filter(source=source, name="second").exists()
        assert (
            _localhost_webhook(client, second_plaintext, source_ref="sibling-live").status_code
            == 201
        )

    def test_a_raise_before_source_deletion_rolls_back_the_token(self, db: None) -> None:
        """The reap is atomic: a failed audit must not leave a deleted credential behind."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client, token, _plaintext = self._mint(org, admin, slug="rollback-src")
        source_id = token.source_id
        token_id = token.id
        client.post(reverse("ui-settings-token-deactivate", kwargs={"token_id": token_id}))

        with mock.patch(
            "identity.audit.record_ingestion_source_deleted", side_effect=RuntimeError("boom")
        ):
            with pytest.raises(RuntimeError):
                client.post(reverse("ui-settings-token-delete", kwargs={"token_id": token_id}))

        assert IngestionToken.objects.filter(pk=token_id).exists()
        assert IngestionSource.objects.filter(pk=source_id).exists()


class TestTokenSourceLocking:
    """§10.12-fu1 — create and delete serialize on the parent feed row."""

    @staticmethod
    def _spy(captured: list[bool]):
        def _locked(source: IngestionSource) -> IngestionSource:
            captured.append(connection.in_atomic_block)
            return _lock_source(source)

        return _locked

    def test_create_locks_the_source_inside_the_transaction(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source(slug="lock-create", name="lock-create", organisation=org)
        captured: list[bool] = []

        with mock.patch(
            "ui.views.ingestion_tokens._lock_source", side_effect=self._spy(captured)
        ) as lock:
            resp = _create_token_via_ui(client, source=source, name="prod")

        assert resp.status_code == 200
        assert lock.call_count == 1
        assert captured == [True]

    def test_delete_locks_the_source_inside_the_transaction(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source(slug="lock-delete", name="lock-delete", organisation=org)
        token, _ = IngestionToken.create_token(source=source, organisation=org, name="prod")
        client.post(reverse("ui-settings-token-deactivate", kwargs={"token_id": token.id}))
        captured: list[bool] = []

        with mock.patch(
            "ui.views.ingestion_tokens._lock_source", side_effect=self._spy(captured)
        ) as lock:
            resp = client.post(reverse("ui-settings-token-delete", kwargs={"token_id": token.id}))

        assert resp.status_code == 302
        assert lock.call_count == 1
        assert captured == [True]

    def test_create_handles_a_source_missing_at_lock(self, db: None) -> None:
        """SQLite smoke for the Postgres delete-wins repair path."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source(slug="race-reap-src", name="race-reap-src", organisation=org)
        calls = 0
        real_lock = _lock_source

        def missing_then_real(src: IngestionSource) -> IngestionSource:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise IngestionSource.DoesNotExist
            return real_lock(src)

        with mock.patch("ui.views.ingestion_tokens._lock_source", side_effect=missing_then_real):
            resp = _create_token_via_ui(client, source=source, name="prod")

        assert resp.status_code == 200
        assert calls == 2
        assert IngestionToken.objects.filter(name="prod", source=source).exists()

    def test_failure_mode_without_reprovision_raises(self, db: None) -> None:
        """R11: disabling the re-provision branch makes the stale-source guard fail."""
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source(slug="race-fail-src", name="race-fail-src", organisation=org)
        calls = 0
        goc_calls = 0
        real_get_or_create = IngestionSource.objects.get_or_create

        def reap_then_raise(src: IngestionSource) -> IngestionSource:
            nonlocal calls
            calls += 1
            IngestionSource.objects.filter(pk=src.pk).delete()
            raise IngestionSource.DoesNotExist

        def disable_reprovision(*args, **kwargs):
            nonlocal goc_calls
            goc_calls += 1
            if goc_calls > 1:
                raise RuntimeError("re-provision disabled")
            return real_get_or_create(*args, **kwargs)

        with (
            mock.patch("ui.views.ingestion_tokens._lock_source", side_effect=reap_then_raise),
            mock.patch.object(IngestionSource.objects, "get_or_create", disable_reprovision),
            pytest.raises(RuntimeError, match="re-provision disabled"),
        ):
            _create_token_via_ui(client, source=source, name="prod")

        assert calls == 1
        assert goc_calls == 2


class TestSourceDetailTokenStatus:
    """§10a regression — the source page's token table shows all three states, not just Active/Revoked."""

    def _details(self, admin: User, source: IngestionSource) -> str:
        return (
            _ui_client(admin)
            .get(reverse("ui-settings-source-detail", kwargs={"source_id": source.id}))
            .content.decode()
        )

    def test_a_deactivated_token_is_not_shown_as_active(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        source = _mk_source(slug="detail-src", organisation=org)
        token, _ = IngestionToken.create_token(source=source, organisation=org, name="prod")

        assert '<span class="pill pill-on">Active</span>' in self._details(admin, source)

        token.deactivated_at = timezone.now()
        token.save(update_fields=["deactivated_at"])
        paused = self._details(admin, source)
        assert '<span class="pill pill-pending">Deactivated</span>' in paused
        assert '<span class="pill pill-on">Active</span>' not in paused

        token.revoked_at = timezone.now()
        token.save(update_fields=["revoked_at"])
        revoked = self._details(admin, source)
        assert '<span class="pill pill-off">Revoked</span>' in revoked
        # Revoked supersedes the pause, exactly as on the Settings → Sources page.
        assert '<span class="pill pill-pending">Deactivated</span>' not in revoked


class TestSourceProvisioning:
    def test_a_new_name_provisions_a_profile_with_a_slugified_key(self, db: None) -> None:
        org = _mk_org("Org1")
        client = _ui_client(_mk_user("admin", org, role="admin"))
        assert not IngestionSource.objects.exists()

        resp = _create_token_via_ui_with_nonce(
            client,
            source=IngestionSource(
                organisation=org,
                name="CrowdStrike EDR (production)",
                slug="crowdstrike-edr-production",
            ),
            name="prod",
        )
        assert resp.status_code == 200, resp.content

        source = IngestionSource.objects.get()
        assert source.name == "CrowdStrike EDR (production)"
        assert source.slug == "crowdstrike-edr-production"
        assert source.mapping_config == {}, "an on-demand profile starts with no mapping rules"
        assert IngestionToken.objects.get(name="prod").source_id == source.id
        # Provisioning global configuration is audited.
        assert AuditLog.objects.filter(action="ingestion_source.created").count() == 1

    def test_the_same_name_in_two_orgs_is_two_feeds(self, db: None) -> None:
        """ADR-009: a feed is org-owned, so "Microsoft 365" is A's feed and B's feed.

        This is the behaviour ADR-009 deliberately changed (it used to be one shared profile, ADR-004
        Q6). The audit row is per creation, so two tenants naming the same tool is two rows — that is
        how "who configured which tenant's feed" stays answerable.
        """
        org_a, org_b = _mk_org("Org A"), _mk_org("Org B")
        client = _ui_client(_mk_user("super", org_a, role="superAdmin"))

        for org in (org_a, org_b):
            resp = _create_token_via_ui_with_nonce(
                client,
                source=IngestionSource(
                    organisation=org, name="Microsoft 365", slug="microsoft-365"
                ),
                name=f"token-{org.name}",
                organisation=org,
            )
            assert resp.status_code == 200, resp.content

        # ADR-009 (reversing ADR-008 §4): the same vendor name in two orgs is two feeds — one each,
        # same slug, each carrying only its own org's rules. Sharing one profile is no longer a
        # thing, which is what "an admin edits only his org's mapping" requires.
        assert IngestionSource.objects.count() == 2, (
            "one profile per tenant, not one shared profile"
        )
        assert {s.slug for s in IngestionSource.objects.all()} == {"microsoft-365"}
        assert {s.organisation_id for s in IngestionSource.objects.all()} == {org_a.id, org_b.id}
        for token in IngestionToken.objects.select_related("source"):
            assert token.source.organisation_id == token.organisation_id
        assert {t.organisation_id for t in IngestionToken.objects.all()} == {org_a.id, org_b.id}
        assert AuditLog.objects.filter(action="ingestion_source.created").count() == 2

    def test_a_name_with_nothing_slugable_is_rejected(self, db: None) -> None:
        """A name that slugifies to nothing would collide with every other one, so it is refused."""
        org = _mk_org("Org1")
        client = _ui_client(_mk_user("admin", org, role="admin"))

        resp = _create_token_via_ui_with_nonce(
            client,
            source=IngestionSource(organisation=org, name="!!!", slug="bad"),
            name="prod",
        )
        assert resp.status_code == 302
        assert not IngestionSource.objects.exists()
        assert not IngestionToken.objects.exists()


class TestTokenCreateNonce:
    def test_reload_repost_does_not_mint_second_token(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source(organisation=org)
        nonce = _token_create_nonce_from(client)

        first = _create_token_via_ui_with_nonce(client, source=source, name="prod", nonce=nonce)
        assert first.status_code == 200
        assert IngestionToken.objects.filter(name="prod").count() == 1

        replay = _create_token_via_ui_with_nonce(client, source=source, name="prod", nonce=nonce)
        assert replay.status_code == 409
        assert IngestionToken.objects.filter(name="prod").count() == 1
        assert "already been used or expired" in replay.content.decode()


class TestModalShowOnce:
    """AC1-AC7: the show-once token is rendered in a modal on the full Sources page."""

    def test_success_renders_full_sources_page(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source()

        resp = _create_token_via_ui(client, source=source, name="prod")
        assert resp.status_code == 200
        body = resp.content.decode()

        # AC1: the response is the full page shell, not the bare partial it replaced.
        assert "<!doctype html>" in body
        assert '<html lang="en"' in body
        assert 'class="shell"' in body
        assert '<link rel="stylesheet" href="/static/ui/app.css">' in body
        assert '<link rel="stylesheet" href="/static/ui/modal.css">' in body
        # Page-specific content: the token list's create modal and heading.
        assert 'id="token-create-modal"' in body
        assert "<h1>Sources</h1>" in body
        assert 'name="token_create_nonce"' in body

    def test_modal_dialog_has_expected_attributes(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source()

        resp = _create_token_via_ui(client, source=source, name="prod")
        assert resp.status_code == 200
        body = resp.content.decode()

        dialog = _dialog_tag(body, "token-created-modal")
        # AC2: has data-autoopen="1"
        assert 'data-autoopen="1"' in dialog, dialog
        # AC3: has data-modal-static
        assert "data-modal-static" in dialog, dialog

    def test_modal_footer_has_single_close_anchor(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source()

        resp = _create_token_via_ui(client, source=source, name="prod")
        assert resp.status_code == 200
        body = resp.content.decode()

        # Scope into the token-created dialog so the assertions are about ITS footer, not the page.
        dialog_open = _dialog_tag(body, "token-created-modal")
        start = body.find(dialog_open)
        assert start != -1
        end = body.find("</dialog>", start)
        assert end != -1
        dialog = body[start:end]

        footer = re.search(r'<footer class="modal-footer">(.*?)</footer>', dialog, re.S)
        assert footer is not None, "the token-created modal has no footer"
        footer_html = footer.group(1)

        # AC4: the footer holds exactly one action control — an <a> to the settings-sources URL
        # that carries data-modal-close="token-created-modal" — and no Cancel button.
        anchors = re.findall(r"<a\b[^>]*>", footer_html)
        assert len(anchors) == 1, f"expected exactly one anchor in the footer: {footer_html}"
        anchor = anchors[0]
        assert 'href="' + reverse("ui-settings-sources") + '"' in anchor, anchor
        assert 'data-modal-close="token-created-modal"' in anchor, anchor
        assert "<button" not in footer_html, "the one-action footer also rendered a button"
        assert "modal-cancel" not in dialog
        assert "Cancel" not in footer_html

    def test_get_sources_unchanged(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source()

        # Create a token first
        resp_create = _create_token_via_ui(client, source=source, name="prod")
        assert resp_create.status_code == 200
        plaintext = _plaintext_from(resp_create)

        # AC6: GET /settings/sources is unchanged
        get_resp = client.get(reverse("ui-settings-sources"))
        assert get_resp.status_code == 200
        get_body = get_resp.content.decode()
        # No token-created-modal
        assert 'id="token-created-modal"' not in get_body
        # No plaintext anywhere
        assert plaintext not in get_body
        # Raw-substring reading: no dialog on the list carries `data-modal-static`, and (since
        # the multi-line `{# … #}` comment leak in settings_sources.html was fixed) the marker
        # must not appear anywhere in the GET body at all — not even in leaked comment text.
        assert "data-modal-static" not in get_body

    def test_rendered_pages_carry_no_template_comment_markers(self, db: None) -> None:
        """Guard for the multi-line `{# … #}` bug class: a `{#` closed on a later line is not
        a comment to Django, so it renders as literal text. Assert on both rendered bodies.

        Repo-wide mechanical coverage lives in
        `tests/conformance/test_ui_inline_assets.py::test_no_multiline_inline_comment`.
        """
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source()

        post_body = _create_token_via_ui(client, source=source, name="prod").content.decode()
        get_body = client.get(reverse("ui-settings-sources")).content.decode()

        for label, body in (("POST success", post_body), ("GET list", get_body)):
            assert "{#" not in body, f"{label}: a template-comment opener leaked into the HTML"
            assert "#}" not in body, f"{label}: a template-comment closer leaked into the HTML"

    def test_no_other_dialog_gained_modal_static(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source()

        resp = _create_token_via_ui(client, source=source, name="prod")
        assert resp.status_code == 200
        body = resp.content.decode()

        # AC7: `data-modal-static` is a *dialog attribute*, so count it among the opening
        # <dialog …> tags rather than as a raw substring of the whole page.
        dialog_tags = re.findall(r"<dialog\b[^>]*>", body)
        static_tags = [tag for tag in dialog_tags if "data-modal-static" in tag]
        assert len(static_tags) == 1, (
            f"expected exactly one static dialog, got {len(static_tags)}: {static_tags}"
        )
        assert 'id="token-created-modal"' in static_tags[0], static_tags[0]

        # The create (unrelated) dialog must NOT be static.
        assert "data-modal-static" not in _dialog_tag(body, "token-create-modal")

    def test_plaintext_element_unique_and_in_dialog(self, db: None) -> None:
        org = _mk_org("Org1")
        admin = _mk_user("admin", org, role="admin")
        client = _ui_client(admin)
        source = _mk_source()

        resp = _create_token_via_ui(client, source=source, name="prod")
        assert resp.status_code == 200
        body = resp.content.decode()
        plaintext = _plaintext_from(resp)

        # AC5 (as written) wants `content.count(plaintext) == 1`, but the body partial also
        # interpolates the secret into the two header hint lines, so the raw string appears
        # three times. The invariant that actually holds is about confinement, not raw count.
        assert body.count('id="token-plaintext"') == 1, "the plaintext <code> element is not unique"
        assert body.count(plaintext) == 3, (
            "expected the body partial's three interpolations (code element + two header hints)"
        )

        # Every occurrence of the secret is inside the token-created dialog body.
        dialog_open = _dialog_tag(body, "token-created-modal")
        start = body.find(dialog_open)
        assert start != -1
        end = body.find("</dialog>", start)
        assert end != -1
        dialog_content = body[start:end]
        assert body.count(plaintext) == dialog_content.count(plaintext), (
            "the plaintext escaped the show-once dialog into the surrounding page"
        )


class TestModalJsPins:
    """AC8 — textual pins on the two modal.js behaviours the show-once dialog relies on.

    Precedent: `test_settings_ui.py:805` asserts on served/file content for the modal
    assets; real Esc/backdrop/anchor behaviour needs a browser, so we pin the source.
    """

    @property
    def _modal_js(self) -> str:
        return (
            Path(__file__).resolve().parents[2] / "ui" / "static" / "ui" / "modal.js"
        ).read_text(encoding="utf-8")

    def test_escape_branch_respects_data_modal_static(self) -> None:
        js = self._modal_js
        # The Escape keydown branch must guard on data-modal-static before closing.
        escape_branch = re.search(r'if \(event\.key === "Escape"\) \{(.*?)\n\s*\}', js, re.S)
        assert escape_branch is not None, "modal.js has no Escape keydown branch"
        branch = escape_branch.group(1)
        # Assert the guard CALL, not the substring: `data-modal-static` also appears in a
        # comment inside this branch, so a bare substring check would pass on prose alone.
        assert 'hasAttribute("data-modal-static")' in branch, (
            "the Escape branch does not guard on data-modal-static; a static dialog "
            "would be dismissable with one key"
        )
        assert "modal.close()" in branch

    def test_modal_close_handler_prevent_default_for_anchors(self) -> None:
        js = self._modal_js
        # The [data-modal-close] delegation must preventDefault when the closer is an <a>.
        close_handler = re.search(
            r'var closer = event\.target\.closest\("\[data-modal-close\]"\);(.*?)modal\.close\(\);',
            js,
            re.S,
        )
        assert close_handler is not None, "modal.js has no [data-modal-close] handler"
        handler = close_handler.group(1)
        assert 'tagName === "A"' in handler, (
            'the close handler does not branch on tagName === "A"; a Close <a href> '
            "would navigate away instead of closing in place"
        )
        assert "preventDefault()" in handler
