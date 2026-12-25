"""People come by email and teams newest first, and `offset` leads through
every page.

The ids here run against both orders, as random ids are free to do.
"""

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from common.models import Profile, Teams, User

pytestmark = pytest.mark.django_db
COUNT = 7


def _walk(client, url, read):
    """Every row's name, following `offset` until there is none."""
    seen, offset = [], 0
    while offset is not None:
        rows, following = read(client.get(f"{url}?limit=3&offset={offset}").json())
        seen += rows
        assert following is None or following > offset
        offset = following
    return seen


@pytest.mark.parametrize("group, active", [("active", True), ("inactive", False)])
def test_people_come_by_email(admin_client, org_a, group, active):
    for n in range(COUNT):
        user = User.objects.create_user(email=f"p{n}@people.test", password="x")
        Profile.objects.create(
            id=uuid.UUID(int=n + 1), user=user, org=org_a, is_active=active
        )

    def read(body):
        page = body[f"{group}_users"]
        rows = page[f"{group}_users"]
        return [r["user_details"]["email"] for r in rows], page["offset"]

    seen = _walk(admin_client, "/api/users/", read)

    assert seen == sorted(seen)
    assert [e for e in seen if e.endswith("@people.test")] == [
        f"p{n}@people.test" for n in range(COUNT)
    ]


def _teams(org):
    for n in range(COUNT):
        team = Teams.objects.create(id=uuid.UUID(int=99 - n), name=f"T{n}", org=org)
        Teams.objects.filter(pk=team.pk).update(
            created_at=timezone.now() - timedelta(days=COUNT - n)
        )
    return [f"T{n}" for n in reversed(range(COUNT))]


def test_teams_come_newest_first(admin_client, org_a):
    newest_first = _teams(org_a)

    def read(body):
        return [t["name"] for t in body["teams"]], body["offset"]

    assert _walk(admin_client, "/api/teams/", read) == newest_first


def test_the_team_picker_has_the_same_order(admin_client, org_a):
    newest_first = _teams(org_a)

    body = admin_client.get("/api/users/get-teams-and-users/").json()

    assert [t["name"] for t in body["teams"]] == newest_first
