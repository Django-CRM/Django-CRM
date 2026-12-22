"""Header-based filters for autoresponders, mailing-list traffic, and bounces.

Drops the obvious self-replying noise so auto-replies don't spawn empty Cases
that immediately need closing. Provider verdicts (SES's scans and DMARC check,
Mailgun's X-Mailgun-Sflag) arrive on `ParsedEmail.spam_verdict` instead.
"""

from __future__ import annotations

import re

from .parser import ParsedEmail

# Set as a constant so the test suite can introspect the policy.
DROP_PRECEDENCE_VALUES = {"bulk", "list", "junk"}


def should_drop(parsed: ParsedEmail) -> tuple[bool, str]:
    """Return `(drop, reason)`. `reason` is one of:
    `bounce`, `auto_submitted`, `precedence_bulk`, `x_autoreply`, or "" when
    the message should be processed.
    """
    headers_lower = {k.lower(): v for k, v in parsed.raw_headers.items()}

    if parsed.is_bounce:
        return True, "bounce"

    auto_submitted = headers_lower.get("auto-submitted", "").strip().lower()
    if auto_submitted and auto_submitted != "no":
        return True, "auto_submitted"

    precedence = headers_lower.get("precedence", "").strip().lower()
    if precedence in DROP_PRECEDENCE_VALUES:
        return True, "precedence_bulk"

    x_autoreply = headers_lower.get("x-autoreply", "").strip().lower()
    if x_autoreply == "yes":
        return True, "x_autoreply"

    # `List-Unsubscribe` plus `List-Id` is the canonical mailing-list signature;
    # one alone (e.g. List-Unsubscribe in transactional mail) isn't enough.
    if "list-id" in headers_lower and "list-unsubscribe" in headers_lower:
        return True, "mailing_list"

    return False, ""


# Mailboxes nobody reads, where an automatic reply only bounces.
_UNREAD_SENDER_RE = re.compile(
    r"^(no[-_.]?reply|do[-_.]?not[-_.]?reply|mailer-daemon|postmaster)\b", re.I
)


def may_acknowledge(parsed: ParsedEmail) -> bool:
    """Whether an email that opened a ticket may get an automatic reply.

    Stricter than `should_drop`: mail a program sent can still be worth a
    ticket, but answering it risks a mail loop (RFC 3834).
    """
    headers = {k.lower(): v for k, v in parsed.raw_headers.items()}
    if "list-id" in headers or "list-unsubscribe" in headers:
        return False
    # Microsoft's header. Its other values stop receipts, not replies.
    suppressed = re.split(
        r"[\s,;]+", headers.get("x-auto-response-suppress", "").strip().lower()
    )
    if {"all", "autoreply"} & set(suppressed):
        return False
    local_part = parsed.from_address.partition("@")[0].replace("_", "-")
    return bool(local_part) and not _UNREAD_SENDER_RE.match(local_part)


def lead_drop_reason(parsed: ParsedEmail, own_addresses) -> str:
    """Why a lead address ignores this email (`bounce`, `own_address`, or a
    `spam_verdict`), or "". `own_addresses` are the org's inbound addresses,
    lowercased.

    Unlike `should_drop`, Auto-Submitted, Precedence, X-Autoreply and list mail
    are kept: portal notifications carry those headers, and a lead address
    never replies, so there is no mail loop to guard against.
    """
    if parsed.is_bounce:
        return "bounce"
    if parsed.from_address and parsed.from_address in own_addresses:
        return "own_address"
    return parsed.spam_verdict
