"""Replace a fetch helper wherever the invoice API uses it."""

import sys
from contextlib import contextmanager
from unittest.mock import patch

from invoices import api_views, permissions

PREFIX = f"{api_views.__name__}."


@contextmanager
def replaced(name, replacement):
    """Every `api_views` module imports the helpers by name, so patch each one
    that has ``name``."""
    users = [
        module
        for path, module in sys.modules.items()
        if path.startswith(PREFIX) and hasattr(module, name)
    ]
    assert users, f"No invoice view uses {name}"
    patches = [patch.object(module, name, replacement) for module in users]
    for each in patches:
        each.start()
    try:
        yield
    finally:
        for each in patches:
            each.stop()


def spy_on_locks(name):
    """Wrap a fetch helper, recording whether each call asked for a locked
    read."""
    real = getattr(permissions, name)
    locked = []

    def spy(request, pk, queryset=None):
        locked.append(queryset is not None and queryset.query.select_for_update)
        return real(request, pk, queryset)

    return replaced(name, spy), locked
