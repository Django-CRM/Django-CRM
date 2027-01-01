"""Scope vocabulary and request matcher for non-interactive credentials.

Two credentials reach this API without a human at the keyboard: a personal
access token (``bcrm_pat_…``, authenticates as its owning profile) and the
organization API key (``Token: <org.api_key>``, authenticates as an arbitrary
active ADMIN of that org). Both inherited the full permissions of the identity
they resolved to, which made a leaked one equivalent to a leaked session.

This module is the whole boundary. It is deliberately a pure function over
``(scopes, method, path)`` with no ORM and no request object, so it can be
tested exhaustively and reasoned about in one screen. Enforcement lives in
``common.middleware.get_company.GetProfileAndOrg``, the single choke point every
``/api/`` request already passes through, so a new view cannot forget to opt in.

THE GRAMMAR
    A scope is ``<resource>:<action>``.
    ``resource`` is an API root segment (the first path segment after ``/api/``)
    or ``*`` for all of them. ``action`` is ``read`` or ``write``.
    ``read`` covers GET/HEAD/OPTIONS; ``write`` covers POST/PUT/PATCH/DELETE,
    except a POST to one of the exact paths in ``READ_ONLY_POST_PATHS``, which
    is ``read``. The action is decided by method and path together, never by
    anything in the body. A path in ``CROSS_RESOURCE_PATHS`` acts on a second
    resource's records and needs that resource's scope as well. An endpoint that
    only lists another module's records beside its own leaves them out instead,
    see ``common.token_access``. ``MCP_PATH`` needs no scope to call: every
    request to it is a POST, and each tool behind it checks its own.

``write`` does NOT imply ``read``. A token that may create leads but not list
them is a coherent thing to want, and a scope whose name understates what it
grants is how a boundary quietly stops being one.

AN EMPTY SCOPE LIST MEANS UNRESTRICTED
    Every token issued before this module existed carries ``scopes=[]``, and the
    documented behaviour has always been "inherits the owning profile's role".
    Treating ``[]`` as "nothing" would revoke every live token on deploy.
    Treating it as "everything" preserves exactly today's behaviour for them,
    and the credential deny-list below still applies.

THE DENY-LIST IS NOT A SCOPE
    ``CREDENTIAL_PATHS`` is checked first and cannot be satisfied by any scope,
    including ``[]``. A credential that can mint another credential cannot be
    revoked: revoke the token, and whatever it already created lives on. A
    credential that can read the org API key upgrades itself into a permanent
    org-admin key that outlives its own revocation. Both chains are closed here
    rather than in each view, because the view that forgets is the one that
    matters.

    ``/api/auth/`` is deliberately absent. Every view under it either pins
    ``authentication_classes = [JWTAuthentication]`` (MeView, OrgSwitchView,
    ProfileDetailView) or takes no authentication at all (the OAuth and
    magic-link entry points), so a bearer token never authenticates there. An
    entry that can never fire reads like a protection and is not one.
"""

import re

# Every first path segment under `api/` that the project serves. Hand-maintained
# so a change to what a token can reach shows up in a diff, and guarded by
# `test_api_resources_covers_the_live_urlconf`, which walks the real URLconf.
API_RESOURCES = frozenset(
    {
        "accounts",
        "activities",
        "api-settings",
        # Industry apps. Every write under it is admin-only in the view.
        "apps",
        # Downloading a file attached to a record. Read-only in practice: the
        # only view under this root is the download, and it is gated by the
        # parent record's own read predicate.
        "attachments",
        "auth",
        "boards",
        "business-hours",
        "cases",
        "contacts",
        "custom-fields",
        "dashboard",
        # Phone push tokens. Listed so the vocabulary matches the URLconf; no
        # scope reaches it, the whole root is in CREDENTIAL_PATHS below.
        "devices",
        "documents",
        # Filling one in also needs `read` on the lead or contact, which the
        # view asks for.
        "email-templates",
        # Calls, meetings and messages logged on a record, and enquiries.
        "interactions",
        "invoices",
        "leads",
        "macros",
        # The MCP endpoint. Listed to match the URLconf: see MCP_PATH.
        "mcp",
        "notifications",
        "opportunities",
        "org",
        "packs",
        # The customer self-service portal. Listed to keep the vocabulary
        # honest against the live URLconf, not because a non-interactive
        # credential can reach it: every view under this root pins
        # `authentication_classes = (PortalContactAuthentication,)`, which
        # refuses anything that is not a portal token, so a PAT is answered 401
        # and an org API key 403 whatever scopes they carry. The reverse
        # direction is closed in `GetProfileAndOrg`, which refuses a portal
        # token on any path outside `/api/portal/`.
        "portal",
        "profile",
        "projects",
        "public",
        # Deleted records. Listed to match the URLconf: see CREDENTIAL_PATHS.
        "recycle-bin",
        # Saved reports. Running one also needs `read` on the list it counts,
        # which only the report itself names, so the view asks for that.
        "reports",
        # A profile's own saved list filters (G29).
        "saved-views",
        "schema",
        "search",
        "tags",
        "tasks",
        "teams",
        "time-entries",
        "user",
        "users",
        # Web form management (issue #634). `webforms:write` is a strong scope:
        # a form is an anonymous endpoint that writes leads into the org, so
        # creating one is closer to minting a credential than to editing a
        # record. It is deliberately still a scope rather than an entry in
        # CREDENTIAL_PATHS, because the views underneath it also require
        # `is_org_admin`, so a non-admin's token is refused there regardless of
        # what scopes it carries.
        #
        # The anonymous submit and embed routes are not reachable through this
        # vocabulary at all: they live under `/api/public/`, which is its own
        # resource and takes no credential.
        "webforms",
        # Outbound webhooks. Listed so the vocabulary matches the URLconf, but
        # no scope reaches it: the whole root is in CREDENTIAL_PATHS below.
        "webhooks",
        # Automation rules. Same: the whole root is in CREDENTIAL_PATHS.
        "automation",
    }
)

SCOPE_ACTIONS = frozenset({"read", "write"})

WILDCARD = "*"

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

# POSTs that write nothing. The duplicate search on a record that is not saved
# yet (`common.views.duplicate_views.DuplicateCheckView`) takes an email, a
# phone number and a name, and takes them in a body only to keep them out of
# access logs, so it needs the resource's `read` scope. Matched exactly: a path
# with a segment more or less, or without its trailing slash, is a write.
READ_ONLY_POST_PATHS = frozenset(
    {
        "/api/leads/duplicates/",
        "/api/contacts/duplicates/",
        "/api/accounts/duplicates/",
        # Works out a report that is not saved yet, and saves nothing.
        "/api/reports/preview/",
    }
)

# The macro endpoints that act on a ticket. The first path segment scopes them
# as `macros`, which alone let a token holding only `macros:write` change a
# ticket it has no `cases:write` for (create a personal macro, then apply it),
# and let a macros token read a ticket's subject and its contact's name and
# email through render. Render writes no record (it bumps the macro's usage
# counter), so like the duplicate search it is a read. The id segment matches
# whatever the `<uid:pk>` converter routes (any one segment, see
# `common.converters`), not only the canonical UUID spelling, so an id written
# as bare hex or in braces cannot route around the rule. Matched in full.
_MACRO_BY_ID = r"/api/macros/[^/]+/"
MACRO_RENDER_PATH = re.compile(_MACRO_BY_ID + "render/")
MACRO_APPLY_PATH = re.compile(_MACRO_BY_ID + "apply/")

READ_ONLY_POST_PATTERNS = (MACRO_RENDER_PATH,)

# Paths that also need a second resource's scope, on top of their own.
# ``{action}`` is the action of the request itself.
CROSS_RESOURCE_PATHS = (
    (MACRO_RENDER_PATH, "cases:read"),
    (MACRO_APPLY_PATH, "cases:write"),
    (re.compile(r"/api/invoices/from-opportunity/[^/]+/"), "opportunities:read"),
    # Marks the entries as billed, so it is a write to them.
    (re.compile(r"/api/invoices/from-time-entries/"), "time-entries:write"),
    (re.compile(r"/api/projects/from-deal/[^/]+/"), "opportunities:read"),
    # Links deals to companies and contacts by name, and adds missing companies.
    (re.compile(r"/api/opportunities/import/(preview|commit)/"), "accounts:{action}"),
    (re.compile(r"/api/opportunities/import/(preview|commit)/"), "contacts:read"),
    (
        re.compile(r"/api/projects/[^/]+/(invoice-amount|retainer/bill)/"),
        "invoices:write",
    ),
    (
        re.compile(
            r"/api/(cases|projects)/[^/]+/"
            r"(time-entries|time-entries/start|time-summary|unbilled)/"
        ),
        "time-entries:{action}",
    ),
)

# Reached with any usable token. What a call may do is decided per tool
# (`common.mcp_tools`), since the path and method are the same for all of them.
MCP_PATH = "/api/mcp/"

# Read or write access to a credential, from a credential. See the module
# docstring: no scope opens these, and neither does an empty scope list.
CREDENTIAL_PATHS = (
    "/api/profile/tokens/",
    "/api/org/tokens/",
    "/api/org/api-key/",
    # A webhook is a standing export of the org's records to a URL of the
    # caller's choosing, and it keeps sending after the token that created it
    # is revoked. Same persistence argument as minting a token, so webhooks are
    # managed from a signed-in session only.
    "/api/webhooks/",
    # A rule keeps acting on the org's records after the token that wrote it
    # is revoked. Managed from a signed-in admin session only; the buttons
    # under it are clicked by a person in the app.
    "/api/automation/",
    # The security audit log records who signed in from where and what was
    # refused. Read from a signed-in admin session only, like webhooks: a
    # leaked token should not also reveal what the org has noticed about it.
    "/api/org/audit-log/",
    # The task calendar feed URL is itself a credential: it reads the member's
    # tasks with no other check, and it keeps working after the token that
    # minted it is revoked. Managed from a signed-in session only.
    "/api/profile/calendar-feed/",
    # An email log address keeps writing to the member's records after the
    # token that made it is revoked. Managed from a signed-in session only.
    "/api/profile/email-log/",
    # A registered phone receives the member's lead alerts, names included,
    # and keeps receiving them after the token that registered it is revoked.
    # Registered from the signed-in phone app only.
    "/api/devices/",
    # The bin holds records of every module, which no one scope covers, and a
    # token that deletes must not be able to empty it as well.
    "/api/recycle-bin/",
    # A lead webhook's key and an inbound mailbox's secret let whoever holds
    # them add records, and both outlive the token that made them. Managed
    # from a signed-in admin session only.
    "/api/leads/intakes/",
    "/api/cases/mailboxes/",
)

# What the organization API key is worth once this module is enforcing. It reads,
# it does not write, and the deny-list above still applies to it. Expressed as a
# scope list so the org key and a read-only PAT go through one code path.
ORG_API_KEY_SCOPES = ("*:read",)

# What extensions add to the two lists above, from their `AppConfig.ready`.
_registered_resources = set()
_registered_credential_paths = []

_RESOURCE_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def register_resource(name):
    """Accept ``name`` as a scope resource, as if it were in ``API_RESOURCES``.

    For an extension that serves its own root under ``/api/``. Idempotent.
    """
    if not isinstance(name, str) or not _RESOURCE_NAME.fullmatch(name):
        raise ValueError(f"{name!r} is not an API root segment.")
    _registered_resources.add(name)


def register_credential_path(prefix):
    """Refuse every token and the org key on paths under ``prefix``, as
    ``CREDENTIAL_PATHS`` does. For an extension's ``AppConfig.ready``. Idempotent.
    """
    if (
        not isinstance(prefix, str)
        or not prefix.startswith("/api/")
        or not prefix.endswith("/")
        or prefix == "/api/"
    ):
        raise ValueError(f"{prefix!r} is not a path prefix under /api/.")
    if prefix not in _registered_credential_paths:
        _registered_credential_paths.append(prefix)


def normalize_scope(raw):
    """Return the canonical form of one scope string, or raise ``ValueError``.

    Used by the create serializer to reject a scope that means nothing, so a
    caller cannot believe they restricted a token when they only misspelled a
    resource. Case and surrounding whitespace are forgiven; anything else is not.
    """
    candidate = (raw or "").strip().lower()
    if not candidate:
        raise ValueError("A scope cannot be empty.")
    parts = candidate.split(":")
    if len(parts) != 2:
        raise ValueError(f"Scope {raw!r} is not in <resource>:<action> form.")
    resource, action = parts
    if (
        resource != WILDCARD
        and resource not in API_RESOURCES
        and resource not in _registered_resources
    ):
        raise ValueError(f"Unknown scope resource {resource!r}.")
    if action not in SCOPE_ACTIONS:
        raise ValueError(f"Unknown scope action {action!r}. Use 'read' or 'write'.")
    return f"{resource}:{action}"


def resource_for_path(path):
    """Return the API root segment for ``path``, or ``None``.

    ``None`` means "no scope can match this", which the matcher turns into a
    denial for any scoped token. That is the fail-closed direction: a path this
    module does not recognise is not a path a restricted token should reach.
    """
    if not path.startswith("/api/"):
        return None
    segment = path[len("/api/") :].split("/")[0]
    return segment or None


def action_for(method, path):
    """``read`` or ``write`` for this request; see THE GRAMMAR above."""
    method = (method or "").upper()
    if method in SAFE_METHODS:
        return "read"
    if method == "POST" and (
        path in READ_ONLY_POST_PATHS
        or any(pattern.fullmatch(path) for pattern in READ_ONLY_POST_PATTERNS)
    ):
        return "read"
    return "write"


def required_scopes(method, path):
    """Every scope this request needs, or ``None`` when no scope can match it."""
    if path == MCP_PATH:
        return []
    resource = resource_for_path(path)
    if resource is None:
        return None
    action = action_for(method, path)
    needed = [f"{resource}:{action}"]
    needed += [
        scope.format(action=action)
        for pattern, scope in CROSS_RESOURCE_PATHS
        if pattern.fullmatch(path)
    ]
    return needed


def _first_missing(held, needed):
    """The first scope in ``needed`` that ``held`` does not grant, else ``None``."""
    for scope in needed:
        action = scope.split(":")[1]
        if scope not in held and f"{WILDCARD}:{action}" not in held:
            return scope
    return None


def _parsed(scopes):
    """Canonicalise a stored scope list, dropping anything unparseable.

    Rows created before `validate_scopes` enforced the vocabulary can hold any
    string at all. Dropping junk (rather than raising) keeps one bad row from
    500-ing every request that token makes, and dropping it (rather than
    ignoring the whole list) keeps junk from ever granting access: a token left
    with no usable scope matches nothing and is refused.
    """
    out = set()
    for raw in scopes or []:
        try:
            out.add(normalize_scope(raw))
        except (ValueError, AttributeError, TypeError):
            continue
    return out


def scopes_allow(scopes, method, path):
    """True when a credential holding ``scopes`` may make this request."""
    if not scopes:
        return True  # unrestricted; see the module docstring
    held = _parsed(scopes)
    if not held:
        return False
    needed = required_scopes(method, path)
    if needed is None:
        return False
    return _first_missing(held, needed) is None


def first_missing_scope(scopes, needed):
    """The first scope in ``needed`` a credential holding ``scopes`` lacks, else
    ``None``. An empty ``scopes`` lacks nothing."""
    return _first_missing(_parsed(scopes), needed) if scopes else None


def missing_scope_message(scope):
    resource, action = scope.split(":")
    return (
        f"This token is not scoped for {action} access to {resource}. "
        f"It needs the {scope} scope."
    )


def credential_path_denial(path):
    """Return a denial reason when ``path`` manages credentials, else ``None``."""
    prefixes = (*CREDENTIAL_PATHS, *_registered_credential_paths)
    if any(path.startswith(prefix) for prefix in prefixes):
        return (
            "API tokens and organization API keys cannot read or manage other "
            "credentials. Sign in to manage them."
        )
    return None


def check_request(scopes, method, path):
    """Return a denial reason for this request, or ``None`` when it is allowed.

    The single entry point the middleware calls, for both credential kinds.
    """
    denial = credential_path_denial(path)
    if denial is not None:
        return denial
    if not scopes_allow(scopes, method, path):
        needed = required_scopes(method, path)
        if not needed:
            action = action_for(method, path)
            return f"This token is not scoped for {action} access to this endpoint."
        # `scopes_allow` refused, so some needed scope is missing, or every
        # stored scope was unparseable and the first one needed is named.
        return missing_scope_message(first_missing_scope(scopes, needed))
    return None
