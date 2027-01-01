"""Limits hold however many requests arrive at the same moment."""

import ast
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.core.cache import cache

from common.throttles import SimpleRateThrottle

HOUR = 3600


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


class TenAnHour(SimpleRateThrottle):
    rate = "10/hour"
    now = 1000 * HOUR

    def timer(self):
        return type(self).now

    def get_cache_key(self, request, view):
        return f"test-throttle-{view.name}"


def _ask(at, name="a"):
    TenAnHour.now = at
    throttle = TenAnHour()
    return throttle.allow_request(None, SimpleNamespace(name=name)), throttle


def test_requests_sent_together_share_one_limit(monkeypatch):
    together = threading.Barrier(30)
    read = cache.get

    def slow_get(*args, **kwargs):
        value = read(*args, **kwargs)
        together.wait(timeout=10)  # Everybody has read before anybody writes.
        return value

    monkeypatch.setattr(cache, "get", slow_get)
    TenAnHour.now = 1000 * HOUR
    allowed = []
    threads = [
        threading.Thread(
            target=lambda: allowed.append(
                TenAnHour().allow_request(None, SimpleNamespace(name="a"))
            )
        )
        for _ in range(30)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(allowed) == 30
    assert sum(allowed) <= 10
    assert sum(allowed) > 0


def test_the_limit_moves_with_the_clock():
    start = 1000 * HOUR
    assert all(_ask(start + HOUR - 60)[0] for _ in range(10))
    refused, throttle = _ask(start + HOUR - 60)
    assert refused is False
    # A new hour does not hand out a second full allowance at once, and the
    # announced wait says so.
    assert throttle.wait() == 60 + HOUR / 10
    early, throttle = _ask(start + HOUR + 60)
    assert early is False
    assert throttle.wait() == HOUR / 10 - 60
    # Half of it is back halfway through, and all of it an hour later.
    assert [_ask(start + HOUR * 1.5)[0] for _ in range(6)] == [True] * 5 + [False]
    assert all(_ask(start + HOUR * 4)[0] for _ in range(10))


def test_a_refused_request_uses_up_nothing_and_buckets_are_separate():
    start = 1000 * HOUR
    for _ in range(50):
        _ask(start)
    assert _ask(start, name="b")[0] is True
    assert all(_ask(start + HOUR * 2)[0] for _ in range(10))


def test_every_limit_counts_this_way():
    own = Path(settings.BASE_DIR) / "common" / "throttles.py"
    for source in Path(settings.BASE_DIR).rglob("*.py"):
        if source == own or {"tests", ".venv"} & set(source.parts):
            continue
        for node in ast.walk(ast.parse(source.read_text())):
            if isinstance(node, ast.ImportFrom):
                assert node.module != "rest_framework.throttling", source
