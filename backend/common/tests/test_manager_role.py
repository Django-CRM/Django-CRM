"""The MANAGER role: the records of the people in their teams, to read and edit.

One table of modules, so a rule that forgets managers, or gives them more than
their teams, fails here whichever module it is in.
"""

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.access import (
    has_account_access,
    may_delete_account,
    visible_accounts_qs,
)
from accounts.models import Account
from cases.access import (
    has_case_read_access,
    has_case_write_access,
    visible_cases_qs,
    writable_cases_qs,
)
from cases.approvals import Approval, ApprovalRule
from cases.models import Case
from common.models import Profile, Teams, User
from common.permissions import is_org_admin, may_configure, offered_people, reach
from common.serializer import OrgAwareRefreshToken
from contacts.access import (
    has_contact_access,
    may_delete_contact,
    visible_contacts_qs,
)
from contacts.models import Contact
from invoices.models import Estimate, Invoice, RecurringInvoice
from invoices.permissions import has_object_access, visible_invoices_qs
from leads.access import has_lead_access, may_delete_lead, visible_leads_qs
from leads.models import Lead
from opportunity.access import has_deal_access, may_delete_deal, visible_deals_qs
from opportunity.models import Opportunity, SalesGoal
from projects.access import (
    has_project_access,
    may_delete_project,
    visible_projects_qs,
)
from projects.models import Project
from tasks.access import has_task_access, has_task_delete_access, visible_tasks_qs
from tasks.models import Task


class _As:
    def __init__(self, profile):
        self.profile = profile


def _invoice_access(profile, invoice):
    return has_object_access(_As(profile), invoice)


def _invoice(org):
    account = Account.objects.create(name="Bill to", org=org)
    contact = Contact.objects.create(first_name="Bill", org=org)
    return Invoice.objects.create(
        invoice_title="I", org=org, account=account, contact=contact
    )


# make(org), may open, the list, may delete (None: not asked here), detail URL
MODULES = {
    "lead": (
        lambda org: Lead.objects.create(title="L", last_name="L", org=org),
        has_lead_access,
        visible_leads_qs,
        may_delete_lead,
        "/api/leads/{}/",
    ),
    "contact": (
        lambda org: Contact.objects.create(first_name="C", org=org),
        has_contact_access,
        visible_contacts_qs,
        may_delete_contact,
        "/api/contacts/{}/",
    ),
    "account": (
        lambda org: Account.objects.create(name="A", org=org),
        has_account_access,
        visible_accounts_qs,
        may_delete_account,
        "/api/accounts/{}/",
    ),
    "deal": (
        lambda org: Opportunity.objects.create(name="D", org=org),
        has_deal_access,
        visible_deals_qs,
        may_delete_deal,
        "/api/opportunities/{}/",
    ),
    "case": (
        lambda org: Case.objects.create(
            name="T", status="New", priority="Low", org=org
        ),
        has_case_write_access,
        visible_cases_qs,
        None,
        "/api/cases/{}/",
    ),
    "case_writable": (
        lambda org: Case.objects.create(
            name="T", status="New", priority="Low", org=org
        ),
        has_case_read_access,
        writable_cases_qs,
        None,
        None,
    ),
    "task": (
        lambda org: Task.objects.create(
            title="T", status="New", priority="Low", org=org
        ),
        has_task_access,
        visible_tasks_qs,
        has_task_delete_access,
        "/api/tasks/{}/",
    ),
    "subtask": (
        lambda org: Task.objects.create(
            title="T", status="New", priority="Low", org=org
        ),
        lambda profile, main: has_task_access(profile, main.subtasks.get()),
        lambda profile: Task.objects.filter(
            subtasks__in=visible_tasks_qs(profile).filter(parent__isnull=False)
        ),
        lambda profile, main: has_task_delete_access(profile, main.subtasks.get()),
        None,
    ),
    "project": (
        lambda org: Project.objects.create(
            name="P", org=org, account=Account.objects.create(name="PA", org=org)
        ),
        has_project_access,
        visible_projects_qs,
        may_delete_project,
        "/api/projects/{}/",
    ),
    "invoice": (
        _invoice,
        _invoice_access,
        visible_invoices_qs,
        None,
        "/api/invoices/{}/",
    ),
}


def _person(org, email, role="USER", **fields):
    user = User.objects.create_user(email=email, password="x")
    return Profile.objects.create(user=user, org=org, role=role, **fields)


def _client(profile):
    client = APIClient()
    token = OrgAwareRefreshToken.for_user_and_org(profile.user, profile.org, profile)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
    return client


@pytest.fixture
def people(org_a):
    class People:
        manager = _person(org_a, "lead@test.com", "MANAGER")
        member = _person(org_a, "in-team@test.com")
        outsider = _person(org_a, "other-team@test.com")
        team = Teams.objects.create(name="North", org=org_a)
        other = Teams.objects.create(name="South", org=org_a)

    People.team.users.set([People.manager, People.member])
    People.other.users.set([People.outsider])
    return People


def _owned(name, org, person, how):
    record = MODULES[name][0](org)
    if name == "subtask":
        Task.objects.create(
            title="S", status="New", priority="Low", org=org, parent=record
        )
    if how == "assigned":
        record.assigned_to.add(person)
    else:
        type(record).objects.filter(pk=record.pk).update(created_by=person.user)
    return type(record).objects.get(pk=record.pk)


@pytest.mark.django_db
@pytest.mark.parametrize("how", ["assigned", "created"])
@pytest.mark.parametrize("name", MODULES)
class TestEveryModule:
    def test_a_managers_team(self, org_a, people, name, how):
        _, opens, listed, deletes, url = MODULES[name]
        record = _owned(name, org_a, people.member, how)
        assert opens(people.manager, record)
        assert [r.pk for r in listed(people.manager)] == [record.pk]
        if deletes is not None:
            assert not deletes(people.manager, record)
        if url is not None:
            assert _client(people.manager).get(url.format(record.pk)).status_code == 200

    def test_not_another_team(self, org_a, people, name, how):
        _, opens, listed, _, url = MODULES[name]
        record = _owned(name, org_a, people.outsider, how)
        assert not opens(people.manager, record)
        assert not listed(people.manager).exists()
        if url is not None:
            response = _client(people.manager).get(url.format(record.pk))
            assert response.status_code in (403, 404)

    def test_a_member_gains_nothing_from_a_shared_team(self, org_a, people, name, how):
        _, opens, listed, _, _ = MODULES[name]
        record = _owned(name, org_a, people.manager, how)
        assert not opens(people.member, record)
        assert not listed(people.member).exists()


@pytest.mark.django_db
class TestReach:
    def test_who_is_in_it(self, org_a, org_b, people):
        gone = _person(org_a, "gone@test.com", is_active=False)
        people.team.users.add(gone)
        assert reach(people.manager).profiles == {
            people.manager.pk,
            people.member.pk,
            gone.pk,
        }
        assert reach(people.member).profiles == {people.member.pk}
        # The same person managing a team in another org brings nothing over.
        elsewhere = Profile.objects.create(
            user=people.manager.user, org=org_b, role="MANAGER"
        )
        assert reach(elsewhere).profiles == {elsewhere.pk}

    def test_leaving_the_team_ends_it_at_once(self, org_a, people):
        lead = _owned("lead", org_a, people.member, "assigned")
        client = _client(people.manager)
        assert client.get(f"/api/leads/{lead.pk}/").status_code == 200
        people.team.users.remove(people.member)
        assert client.get(f"/api/leads/{lead.pk}/").status_code == 404

    def test_the_contacts_of_a_team_members_account(self, org_a, people):
        account = Account.objects.create(name="A", org=org_a)
        account.assigned_to.add(people.member)
        contact = Contact.objects.create(first_name="C", org=org_a, account=account)
        assert has_contact_access(people.manager, contact)
        assert visible_contacts_qs(people.manager).get() == contact
        assert not has_contact_access(people.outsider, contact)

    def test_whom_a_form_offers(self, org_a, people, admin_profile):
        everyone = Profile.objects.filter(org=org_a)
        admins = {admin_profile.pk}

        def offered(profile):
            return {p.pk for p in offered_people(profile, everyone)}

        assert offered(people.member) == admins
        assert offered(people.manager) == admins | reach(people.manager).profiles
        assert offered(admin_profile) == {p.pk for p in everyone}


@pytest.mark.django_db
class TestEditing:
    def test_edits_a_team_members_lead(self, org_a, people):
        lead = _owned("lead", org_a, people.member, "assigned")
        client = _client(people.manager)
        url = f"/api/leads/{lead.pk}/"
        response = client.patch(url, {"title": "Renamed"}, format="json")
        assert response.status_code == 200, response.json()
        lead.refresh_from_db()
        assert lead.title == "Renamed"
        assert client.delete(url).status_code in (403, 404)
        assert Lead.objects.filter(pk=lead.pk).exists()

    @pytest.mark.parametrize("kind", ["estimates", "recurring"])
    def test_a_teammates_document_is_not_theirs_to_delete(self, org_a, people, kind):
        account = Account.objects.create(name="A", org=org_a)
        contact = Contact.objects.create(first_name="C", org=org_a)
        if kind == "estimates":
            made = Estimate.objects.create(org=org_a, account=account, contact=contact)
        else:
            made = RecurringInvoice.objects.create(
                org=org_a,
                title="R",
                account=account,
                contact=contact,
                start_date=timezone.localdate(),
                next_generation_date=timezone.localdate(),
            )
        made.assigned_to.add(people.member)
        url = f"/api/invoices/{kind}/{made.pk}/"
        client = _client(people.manager)
        assert client.get(url).status_code == 200
        assert client.delete(url).status_code == 403
        assert type(made).objects.filter(pk=made.pk).exists()
        assert _client(people.member).delete(url).status_code == 200


@pytest.mark.django_db
def test_a_list_asks_who_is_in_the_team_once(org_a, people, django_assert_num_queries):
    leads = [_owned("lead", org_a, people.member, "assigned") for _ in range(3)]
    leads = list(
        Lead.objects.prefetch_related("assigned_to").filter(
            pk__in=[lead.pk for lead in leads]
        )
    )
    with django_assert_num_queries(1):
        assert all(has_lead_access(people.manager, lead) for lead in leads)


@pytest.mark.django_db
class TestNotAnAdmin:
    def test_the_two_facts(self, people):
        assert not is_org_admin(people.manager)
        assert not may_configure(people.manager)
        assert people.manager.is_organization_admin is False

    @pytest.mark.parametrize(
        ("method", "url", "body"),
        [
            ("get", "/api/users/", None),
            ("post", "/api/users/", {"email": "new@test.com", "role": "ADMIN"}),
            ("patch", "/api/org/settings/", {"name": "Mine"}),
            ("post", "/api/automation/rules/", {"name": "R"}),
            ("post", "/api/teams/", {"name": "Mine", "assign_users": []}),
        ],
    )
    def test_no_settings_and_no_members(self, people, method, url, body):
        response = getattr(_client(people.manager), method)(url, body, format="json")
        assert response.status_code == 403

    def test_cannot_change_a_role_or_a_team(self, people):
        client = _client(people.manager)
        for person in (people.manager, people.member):
            url, before = f"/api/user/{person.user_id}/", person.role
            for send in (client.patch, client.put):
                response = send(url, {"role": "ADMIN"}, format="json")
                assert response.status_code in (400, 403)
            person.refresh_from_db()
            assert person.role == before
        client.put(
            f"/api/teams/{people.other.pk}/",
            {"name": "South", "assign_users": [str(people.manager.pk)]},
            format="json",
        )
        assert people.manager not in people.other.users.all()

    def test_an_admin_grants_it(self, admin_client, people):
        response = admin_client.patch(
            f"/api/user/{people.member.user_id}/", {"role": "MANAGER"}, format="json"
        )
        assert response.status_code == 200, response.json()
        people.member.refresh_from_db()
        assert people.member.role == "MANAGER"


@pytest.mark.django_db
class TestReports:
    @pytest.mark.parametrize(
        "url", ["/api/leads/response-times/", "/api/leads/outcomes/"]
    )
    def test_a_row_for_each_active_person_in_the_team(self, people, url):
        def seen(profile):
            rows = _client(profile).get(url).json()["rows"]
            return {row["profile"] for row in rows}

        assert seen(people.manager) == {str(people.manager.pk), str(people.member.pk)}
        assert seen(people.member) == {str(people.member.pk)}

    def test_goals(self, org_a, people):
        today = timezone.localdate()
        for person in (people.member, people.outsider):
            SalesGoal.objects.create(
                org=org_a,
                name=person.user.email,
                goal_type="REVENUE",
                period_type="MONTHLY",
                target_value=10,
                period_start=today,
                period_end=today,
                assigned_to=person,
            )
        page = _client(people.manager).get("/api/opportunities/goals/").json()
        names = str(page)
        assert people.member.user.email in names
        assert people.outsider.user.email not in names


@pytest.mark.django_db
def test_a_manager_approves_only_their_teams_tickets(org_a, people):
    rule = ApprovalRule.objects.create(org=org_a, name="R", approver_role="MANAGER")

    def approval(person):
        case = _owned("case", org_a, person, "assigned")
        return Approval.objects.create(
            org=org_a, rule=rule, case=case, requested_by=person
        )

    theirs, not_theirs = approval(people.member), approval(people.outsider)
    assert theirs.can_be_acted_on_by(people.manager)
    assert not not_theirs.can_be_acted_on_by(people.manager)
    assert not theirs.can_be_acted_on_by(people.member)
