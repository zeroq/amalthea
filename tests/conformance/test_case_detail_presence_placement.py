"""Case-detail presence chip is on its own row below the title, and smaller.

The chip (`#case-presence`) used to sit inside the `<h1>` next to the case title.
It now renders in the `page-head` subheading slot, after `</h1>`. These tests pin
both the structure and the relative size:

* structure: the chip is a sibling of the title, after it, inside `.page-head`,
  and the header is a column so it lands on its own row;
* size: the `.presence` font-size is smaller than `.page-head h1`'s.

Failure mode: put the chip back inside `<h1>` (or drop `.presence`) and the
structure/size assertions fail; the CSS is the generated artifact, so a stale
`app.css` also fails the size check.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from django.test import Client
from django.urls import reverse

from cases.models import Case, CaseStatus
from identity.models import Organisation, User

pytestmark = pytest.mark.django_db


def _org(name: str) -> Organisation:
    return Organisation.objects.create(name=name)


def _user(login: str, org: Organisation) -> User:
    return User.objects.create_user(
        username=login,
        login=login,
        password=f"pw-{login}",
        email=f"{login}@example.net",
        org=org,
        role="analyst",
        is_active=True,
    )


def _case(org: Organisation) -> Case:
    status = CaseStatus.objects.get_or_create(value="New", defaults={"stage": "New", "order": 1})[0]
    return Case.objects.create(title="Presence placement case", status=status, owner_org=org)


def _render_header(org: Organisation, case: Case) -> str:
    client = Client()
    client.force_login(_user("presence-placement", org))
    response = client.get(reverse("ui-case-detail", kwargs={"case_id": case.number}))
    assert response.status_code == 200
    html = response.content.decode()
    match = re.search(r'<header class="page-head">(.*?)</header>', html, re.S)
    assert match is not None, "page-head header was not found"
    return match.group(1)


def test_presence_chip_is_a_separate_row_below_the_title() -> None:
    org = _org("OrgPresencePlacement")
    case = _case(org)
    header = _render_header(org, case)

    title_match = re.search(r"<h1>(.*?)</h1>", header, re.S)
    assert title_match is not None, "case title <h1> was not found"
    title = title_match.group(1)

    # Title still carries the case identity.
    assert f"#{case.number} {case.title}" in title
    # The presence chip was moved out of the title.
    assert "case-presence" not in title
    # …and into the header, after the title.
    assert 'id="case-presence"' in header
    assert header.index('id="case-presence"') > header.index("</h1>")
    # The chip keeps its accessible live-region semantics and fallback copy.
    assert 'class="presence"' in header
    assert 'aria-live="polite"' in header
    assert "Live updates unavailable" in header


def test_presence_is_smaller_than_the_title_and_header_is_a_column() -> None:
    css = Path("ui/static/ui/app.css").read_text()

    page_head = re.search(r"\.page-head\{([^}]*)\}", css)
    assert page_head is not None, ".page-head rule missing from app.css"
    # Column layout is what puts the chip on its own row below the title.
    assert "flex-direction:column" in page_head.group(1)

    presence = re.search(r"\.presence\{([^}]*)\}", css)
    title = re.search(r"\.page-head h1\{([^}]*)\}", css)
    assert presence is not None, ".presence rule missing from app.css"
    assert title is not None, ".page-head h1 rule missing from app.css"

    presence_size = re.search(r"font-size:([\d.]+)px", presence.group(1))
    title_size = re.search(r"font-size:([\d.]+)px", title.group(1))
    assert presence_size is not None and title_size is not None
    assert float(presence_size.group(1)) < float(title_size.group(1))


def test_case_timeline_asks_for_presence_counts() -> None:
    """The case-room socket must ping for presence; join alone never broadcasts a count."""
    js = Path("ui/static/ui/live.js").read_text()
    start = js.index("function setupCaseTimeline")
    # `setupStandalonePresence` is the next function and also pings; scope the
    # assertion to the case-timeline path so it cannot pass on the other one.
    end = js.index("function setupStandalonePresence", start)
    setup = js[start:end]
    assert '"presence_ping"' in setup
    assert "setInterval(pingPresence, 30000)" in setup
    assert "clearInterval(pingTimer)" in setup
