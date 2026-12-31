"""Whether two email addresses are the same, and whether text is one at all."""

import re
import string

_LOWER = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_MAX_LENGTH = 254


def fold_email(address):
    """``address`` with A to Z in lower case and every other letter untouched."""
    return (address or "").translate(_LOWER)


def same_email(one, other):
    return bool(one) and fold_email(one) == fold_email(other)


def with_email(queryset, address, field="email"):
    """The rows of ``queryset`` whose ``field`` is ``address``, as a list.

    `iexact` alone is not enough to say who somebody is: PostgreSQL compares in
    upper case, where a few letters outside A to Z become plain ones, so an
    address at another domain can match.
    """
    return [
        row
        for row in queryset.filter(**{f"{field}__iexact": address})
        if same_email(getattr(row, field), address)
    ]


def looks_like_email(text):
    """A cheap shape check for a spreadsheet cell. The length comes first: the
    pattern's cost grows with the square of it."""
    return len(text) <= _MAX_LENGTH and _EMAIL_RE.fullmatch(text) is not None
