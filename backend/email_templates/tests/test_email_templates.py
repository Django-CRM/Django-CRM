import pytest

from common.models import Profile, User
from common.testing import _make_authenticated_client, set_modules_off
from contacts.models import Contact
from email_templates.models import MAX_BODY_LENGTH, EmailTemplate
from leads.models import Lead

URL = "/api/email-templates/"

pytestmark = pytest.mark.django_db


@pytest.fixture
def shared(org_a):
    return EmailTemplate.objects.create(
        org=org_a,
        name="Hello",
        subject="Hi from %org_name%",
        body="Hi %first_name%,\n\nIs %company_name% still looking?\n\n%my_name%",
    )


@pytest.fixture
def lead(org_a, user_profile):
    lead = Lead.objects.create(
        org=org_a,
        first_name="Maria",
        last_name="Lopez",
        email="maria@example.com",
        company_name="Lopez Ltd",
        status="assigned",
    )
    lead.assigned_to.add(user_profile)
    return lead


def own(profile, name="Mine"):
    return EmailTemplate.objects.create(
        org=profile.org, owner=profile, name=name, body="Hi"
    )


def names(client, **params):
    answer = client.get(URL, params)
    assert answer.status_code == 200, answer.content
    return [row["name"] for row in answer.json()["results"]]


def test_the_list_holds_shared_ones_and_your_own(
    user_client, admin_client, user_profile, org_b_client, shared
):
    own(user_profile)
    assert names(user_client) == ["Hello", "Mine"]
    assert names(admin_client) == ["Hello"]
    assert names(org_b_client) == []


def test_filled_in_for_a_lead(user_client, user_profile, shared, lead):
    user_profile.user.name = "Sam"
    user_profile.user.save()
    row = user_client.get(URL, {"lead": lead.id}).json()["results"][0]
    assert row["filled"] == {
        "to": "maria@example.com",
        "subject": f"Hi from {user_profile.org.name}",
        "body": "Hi Maria,\n\nIs Lopez Ltd still looking?\n\nSam",
        "missing": [],
    }


def test_filled_in_for_a_contact_and_says_what_is_missing(admin_client, org_a, shared):
    contact = Contact.objects.create(
        org=org_a, first_name="Ana", last_name="Diaz", email="ana@example.com"
    )
    filled = admin_client.get(URL, {"contact": contact.id}).json()["results"][0][
        "filled"
    ]
    assert filled["body"].startswith("Hi Ana,")
    assert filled["missing"] == ["%company_name%"]


def test_without_a_person_nothing_is_filled(user_client, shared):
    assert user_client.get(URL).json()["results"][0]["filled"] is None


def test_a_name_cannot_add_lines_to_the_subject(user_client, user_profile, lead):
    template = own(user_profile)
    EmailTemplate.objects.filter(pk=template.pk).update(subject="For %first_name%")
    Lead.objects.filter(pk=lead.pk).update(first_name="Maria\r\nBcc: x@example.com")
    row = user_client.get(URL, {"lead": lead.id}).json()["results"][0]
    assert row["filled"]["subject"] == "For Maria Bcc: x@example.com"


def test_a_lead_or_contact_you_cannot_open_is_a_404(
    user_client, org_b_client, org_a, admin_user, shared, lead
):
    hidden = Lead.objects.create(org=org_a, first_name="Hidden", status="assigned")
    Lead.objects.filter(pk=hidden.pk).update(created_by=admin_user)
    contact = Contact.objects.create(org=org_a, first_name="H", last_name="H")
    Contact.objects.filter(pk=contact.pk).update(created_by=admin_user)
    assert user_client.get(URL, {"lead": hidden.id}).status_code == 404
    assert user_client.get(URL, {"contact": contact.id}).status_code == 404
    assert org_b_client.get(URL, {"lead": lead.id}).status_code == 404


def test_bad_questions_are_refused(user_client, lead):
    assert user_client.get(URL, {"lead": "nope"}).status_code == 400
    both = {"lead": lead.id, "contact": lead.id}
    assert user_client.get(URL, both).status_code == 400


def test_leads_switched_off(user_client, org_a, shared, lead):
    set_modules_off(org_a, "leads")
    assert user_client.get(URL, {"lead": lead.id}).json()["code"] == "module_off"
    assert names(user_client) == ["Hello"]


def test_a_member_makes_their_own(user_client, user_profile):
    answer = user_client.post(
        URL, {"name": "Mine", "subject": "Hi", "body": "Hi %first_name%"}, format="json"
    )
    assert answer.status_code == 201, answer.content
    assert answer.json()["shared"] is False
    assert EmailTemplate.objects.get().owner == user_profile


def test_only_an_admin_shares(user_client, admin_client):
    body = {"name": "All", "body": "Hi", "shared": True}
    assert user_client.post(URL, body, format="json").status_code == 400
    answer = admin_client.post(URL, body, format="json")
    assert answer.status_code == 201
    assert EmailTemplate.objects.get().owner is None


@pytest.mark.parametrize(
    "change",
    [
        {"body": "Hi %frist_name%"},
        {"subject": "%nope%"},
        {"body": ""},
        {"name": ""},
        {"body": "x" * (MAX_BODY_LENGTH + 1)},
    ],
)
def test_what_a_template_may_not_hold(user_client, change):
    body = {"name": "N", "subject": "S", "body": "B", **change}
    assert user_client.post(URL, body, format="json").status_code == 400
    assert not EmailTemplate.objects.exists()


def test_a_plain_percent_sign_is_fine(user_client):
    body = {"name": "Sale", "body": "20% off now, 30% next week"}
    assert user_client.post(URL, body, format="json").status_code == 201


def test_a_shared_one_is_the_admins_to_change(user_client, admin_client, shared):
    url = f"{URL}{shared.id}/"
    assert user_client.patch(url, {"name": "X"}, format="json").status_code == 403
    assert user_client.delete(url).status_code == 403
    assert user_client.get(URL).json()["results"][0]["can_edit"] is False
    assert admin_client.patch(url, {"name": "X"}, format="json").json()["shared"]
    shared.refresh_from_db()
    assert (shared.name, shared.owner) == ("X", None)
    assert admin_client.delete(url).status_code == 204


def test_somebody_elses_own_template_is_a_404(
    user_client, admin_client, org_b_client, user_profile
):
    url = f"{URL}{own(user_profile).id}/"
    for client in (admin_client, org_b_client):
        assert client.patch(url, {"name": "X"}, format="json").status_code == 404
        assert client.delete(url).status_code == 404
    assert user_client.patch(url, {"shared": True}, format="json").status_code == 400
    assert user_client.patch(url, {"name": "X"}, format="json").status_code == 200
    assert user_client.delete(url).status_code == 204


def test_the_company_is_the_contacts_account(admin_client, org_a, shared):
    from accounts.models import Account

    account = Account.objects.create(org=org_a, name="Acme")
    contact = Contact.objects.create(
        org=org_a, first_name="A", last_name="B", organization="Old", account=account
    )
    row = admin_client.get(URL, {"contact": contact.id}).json()["results"][0]
    assert "Is Acme still looking?" in row["filled"]["body"]
    assert row["filled"]["to"] == ""


def test_a_colleague_in_the_same_org_never_sees_it(org_a, user_profile):
    own(user_profile)
    user = User.objects.create_user(email="other@test.com", password="x")
    other = Profile.objects.create(user=user, org=org_a, role="USER", is_active=True)
    assert names(_make_authenticated_client(user, org_a, other)) == []
