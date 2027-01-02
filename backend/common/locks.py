"""Locks for a rule that reads before it writes, so two requests at the same
moment cannot both pass it. Each lasts until the surrounding transaction ends."""

from django.db import connection
from rest_framework.exceptions import PermissionDenied

from common.models import Org, Profile
from common.permissions import may_configure


def lock_key(key):
    """Hold `key`, for a rule about rows that may not exist yet."""
    # SQLite, a test-only backend, serializes writers itself.
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [key])


def lock_org(org):
    """Hold the organization's own row. Work that only points at it goes on."""
    Org.objects.select_for_update(no_key=True).get(pk=org.pk)


def lock_members(request):
    """Hold the organization while an admin changes somebody else's membership.

    Another admin may have removed the caller since this request began, and two
    who remove each other would leave nobody, so who they are is read again."""
    lock_org(request.profile.org)
    caller = (
        Profile.objects.select_related("user")
        .filter(pk=request.profile.pk, is_active=True, user__is_active=True)
        .first()
    )
    if caller is None or not may_configure(caller):
        raise PermissionDenied("You no longer have permission to do this.")
