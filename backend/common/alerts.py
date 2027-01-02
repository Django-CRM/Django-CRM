"""Telling members about a record: an in-app notification, and a phone push
where push is on.

`tell` writes the notification, and queues a push when it is given the words
for one. Each kind of alert has its own phone switch on the member's profile
(`common.push.push_switch`); the notification is written either way.

`tell_assigned` is for an `m2m_changed` receiver on a record's `assigned_to`,
so every path that assigns is covered once. Whoever made the change is not
told: the request's profile, or the one `assigned_by` names. A running
automation rule is no person, so everyone it adds is told.

Bulk writes (a bulk edit, a spreadsheet import, sample data, `seed_data`, a
merge, a team's members joining its records) run inside `quiet()`, which
writes no alert and sends no push; the existing emails are unaffected.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from functools import partial

from crum import get_current_request
from django.db import transaction
from django.db.models import Q

from common import notifications
from common.actor import current_actor
from common.app_members import app_member_name
from common.models import DeviceToken, Profile
from common.push import push_configured, push_switch, send_push

PUSH_TITLE = "BottleCRM"
NAME_MAX = 100

_quiet = ContextVar("alerts_quiet", default=False)
_assigner = ContextVar("alerts_assigner", default=None)


@contextmanager
def quiet():
    """Write no alert and send no push inside the block."""
    token = _quiet.set(True)
    try:
        yield
    finally:
        _quiet.reset(token)


def is_quiet():
    return _quiet.get()


@contextmanager
def assigned_by(profile):
    """Name who is assigning inside the block, for a caller with no request."""
    token = _assigner.set(profile)
    try:
        yield
    finally:
        _assigner.reset(token)


def one_line(text):
    return " ".join((text or "").split())[:NAME_MAX]


def person_name(profile):
    """How a push names a member: their name, else their email's local part."""
    if profile is None:
        return "Somebody"
    name = app_member_name(profile) or profile.user.name
    return one_line(name) or profile.user.email.split("@")[0]


def members(profiles):
    """The profiles that can sign in."""
    return profiles.filter(is_active=True, user__is_active=True).select_related(
        "user", "org"
    )


def admins(org_id):
    """`common.permissions.is_org_admin` as a query."""
    admin = Q(role="ADMIN") | Q(user__is_superuser=True)
    return list(members(Profile.objects.filter(admin, org_id=org_id)))


def tell(
    recipients,
    verb,
    entity,
    link,
    *,
    name="",
    actor=None,
    data=None,
    push="",
    pushing=None,
):
    """Tell `recipients` about `entity`, named `name` and opened at `link`.

    `push` is what a phone shows; empty keeps the alert in the app. `pushing`
    is `push_configured()`, read once by a caller alerting many.
    """
    if _quiet.get() or not recipients:
        return
    if pushing is None:
        pushing = bool(push) and push_configured()
    for profile in recipients:
        notifications.create(
            profile,
            verb,
            actor=actor,
            entity=entity,
            entity_name=name,
            link=link,
            data=data,
        )
        if (
            push
            and pushing
            and getattr(profile, push_switch(verb))
            and _has_phone(profile)
        ):
            transaction.on_commit(
                partial(
                    send_push.delay, str(profile.pk), PUSH_TITLE, push, link, verb=verb
                ),
                robust=True,
            )


def _has_phone(profile):
    return DeviceToken.objects.filter(
        org_id=profile.org_id, user_id=profile.user_id
    ).exists()


def _current_assigner(org_id):
    if current_actor() is not None:
        return None
    named = _assigner.get()
    if named is None:
        named = getattr(get_current_request(), "profile", None)
    if not isinstance(named, Profile) or named.org_id != org_id:
        return None
    return named


def not_self_assigned(profile_ids, org_id):
    """`profile_ids` without whoever is assigning them, for the emails, which
    follow the rule above: nobody is told what they did themselves."""
    assigner = _current_assigner(org_id)
    return [pk for pk in profile_ids if assigner is None or str(pk) != str(assigner.pk)]


def newly_assigned(record, action, reverse, pk_set):
    """`(who to tell, who assigned them)` for an `m2m_changed` on
    `record.assigned_to`, or `([], None)` when it put nobody on it."""
    if action != "post_add" or reverse or not pk_set or _quiet.get():
        return [], None
    assigner = _current_assigner(record.org_id)
    added = members(Profile.objects.filter(pk__in=pk_set, org_id=record.org_id))
    return [
        p for p in added if assigner is None or p.user_id != assigner.user_id
    ], assigner


def tell_assigned(verb, record, name, link, push, **change):
    """The assignment alert, for a receiver passing the signal's `action`,
    `reverse` and `pk_set`. `push` is the words before the record's name."""
    people, assigner = newly_assigned(record, **change)
    tell(
        people,
        verb,
        record,
        link,
        name=(name or "")[:255],
        actor=assigner,
        push=f"{push}{one_line(name)}",
    )
