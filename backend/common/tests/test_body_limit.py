"""A request body is refused by size before anything reads it."""

import asyncio
import io

import pytest

from common.body_limit import LimitBodyASGI, LimitBodyWSGI, body_limit

MB = 1024 * 1024


@pytest.mark.parametrize(
    "path, limit",
    [
        ("/api/auth/google/", MB),
        ("//api/auth/google/", MB),
        ("/api/portal/login/x/request/", MB),
        ("/api/public/forms/x/", MB),
        ("/api/cases/inbound/x/", 50 * MB),
        ("/api/documents/", 30 * MB),
        ("/admin/login/", 30 * MB),
    ],
)
def test_the_limit_by_path(path, limit):
    assert body_limit(path) == limit


def _wsgi(path, length):
    calls, answer = [], []

    def app(environ, start_response):
        calls.append(path)
        return [b"ok"]

    environ = {
        "PATH_INFO": path,
        "CONTENT_LENGTH": length,
        "wsgi.input": io.BytesIO(),
    }
    LimitBodyWSGI(app)(environ, lambda status, headers: answer.append(status))
    return bool(calls), answer


def test_wsgi_refuses_a_large_declared_body():
    assert _wsgi("/api/auth/google/", str(MB)) == (True, [])
    reached, answer = _wsgi("/api/auth/google/", str(MB + 1))
    assert not reached
    assert answer[0].startswith("413")
    assert _wsgi("/api/auth/google/", "")[0]
    assert _wsgi("/api/auth/google/", "junk")[0]


def _asgi(path, chunks, declared=None):
    """Returns (bytes the app was given, status sent)."""
    got, sent = [], []
    queue = [
        {"type": "http.request", "body": c, "more_body": i < len(chunks) - 1}
        for i, c in enumerate(chunks)
    ]

    async def app(scope, receive, send):
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            got.append(len(message["body"]))
            if not message["more_body"]:
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})

    async def receive():
        return queue.pop(0)

    async def send(message):
        if message["type"] == "http.response.start":
            sent.append(message["status"])

    headers = [(b"content-length", str(declared).encode())] if declared else []
    scope = {"type": "http", "path": path, "headers": headers}
    asyncio.run(LimitBodyASGI(app)(scope, receive, send))
    return sum(got), sent


def test_asgi_refuses_a_large_declared_body_unread():
    assert _asgi("/api/auth/google/", [b"x"], declared=MB + 1) == (0, [413])


def test_asgi_stops_a_body_that_never_said_its_length():
    got, sent = _asgi("/api/auth/google/", [b"x" * (MB // 2)] * 5)
    assert got <= MB
    assert sent == [413]


def test_asgi_passes_an_ordinary_body():
    assert _asgi("/api/auth/google/", [b"x" * 10, b"y"]) == (11, [200])


def test_both_entrypoints_are_wrapped():
    from crm.asgi import application as asgi
    from crm.wsgi import application as wsgi

    assert isinstance(asgi, LimitBodyASGI)
    assert isinstance(wsgi, LimitBodyWSGI)
