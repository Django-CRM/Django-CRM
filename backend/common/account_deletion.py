"""Deleting your own account: deactivated for 30 days, then deleted for good.

Asking deactivates the person everywhere at once. Signing in during the 30 days
offers the account back (`restore`); after them `purge_due` deletes it. The two
kinds of inactive account must never be confused: only one with
`deletion_requested_at` set was given up by its owner, and any other was
disabled by somebody else, which signing in must not undo.

What the person did for an organization others still use stays there under the
name "Deleted user". An organization that has nobody else, or whose only admin
chose to delete it, goes with them.
"""

import logging
import re
from collections import defaultdict
from datetime import timedelta

from django.apps import apps
from django.core import signing
from django.db import models, transaction
from django.db.models import ProtectedError, Q, TextField
from django.db.models.functions import Cast
from django.dispatch import Signal
from django.utils import timezone

from common.audit_log import SecurityAuditLog, audit_log
from common.lookups import active_memberships
from common.models import (
    Address,
    CalendarFeedToken,
    DeviceToken,
    MagicLinkToken,
    Notification,
    Org,
    PersonalAccessToken,
    Profile,
    ReportDashboard,
    SavedReport,
    SavedView,
    User,
)
from common.permissions import is_org_admin
from common.tasks import clear_rls_context, set_rls_context

logger = logging.getLogger(__name__)

GRACE_DAYS = 30
CONFIRMATION = "DELETE"
DELETED_NAME = "Deleted user"

LEAVE, DELETE, CHOOSE = "leave", "delete", "choose"
OUTCOMES = ((LEAVE, "Leave"), (DELETE, "Delete"), (CHOOSE, "Choose"))

_RESTORE_SALT = "common.account_deletion.restore"
_RESTORE_SECONDS = 15 * 60

# Sent with `org`, for whatever charges or runs outside this database. A
# receiver of the first or last that raises stops the step it was sent for.
org_deletion_requested = Signal()
org_deletion_withdrawn = Signal()
org_purging = Signal()


class CannotDelete(Exception):
    """Raised with a sentence that is safe to show."""


class CannotRestore(Exception):
    """Raised with a sentence that is safe to show."""


def is_pending(user):
    return not user.is_active and user.deletion_requested_at is not None


def delete_at(user):
    return user.deletion_requested_at + timedelta(days=GRACE_DAYS)


def is_due(user):
    return delete_at(user) <= timezone.now()


def _date(moment):
    return f"{moment.day} {moment:%B %Y}"


# Asking


def _others(profile):
    return Profile.objects.filter(
        org_id=profile.org_id, is_active=True, user__is_active=True
    ).exclude(pk=profile.pk)


def plan(user):
    """What leaving means for each organization of `user`."""
    rows = []
    for profile in (
        active_memberships(user).select_related("org", "user").order_by("org__name")
    ):
        others = _others(profile)
        members = others.count()
        if not members:
            outcome = DELETE
        elif is_org_admin(profile) and not others.filter(role="ADMIN").exists():
            outcome = CHOOSE
        else:
            outcome = LEAVE
        rows.append({"profile": profile, "members": members, "outcome": outcome})
    return rows


def _email(to, subject, paragraphs, button=None):
    from common.tasks import send_account_deletion_email

    transaction.on_commit(
        lambda: send_account_deletion_email.delay(to, subject, paragraphs, button),
        robust=True,
    )


def _sign_out_everywhere(user):
    from rest_framework_simplejwt.token_blacklist.models import (
        BlacklistedToken,
        OutstandingToken,
    )

    BlacklistedToken.objects.bulk_create(
        [
            BlacklistedToken(token=token)
            for token in OutstandingToken.objects.filter(
                user=user, blacklistedtoken__isnull=True
            )
        ],
        ignore_conflicts=True,
    )


def _check(rows, delete_org_ids):
    """Every organization that would be deleted must be named, so nobody
    deletes one they were never shown."""
    named = set(delete_org_ids)
    may_go = {row["profile"].org_id for row in rows if row["outcome"] != LEAVE}
    if named - may_go:
        raise CannotDelete(
            "Your organizations have changed. Check the list and try again."
        )
    for row in rows:
        name = row["profile"].org.name
        if row["profile"].org_id in named:
            continue
        if row["outcome"] == CHOOSE:
            raise CannotDelete(
                f"You are the only admin of {name}. Make someone else an admin "
                "first, or choose to delete it."
            )
        if row["outcome"] == DELETE:
            raise CannotDelete(
                f"You are the only person in {name}, so it would be deleted too. "
                "Check the list and try again."
            )


@transaction.atomic
def request_deletion(user, delete_org_ids, request=None):
    """Deactivate `user` and start the 30 days. Gives the locked, saved user."""
    from common.tasks import purge_deleted_accounts

    user = User.objects.select_for_update().get(pk=user.pk)
    if not user.is_active:
        raise CannotDelete("This account is already deactivated.")
    # Two admins leaving together must not each count on the other to stay.
    org_ids = active_memberships(user).order_by().values_list("org_id", flat=True)
    list(Org.objects.select_for_update().filter(pk__in=list(org_ids)).order_by("pk"))
    rows = plan(user)
    _check(rows, delete_org_ids)

    user.deletion_requested_at = timezone.now()
    when = _date(delete_at(user))
    who = user.name or user.email
    for row in rows:
        profile, org = row["profile"], row["profile"].org
        if row["outcome"] != LEAVE:
            recipients = list(_others(profile).values_list("user__email", flat=True))
            # Whoever asked first keeps it: theirs is the restore that brings
            # the organization back.
            org.deletion_requested_by = org.deletion_requested_by or user
            if not recipients:
                org.is_active = False
                org.deletion_paused = True
            org.save(
                update_fields=["deletion_requested_by", "is_active", "deletion_paused"]
            )
            org_deletion_requested.send(sender=Org, org=org)
            for email in recipients:
                _email(
                    email,
                    f"{org.name} will be deleted on {when}",
                    [
                        f"{who} asked to delete {org.name} on BottleCRM. It will be "
                        f"deleted on {when}, with all of its records and files.",
                        "You can keep working in it until then. Save anything you "
                        f"need before that date, or ask {who} to sign in and "
                        "restore their account, which keeps the organization too.",
                    ],
                )
        profile.is_active = False
        profile.deletion_paused = True
        profile.save(update_fields=["is_active", "deletion_paused"])

    user.is_active = False
    user.save(update_fields=["is_active", "deletion_requested_at"])
    _sign_out_everywhere(user)
    audit_log.account_deletion("ACCOUNT_DELETION_REQUESTED", user, request)
    _email(
        user.email,
        "Your BottleCRM account is deactivated",
        [
            f"You asked to delete your account. It is deactivated now, and it "
            f"will be deleted for good on {when}.",
            "Changed your mind? Sign in before that date and choose Restore my "
            "account. If you did not ask for this, do that now.",
        ],
        button=["Sign in to restore", "/login"],
    )
    # Installs with no scheduler still delete what is due.
    transaction.on_commit(purge_deleted_accounts.delay, robust=True)
    return user


# Coming back


def restore_token(user):
    """Proof of a sign-in that just succeeded, good for one deletion request."""
    return signing.dumps(
        [str(user.pk), user.deletion_requested_at.isoformat()], salt=_RESTORE_SALT
    )


@transaction.atomic
def restore(token, request=None):
    """Give the account in `token` back, and what was paused with it."""
    expired = CannotRestore("This took too long. Sign in again to restore.")
    try:
        user_id, requested_at = signing.loads(
            token, salt=_RESTORE_SALT, max_age=_RESTORE_SECONDS
        )
    except signing.BadSignature:
        raise expired from None
    user = User.objects.select_for_update().filter(pk=user_id).first()
    if (
        user is None
        or not is_pending(user)
        or user.deletion_requested_at.isoformat() != requested_at
    ):
        raise expired
    if is_due(user):
        raise CannotRestore("The 30 days are over, so this account is being deleted.")

    user.is_active = True
    user.deletion_requested_at = None
    user.save(update_fields=["is_active", "deletion_requested_at"])
    for org in Org.objects.select_for_update().filter(deletion_requested_by=user):
        if org.deletion_paused:
            org.is_active = True
        org.deletion_paused = False
        org.deletion_requested_by = None
        org.save(
            update_fields=["deletion_requested_by", "is_active", "deletion_paused"]
        )
        # A plan that cannot be resumed must not keep the person locked out.
        for _receiver, answer in org_deletion_withdrawn.send_robust(
            sender=Org, org=org
        ):
            if isinstance(answer, Exception):
                logger.error(
                    "Org %s was kept, but a receiver failed",
                    org.pk,
                    exc_info=answer,
                )
        for email in Profile.objects.filter(
            org=org, is_active=True, user__is_active=True
        ).values_list("user__email", flat=True):
            _email(
                email,
                f"{org.name} will not be deleted",
                [
                    f"{user.name or user.email} restored their account, so "
                    f"{org.name} stays as it is. There is nothing you need to do."
                ],
            )
    # Somebody else asked for these to be deleted, and still does, but this
    # person worked in them until they left.
    Org.objects.filter(
        profiles__user=user, profiles__deletion_paused=True, deletion_paused=True
    ).update(is_active=True, deletion_paused=False)
    for profile in Profile.objects.filter(user=user, deletion_paused=True):
        profile.is_active = True
        profile.deletion_paused = False
        profile.save(update_fields=["is_active", "deletion_paused"])
    audit_log.account_deletion("ACCOUNT_RESTORED", user, request)
    return user


# Deleting for good


def purge_due():
    """Delete every account whose 30 days are over. Gives (deleted, failed)."""
    due = User.objects.filter(
        is_active=False,
        deletion_requested_at__lte=timezone.now() - timedelta(days=GRACE_DAYS),
    ).values_list("pk", flat=True)
    deleted = failed = 0
    try:
        for user_id in list(due):
            try:
                deleted += _purge(user_id)
            except Exception:
                # What did go stays gone; the next run picks up the rest.
                logger.exception("Could not delete the account of user %s", user_id)
                failed += 1
    finally:
        clear_rls_context()
    return deleted, failed


def _purge(user_id):
    for org_id in list(
        Org.objects.filter(deletion_requested_by_id=user_id).values_list(
            "pk", flat=True
        )
    ):
        _purge_org(org_id, user_id)
    with transaction.atomic():
        user = _still_due(user_id)
        if user is None:
            return False
        _forget_person(user)
    return True


def _still_due(user_id):
    """The locked user, unless they came back since the list was read."""
    user = User.objects.select_for_update().get(pk=user_id)
    return user if is_pending(user) and is_due(user) else None


@transaction.atomic
def _purge_org(org_id, user_id):
    if _still_due(user_id) is None:
        return
    org = (
        Org.objects.select_for_update()
        .filter(pk=org_id, deletion_requested_by_id=user_id)
        .first()
    )
    if org is None:
        return
    set_rls_context(org_id)
    org_purging.send(sender=Org, org=org)
    files = _files_of(org)
    _delete_rows(Org.objects.filter(pk=org_id), org_id)
    # Deleting a ticket logs an activity, which would now point at no org.
    for model in _org_models():
        model._base_manager.filter(org_id=org_id).delete()
    transaction.on_commit(lambda: _remove_files(files))
    audit_log.org_deleted(org_id)


def _delete_rows(rows, org_id):
    """Delete `rows`, first clearing what refuses to let them go.

    Django refuses a PROTECT link even when both ends are being deleted.
    """
    while True:
        try:
            with transaction.atomic():
                rows.delete()
            return
        except ProtectedError as exc:
            blocking = defaultdict(list)
            for row in exc.protected_objects:
                if getattr(row, "org_id", None) != org_id:
                    raise
                blocking[type(row)].append(row.pk)
            for model, pks in blocking.items():
                _delete_rows(model._base_manager.filter(pk__in=pks), org_id)


def _org_models():
    return [
        model
        for model in apps.get_models()
        if any(
            column.name == "org" and column.related_model is Org
            for column in model._meta.concrete_fields
        )
    ]


def _files_of(org):
    """Every stored file of `org`, as `(storage, name)`."""
    found = [(org.logo.storage, org.logo.name)] if org.logo else []
    for model in _org_models():
        for column in model._meta.concrete_fields:
            if not isinstance(column, models.FileField):
                continue
            found += [
                (column.storage, name)
                for name in model._base_manager.filter(org=org).values_list(
                    column.name, flat=True
                )
                if name
            ]
    return found


def _remove_files(files):
    for storage, name in files:
        try:
            storage.delete(name)
        except Exception:
            # The rows are gone, so this line is how to find the file.
            logger.exception("Could not delete the file %s", name)


def _forget_person(user):
    """Take the person out and leave the row, which their work points at."""
    from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

    email, name = user.email, user.name
    profiles = Profile.all_objects.filter(user=user)
    addresses = {}
    for profile in profiles:
        set_rls_context(profile.org_id)
        Notification.objects.filter(recipient=profile).delete()
        for model in (SavedView, PersonalAccessToken, CalendarFeedToken):
            model.objects.filter(profile=profile).delete()
        # A shared one is the team's by now, so it stays.
        for model in (SavedReport, ReportDashboard):
            model.objects.filter(profile=profile, is_shared=False).delete()
        DeviceToken.objects.filter(user=user, org_id=profile.org_id).delete()
        if profile.address_id:
            addresses[profile.org_id] = profile.address_id
    profiles.update(
        phone=None,
        alternate_phone=None,
        address=None,
        is_active=False,
        deletion_paused=False,
    )
    # Only now: deleting an address deletes a profile still using it.
    for org_id, address_id in addresses.items():
        set_rls_context(org_id)
        Address.objects.filter(pk=address_id).delete()
    # Each holds the email, inside the token itself.
    OutstandingToken.objects.filter(user=user).delete()
    MagicLinkToken.objects.filter(email__iexact=email).delete()
    _clean_audit_log(user, email, name)

    user.email = f"deleted-{user.pk}@deleted.invalid"
    user.name = DELETED_NAME
    user.profile_pic = None
    # Freed with the email, so signing up again with the same Microsoft
    # account starts a new user instead of landing in this anonymised row.
    user.microsoft_tid = None
    user.microsoft_oid = None
    user.activation_key = None
    user.key_expires = None
    user.last_login = None
    user.deletion_requested_at = None
    user.set_unusable_password()
    user.save()
    audit_log.account_deletion("ACCOUNT_DELETED", user)
    _email(
        email,
        "Your BottleCRM account has been deleted",
        [
            "The 30 days are over, so your account and your personal details have "
            "been deleted. This cannot be undone.",
            "You are welcome to sign up again with this email address at any time.",
        ],
    )


def _clean_audit_log(user, email, name):
    """Security events stay, without saying who."""
    # The whole address: this one may be the end of somebody else's.
    pattern = re.compile(
        rf"(?<![\w.+-]){re.escape(email)}(?![\w-]|\.\w)", re.IGNORECASE
    )

    def clean(value):
        if isinstance(value, dict):
            return {key: clean(each) for key, each in value.items()}
        if isinstance(value, list):
            return [clean(each) for each in value]
        if isinstance(value, str):
            return DELETED_NAME if value == name else pattern.sub(DELETED_NAME, value)
        return value

    rows = SecurityAuditLog.objects.annotate(text=Cast("metadata", TextField()))
    for row in rows.filter(
        Q(user=user)
        | Q(text__icontains=email)
        | Q(text__icontains=str(user.pk))
        | Q(description__icontains=email)
    ).iterator():
        text = f"{row.description}\n{row.text}"
        if row.user_id != user.pk and str(user.pk) not in text:
            if not pattern.search(text):
                continue
        SecurityAuditLog.objects.filter(pk=row.pk).update(
            description=clean(row.description), metadata=clean(row.metadata)
        )
    SecurityAuditLog.objects.filter(user=user).update(ip_address=None, user_agent="")
