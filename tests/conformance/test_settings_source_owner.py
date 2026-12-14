"""ADR-009 source ownership, token invariant, and page gates."""

from __future__ import annotations

import re
import uuid
from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models.deletion import ProtectedError
from django.urls import reverse

from identity.models import AuditLog, IngestionToken, Organisation, User
from identity.services import organisation_blockers
from ingest.models import IngestionSource
from tests.conformance.source_mapping_helpers import (
    MAPPING,
    MIGRATION,
    _before_state,
    _column_names,
    _leaves,
    _migrate,
    _mk_org,
    _mk_source,
    _mk_user,
    _ui_client,
)

pytestmark = pytest.mark.django_db


class TestMigrationAssignsTheOwner:
    """AC7 — the backfill derives the org from the tokens, and refuses when it cannot."""

    @pytest.mark.django_db(transaction=True, serialized_rollback=True)
    def test_a_source_takes_the_organisation_of_its_tokens(self) -> None:
        before = _before_state()
        _migrate(before)
        try:
            apps = MigrationExecutor(connection).loader.project_state(before).apps
            historical_source = apps.get_model("ingest", "IngestionSource")
            historical_token = apps.get_model("identity", "IngestionToken")

            assert "organisation_id" not in _column_names("ingestion_source"), (
                "precondition: without this the backfill below is never exercised"
            )
            org = _mk_org("Backfill Org")
            # The historical source has no `organisation` field at all: that is why this goes through
            # the executor instead of the live model, whose column is NOT NULL.
            source = historical_source.objects.create(slug="legacy-feed", name="Legacy feed")
            historical_token.objects.create(
                source_id=source.pk,
                organisation_id=org.pk,
                name="legacy token",
                prefix="abcdefghijkl",
                secret_hash="hash",
            )

            _migrate([MIGRATION])

            assert IngestionSource.objects.get(pk=source.pk).organisation_id == org.pk, (
                "the backfill did not take the organisation of the source's own tokens"
            )
            assert "organisation_id" in _column_names("ingestion_source"), (
                "the column must exist at the end state — the backfill is not the only operation"
            )
        finally:
            _migrate(_leaves())

    @pytest.mark.django_db(transaction=True, serialized_rollback=True)
    def test_two_token_organisations_raise_and_the_documented_remedy_lands(self) -> None:
        """Guessing here is a cross-tenant ingest, so the migration must stop and let a human decide."""
        before = _before_state()
        _migrate(before)
        try:
            apps = MigrationExecutor(connection).loader.project_state(before).apps
            historical_source = apps.get_model("ingest", "IngestionSource")
            historical_token = apps.get_model("identity", "IngestionToken")

            org_a, org_b = _mk_org("Split Org A"), _mk_org("Split Org B")
            source = historical_source.objects.create(slug="split-feed", name="Split feed")
            for org_id, prefix in ((org_a.pk, "aaaaaaaaaaaa"), (org_b.pk, "bbbbbbbbbbbb")):
                historical_token.objects.create(
                    source_id=source.pk,
                    organisation_id=org_id,
                    name=f"token-{prefix[:1]}",
                    prefix=prefix,
                    secret_hash="hash",
                )

            # Historical models carry no custom `save()`, so the ADR-009 invariant does not get in the
            # way of building the pre-state this test is about.
            with pytest.raises(RuntimeError, match="cannot decide which one owns it"):
                _migrate([MIGRATION])

            # The rejected migration rolled back whole: the column is still absent, which is what
            # makes the operator's remedy possible instead of leaving a half-migrated table.
            assert "organisation_id" not in _column_names("ingestion_source"), (
                "the failed migration left the column behind, so the remedy below proves nothing"
            )

            # Do what the error message says: keep one org's token, move the other out.
            moved = historical_token.objects.get(source_id=source.pk, organisation_id=org_b.pk)
            historical_token.objects.filter(pk=moved.pk).update(organisation_id=org_a.pk)

            _migrate([MIGRATION])

            assert IngestionSource.objects.get(pk=source.pk).organisation_id == org_a.pk, (
                "after the split the feed must land in the org that still has its tokens"
            )
        finally:
            _migrate(_leaves())


class TestSlugIsUniquePerOrganisation:
    """AC10 — the composite constraint, behaviourally (the DB columns are pinned in `test_integrity`)."""

    def test_the_same_slug_in_two_organisations_is_two_feeds(self) -> None:
        org_a, org_b = _mk_org("Slug Org A"), _mk_org("Slug Org B")

        a = _mk_source(org_a, slug="crowdstrike-edr", name="CrowdStrike (A)")
        b = _mk_source(org_b, slug="crowdstrike-edr", name="CrowdStrike (B)")

        assert IngestionSource.objects.filter(slug="crowdstrike-edr").count() == 2
        assert (a.organisation_id, b.organisation_id) == (org_a.pk, org_b.pk)

    def test_the_same_slug_twice_in_one_org_is_refused(self) -> None:
        org = _mk_org("One Org")
        _mk_source(org, slug="dup", name="First")

        with transaction.atomic(), pytest.raises(IntegrityError):
            IngestionSource.objects.create(organisation=org, slug="dup", name="Second")


class TestTokenMustMatchItsSourcesOwner:
    """AC9 — one test per path, because a cross-table CHECK cannot express this pair."""

    @pytest.fixture
    def two_orgs(self) -> tuple[Organisation, Organisation, User]:
        org_a, org_b = _mk_org("Token Org A"), _mk_org("Token Org B")
        return org_a, org_b, _mk_user("admin-a", org_a, role="admin")

    def test_the_model_refuses_the_pair(self, two_orgs) -> None:
        org_a, org_b, _ = two_orgs
        foreign = _mk_source(org_b, slug="theirs", name="Their feed")

        token = IngestionToken(
            source=foreign,
            organisation=org_a,
            name="wrong-side",
            prefix="mmmmmmmmmmmm",
            secret_hash="hash",
        )
        with pytest.raises(ValidationError, match="ADR-009"):
            token.save()

        assert not IngestionToken.objects.filter(name="wrong").exists()
        assert not IngestionToken.objects.filter(source=foreign).exists()

    def test_the_service_refuses_the_pair_before_hashing(self, two_orgs) -> None:
        org_a, org_b, _ = two_orgs
        source_b = _mk_source(org_b, slug="service-source", name="Theirs")

        with pytest.raises(ValidationError, match="ADR-009"):
            IngestionToken.create_token(source=source_b, organisation=org_a, name="sneaky")

        assert not IngestionToken.objects.filter(name="sneaky").exists()

    def test_the_settings_form_binds_the_token_to_the_actors_own_feed(self, two_orgs) -> None:
        """The form names a *feed name*, resolved inside the actor's org — so naming another tenant's
        feed provisions this tenant's own, and can never mint a token for the other one (AC9 + AC10).
        """
        org_a, org_b, admin_a = two_orgs
        theirs = _mk_source(org_b, slug="shared-name", name="Shared Name")

        client = _ui_client(admin_a)
        nonce_resp = client.get(reverse("ui-settings-sources"))

        nonce = re.search(
            r'name="token_create_nonce" value="([^"]+)" form="token-create-form"',
            nonce_resp.content.decode(),
        ).group(1)
        response = client.post(
            reverse("ui-settings-token-create"),
            {"source_name": theirs.name, "name": "minted-by-a", "token_create_nonce": nonce},
        )

        assert response.status_code == 200, "the create-POST success re-renders the Sources page"
        token = IngestionToken.objects.get(name="minted-by-a")
        assert token.organisation_id == org_a.pk
        assert token.source.organisation_id == org_a.pk, "A's token bound to A's own feed"
        assert token.source_id != theirs.pk
        assert not IngestionToken.objects.filter(source=theirs).exists(), (
            "an admin minted a token for another organisation's feed"
        )

    def test_the_matching_pair_is_accepted(self, two_orgs) -> None:
        """The non-vacuous half: the refusals above are not a blanket ban on creation."""
        org_a, _, _ = two_orgs
        source = _mk_source(org_a, slug="mine", name="My feed")

        token, plaintext = IngestionToken.create_token(
            source=source, organisation=org_a, name="allowed"
        )

        assert token.source_id == source.pk and token.organisation_id == org_a.pk
        assert token.verify(plaintext)


class TestSourcePageGates:
    """AC8 — role gate *and* org gate, both answering with a uniform 404."""

    @pytest.fixture
    def two_orgs_with_feeds(
        self,
    ) -> tuple[Organisation, Organisation, IngestionSource, IngestionSource]:
        org_a, org_b = _mk_org("Page Org A"), _mk_org("Page Org B")
        mine = _mk_source(org_a, slug="mine-feed", name="Mine", mapping_config=MAPPING)
        theirs = _mk_source(org_b, slug="theirs-feed", name="Theirs")
        return org_a, org_b, mine, theirs

    def _url(self, source: IngestionSource) -> str:
        return reverse("ui-settings-source-detail", kwargs={"source_id": source.id})

    def test_an_admin_sees_their_owner_org_feed_with_its_rules(self, two_orgs_with_feeds) -> None:
        org_a, _, mine, _ = two_orgs_with_feeds
        admin = _mk_user("page-admin-a", org_a, role="admin")
        IngestionToken.create_token(source=mine, organisation=org_a, name="live token")

        response = _ui_client(admin).get(self._url(mine))
        body = response.content.decode()

        assert response.status_code == 200
        assert "Mine" in body
        assert org_a.name in body
        # The rules table, not just the shell: target, path and transform must all be on the page.
        assert "$.name" in body
        assert "severity_score" in body
        assert "2 rules" in body
        assert "live token" in body
        # An own-org read is routine, so it is *not* a break-glass read.
        assert not AuditLog.objects.filter(target_type="IngestionSource").exists()

    def test_another_orgs_feed_is_a_uniform_404(self, two_orgs_with_feeds) -> None:
        org_a, _, _, theirs = two_orgs_with_feeds
        admin = _mk_user("page-admin-a2", org_a, role="admin")

        response = _ui_client(admin).get(self._url(theirs))
        body = response.content.decode()

        assert response.status_code == 404, "an org admin reached another tenant's feed"
        assert theirs.slug not in body and theirs.name not in body, (
            "the 404 leaked the existence or the name of another tenant's feed"
        )

    def test_a_nonexistent_feed_is_the_same_404(self, two_orgs_with_feeds) -> None:
        org_a, _, _, _ = two_orgs_with_feeds
        admin = _mk_user("page-admin-a3", org_a, role="admin")

        # A well-formed UUID that exists nowhere must be indistinguishable from a foreign one.
        response = _ui_client(admin).get(
            reverse("ui-settings-source-detail", kwargs={"source_id": uuid.uuid4()})
        )
        assert response.status_code == 404

    def test_a_superadmin_reaches_both_and_the_foreign_read_is_audited(
        self, two_orgs_with_feeds
    ) -> None:
        org_a, org_b, mine, theirs = two_orgs_with_feeds
        superadmin = _mk_user("page-super", org_a, role="superAdmin")
        client = _ui_client(superadmin)

        assert client.get(self._url(mine)).status_code == 200

        foreign = client.get(self._url(theirs))
        assert foreign.status_code == 200
        assert "not your own organisation" in foreign.content.decode(), (
            "a break-glass read should say so on the page"
        )

        log = AuditLog.objects.get(action="cross_org_read", target_type="IngestionSource")
        assert log.target_id == str(theirs.id)
        assert log.target_org_id == org_b.pk

    @pytest.mark.parametrize("role", ["analyst", "viewer"])
    def test_non_admin_roles_never_reach_the_page(self, two_orgs_with_feeds, role: str) -> None:
        org_a, _, mine, _ = two_orgs_with_feeds
        user = _mk_user(f"page-{role}", org_a, role=role)

        response = _ui_client(user).get(self._url(mine))

        assert response.status_code == 404, "the ADR-006 role gate must answer before the org gate"
        assert mine.slug not in response.content.decode()


class TestTheOwnerIsProtected:
    """The FK policy ADR-009 chose: PROTECT, reported by name."""

    def test_an_org_that_owns_a_feed_cannot_be_deleted(self) -> None:
        org = _mk_org("Owner Org")
        _mk_source(org, slug="owned", name="Owned feed")

        assert organisation_blockers(org)["ingestionSources"] == 1

        with pytest.raises(ProtectedError):
            org.delete()

    def test_the_delete_warning_names_the_feed(self) -> None:
        from ui.views import _org_blockers_text

        # `_org_blockers_text` reads counts off an annotated organisation, so a stub is the honest
        # input here — the annotation itself is asserted by the Settings view tests.
        assert _org_blockers_text(SimpleNamespace(sources_count=1)) == "1 ingestion source"
        assert _org_blockers_text(SimpleNamespace(sources_count=3)) == "3 ingestion sources"
