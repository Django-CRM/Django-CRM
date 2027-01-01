"""Refuse a request body by size before anything reads it.

Django bounds form fields and JSON, never a file part. Under ASGI it stores the
whole body before the first middleware runs, so this wraps the application.
"""

import re

_MB = 1024 * 1024

# An attachment is at most 25 MB (`common.utils.ATTACHMENT_MAX_BYTES`).
DEFAULT_LIMIT = 30 * _MB
_LIMITS = (
    # Open to callers without an account, and none of them takes a file.
    (("/api/auth/", "/api/portal/", "/api/public/"), _MB),
    # A mail provider posts an email with its attachments.
    (("/api/cases/inbound/",), 50 * _MB),
)
_BODY = b'{"detail": "The request is too large."}'


def body_limit(path):
    path = re.sub(r"/{2,}", "/", path)
    for prefixes, limit in _LIMITS:
        if path.startswith(prefixes):
            return limit
    return DEFAULT_LIMIT


def _length(declared):
    try:
        return int(declared or 0)
    except ValueError:
        return 0


class LimitBodyWSGI:
    """A WSGI server hands over no more than the length the request declared."""

    def __init__(self, app):
        self.app = app

    def __call__(self, environ, start_response):
        declared = _length(environ.get("CONTENT_LENGTH"))
        if declared > body_limit(environ.get("PATH_INFO", "")):
            start_response(
                "413 Content Too Large",
                [
                    ("Content-Type", "application/json"),
                    ("Content-Length", str(len(_BODY))),
                    ("Connection", "close"),
                ],
            )
            return [_BODY]
        return self.app(environ, start_response)


class LimitBodyASGI:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = body_limit(scope["path"])
        declared = dict(scope["headers"]).get(b"content-length")
        if _length(declared) > limit:
            return await self._refuse(send)

        seen = 0

        async def counted():
            """A body sent in chunks declares no length, so it is counted."""
            nonlocal seen
            if seen > limit:
                return {"type": "http.disconnect"}
            message = await receive()
            seen += len(message.get("body", b""))
            return {"type": "http.disconnect"} if seen > limit else message

        started = False

        async def noted(message):
            nonlocal started
            started = True
            await send(message)

        await self.app(scope, counted, noted)
        if seen > limit and not started:
            await self._refuse(send)

    @staticmethod
    async def _refuse(send):
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(_BODY)).encode()),
                    (b"connection", b"close"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": _BODY})
