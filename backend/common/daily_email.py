"""The morning email: what a member has to do today, in their org's morning.

It goes only when something is due today or fell due in the last week, so a
person who stops using the app stops hearing from it. Older overdue work stays
on the Today page.
"""

import logging
from datetime import timedelta
from itertools import groupby
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.core import signing
from django.core.mail import EmailMultiAlternatives
from django.db.models import Q
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from common.links import api_url, frontend_url
from common.models import Org, Profile
from common.modules import module_is_available
from common.org_time import org_timezone, resolve_timezone_name
from common.tasks import clear_rls_context, set_rls_context
from leads.models import Lead
from tasks.models import Task

logger = logging.getLogger(__name__)

# Local hours in which it may go out. More than one, so a missed or failed
# hourly run is made up the same morning and never in the afternoon.
MORNING = range(8, 11)
OVERDUE_DAYS = 7
SHOWN = 10
SALT = "common.daily_email.unsubscribe"


def unsubscribe_token(profile_id):
    """Never expires: the link in an old email has to keep working."""
    return signing.Signer(salt=SALT).sign(str(profile_id))


def profile_id_from_token(token):
    try:
        return signing.Signer(salt=SALT).unsign(token)
    except signing.BadSignature:
        return None


def _is_morning(org, now):
    try:
        zone = ZoneInfo(resolve_timezone_name(org))
    except (ZoneInfoNotFoundError, ValueError):
        zone = ZoneInfo(settings.TIME_ZONE)
    return now.astimezone(zone).hour in MORNING


def _own(profile):
    """Theirs to do: assigned to them, or made by them and assigned to nobody."""
    return Q(assigned_to=profile) | Q(created_by=profile.user, assigned_to__isnull=True)


def due_items(profile, today):
    """What `profile` has to do, oldest first."""
    items = []
    if module_is_available(profile.org, "tasks"):
        tasks = Task.objects.filter(
            _own(profile),
            org=profile.org,
            status__in=("New", "In Progress"),
            is_sample=False,
            due_date__lte=today,
            due_date__gte=today - timedelta(days=OVERDUE_DAYS),
        ).distinct()
        items += [
            {"due": t.due_date, "title": t.title, "url": frontend_url(f"/tasks/{t.id}")}
            for t in tasks
        ]
    if module_is_available(profile.org, "leads"):
        # Only today's: nothing clears a lead's follow-up date once it passes.
        leads = (
            Lead.objects.filter(
                _own(profile),
                org=profile.org,
                is_active=True,
                is_sample=False,
                next_follow_up=today,
            )
            .exclude(status__in=("converted", "closed"))
            .distinct()
        )
        for lead in leads:
            name = " ".join(filter(None, [lead.first_name, lead.last_name]))
            name = name or lead.company_name or lead.email or lead.title or "a lead"
            items.append(
                {
                    "due": today,
                    "title": f"Follow up with {name}",
                    "url": frontend_url(f"/leads/{lead.id}"),
                }
            )
    return sorted(items, key=lambda item: (item["due"], item["title"].lower()))


def _subject(items, today):
    now = sum(item["due"] == today for item in items)
    late = len(items) - now
    if not now:
        return f"{late} {'thing is' if late == 1 else 'things are'} overdue"
    subject = f"{now} {'thing' if now == 1 else 'things'} to do today"
    return f"{subject}, {late} overdue" if late else subject


def _message(profile, items, today):
    unsubscribe_url = api_url(
        reverse("daily_email_unsubscribe", args=[unsubscribe_token(profile.id)])
    )
    subject = _subject(items, today)
    context = {
        "subject": subject,
        "items": [{**i, "overdue": i["due"] < today} for i in items[:SHOWN]],
        "more": max(len(items) - SHOWN, 0),
        "org_name": profile.org.name,
        "today_url": frontend_url("/"),
        "profile_url": frontend_url("/profile"),
        "unsubscribe_url": unsubscribe_url,
    }
    message = EmailMultiAlternatives(
        subject=subject,
        body=render_to_string("daily_email.txt", context),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[profile.user.email],
        headers={
            "List-Unsubscribe": f"<{unsubscribe_url}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        },
    )
    message.attach_alternative(
        render_to_string("daily_email.html", context), "text/html"
    )
    return message


def _send(profile, today):
    """True when sent, False when it failed, None when there was nothing to send."""
    items = due_items(profile, today)
    if not items:
        return None
    message = _message(profile, items, today)
    # Claimed before sending, so two runs at once cannot both send it.
    claimed = (
        Profile.objects.filter(pk=profile.pk, daily_email=True)
        .filter(Q(daily_email_sent_on__isnull=True) | Q(daily_email_sent_on__lt=today))
        .update(daily_email_sent_on=today)
    )
    if not claimed:
        return None
    try:
        message.send()
    except Exception as exc:
        # The class name only: mail errors quote the recipient's address.
        logger.error(
            "Morning email failed for profile %s: %s", profile.pk, type(exc).__name__
        )
        Profile.objects.filter(pk=profile.pk).update(
            daily_email_sent_on=profile.daily_email_sent_on
        )
        return False
    return True


def send_due(now=None):
    """One hourly pass over the orgs where it is morning: (sent, failed)."""
    now = now or timezone.now()
    results = []
    orgs = [o for o in Org.objects.filter(is_active=True) if _is_morning(o, now)]
    members = (
        Profile.objects.filter(
            org__in=orgs,
            daily_email=True,
            is_active=True,
            is_app=False,
            user__is_active=True,
        )
        .select_related("user", "org")
        .order_by("org_id", "id")
    )
    try:
        for org, profiles in groupby(members, key=lambda p: p.org):
            set_rls_context(org.id)
            with org_timezone(org):
                today = timezone.localdate(now)
                for profile in profiles:
                    if profile.daily_email_sent_on == today:
                        continue
                    # Not on the day they joined: they were just here.
                    if timezone.localdate(profile.created_at) == today:
                        continue
                    try:
                        results.append(_send(profile, today))
                    except Exception:
                        logger.exception("Morning email failed: %s", profile.pk)
                        results.append(False)
    finally:
        clear_rls_context()
    return results.count(True), results.count(False)
