"""The tools an AI assistant can call at ``POST /api/mcp/``.

Each tool runs the code behind an existing endpoint and names the scope that
endpoint needs, so it returns what the same token would get over REST.
"""

from collections.abc import Callable
from dataclasses import dataclass

from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from common.scopes import first_missing_scope
from common.search_views import MIN_QUERY, PER_TYPE, search_records
from common.token_access import require_token_scopes
from common.views.dashboard_views import ApiTodayView


@dataclass(frozen=True)
class Tool:
    name: str
    title: str
    description: str
    scope: str
    input_schema: dict
    run: Callable

    def definition(self):
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
        }

    def call(self, profile, arguments):
        """The tool's result. Raises DRF's `PermissionDenied` when the token
        lacks the scope and `ValidationError` for arguments it cannot use."""
        require_token_scopes(self.scope)
        unknown = sorted(arguments.keys() - self.input_schema["properties"].keys())
        if unknown:
            raise ValidationError({name: ["Unknown argument."] for name in unknown})
        return self.run(profile, arguments)


class _SearchArguments(serializers.Serializer):
    query = serializers.CharField(min_length=MIN_QUERY)


def _search(profile, arguments):
    serializer = _SearchArguments(data=arguments)
    serializer.is_valid(raise_exception=True)
    return search_records(profile, serializer.validated_data["query"])


def _my_day(profile, arguments):
    return ApiTodayView.today_for(profile)


_NARROW_TOKEN = (
    "Modules this token has no read scope for are left out, so an empty result "
    "does not prove there are no records."
)

TOOLS = {
    tool.name: tool
    for tool in (
        Tool(
            name="search",
            title="Search the CRM",
            description=(
                "Find leads, contacts, accounts, deals, tickets, invoices and "
                "knowledge base articles whose name, email or similar text "
                f"contains the query. Returns at most {PER_TYPE} matches of each "
                f"type, with their ids. {_NARROW_TOKEN}"
            ),
            scope="search:read",
            input_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "minLength": MIN_QUERY,
                        "description": "Text to look for, matched as one phrase.",
                    }
                },
                "required": ["query"],
                "additionalProperties": False,
            },
            run=_search,
        ),
        Tool(
            name="my_day",
            title="My day",
            description=(
                "What needs the token owner's attention today, most urgent first: "
                "tickets awaiting a first reply, overdue invoices, deals that "
                "stopped moving and tasks due. `summary` counts everything, "
                "including what the short `queue` leaves out, and `later` lists "
                f"the coming week. {_NARROW_TOKEN}"
            ),
            scope="dashboard:read",
            input_schema={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
            run=_my_day,
        ),
    )
}


def tools_for(token):
    """The tools `token` holds the scope for, in a fixed order."""
    return [
        tool
        for tool in TOOLS.values()
        if first_missing_scope(token.scopes, [tool.scope]) is None
    ]
