"""Deleting your own account (`common.account_deletion`)."""

from datetime import timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core import mail
from django.core.files.base import ContentFile
from django.core.management import CommandError, call_command
from django.utils import timezone
from rest_framework.test import APIClient

from cases.models import Approval, ApprovalRule, Case, TimeEntry
from common import account_deletion, tasks
from common.audit_log import SecurityAuditLog
from common.models import (
    Address,
    Attachments,
    Comment,
    MagicLinkToken,
    Notification,
    Org,
    PersonalAccessToken,
    Profile,
    User,
)
from common.serializer import OrgAwareRefreshToken
from common.testing import set_rls_context
from common.tests.object_records import _BUILDERS, make_record

URL = "/api/auth/account-deletion/"
RESTORE = "/api/auth/account-restore/"
VERIFY = "/api/auth/magic-link/verify/"
REFRESH = "/api/auth/refresh-token/"

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _emails_at_once(monkeypatch):
    task = tasks.send_account_deletion_email
    monkeypatch.setattr(task, "delay", lambda *args: task(*args))


def _body(*orgs):
    return {"confirm": "DELETE", "delete_org_ids": [str(org.pk) for org in orgs]}


def _ask(client, *orgs):
    return client.post(URL, _body(*orgs), format="json")


def _member(org, email, role="USER", **extra):
    user = User.objects.create_user(email=email, password="x")
    return Profile.objects.create(user=user, org=org, role=role, **extra)


def _sign_in(user):
    link = MagicLinkToken.objects.create(
        email=user.email,
        token=f"link-{timezone.now().timestamp()}",
        expires_at=timezone.now() + timedelta(minutes=5),
    )
    return APIClient().post(VERIFY, {"token": link.token}, format="json")


def _age(user, days):
    User.objects.filter(pk=user.pk).update(
        deletion_requested_at=timezone.now() - timedelta(days=days)
    )


def _outcomes(client):
    return {
        row["name"]: row["outcome"] for row in client.get(URL).json()["organizations"]
    }


# What it would mean


def test_alone_in_an_org_deletes_it(admin_client, org_a):
    assert _outcomes(admin_client) == {org_a.name: "delete"}


def test_only_admin_among_members_must_choose(admin_client, user_profile, org_a):
    assert _outcomes(admin_client) == {org_a.name: "choose"}


def test_another_admin_means_just_leaving(admin_client, org_a):
    _member(org_a, "second@example.com", "ADMIN")
    assert _outcomes(admin_client) == {org_a.name: "leave"}


def test_a_member_just_leaves(user_client, admin_profile, org_a):
    assert _outcomes(user_client) == {org_a.name: "leave"}


@pytest.mark.parametrize("off", ["profile", "user"])
def test_an_inactive_colleague_does_not_count(admin_client, org_a, off):
    other = _member(org_a, "gone@example.com", "ADMIN", is_active=off != "profile")
    User.objects.filter(pk=other.user_id).update(is_active=off != "user")
    assert _outcomes(admin_client) == {org_a.name: "delete"}


def test_works_with_no_organization():
    user = User.objects.create_user(email="none@example.com", password="x")
    client = APIClient()
    token = OrgAwareRefreshToken.for_user_and_org(user, None)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
    assert client.get(URL).json()["organizations"] == []
    assert _ask(client).status_code == 200
    user.refresh_from_db()
    assert account_deletion.is_pending(user)


# Who may ask


def test_needs_a_session(unauthenticated_client):
    assert unauthenticated_client.get(URL).status_code == 401
    assert _ask(unauthenticated_client).status_code == 401


def test_an_api_key_or_access_token_may_not(admin_profile, org_a):
    raw, _pat = PersonalAccessToken.generate(
        admin_profile, "t", scopes=["read", "write"]
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    assert _ask(client, org_a).status_code == 401
    client.credentials(HTTP_TOKEN=org_a.api_key)
    assert _ask(client, org_a).status_code == 401


@pytest.mark.parametrize("flag", ["is_superuser", "is_staff"])
def test_an_account_that_runs_the_server_may_not(admin_client, admin_user, org_a, flag):
    User.objects.filter(pk=admin_user.pk).update(**{flag: True})
    assert admin_client.get(URL).status_code == 403
    assert _ask(admin_client, org_a).status_code == 403
    admin_user.refresh_from_db()
    assert admin_user.is_active


@pytest.mark.parametrize("confirm", [None, "", "delete", "yes"])
def test_needs_the_word(admin_client, admin_user, org_a, confirm):
    body = {**_body(org_a), "confirm": confirm}
    assert admin_client.post(URL, body, format="json").status_code == 400
    admin_user.refresh_from_db()
    assert admin_user.is_active


# Asking


def test_only_admin_is_refused_until_they_choose(
    admin_client, admin_user, user_profile, org_a
):
    refused = _ask(admin_client)
    assert refused.status_code == 409
    assert "only admin" in refused.json()["error"]
    admin_user.refresh_from_db()
    assert admin_user.is_active
    assert _ask(admin_client, org_a).status_code == 200


def test_a_deleted_org_must_be_named(admin_client, org_a):
    assert _ask(admin_client).status_code == 409


def test_cannot_name_an_org_they_only_leave(user_client, admin_profile, org_a):
    assert _ask(user_client, org_a).status_code == 409
    org_a.refresh_from_db()
    assert org_a.deletion_requested_by is None


def test_cannot_name_somebody_elses_org(admin_client, profile_b, org_a, org_b):
    assert _ask(admin_client, org_a, org_b).status_code == 409
    org_b.refresh_from_db()
    assert org_b.deletion_requested_by is None


def test_everything_stops_at_once(admin_client, admin_user, admin_profile, org_a):
    refresh = OrgAwareRefreshToken.for_user_and_org(admin_user, org_a, admin_profile)
    assert _ask(admin_client, org_a).status_code == 200
    assert admin_client.get("/api/profile/").status_code in (401, 403)
    assert (
        APIClient().post(REFRESH, {"refresh": str(refresh)}, format="json").status_code
        == 401
    )
    org_a.refresh_from_db()
    admin_profile.refresh_from_db()
    assert not org_a.is_active and not admin_profile.is_active


def test_an_org_with_others_keeps_working(
    admin_client, user_client, org_a, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        assert _ask(admin_client, org_a).status_code == 200
    org_a.refresh_from_db()
    assert org_a.is_active
    assert user_client.get("/api/profile/").status_code == 200
    sent = {message.to[0]: message for message in mail.outbox}
    assert "will be deleted on" in sent["user@test.com"].subject
    assert "deactivated" in sent["admin@test.com"].subject


def test_an_email_escapes_the_org_name_and_survives_a_line_break(
    admin_client, user_profile, org_a, django_capture_on_commit_callbacks
):
    Org.objects.filter(pk=org_a.pk).update(name="A\nB <b>x</b>")
    with django_capture_on_commit_callbacks(execute=True):
        assert _ask(admin_client, org_a).status_code == 200
    message = next(m for m in mail.outbox if m.to == ["user@test.com"])
    assert "\n" not in message.subject
    assert "<b>x</b>" not in message.body


def test_the_second_of_two_admins_must_choose(admin_client, org_a, user_profile):
    second = _member(org_a, "second@example.com", "ADMIN")
    assert _ask(admin_client).status_code == 200
    rows = account_deletion.plan(second.user)
    assert [row["outcome"] for row in rows] == ["choose"]


def test_a_receiver_that_fails_stops_the_request(admin_client, admin_user, org_a):
    def fail(**kwargs):
        raise RuntimeError("billing is down")

    account_deletion.org_deletion_requested.connect(fail)
    try:
        with pytest.raises(RuntimeError):
            _ask(admin_client, org_a)
    finally:
        account_deletion.org_deletion_requested.disconnect(fail)
    admin_user.refresh_from_db()
    org_a.refresh_from_db()
    assert admin_user.is_active and org_a.is_active


# Coming back


def test_signing_in_offers_the_account_back(
    admin_client, admin_user, admin_profile, org_a
):
    _ask(admin_client, org_a)
    refused = _sign_in(admin_user)
    assert refused.status_code == 403
    assert refused.json()["code"] == "account_deletion_pending"
    assert "access_token" not in refused.json()

    token = refused.json()["restore_token"]
    back = APIClient().post(RESTORE, {"restore_token": token}, format="json")
    assert back.status_code == 200
    assert back.json()["current_org"]["id"] == str(org_a.pk)
    for row in (admin_user, admin_profile, org_a):
        row.refresh_from_db()
        assert row.is_active
    assert org_a.deletion_requested_by is None
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {back.json()['access_token']}")
    assert client.get("/api/profile/").status_code == 200
    assert _sign_in(admin_user).status_code == 200


@pytest.mark.parametrize("path", ["google", "code"])
def test_the_other_sign_ins_offer_it_too(admin_client, admin_user, org_a, path):
    _ask(admin_client, org_a)
    if path == "google":
        claims = {"email": admin_user.email, "email_verified": True}
        with patch("google.oauth2.id_token.verify_oauth2_token", return_value=claims):
            answer = APIClient().post(
                "/api/auth/google/", {"idToken": "x"}, format="json"
            )
    else:
        from django.contrib.auth.hashers import make_password

        MagicLinkToken.objects.create(
            email=admin_user.email,
            token="code-row",
            delivery="code",
            code_hash=make_password("123456"),
            expires_at=timezone.now() + timedelta(minutes=5),
        )
        answer = APIClient().post(
            "/api/auth/magic-link/verify-code/",
            {"email": admin_user.email, "code": "123456"},
            format="json",
        )
    assert answer.status_code == 403
    assert answer.json()["restore_token"]


def test_an_account_disabled_by_someone_else_is_not_offered_back(admin_user):
    User.objects.filter(pk=admin_user.pk).update(is_active=False)
    answer = _sign_in(admin_user)
    assert answer.status_code == 403
    assert answer.json() == {"error": "User account is disabled"}


@pytest.mark.parametrize("token", [None, "", 5, ["x"], "nonsense"])
def test_a_made_up_restore_token_is_refused(token):
    answer = APIClient().post(RESTORE, {"restore_token": token}, format="json")
    assert answer.status_code == 400


def test_a_restore_token_works_once_and_for_one_request(
    admin_client, admin_user, admin_profile, org_a
):
    _ask(admin_client, org_a)
    token = _sign_in(admin_user).json()["restore_token"]
    assert APIClient().post(RESTORE, {"restore_token": token}).status_code == 200
    assert APIClient().post(RESTORE, {"restore_token": token}).status_code == 400
    # A second request later is not undone by the first one's token.
    admin_user.refresh_from_db()
    account_deletion.request_deletion(admin_user, [org_a.pk])
    assert APIClient().post(RESTORE, {"restore_token": token}).status_code == 400


def test_a_restore_token_expires(admin_client, admin_user, org_a):
    _ask(admin_client, org_a)
    token = _sign_in(admin_user).json()["restore_token"]
    with patch.object(account_deletion, "_RESTORE_SECONDS", -1):
        assert APIClient().post(RESTORE, {"restore_token": token}).status_code == 400


def test_an_admins_decision_meanwhile_is_kept(user_client, regular_user, admin_client):
    profile = Profile.objects.get(user=regular_user)
    assert _ask(user_client).status_code == 200
    answer = admin_client.post(
        f"/api/user/{regular_user.pk}/status/", {"status": "Inactive"}, format="json"
    )
    assert answer.status_code == 200
    account_deletion.restore(
        account_deletion.restore_token(User.objects.get(pk=regular_user.pk))
    )
    profile.refresh_from_db()
    assert not profile.is_active


def test_members_hear_that_the_org_stays(
    admin_client, admin_user, user_profile, org_a, django_capture_on_commit_callbacks
):
    _ask(admin_client, org_a)
    admin_user.refresh_from_db()
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        account_deletion.restore(account_deletion.restore_token(admin_user))
    assert [m.to for m in mail.outbox] == [["user@test.com"]]


def test_an_org_switched_off_meanwhile_stays_off(
    admin_client, admin_user, user_profile, org_a
):
    _ask(admin_client, org_a)
    Org.objects.filter(pk=org_a.pk).update(is_active=False)
    admin_user.refresh_from_db()
    account_deletion.restore(account_deletion.restore_token(admin_user))
    org_a.refresh_from_db()
    assert not org_a.is_active


def test_the_last_active_admin_cannot_lean_on_one_who_is_leaving(
    admin_client, admin_user, org_a
):
    second = _member(org_a, "second@example.com", "ADMIN")
    User.objects.filter(pk=second.user_id).update(is_active=False)
    answer = admin_client.post(
        f"/api/user/{admin_user.pk}/status/", {"status": "Inactive"}, format="json"
    )
    assert answer.status_code == 400


# Deleting for good


def test_nothing_goes_before_30_days(admin_client, admin_user, org_a):
    _ask(admin_client, org_a)
    _age(admin_user, 29)
    assert account_deletion.purge_due() == (0, 0)
    assert Org.objects.filter(pk=org_a.pk).exists()


def test_an_account_disabled_by_someone_else_is_never_deleted(admin_user):
    User.objects.filter(pk=admin_user.pk).update(is_active=False)
    assert account_deletion.purge_due() == (0, 0)


def test_after_30_days_it_can_no_longer_be_restored(admin_client, admin_user, org_a):
    _ask(admin_client, org_a)
    admin_user.refresh_from_db()
    early = account_deletion.restore_token(admin_user)
    _age(admin_user, 31)
    with patch("common.tasks.purge_deleted_accounts.delay") as purge:
        answer = _sign_in(admin_user)
    assert answer.status_code == 403
    assert "restore_token" not in answer.json()
    purge.assert_called_once()
    admin_user.refresh_from_db()
    for token in (early, account_deletion.restore_token(admin_user)):
        with pytest.raises(account_deletion.CannotRestore):
            account_deletion.restore(token)


def test_a_full_org_is_deleted_and_no_other(
    admin_client, admin_user, admin_profile, org_a, org_b, profile_b
):
    for key in _BUILDERS:
        make_record(key, org_a)
    case = Case.objects.filter(org=org_a).first()
    TimeEntry.objects.create(
        case=case, profile=admin_profile, org=org_a, started_at=timezone.now()
    )
    rule = ApprovalRule.objects.create(name="r", org=org_a)
    Approval.objects.create(case=case, rule=rule, requested_by=admin_profile, org=org_a)
    attachment = Attachments.objects.create(
        file_name="a.txt",
        attachment=ContentFile(b"x", "a.txt"),
        content_type=ContentType.objects.get_for_model(Case),
        object_id=case.pk,
        org=org_a,
    )
    storage, name = attachment.attachment.storage, attachment.attachment.name
    set_rls_context(org_b)
    kept = make_record("lead", org_b)
    set_rls_context(org_a)

    assert _ask(admin_client, org_a).status_code == 200
    _age(admin_user, 31)
    with patch.object(account_deletion.transaction, "on_commit", lambda f, **k: f()):
        assert account_deletion.purge_due() == (1, 0)

    assert not Org.objects.filter(pk=org_a.pk).exists()
    assert not storage.exists(name)
    set_rls_context(org_b)
    assert type(kept).objects.filter(pk=kept.pk).exists()
    assert Profile.objects.filter(pk=profile_b.pk, is_active=True).exists()


def test_the_person_goes_and_their_work_stays(
    user_client, regular_user, user_profile, admin_profile, org_a
):
    email = regular_user.email
    User.objects.filter(pk=regular_user.pk).update(
        name="Asha Rao", microsoft_tid="tid-1", microsoft_oid="oid-1"
    )
    address = Address.objects.create(city="Pune", org=org_a)
    Profile.objects.filter(pk=user_profile.pk).update(
        phone="+919000000001", address=address
    )
    case = make_record("ticket", org_a)
    comment = Comment.objects.create(
        comment="Called them",
        commented_by=user_profile,
        content_type=ContentType.objects.get_for_model(Case),
        object_id=case.pk,
        org=org_a,
    )
    entry = TimeEntry.objects.create(
        case=case, profile=user_profile, org=org_a, started_at=timezone.now()
    )
    Notification.objects.create(
        recipient=user_profile, org=org_a, verb="x", entity_type="Case"
    )
    SecurityAuditLog.objects.create(
        event_type="LOGIN_FAILURE",
        description=f"Failed for {email.upper()}",
        metadata={"email": email, "owner_name": "Asha Rao"},
    )
    assert _ask(user_client).status_code == 200
    _age(regular_user, 31)
    assert account_deletion.purge_due() == (1, 0)

    set_rls_context(org_a)
    regular_user.refresh_from_db()
    user_profile.refresh_from_db()
    assert regular_user.name == "Deleted user"
    assert regular_user.email.endswith("@deleted.invalid")
    # The Microsoft identity goes too, so signing up again with the same
    # Microsoft account cannot land in this anonymised row.
    assert regular_user.microsoft_tid is None
    assert regular_user.microsoft_oid is None
    assert not regular_user.is_active
    assert user_profile.phone is None and user_profile.address is None
    assert Comment.objects.filter(pk=comment.pk, commented_by=user_profile).exists()
    assert TimeEntry.objects.filter(pk=entry.pk).exists()
    assert not Notification.objects.filter(recipient=user_profile).exists()
    assert not Address.objects.filter(pk=address.pk).exists()
    for row in SecurityAuditLog.objects.all():
        text = f"{row.description} {row.metadata}".casefold()
        assert email.casefold() not in text and "asha" not in text
    # Not picked up again, and the address is free for a new account.
    assert account_deletion.purge_due() == (0, 0)
    fresh = User.objects.create_user(email=email, password="x")
    assert _sign_in(fresh).status_code == 200


def test_one_failure_does_not_stop_the_rest_and_is_retried(
    admin_client, admin_user, org_a
):
    other = User.objects.create_user(email="other@example.com", password="x")
    account_deletion.request_deletion(other, [])
    _ask(admin_client, org_a)
    _age(admin_user, 31)
    _age(other, 31)

    def fail(**kwargs):
        raise RuntimeError("billing is down")

    account_deletion.org_purging.connect(fail)
    try:
        with pytest.raises(CommandError):
            call_command("purge_deleted_accounts", stdout=StringIO())
    finally:
        account_deletion.org_purging.disconnect(fail)
    assert Org.objects.filter(pk=org_a.pk).exists()
    assert not User.objects.filter(email="other@example.com").exists()
    out = StringIO()
    call_command("purge_deleted_accounts", stdout=out)
    assert "1 account(s) deleted, 0 failed" in out.getvalue()


def test_a_row_of_another_org_is_never_cleared_out_of_the_way(
    admin_profile, org_a, org_b
):
    """Only bad data could link two orgs; the purge must stop, not follow it."""
    from django.db.models import ProtectedError

    set_rls_context(org_b)
    case = make_record("ticket", org_b)
    entry = TimeEntry.objects.create(
        case=case, profile=admin_profile, org=org_b, started_at=timezone.now()
    )
    with pytest.raises(ProtectedError):
        account_deletion._delete_rows(Org.objects.filter(pk=org_a.pk), org_a.pk)
    assert TimeEntry.objects.filter(pk=entry.pk).exists()


def test_an_org_switched_off_takes_no_public_form_posts(org_a):
    from webforms.models import WebForm
    from webforms.public_views import live_form

    form = WebForm.objects.create(name="F", org=org_a, is_published=True)
    assert live_form(org_a.pk, form.pk) is not None
    Org.objects.filter(pk=org_a.pk).update(is_active=False)
    assert live_form(org_a.pk, form.pk) is None


def test_a_deactivated_person_can_still_ask_for_a_sign_in_link(
    client, admin_client, admin_user, org_a
):
    assert _ask(admin_client, org_a).status_code == 200
    client.post("/api/auth/magic-link/request/", {"email": admin_user.email})
    assert MagicLinkToken.objects.filter(email=admin_user.email).exists()


@pytest.mark.postgres_only
def test_a_seeded_org_leaves_nothing_behind():
    """`seed_data` fills most tables, protected links included."""
    call_command(
        "seed_data", email="owner@example.com", users_per_org=1, stdout=StringIO()
    )
    owner = User.objects.get(email="owner@example.com")
    org = Org.objects.get(profiles__user=owner)
    Profile.objects.filter(org=org).exclude(user=owner).update(is_active=False)
    owner = account_deletion.request_deletion(owner, [org.pk])
    _age(owner, 31)
    assert account_deletion.purge_due() == (1, 0)
    set_rls_context(org)
    assert not Org.objects.filter(pk=org.pk).exists()
    left = {
        model._meta.label: count
        for model in account_deletion._org_models()
        if (count := model._base_manager.filter(org_id=org.pk).count())
    }
    assert left == {}
