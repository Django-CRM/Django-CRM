"""What the API token behind the current request may read or change beyond the
endpoint it called.

`common.scopes` decides which endpoints a token reaches. Some of those also
show or write another module's records: an account lists its deals, converting a
lead creates a contact. Those places ask here. A signed-in session, a background
job and a token with no scopes are not limited. The organization key is not a
personal token either, and its `*:read` already covers every read.
"""

import crum
from rest_framework.exceptions import PermissionDenied

from common import scopes


def _missing(*needed):
    token = getattr(crum.get_current_request(), "_pat", None)
    return None if token is None else scopes.first_missing_scope(token.scopes, needed)


def token_may_read(resource):
    """`resource` is an API root segment, or `*` for a record whose resource
    this package does not know."""
    return _missing(f"{resource}:read") is None


def only_token_readable(resource, queryset):
    return queryset if token_may_read(resource) else queryset.none()


def require_token_scopes(*needed):
    """Refuse the request with a 403 naming the first scope the token lacks."""
    scope = _missing(*needed)
    if scope is not None:
        raise PermissionDenied(scopes.missing_scope_message(scope))
