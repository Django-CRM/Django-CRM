"""What the API token behind the current request may read or change beyond the
endpoint it called.

`common.scopes` decides which endpoints a token reaches. Some of those also
show or write another module's records: an account lists its deals, converting a
lead creates a contact. Those places ask here. A signed-in session, a background
job and a token with no scopes are not limited. The organization key counts as a
token holding `*:read`.
"""

import crum
from rest_framework.exceptions import PermissionDenied

from common import scopes

# The scope resource each object in `common.object_registry` is read under.
RESOURCES = {
    "lead": "leads",
    "contact": "contacts",
    "account": "accounts",
    "deal": "opportunities",
    "ticket": "cases",
    "task": "tasks",
    "invoice": "invoices",
}


def resource_of(object_key):
    """`*` for an object no scope is named after."""
    return RESOURCES.get(object_key, "*")


def _token_scopes():
    """The scopes of the credential behind the request, or None without one."""
    request = crum.get_current_request()
    token = getattr(request, "_pat", None)
    if token is not None:
        return token.scopes
    if request is not None and request.META.get("org_api_key_auth"):
        return scopes.ORG_API_KEY_SCOPES
    return None


def _missing(*needed):
    held = _token_scopes()
    return None if held is None else scopes.first_missing_scope(held, needed)


def from_token():
    return _token_scopes() is not None


def refuse_token(message):
    """Refuse the request with a 403 when any API token made it, whatever its
    scopes."""
    if from_token():
        raise PermissionDenied(message)


def token_may_read(resource):
    """`resource` is an API root segment, or `*` for a record whose resource
    this package does not know."""
    return _missing(f"{resource}:read") is None


def token_may_write(resource):
    return _missing(f"{resource}:write") is None


def only_token_readable(resource, queryset):
    return queryset if token_may_read(resource) else queryset.none()


# The scope resource a named record is read under. One of any other type takes
# `*:read`.
_ENTITY_RESOURCES = {
    "Account": "accounts",
    "Case": "cases",
    "Contact": "contacts",
    "Estimate": "invoices",
    "Invoice": "invoices",
    "Lead": "leads",
    "Opportunity": "opportunities",
    "Project": "projects",
    "RecurringInvoice": "invoices",
    "Task": "tasks",
}


def token_readable_entities():
    """The record types a feed may name to this token, or None for all."""
    if token_may_read("*"):
        return None
    return [name for name, root in _ENTITY_RESOURCES.items() if token_may_read(root)]


def require_token_may_delete(models):
    """Refuse a token that would delete records it may not write."""
    roots = {**_ENTITY_RESOURCES, "TimeEntry": "time-entries"}
    require_token_scopes(
        *sorted({f"{roots[name]}:write" for name in models if name in roots})
    )


def require_token_scopes(*needed):
    """Refuse the request with a 403 naming the first scope the token lacks."""
    scope = _missing(*needed)
    if scope is not None:
        raise PermissionDenied(scopes.missing_scope_message(scope))
