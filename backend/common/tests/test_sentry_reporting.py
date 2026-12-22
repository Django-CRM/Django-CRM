"""What production sends to Sentry, taken from the installed SDK.

A child process starts the SDK with the arguments `crm/server_settings.py`
passes, raises errors in real requests and prints every envelope. It has to be
a child: the SDK patches Django and Celery for the life of the process.
"""

import json
import os
import subprocess
import sys

import pytest

CHILD = r"""
import json, logging, os, sys, time
from unittest import mock

import django
from django.conf import settings

settings.configure(
    ROOT_URLCONF="__main__",
    SECRET_KEY="x",
    ALLOWED_HOSTS=["*"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)

import sentry_sdk
from sentry_sdk.transport import Transport

with mock.patch("sentry_sdk.init") as init:
    import crm.server_settings  # noqa: F401
options = {**init.call_args.kwargs, "dsn": "https://public@sentry.invalid/1"}

sent = []


class Capture(Transport):
    def capture_envelope(self, envelope):
        for item in envelope.items:
            sent.append({"type": item.type, "body": json.loads(item.get_bytes())})


sentry_sdk.init(**options, transport=Capture)
django.setup()

from django.db import connection
from django.http import HttpResponse
from django.core.wsgi import get_wsgi_application
from django.test import RequestFactory
from django.urls import path


def boom(request, **kwargs):
    cookie = "SECRET-local-cookie"
    password = "SECRET-local-password"
    plain = "kept-local"
    with connection.cursor() as cursor:
        cursor.execute("select %s", ["SECRET-sql-value"])
    raise RuntimeError("boom")


def log(request):
    logging.getLogger("app").error("kept-logged-error")
    logging.getLogger("app").warning("quiet-warning")
    return HttpResponse("ok")


urlpatterns = [
    path("api/boom/", boom),
    path("api/log/", log),
    path("api/public/invoice/<str:token>/", boom),
    path("api/public/leads/<str:pk>/", boom),
]

# The WSGI entry point, not the test client: the SDK wraps the former.
application = get_wsgi_application()
make = RequestFactory()
make.cookies["jwt_access"] = "SECRET-cookie"


def serve(request):
    response = application(request.environ, lambda *args: None)
    b"".join(response)
    response.close()


headers = {
    "HTTP_AUTHORIZATION": "Bearer SECRET-bearer",
    "HTTP_TOKEN": "SECRET-org-key",
    "HTTP_X_BOTTLECRM_RELAY_SECRET": "SECRET-relay",
    "HTTP_X_KEPT": "kept-header",
}
serve(make.post(
    "/api/boom/?token=SECRET-query",
    {
        "password": "SECRET-body",
        "user": {"new_password": "SECRET-new", "api_key": "SECRET-nested"},
        "items": [{"refresh_token": "SECRET-list"}],
        "title": "kept-body",
    },
    content_type="application/json",
    **headers,
))
serve(make.get("/api/public/invoice/SECRET-link/"))
serve(make.post(
    "/api/public/leads/abc/?KEY=SECRET-intake",
    {"google_key": "SECRET-google", "name": "SECRET-person"},
    content_type="application/json",
))
serve(make.get("/api/log/"))
sentry_sdk.flush()


def traced():
    spans = [s for i in sent if i["type"] == "span" for s in i["body"]["items"]]
    return sum(span["is_segment"] for span in spans)


# The SDK's own thread may still be sending a request's spans after the flush.
deadline = time.monotonic() + 20
while traced() < 4 and time.monotonic() < deadline:
    time.sleep(0.05)
print("SENT" + json.dumps(sent))
"""


@pytest.fixture(scope="module")
def sent():
    env = {
        **os.environ,
        "AWS_BUCKET_NAME": "test-bucket",
        "AWS_ACCESS_KEY_ID": "test-key-id",
        "AWS_SECRET_ACCESS_KEY": "test-secret-value",
        "AWS_SES_REGION_NAME": "ap-south-1",
        "AWS_SES_REGION_ENDPOINT": "email.ap-south-1.amazonaws.com",
        "SENTRY_DSN": "",
    }
    env.pop("DJANGO_SETTINGS_MODULE", None)
    result = subprocess.run(
        [sys.executable, "-c", CHILD],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=False,
    )
    assert "SENT" in result.stdout, result.stderr[-3000:]
    return json.loads(result.stdout.split("SENT", 1)[1])


def _bodies(sent, kind):
    return [item["body"] for item in sent if item["type"] == kind]


@pytest.mark.parametrize(
    "secret",
    [
        "local-cookie",
        "local-password",
        "sql-value",
        "cookie",
        "bearer",
        "org-key",
        "relay",
        "query",
        "body",
        "new",
        "nested",
        "list",
        "link",
        "intake",
        "google",
        "person",
    ],
)
def test_no_secret_is_sent(sent, secret):
    assert f"SECRET-{secret}" not in json.dumps(sent)


def test_errors_keep_what_helps_to_fix_them(sent):
    errors = _bodies(sent, "event")
    raised = [e for e in errors if "exception" in e]
    assert len(raised) == 3
    text = json.dumps(raised)
    for kept in ("kept-local", "kept-header", "kept-body"):
        assert kept in text


def test_a_logged_error_is_an_event_and_nothing_else_from_the_log_is(sent):
    logged = [e for e in _bodies(sent, "event") if "exception" not in e]
    assert "kept-logged-error" in json.dumps(logged)
    assert not _bodies(sent, "log")


def test_requests_are_traced(sent):
    spans = json.dumps(_bodies(sent, "span"))
    assert "/api/public/invoice/" in spans
