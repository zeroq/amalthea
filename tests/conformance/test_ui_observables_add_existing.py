"""Conformance tests for the "Add existing observable" picker (TODO §27).

Plan: `docs/planning/PLAN-2026-12-09-add-existing-observables.md` (AC-P1.1-P4.4).

The tests use the shared factories in `tests/conftest.py`. They assert the
candidate-query contract, the HTMX partial, link idempotence, automation
dispatch, ledger evidence, metadata preservation, and the permission gates.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from django.test import Client
from django.urls import reverse

from cases.models import CaseObservable, Share, Tag, TimelineEvent
from identity.models import Organisation, User
from observables.picker import OBSERVABLE_PICKER_LIMIT, observable_picker_queryset

pytestmark = pytest.mark.django_db


def _client(user: User, *, enforce_csrf: bool = False) -> Client:
    client = Client(enforce_csrf_checks=enforce_csrf)
    client.force_login(user)
    return client


def _user(org: Organisation, username: str, *, role: str = "analyst") -> User:
    return User.objects.create(username=username, login=username, org=org, role=role)


def _case_url(case) -> str:
    return reverse("ui-case-detail", kwargs={"case_id": case.number})


def _available_url(case) -> str:
    return reverse("ui-case-observable-available", kwargs={"case_id": case.number})


def _add_existing_url(case) -> str:
    return reverse("ui-case-observable-add-existing", kwargs={"case_id": case.number})


# --- AC-P1.1-P1.4: candidate query ------------------------------------------------


def test_picker_scopes_to_owner_org_and_excludes_already_linked(
    default_org: Organisation, make_case, make_observable
) -> None:
    # R11 probe: delete the owner_org filter and the cross-org value appears here.
    case = make_case(title="Picker scope")
    other_org = Organisation.objects.create(name="Picker other org")
    available = make_observable(data="10.0.0.1")
    linked = make_observable(data="10.0.0.2")
    foreign = make_observable(data="10.0.0.3", org=other_org)
    CaseObservable.objects.create(case=case, observable=linked)

    ids = {str(obs.id) for obs in observable_picker_queryset(case)}

    assert str(available.id) in ids
    assert str(linked.id) not in ids
    assert str(foreign.id) not in ids


def test_picker_type_filter_and_unknown_type(
    default_org: Organisation, make_case, make_observable
) -> None:
    case = make_case(title="Picker type filter")
    ip = make_observable(data="10.0.0.1")
    domain = make_observable(data="evil.example", data_type="domain")

    ip_ids = {str(obs.id) for obs in observable_picker_queryset(case, type_name="ip")}
    assert ip_ids == {str(ip.id)}

    ignored_ids = {str(obs.id) for obs in observable_picker_queryset(case, type_name="nope")}
    assert ignored_ids == {str(ip.id), str(domain.id)}


def test_picker_substring_is_case_insensitive_and_prefix_ranks_first(
    default_org: Organisation, make_case, make_observable
) -> None:
    case = make_case(title="Picker search")
    prefix = make_observable(data="10.0.0.99")
    mid = make_observable(data="5.10.0.1")
    other = make_observable(data="192.168.1.1")

    results = list(observable_picker_queryset(case, query="10"))
    assert results[0].id == prefix.id
    assert mid.id in {obs.id for obs in results}
    assert other.id not in {obs.id for obs in results}

    exact = make_observable(data="10.0.0.1")
    exact_results = list(observable_picker_queryset(case, query="10.0.0.1"))
    assert [obs.id for obs in exact_results] == [exact.id]

    mixed_case = make_observable(data="EVIL.example")
    mixed_results = list(observable_picker_queryset(case, query="evil"))
    assert [obs.id for obs in mixed_results] == [mixed_case.id]


# --- AC-P1.1-P1.6: GET partial and initial render --------------------------------


def test_case_detail_renders_picker_for_writer_with_initial_candidates(
    default_org: Organisation, make_case, make_observable
) -> None:
    case = make_case(title="Initial picker")
    available = make_observable(data="10.0.0.1")
    linked = make_observable(data="10.0.0.2")
    foreign = make_observable(
        data="10.0.0.3", org=Organisation.objects.create(name="Initial other org")
    )
    CaseObservable.objects.create(case=case, observable=linked)
    client = _client(_user(default_org, "initial-writer"))

    response = client.get(_case_url(case))

    assert response.status_code == 200
    html = response.content.decode()
    assert 'data-modal-open="observable-add-existing-modal"' in html
    assert "fa-magnifying-glass-plus" in html
    assert html.index("Add existing") < html.index("New artifact")
    assert 'id="add-existing-observable-q"' in html
    assert 'role="status"' in html
    assert f'value="{available.id}"' in html
    assert f'value="{linked.id}"' not in html
    assert f'value="{foreign.id}"' not in html


def test_available_partial_filters_by_q_and_type(
    default_org: Organisation, make_case, make_observable
) -> None:
    case = make_case(title="Partial filters")
    ip = make_observable(data="10.0.0.1")
    domain = make_observable(data="evil.example", data_type="domain")
    client = _client(_user(default_org, "partial-writer"))

    response = client.get(_available_url(case), {"q": "0.0.1"})
    assert response.status_code == 200
    html = response.content.decode()
    assert f'value="{ip.id}"' in html
    assert f'value="{domain.id}"' not in html

    response = client.get(_available_url(case), {"type": "domain"})
    html = response.content.decode()
    assert f'value="{domain.id}"' in html
    assert f'value="{ip.id}"' not in html


def test_available_partial_caps_at_twenty_and_reports_more(
    default_org: Organisation, make_case, make_observable
) -> None:
    case = make_case(title="Partial cap")
    for i in range(OBSERVABLE_PICKER_LIMIT + 1):
        make_observable(data=f"10.0.{i // 250}.{i % 250}")
    client = _client(_user(default_org, "cap-writer"))

    response = client.get(_available_url(case))

    assert response.status_code == 200
    html = response.content.decode()
    assert html.count('name="observable_id"') == OBSERVABLE_PICKER_LIMIT
    assert "More matches available" in html


def test_available_partial_truncates_overlong_q(
    default_org: Organisation, make_case, make_observable
) -> None:
    case = make_case(title="Partial long q")
    make_observable(data="needle")
    client = _client(_user(default_org, "long-q-writer"))

    response = client.get(_available_url(case), {"q": "x" * 201})

    assert response.status_code == 200
    assert "No matches" in response.content.decode()


def test_viewer_and_read_only_share_are_denied_without_data(
    default_org: Organisation, make_case, make_observable
) -> None:
    case = make_case(title="Denied picker")
    observable = make_observable(data="10.0.0.1")
    viewer = _client(_user(default_org, "picker-viewer", role="viewer"))

    response = viewer.get(_available_url(case))
    assert response.status_code == 404
    assert str(observable.id) not in response.content.decode()

    # R11 probe: `can_write = is_owner or ...` lets an owner-org viewer see the button
    # and the initial catalog. The write=True resolve must deny the viewer first.
    response = viewer.get(_case_url(case))
    assert response.status_code == 200
    assert "Add existing" not in response.content.decode()

    other_org = Organisation.objects.create(name="Read-only share org")
    Share.objects.create(case=case, organisation=other_org, permissions={"read": True})
    share_user = _client(_user(other_org, "picker-readonly"))

    response = share_user.get(_case_url(case))
    assert response.status_code == 200
    assert "Add existing" not in response.content.decode()
    assert share_user.get(_available_url(case)).status_code == 404


# --- AC-P2.1-P2.7: link action ----------------------------------------------------


def test_post_links_dispatches_once_and_writes_ledger_event(
    default_org: Organisation, make_case, make_observable
) -> None:
    case = make_case(title="Link action")
    observable = make_observable(data="10.0.0.1")
    user = _user(default_org, "link-writer")
    client = _client(user)

    with patch("automation.registry.dispatch_observable_linked") as dispatch:
        response = client.post(
            _add_existing_url(case),
            {"observable_id": str(observable.id), "tab": "observables"},
        )

    assert response.status_code == 302
    assert response["Location"].endswith("?tab=observables")
    link = CaseObservable.objects.get(case=case, observable=observable)
    assert link.added_by == user
    dispatch.assert_called_once_with(observable, case.pk)

    event = TimelineEvent.objects.get(case=case, kind="artifact-linked")
    assert event.actor == user
    assert event.metadata == {"observable_id": str(observable.id)}

    # The redirect target shows the new artifact on the case.
    assert observable.data in client.get(_case_url(case)).content.decode()


def test_repost_is_a_noop_with_no_duplicate_event_or_dispatch(
    default_org: Organisation, make_case, make_observable
) -> None:
    case = make_case(title="Idempotent link")
    observable = make_observable(data="10.0.0.1")
    CaseObservable.objects.create(case=case, observable=observable)
    client = _client(_user(default_org, "idempotent-writer"))

    with patch("automation.registry.dispatch_observable_linked") as dispatch:
        response = client.post(
            _add_existing_url(case),
            {"observable_id": str(observable.id), "tab": "observables"},
        )

    assert response.status_code == 302
    assert CaseObservable.objects.filter(case=case, observable=observable).count() == 1
    assert TimelineEvent.objects.filter(case=case, kind="artifact-linked").count() == 0
    dispatch.assert_not_called()


def test_post_preserves_existing_observable_metadata(
    default_org: Organisation, make_case, make_observable
) -> None:
    case = make_case(title="Metadata preservation")
    observable = make_observable(
        data="10.0.0.1",
        message="keep me",
        tlp=4,
        pap=3,
        enrichment_data={"keep": True},
    )
    tag = Tag.objects.create(name="keep-tag")
    observable.tags.add(tag)
    client = _client(_user(default_org, "metadata-writer"))

    client.post(_add_existing_url(case), {"observable_id": str(observable.id)})

    observable.refresh_from_db()
    assert observable.message == "keep me"
    assert observable.tlp == 4
    assert observable.pap == 3
    assert observable.enrichment_data == {"keep": True}
    assert list(observable.tags.values_list("name", flat=True)) == ["keep-tag"]
    assert observable.data == "10.0.0.1"


def test_post_cross_org_and_malformed_ids_are_404(
    default_org: Organisation, make_case, make_observable
) -> None:
    case = make_case(title="Scoped POST")
    foreign = make_observable(
        data="10.0.0.9", org=Organisation.objects.create(name="POST other org")
    )
    client = _client(_user(default_org, "scope-writer"))

    assert (
        client.post(_add_existing_url(case), {"observable_id": str(foreign.id)}).status_code == 404
    )
    assert client.post(_add_existing_url(case), {"observable_id": "not-a-uuid"}).status_code == 404
    assert CaseObservable.objects.filter(case=case).count() == 0


def test_post_missing_selection_redirects_with_message(
    default_org: Organisation, make_case
) -> None:
    case = make_case(title="Missing selection")
    client = _client(_user(default_org, "missing-writer"))

    response = client.post(_add_existing_url(case), {"tab": "observables"}, follow=True)

    assert response.status_code == 200
    assert "No observable selected." in response.content.decode()
    assert CaseObservable.objects.filter(case=case).count() == 0


def test_share_writer_can_link_and_sees_button(
    default_org: Organisation, make_case, make_observable
) -> None:
    case = make_case(title="Shared writer")
    observable = make_observable(data="10.0.0.1")
    shared_org = Organisation.objects.create(name="Shared writer org")
    Share.objects.create(
        case=case,
        organisation=shared_org,
        permissions={"read": True, "write": True},
    )
    user = _user(shared_org, "shared-writer")
    client = _client(user)

    assert "Add existing" in client.get(_case_url(case)).content.decode()
    with patch("automation.registry.dispatch_observable_linked"):
        response = client.post(_add_existing_url(case), {"observable_id": str(observable.id)})

    assert response.status_code == 302
    assert CaseObservable.objects.filter(case=case, observable=observable).exists()


def test_viewer_post_is_denied(default_org: Organisation, make_case, make_observable) -> None:
    case = make_case(title="Viewer POST")
    observable = make_observable(data="10.0.0.1")
    client = _client(_user(default_org, "post-viewer", role="viewer"))

    response = client.post(_add_existing_url(case), {"observable_id": str(observable.id)})

    assert response.status_code == 404
    assert CaseObservable.objects.filter(case=case).count() == 0


def test_post_requires_csrf_token(default_org: Organisation, make_case, make_observable) -> None:
    case = make_case(title="CSRF link")
    observable = make_observable(data="10.0.0.1")
    client = _client(_user(default_org, "csrf-writer"), enforce_csrf=True)

    response = client.post(_add_existing_url(case), {"observable_id": str(observable.id)})

    assert response.status_code == 403
    assert CaseObservable.objects.filter(case=case).count() == 0
