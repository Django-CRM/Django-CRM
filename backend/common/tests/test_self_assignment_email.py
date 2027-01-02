"""Nobody is emailed about a record they put on themselves. The web and phone
forms assign a new record to its maker, so every one of them used to."""

import pytest
from django.core import mail

from common.actor import acting_for
from common.alerts import assigned_by, not_self_assigned

CREATES = [
    ("/api/leads/", {"first_name": "Ada", "last_name": "L"}),
    ("/api/contacts/", {"first_name": "Ada", "last_name": "L"}),
    ("/api/accounts/", {"name": "Acme"}),
    ("/api/opportunities/", {"name": "Deal", "stage": "PROSPECTING"}),
    ("/api/cases/", {"name": "Help", "status": "New", "priority": "Normal"}),
    ("/api/tasks/", {"title": "Call", "status": "New", "priority": "Medium"}),
]


@pytest.mark.django_db
@pytest.mark.parametrize(("url", "body"), CREATES, ids=[url for url, _ in CREATES])
def test_only_the_colleague_is_emailed(
    url,
    body,
    admin_client,
    admin_profile,
    user_profile,
    settings,
    django_capture_on_commit_callbacks,
):
    settings.CELERY_TASK_ALWAYS_EAGER = True
    both = [str(admin_profile.id), str(user_profile.id)]
    with django_capture_on_commit_callbacks(execute=True):
        response = admin_client.post(
            url, {**body, "assigned_to": both}, content_type="application/json"
        )
    assert response.status_code in (200, 201), response.content
    told = [to for message in mail.outbox for to in message.to]
    assert told == [user_profile.user.email]


@pytest.mark.django_db
def test_a_rule_still_emails_its_owner(admin_profile, user_profile):
    ids, org_id = [admin_profile.id, user_profile.id], admin_profile.org_id
    with assigned_by(admin_profile):
        assert not_self_assigned(ids, org_id) == [user_profile.id]
        with acting_for(admin_profile, "a rule"):
            assert not_self_assigned(ids, org_id) == ids
    assert not_self_assigned(ids, org_id) == ids
