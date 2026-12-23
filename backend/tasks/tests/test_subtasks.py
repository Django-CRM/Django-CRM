"""Tasks under a task: who reads them, what they are linked to, where they
are listed, and what happens to them when the main task goes."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import Account
from common.models import Profile, User
from tasks.access import has_task_access, has_task_delete_access, visible_tasks_qs
from tasks.models import Task

URL = "/api/tasks/"


def _task(org, creator=None, assignees=(), **kwargs):
    """`.update()` sets `created_by`: `save()` stamps it from the request."""
    values = {"title": "Main", "status": "New", "priority": "Medium", **kwargs}
    task = Task.objects.create(org=org, **values)
    if creator is not None:
        Task.objects.filter(pk=task.pk).update(created_by=creator)
        task.refresh_from_db()
    task.assigned_to.set(assignees)
    return task


def _body(**kwargs):
    return {"title": "Step", "status": "New", "priority": "Medium", **kwargs}


def _listed(client, query=""):
    response = client.get(f"{URL}?slim=true{query}")
    assert response.status_code == 200, response.content
    return {row["title"] for row in response.json()["tasks"]}


@pytest.fixture
def outsider(org_a):
    user = User.objects.create_user(email="outsider@test.com", password="testpass123")
    return Profile.objects.create(user=user, org=org_a, role="USER", is_active=True)


@pytest.fixture
def account(org_a):
    return Account.objects.create(name="Acme", org=org_a)


@pytest.mark.django_db
class TestCreate:
    def test_takes_the_main_tasks_link(self, admin_client, org_a, account):
        main = _task(org_a, account=account)
        response = admin_client.post(URL, _body(parent=str(main.pk)), format="json")
        assert response.status_code == 200, response.content
        sub = Task.objects.get(title="Step")
        assert (sub.parent_id, sub.account_id) == (main.pk, account.pk)

    def test_a_link_of_its_own_is_refused(self, admin_client, org_a, account):
        main = _task(org_a)
        response = admin_client.post(
            URL, _body(parent=str(main.pk), account=str(account.pk)), format="json"
        )
        assert response.status_code == 400
        assert "account" in response.json()["errors"]
        assert not Task.objects.filter(title="Step").exists()

    def test_an_assignee_of_the_main_task_may_add_one(
        self, user_client, org_a, user_profile, account
    ):
        # The account is not theirs to open; the subtask still follows it.
        main = _task(org_a, assignees=[user_profile], account=account)
        response = user_client.post(URL, _body(parent=str(main.pk)), format="json")
        assert response.status_code == 200, response.content
        assert Task.objects.get(title="Step").account_id == account.pk

    def test_a_main_task_the_caller_cannot_open_is_refused(self, user_client, org_a):
        main = _task(org_a)
        response = user_client.post(URL, _body(parent=str(main.pk)), format="json")
        assert response.status_code == 400
        assert "parent" in response.json()["errors"]

    def test_another_orgs_task_is_refused(self, admin_client, org_b):
        main = _task(org_b)
        response = admin_client.post(URL, _body(parent=str(main.pk)), format="json")
        assert response.status_code == 400
        assert "parent" in response.json()["errors"]

    @pytest.mark.parametrize("value", ["nope", 1, ["x"], {"a": 1}])
    def test_a_malformed_parent_is_refused(self, admin_client, value):
        response = admin_client.post(URL, _body(parent=value), format="json")
        assert response.status_code == 400

    def test_one_level_only(self, admin_client, org_a):
        sub = _task(org_a, title="Sub", parent=_task(org_a))
        response = admin_client.post(URL, _body(parent=str(sub.pk)), format="json")
        assert response.status_code == 400
        assert "parent" in response.json()["errors"]


@pytest.mark.django_db
class TestModelRules:
    def test_not_its_own_parent(self, org_a):
        task = _task(org_a)
        task.parent = task
        with pytest.raises(ValidationError):
            task.save()

    def test_not_under_a_subtask(self, org_a):
        sub = _task(org_a, parent=_task(org_a))
        with pytest.raises(ValidationError):
            _task(org_a, parent=sub)

    def test_a_task_with_subtasks_cannot_become_one(self, org_a):
        main = _task(org_a)
        _task(org_a, parent=main)
        main.parent = _task(org_a)
        with pytest.raises(ValidationError):
            main.save()

    def test_not_across_orgs(self, org_a, org_b):
        with pytest.raises(ValidationError):
            _task(org_a, parent=_task(org_b))


@pytest.mark.django_db
class TestUpdate:
    @pytest.mark.parametrize("method", ["patch", "put"])
    def test_the_main_task_cannot_be_changed(self, admin_client, org_a, method):
        main, other = _task(org_a), _task(org_a, title="Other")
        sub = _task(org_a, title="Sub", parent=main)
        for value in (str(other.pk), None):
            response = getattr(admin_client, method)(
                f"{URL}{sub.pk}/", _body(parent=value), format="json"
            )
            assert response.status_code == 400, value
        sub.refresh_from_db()
        assert sub.parent_id == main.pk

    def test_a_task_cannot_be_moved_under_another(self, admin_client, org_a):
        main, task = _task(org_a), _task(org_a, title="Other")
        response = admin_client.patch(
            f"{URL}{task.pk}/", {"parent": str(main.pk)}, format="json"
        )
        assert response.status_code == 400

    @pytest.mark.parametrize("method", ["patch", "put"])
    def test_sending_it_back_or_leaving_it_out_keeps_it(
        self, admin_client, org_a, method
    ):
        main = _task(org_a)
        sub = _task(org_a, title="Sub", parent=main)
        for body in (_body(parent=str(main.pk)), _body(title="Renamed")):
            response = getattr(admin_client, method)(
                f"{URL}{sub.pk}/", body, format="json"
            )
            assert response.status_code == 200, response.content
        sub.refresh_from_db()
        assert (sub.title, sub.parent_id) == ("Renamed", main.pk)

    def test_its_link_is_the_main_tasks(self, admin_client, org_a, account):
        other = Account.objects.create(name="Other", org=org_a)
        main = _task(org_a, account=account)
        sub = _task(org_a, title="Sub", parent=main, account=account)
        for value in (str(other.pk), None):
            response = admin_client.patch(
                f"{URL}{sub.pk}/", {"account": value}, format="json"
            )
            assert response.status_code == 400, value
        same = admin_client.patch(
            f"{URL}{sub.pk}/", {"account": str(account.pk)}, format="json"
        )
        assert same.status_code == 200

    @pytest.mark.parametrize("method", ["patch", "put"])
    def test_subtasks_follow_a_changed_link(self, admin_client, org_a, account, method):
        main = _task(org_a)
        sub = _task(org_a, title="Sub", parent=main)
        before = sub.updated_at
        response = getattr(admin_client, method)(
            f"{URL}{main.pk}/", _body(account=str(account.pk)), format="json"
        )
        assert response.status_code == 200, response.content
        sub.refresh_from_db()
        assert sub.account_id == account.pk
        # The change feed reads by `updated_at`.
        assert sub.updated_at > before


@pytest.mark.django_db
class TestAccess:
    def test_whoever_opens_the_main_task_opens_its_subtasks(
        self, org_a, user_profile, regular_user, outsider
    ):
        assigned = _task(
            org_a, title="a", parent=_task(org_a, assignees=[user_profile])
        )
        created = _task(org_a, title="b", parent=_task(org_a, creator=regular_user))
        for sub in (assigned, created):
            assert has_task_access(user_profile, sub)
            assert visible_tasks_qs(user_profile).filter(pk=sub.pk).count() == 1
            assert not has_task_access(outsider, sub)
            assert not visible_tasks_qs(outsider).filter(pk=sub.pk).exists()

    def test_a_subtask_does_not_open_its_main_task(
        self, user_client, org_a, user_profile
    ):
        main = _task(org_a)
        sub = _task(org_a, title="Sub", parent=main, assignees=[user_profile])
        sibling = _task(org_a, title="Sibling", parent=main)
        body = user_client.get(f"{URL}{sub.pk}/")
        assert body.status_code == 200
        assert body.json()["task_obj"]["parent"]["title"] == "Main"
        assert body.json()["can_open_parent"] is False
        assert user_client.get(f"{URL}{main.pk}/").status_code == 403
        assert user_client.get(f"{URL}{sibling.pk}/").status_code == 403

    def test_the_main_tasks_creator_may_delete_a_subtask(
        self, org_a, admin_user, regular_user, user_profile, outsider
    ):
        main = _task(org_a, creator=regular_user, assignees=[outsider])
        sub = _task(org_a, creator=admin_user, parent=main)
        assert has_task_delete_access(user_profile, sub)
        assert not has_task_delete_access(outsider, sub)


@pytest.mark.django_db
class TestDetail:
    def test_carries_its_subtasks_oldest_first(self, admin_client, org_a):
        main = _task(org_a)
        _task(org_a, title="One", parent=main, status="Completed")
        _task(org_a, title="Two", parent=main)
        body = admin_client.get(f"{URL}{main.pk}/").json()
        assert [row["title"] for row in body["subtasks"]] == ["One", "Two"]
        assert body["task_obj"]["parent"] is None
        assert body["can_open_parent"] is False

    def test_a_subtask_names_its_main_task(self, admin_client, org_a):
        main = _task(org_a)
        sub = _task(org_a, title="Sub", parent=main)
        body = admin_client.get(f"{URL}{sub.pk}/").json()
        assert body["task_obj"]["parent"] == {"id": str(main.pk), "title": "Main"}
        assert body["can_open_parent"] is True
        assert body["subtasks"] == []


@pytest.mark.django_db
class TestList:
    def test_listed_under_the_main_task_with_its_progress(self, admin_client, org_a):
        main = _task(org_a)
        _task(org_a, title="One", parent=main, status="Completed")
        _task(org_a, title="Two", parent=main)
        body = admin_client.get(f"{URL}?slim=true").json()
        assert [row["title"] for row in body["tasks"]] == ["Main"]
        assert body["tasks"][0]["subtask_progress"] == {"done": 1, "total": 2}
        assert (body["tasks_count"], body["totals"]["open"]) == (1, 1)

    def test_a_task_without_any_has_no_progress(self, admin_client, org_a):
        _task(org_a)
        body = admin_client.get(f"{URL}?slim=true").json()
        assert body["tasks"][0]["subtask_progress"] is None

    def test_on_its_own_where_the_main_task_is_not_listed(
        self, user_client, org_a, user_profile
    ):
        _task(org_a, title="Mine", parent=_task(org_a), assignees=[user_profile])
        body = user_client.get(f"{URL}?slim=true").json()
        assert [row["title"] for row in body["tasks"]] == ["Mine"]
        assert body["tasks"][0]["parent"]["title"] == "Main"

    def test_an_open_one_shows_beside_a_finished_main_task(self, admin_client, org_a):
        main = _task(org_a, status="Completed")
        _task(org_a, title="Left over", parent=main)
        _task(org_a, title="Finished", parent=main, status="Completed")
        assert _listed(admin_client) == {"Main", "Left over"}

    def test_all_lists_every_one(self, admin_client, org_a):
        _task(org_a, title="Sub", parent=_task(org_a))
        assert _listed(admin_client, "&subtasks=all") == {"Main", "Sub"}

    def test_an_unknown_value_is_ignored(self, admin_client, org_a):
        _task(org_a, title="Sub", parent=_task(org_a))
        assert _listed(admin_client, "&subtasks=nope") == {"Main"}

    def test_a_date_filter_lists_every_one(self, admin_client, org_a):
        late = timezone.localdate() - timedelta(days=2)
        _task(
            org_a,
            title="Sub",
            due_date=late,
            parent=_task(org_a, due_date=late),
        )
        assert _listed(admin_client, f"&due_date__lte={late}") == {"Main", "Sub"}

    def test_a_late_subtask_counts_as_overdue(self, admin_client, org_a):
        late = timezone.localdate() - timedelta(days=2)
        _task(org_a, title="Sub", due_date=late, parent=_task(org_a))
        totals = admin_client.get(f"{URL}?slim=true").json()["totals"]
        assert (totals["count"], totals["overdue"]) == (1, 1)

    def test_select_all_picks_what_is_listed(self, admin_client, org_a):
        main = _task(org_a)
        _task(org_a, title="Sub", parent=main)
        body = admin_client.get(f"{URL}bulk/ids/").json()
        assert body == {"count": 1, "ids": [str(main.pk)]}

    def test_queries_do_not_grow_with_the_list(self, admin_client, org_a):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def queries():
            with CaptureQueriesContext(connection) as captured:
                admin_client.get(f"{URL}?slim=true&subtasks=all")
            return len(captured)

        def add():
            _task(org_a, title="Sub", parent=_task(org_a))

        add()
        queries()
        few = queries()
        for _ in range(4):
            add()
        assert queries() == few


@pytest.mark.django_db
class TestDelete:
    def test_keeps_them_as_tasks_of_their_own(self, admin_client, org_a, account):
        main = _task(org_a, account=account)
        sub = _task(org_a, title="Sub", parent=main, account=account)
        before = sub.updated_at
        assert admin_client.delete(f"{URL}{main.pk}/").status_code == 200
        sub.refresh_from_db()
        assert (sub.parent_id, sub.account_id) == (None, account.pk)
        assert sub.updated_at > before

    def test_deletes_them_when_asked(self, admin_client, org_a):
        main = _task(org_a)
        _task(org_a, title="Sub", parent=main)
        other = _task(org_a, title="Other")
        response = admin_client.delete(f"{URL}{main.pk}/?subtasks=delete")
        assert response.status_code == 200
        assert list(Task.objects.all()) == [other]

    def test_an_unknown_choice_deletes_nothing(self, admin_client, org_a):
        main = _task(org_a)
        response = admin_client.delete(f"{URL}{main.pk}/?subtasks=nope")
        assert response.status_code == 400
        assert Task.objects.filter(pk=main.pk).exists()

    def test_an_assignee_can_delete_neither(self, user_client, org_a, user_profile):
        main = _task(org_a, assignees=[user_profile])
        _task(org_a, title="Sub", parent=main)
        response = user_client.delete(f"{URL}{main.pk}/?subtasks=delete")
        assert response.status_code == 403
        assert Task.objects.count() == 2

    def test_bulk_delete_keeps_them(self, admin_client, org_a):
        main = _task(org_a)
        sub = _task(org_a, title="Sub", parent=main)
        response = admin_client.post(
            f"{URL}bulk/delete/", {"ids": [str(main.pk)]}, format="json"
        )
        assert response.json()["deleted"] == 1
        sub.refresh_from_db()
        assert sub.parent_id is None

    def test_bulk_delete_of_both(self, admin_client, org_a):
        main = _task(org_a)
        sub = _task(org_a, title="Sub", parent=main)
        response = admin_client.post(
            f"{URL}bulk/delete/", {"ids": [str(main.pk), str(sub.pk)]}, format="json"
        )
        assert response.json()["deleted"] == 2
        assert not Task.objects.exists()
