"""Two addresses are the same one only when they differ in plain A to Z case."""

import pytest

from common.email_match import looks_like_email, same_email
from common.models import Profile, User
from contacts.models import Contact

LOOKALIKE = "anna@v\u0131ctim.example"
REAL = "anna@victim.example"


def test_case_is_ignored():
    assert same_email("Anna@Victim.Example", REAL)


@pytest.mark.parametrize("other", [LOOKALIKE, "anna@victim.example.org", "", None])
def test_another_address_is_not_the_same(other):
    assert not same_email(other, REAL)


@pytest.mark.parametrize("text", ["a@b.co", "Ada.L+x@mail.example.com"])
def test_an_email(text):
    assert looks_like_email(text)


@pytest.mark.parametrize(
    "text", ["", "a@b", "a b@c.co", "a@b@c.co", "@b.co", "a@" + "b" * 400 + ".co"]
)
def test_not_an_email(text):
    assert not looks_like_email(text)


def test_a_huge_value_is_refused_without_being_matched():
    import time

    started = time.monotonic()
    assert not looks_like_email("a@" + "." * 120_000 + "@")
    assert time.monotonic() - started < 0.5


@pytest.mark.postgres_only
@pytest.mark.django_db
def test_an_invitation_does_not_reach_a_lookalike_account(admin_client, org_a):
    """PostgreSQL upper-cases a dotless i to I, so `iexact` alone matches it."""
    other = User.objects.create_user(email=LOOKALIKE, password="x")
    response = admin_client.post(
        "/api/users/", {"email": REAL, "role": "ADMIN"}, format="json"
    )
    assert response.status_code == 201, response.content
    assert not Profile.objects.filter(user=other).exists()
    assert Profile.objects.get(org=org_a, user__email=REAL).role == "ADMIN"


@pytest.mark.django_db
def test_an_invitation_reuses_the_account_in_any_case(admin_client, org_a):
    existing = User.objects.create_user(email="Anna@Victim.example", password="x")
    response = admin_client.post(
        "/api/users/", {"email": REAL, "role": "USER"}, format="json"
    )
    assert response.status_code == 201, response.content
    assert Profile.objects.get(org=org_a, user=existing).role == "USER"


@pytest.mark.postgres_only
@pytest.mark.django_db
def test_mail_from_a_lookalike_is_not_the_contact(org_a):
    from types import SimpleNamespace

    from cases.inbound.contacts import resolve_contact
    from cases.inbound.pipeline import _sender_is_on_case
    from cases.models import Case

    contact = Contact.objects.create(org=org_a, first_name="Anna", email=REAL)
    case = Case.objects.create(
        org=org_a, name="Shared", status="New", priority="Normal"
    )
    case.contacts.add(contact)

    def mail(address):
        return SimpleNamespace(from_address=address, from_display_name="Anna")

    assert not _sender_is_on_case(mail(LOOKALIKE), case)
    assert _sender_is_on_case(mail(REAL.upper()), case)
    assert resolve_contact(mail(LOOKALIKE), org_a) != contact
    assert resolve_contact(mail(REAL.upper()), org_a) == contact
