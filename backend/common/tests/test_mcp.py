"""The MCP endpoint, `POST /api/mcp/`, and its `search` and `my_day` tools.

A tool must return what its endpoint returns for the same token, and refuse
what that endpoint refuses, so most tests here compare the two.
"""

import base64
import json
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from cases.models import Case
from common import mcp_tools
from common.models import PersonalAccessToken
from common.testing import clear_rls_context, set_rls_context
from leads.models import Lead
from tasks.models import Task

URL = "/api/mcp/"
VERSION = "2026-07-28"
OLDER = "2025-11-25"
META = "io.modelcontextprotocol/"

SEARCH = ("search", {"query": "Zephyr"})
MY_DAY = ("my_day", {})
BOTH = pytest.mark.parametrize("tool", [SEARCH, MY_DAY], ids=["search", "my_day"])


def _token(profile, *scopes):
    raw, token = PersonalAccessToken.generate(
        profile=profile, name="assistant", scopes=list(scopes)
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    client.token = token
    return client


def _send(client, body, **headers):
    # Encoded here because the test client cannot encode a lone surrogate.
    return client.post(
        URL, json.dumps(body), content_type="application/json", headers=headers
    )


def _post(client, method, params=None, *, version=VERSION, drop=(), **headers):
    """One stateless request, as a conforming client sends it."""
    params = params or {}
    sent = {"MCP-Protocol-Version": version, "Mcp-Method": method}
    if method == "tools/call":
        sent["Mcp-Name"] = str(params.get("name"))
    sent.update({k.replace("_", "-"): v for k, v in headers.items()})
    meta = {f"{META}protocolVersion": version, f"{META}clientCapabilities": {}}
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": method,
        "params": {**params, "_meta": meta},
    }
    return _send(client, body, **{k: v for k, v in sent.items() if k not in drop})


def _call(client, name, arguments=None):
    params = {"name": name, "arguments": {} if arguments is None else arguments}
    resp = _post(client, "tools/call", params)
    assert resp.status_code == 200, resp.content
    return resp.json()["result"]


def _older(client, method, params=None, *, version=OLDER, **message):
    """One request from a client that opened with `initialize`."""
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    headers = {"MCP-Protocol-Version": version} if version else {}
    return _send(client, {**body, **message}, **headers)


def _error(resp, status, code):
    assert resp.status_code == status, resp.content
    error = resp.json()["error"]
    assert error["code"] == code, error
    return error


def _refused(result, text):
    assert result["isError"] is True
    assert text in result["content"][0]["text"]
    assert "structuredContent" not in result


@pytest.fixture
def records(org_a, org_b, admin_user, user_profile, profile_b):
    """A lead, a ticket and a task the member is assigned, the same three they
    are not, and the same three in another org. All match "Zephyr"."""

    def seed(org, label, user, assignee=None):
        lead = Lead.objects.create(
            title=f"Zephyr {label} lead", first_name="Zed", last_name="Lee", org=org
        )
        case = Case.objects.create(
            name=f"Zephyr {label} ticket", status="New", priority="Urgent", org=org
        )
        task = Task.objects.create(
            title=f"Zephyr {label} task",
            status="New",
            priority="High",
            due_date=timezone.localdate(),
            org=org,
        )
        for record in (lead, case, task):
            type(record).objects.filter(pk=record.pk).update(created_by=user)
            if assignee:
                record.assigned_to.add(assignee)

    set_rls_context(org_b)
    seed(org_b, "foreign", profile_b.user)
    set_rls_context(org_a)
    seed(org_a, "own", admin_user, user_profile)
    seed(org_a, "hidden", admin_user)


@pytest.mark.django_db
class TestSameRecordsAsTheEndpoint:
    @pytest.mark.parametrize(
        "scopes",
        [
            (),
            ("search:read", "dashboard:read", "leads:read"),
            ("*:read",),
        ],
        ids=["unrestricted", "leads only", "read all"],
    )
    @pytest.mark.parametrize("who", ["user_profile", "admin_profile"])
    def test_a_tool_returns_what_its_endpoint_returns(
        self, records, request, who, scopes
    ):
        client = _token(request.getfixturevalue(who), *scopes)
        found = _call(client, *SEARCH)["structuredContent"]
        assert found == client.get("/api/search/?q=Zephyr").json()
        assert found["results"]
        today = _call(client, *MY_DAY)["structuredContent"]
        assert today == client.get("/api/dashboard/today/").json()

    def test_a_member_gets_only_records_they_can_open(self, records, user_profile):
        client = _token(user_profile)
        found = _call(client, *SEARCH)["structuredContent"]["results"]
        assert sorted(r["title"] for r in found) == [
            "Zephyr own lead",
            "Zephyr own ticket",
        ]
        today = _call(client, *MY_DAY)["structuredContent"]
        assert sorted(r["title"] for r in today["queue"]) == [
            "Zephyr own task",
            "Zephyr own ticket",
        ]
        assert today["summary"]["count"] == 2

    def test_an_admin_gets_the_whole_org_and_no_other(self, records, admin_profile):
        client = _token(admin_profile)
        found = _call(client, *SEARCH)["structuredContent"]["results"]
        assert len(found) == 4
        today = _call(client, *MY_DAY)["structuredContent"]
        assert today["summary"]["count"] == 4
        assert "foreign" not in json.dumps([found, today])

    def test_a_type_the_token_may_not_read_is_left_out(self, records, admin_profile):
        client = _token(admin_profile, "search:read", "dashboard:read", "cases:read")
        found = _call(client, *SEARCH)["structuredContent"]["results"]
        assert {r["type"] for r in found} == {"ticket"}
        today = _call(client, *MY_DAY)["structuredContent"]
        assert {r["id"].split("-")[0] for r in today["queue"]} == {"case"}

    @BOTH
    def test_the_text_holds_the_same_result(self, records, admin_profile, tool):
        result = _call(_token(admin_profile), *tool)
        assert result["isError"] is False
        assert json.loads(result["content"][0]["text"]) == result["structuredContent"]


@pytest.mark.django_db
class TestScopes:
    def test_the_list_holds_only_usable_tools(self, admin_profile):
        def names(*scopes):
            resp = _post(_token(admin_profile, *scopes), "tools/list")
            return [t["name"] for t in resp.json()["result"]["tools"]]

        assert names() == ["search", "my_day"]
        assert names("*:read") == ["search", "my_day"]
        assert names("search:read") == ["search"]
        assert names("dashboard:read") == ["my_day"]
        assert names("leads:read") == []
        assert names("*:write") == []

    @BOTH
    def test_calling_a_tool_without_its_scope_is_refused(
        self, records, admin_profile, tool
    ):
        """Naming the tool directly, whatever `tools/list` left out."""
        scope = mcp_tools.TOOLS[tool[0]].scope
        others = {"search:read", "dashboard:read", "leads:read", "cases:read"}
        _refused(
            _call(_token(admin_profile, *(others - {scope})), *tool),
            f"It needs the {scope} scope.",
        )
        assert _call(_token(admin_profile, scope), *tool)["isError"] is False

    @BOTH
    def test_a_write_scope_does_not_read(self, admin_profile, tool):
        _refused(_call(_token(admin_profile, "*:write"), *tool), "read access")

    def test_a_token_with_no_usable_scope_is_refused(self, admin_profile):
        """Stored before scopes were validated. `[]` is unrestricted; this is not."""
        client = _token(admin_profile)
        PersonalAccessToken.objects.filter(pk=client.token.pk).update(
            scopes=["nonsense"]
        )
        assert _post(client, "tools/list").status_code == 403


@pytest.mark.django_db
class TestCredentials:
    def test_a_personal_token_is_accepted(self, admin_profile):
        assert _post(_token(admin_profile), "tools/list").status_code == 200

    def test_a_signed_in_session_is_refused(self, admin_client):
        resp = _post(admin_client, "tools/list")
        assert resp.status_code == 403
        assert "personal access token" in resp.json()["detail"]

    def test_the_org_key_is_refused(self, org_a, admin_profile):
        client = APIClient()
        client.credentials(HTTP_TOKEN=org_a.api_key)
        assert client.get("/api/search/?q=ab").status_code == 200
        resp = _post(client, "tools/list")
        assert resp.status_code == 403
        assert "personal access token" in resp.json()["detail"]

    def test_no_credential_is_refused(self, unauthenticated_client):
        assert _post(unauthenticated_client, "tools/list").status_code == 403

    def test_a_revoked_or_expired_token_is_refused(self, admin_profile):
        now = timezone.now()
        for field in ("revoked_at", "expires_at"):
            client = _token(admin_profile)
            assert _post(client, "tools/list").status_code == 200
            PersonalAccessToken.objects.filter(pk=client.token.pk).update(
                **{field: now - timedelta(minutes=1)}
            )
            assert _post(client, "tools/list").status_code == 403

    def test_a_deactivated_owner_is_refused(self, user_profile):
        client = _token(user_profile)
        user_profile.is_active = False
        user_profile.save()
        assert _post(client, "tools/list").status_code == 403

    def test_the_token_rate_limit_counts_calls(self, admin_profile, settings):
        settings.API_TOKEN_RATE_PER_MINUTE = 1
        client = _token(admin_profile)
        assert _post(client, "tools/list").status_code == 200
        assert _post(client, "tools/list").status_code == 429

    def test_origin(self, admin_profile, settings):
        settings.CORS_ALLOWED_ORIGINS = ["https://crm.example.com"]
        client = _token(admin_profile)
        ok = _post(client, "tools/list", Origin="https://crm.example.com")
        assert ok.status_code == 200
        for origin in ("https://evil.example", "null", ""):
            _error(_post(client, "tools/list", Origin=origin), 403, -32600)
        settings.CORS_ORIGIN_ALLOW_ALL = True
        ok = _post(client, "tools/list", Origin="https://evil.example")
        assert ok.status_code == 200


@pytest.mark.django_db
class TestArguments:
    @pytest.mark.parametrize(
        "arguments, text",
        [
            ({}, "query: This field is required."),
            ({"query": "Z"}, "query: Ensure this field has at least 2 characters."),
            ({"query": " Z "}, "query: Ensure this field has at least 2 characters."),
            ({"query": None}, "query: This field may not be null."),
            ({"query": ["Zephyr"]}, "query: Not a valid string."),
            ({"query": "Ze\x00"}, "query: Null characters are not allowed."),
            ({"query": "Ze\ud800"}, "query: Surrogate characters are not allowed"),
            ({"query": "Zephyr", "limit": 50}, "limit: Unknown argument."),
        ],
    )
    def test_search_says_what_is_wrong(self, admin_profile, arguments, text):
        _refused(_call(_token(admin_profile), "search", arguments), text)

    def test_my_day_takes_none(self, admin_profile):
        result = _call(_token(admin_profile), "my_day", {"date": "2026-01-01"})
        _refused(result, "date: Unknown argument.")

    def test_arguments_may_be_left_out(self, admin_profile):
        resp = _post(_token(admin_profile), "tools/call", {"name": "my_day"})
        assert resp.json()["result"]["isError"] is False

    def test_an_unusable_call_is_a_protocol_error(self, admin_profile):
        client = _token(admin_profile)
        for params in (
            {"name": "delete_everything", "arguments": {}},
            {"name": "search", "arguments": ["Zephyr"]},
        ):
            _error(_post(client, "tools/call", params), 200, -32602)
        nameless = _post(client, "tools/call", {"arguments": {}}, drop=["Mcp-Name"])
        _error(nameless, 200, -32602)
        # A name that is not a string has no header it could match.
        _error(_post(client, "tools/call", {"name": ["search"]}), 400, -32020)


@pytest.mark.django_db
class TestStatelessRevision:
    def test_discover(self, admin_profile):
        result = _post(_token(admin_profile), "server/discover").json()["result"]
        assert result["resultType"] == "complete"
        assert result["supportedVersions"][0] == VERSION
        assert result["capabilities"] == {"tools": {}}
        assert result["cacheScope"] == "private"
        assert result["_meta"][f"{META}serverInfo"]["name"] == "BottleCRM"

    def test_the_list_describes_each_tool(self, admin_profile):
        result = _post(_token(admin_profile), "tools/list").json()["result"]
        assert result["resultType"] == "complete"
        assert result["cacheScope"] == "private"
        for tool in result["tools"]:
            assert tool["description"]
            assert tool["inputSchema"]["type"] == "object"
            assert tool["annotations"]["readOnlyHint"] is True

    @pytest.mark.parametrize("name", ["MCP-Protocol-Version", "Mcp-Method", "Mcp-Name"])
    def test_a_header_must_match_the_body(self, admin_profile, name):
        client = _token(admin_profile)
        params = {"name": "my_day"}
        missing = _post(client, "tools/call", params, drop=[name])
        assert name in _error(missing, 400, -32020)["message"]
        wrong = _post(client, "tools/call", params, **{name.replace("-", "_"): "x"})
        assert name in _error(wrong, 400, -32020)["message"]

    def test_a_base64_name_header_is_decoded(self, admin_profile):
        client = _token(admin_profile)
        coded = f"=?base64?{base64.b64encode(b'my_day').decode()}?="
        params = {"name": "my_day"}
        ok = _post(client, "tools/call", params, Mcp_Name=coded)
        assert ok.json()["result"]["isError"] is False
        for bad in ("=?base64?!!!?=", "=?base64?/w==?=", "=?base64?="):
            resp = _post(client, "tools/call", params, Mcp_Name=bad)
            _error(resp, 400, -32020)

    def test_an_unknown_version_names_the_supported_ones(self, admin_profile):
        resp = _post(_token(admin_profile), "tools/list", version="2099-01-01")
        data = _error(resp, 400, -32022)["data"]
        assert data["requested"] == "2099-01-01"
        assert VERSION in data["supported"]

    def test_an_unknown_version_is_named_before_its_metadata_is_judged(
        self, admin_profile
    ):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list",
            "params": {"_meta": {f"{META}protocolVersion": "2099-01-01"}},
        }
        headers = {"MCP-Protocol-Version": "2099-01-01"}
        _error(_send(_token(admin_profile), body, **headers), 400, -32022)

    def test_the_body_must_carry_its_metadata(self, admin_profile):
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        headers = {"MCP-Protocol-Version": VERSION, "Mcp-Method": "tools/list"}
        no_capabilities = {"_meta": {f"{META}protocolVersion": VERSION}}
        for params in ({}, no_capabilities, {"_meta": "x"}):
            resp = _send(_token(admin_profile), {**body, "params": params}, **headers)
            _error(resp, 400, -32602)

    @pytest.mark.parametrize("method", ["ping", "initialize", "resources/list"])
    def test_a_method_it_does_not_have(self, admin_profile, method):
        _error(_post(_token(admin_profile), method), 404, -32601)


@pytest.mark.django_db
class TestOlderClients:
    @pytest.mark.parametrize(
        "asked, given",
        [
            ("2025-11-25", "2025-11-25"),
            ("2025-06-18", "2025-06-18"),
            ("2024-11-05", "2025-11-25"),
            (None, "2025-11-25"),
        ],
    )
    def test_initialize_agrees_on_a_version(self, admin_profile, asked, given):
        params = {"protocolVersion": asked, "capabilities": {}, "clientInfo": {}}
        resp = _older(_token(admin_profile), "initialize", params, version=None)
        result = resp.json()["result"]
        assert result["protocolVersion"] == given
        assert result["serverInfo"]["name"] == "BottleCRM"
        assert "Mcp-Session-Id" not in resp

    def test_the_tools_work_the_same(self, records, user_profile):
        client = _token(user_profile, "search:read", "leads:read")
        listed = _older(client, "tools/list").json()["result"]
        assert [t["name"] for t in listed["tools"]] == ["search"]
        params = {"name": "search", "arguments": {"query": "Zephyr"}}
        result = _older(client, "tools/call", params).json()["result"]
        assert (
            result["structuredContent"] == _call(client, *SEARCH)["structuredContent"]
        )
        refused = _older(client, "tools/call", {"name": "my_day"}).json()["result"]
        _refused(refused, "It needs the dashboard:read scope.")

    def test_ping_and_unknown_methods(self, admin_profile):
        client = _token(admin_profile)
        assert _older(client, "ping").json()["result"] == {}
        _error(_older(client, "resources/list"), 200, -32601)

    def test_the_version_header_is_checked(self, admin_profile):
        client = _token(admin_profile)
        _error(_older(client, "tools/list", version=None), 400, -32020)
        _error(_older(client, "tools/list", version="2025-03-26"), 400, -32022)


@pytest.mark.django_db
class TestMessages:
    def test_a_notification_is_accepted_without_a_body(self, admin_profile):
        message = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        resp = _send(_token(admin_profile), message)
        assert resp.status_code == 202
        assert resp.content == b""

    @pytest.mark.parametrize(
        "body, code",
        [
            ("{not json", -32700),
            ("", -32600),
            ("[]", -32600),
            ('[{"jsonrpc": "2.0", "id": 1, "method": "ping"}]', -32600),
            ('{"id": 1, "method": "ping"}', -32600),
            ('{"jsonrpc": "2.0", "id": 1, "result": {}}', -32600),
            ('{"jsonrpc": "2.0", "id": 1, "method": 5}', -32600),
            ('{"jsonrpc": "2.0", "id": null, "method": "ping"}', -32600),
            ('{"jsonrpc": "2.0", "id": true, "method": "ping"}', -32600),
            ('{"jsonrpc": "2.0", "id": 1.5, "method": "ping"}', -32600),
            ('{"jsonrpc": "2.0", "method": "tools/call"}', -32600),
            ('{"jsonrpc": "2.0", "id": 1, "method": "ping", "params": []}', -32602),
            ('{"jsonrpc": "2.0", "id": 1, "method": "ping", "params": null}', -32602),
        ],
    )
    def test_a_malformed_message_is_a_400(self, admin_profile, body, code):
        resp = _token(admin_profile).post(URL, body, content_type="application/json")
        _error(resp, 400, code)

    def test_a_reply_repeats_the_id(self, admin_profile):
        client = _token(admin_profile)
        for message_id in (0, 7, "a-1", "\ud800"):
            for method in ("ping", "nope"):
                resp = _older(client, method, id=message_id)
                assert resp.json()["id"] == message_id
        assert "id" not in _older(client, "ping", id=None).json()

    @pytest.mark.parametrize("method", ["get", "delete", "put"])
    def test_only_post_is_served(self, admin_profile, method):
        assert getattr(_token(admin_profile), method)(URL).status_code == 405


@pytest.mark.django_db
@pytest.mark.postgres_only
def test_the_tools_read_under_row_level_security(records, user_profile):
    """With no context set beforehand, so only the request's own can be used."""
    client = _token(user_profile)
    clear_rls_context()
    assert len(_call(client, *SEARCH)["structuredContent"]["results"]) == 2
    assert _call(client, *MY_DAY)["structuredContent"]["summary"]["count"] == 2
