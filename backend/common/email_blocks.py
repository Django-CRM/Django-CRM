"""The addresses no email goes to, checked on every send.

A bounce or a spam report stops everything to an address, from every org,
because all of them send from one address and one sender reputation. An
unsubscribe stops one org's optional email (`make_optional`): reminders, surveys
and mail a member writes. Invoices, ticket replies and sign-in codes still go.

`common.app_members.install_mail_guard` runs the check inside
`EmailMessage.send`, so a new email cannot forget it.
"""

import hashlib
import logging
from email.utils import parseaddr
from html import escape

from django.core import signing
from django.db.models import Q
from django.urls import reverse

from common.links import api_url
from common.models import EmailBlock, Org

logger = logging.getLogger(__name__)

SALT = "common.email_blocks.unsubscribe"
LASTING = (EmailBlock.BOUNCED, EmailBlock.COMPLAINED)


def _bare(address):
    return parseaddr(str(address or ""))[1].strip().lower()


def digest_of(address):
    return hashlib.sha256(_bare(address).encode()).hexdigest()


def block(address, reason, org=None):
    """List ``address``. An unsubscribe is for one org and a bounce for all."""
    if not _bare(address):
        return
    EmailBlock.objects.get_or_create(
        digest=digest_of(address),
        reason=reason,
        org=org,
        defaults={"email": _bare(address)},
    )


def _applying(digests, org_id):
    applies = Q(reason__in=LASTING)
    if org_id is not None:
        applies |= Q(reason=EmailBlock.UNSUBSCRIBED, org_id=org_id)
    return EmailBlock.objects.filter(applies, digest__in=digests)


def blocked_reason(address, org=None):
    """Why ``address`` gets no email, or None. Pass ``org`` for optional email."""
    rows = _applying([digest_of(address)], org and org.pk)
    return rows.order_by("reason").values_list("reason", flat=True).first()


def contact_block(address, org):
    """What an org may know of an address: a bounce and a spam report answer the
    same, because either can come from another org's email."""
    reason = blocked_reason(address, org) if address else None
    return "undeliverable" if reason in LASTING else reason


def undeliverable(address):
    """What to tell somebody about to write to ``address``, or None."""
    if blocked_reason(address) is None:
        return None
    return (
        f"Email to {address} does not arrive: an earlier one was returned or "
        "refused. Check the address with them."
    )


def drop_blocked_recipients(message):
    """Take every blocked address off ``message``'s to, cc and bcc."""
    fields = {f: list(getattr(message, f, None) or ()) for f in ("to", "cc", "bcc")}
    digests = {digest_of(a) for addresses in fields.values() for a in addresses}
    if not digests:
        return
    org_id = getattr(message, "optional_for_org_id", None)
    blocked = set(_applying(digests, org_id).values_list("digest", flat=True))
    if not blocked:
        return
    for field, addresses in fields.items():
        setattr(message, field, [a for a in addresses if digest_of(a) not in blocked])
    logger.info("Left %s blocked address(es) off an email", len(blocked))


# The unsubscribe link


def unsubscribe_url(org, address):
    """It holds a digest, not the address: servers log the URLs they are asked
    for. It never expires, because a link in an old email has to keep working."""
    token = signing.Signer(salt=SALT).sign(f"{org.pk}:{digest_of(address)}")
    return api_url(reverse("email_unsubscribe", args=[token]))


def read_unsubscribe_token(token):
    """``(org, digest)``, or None."""
    try:
        org_id, digest = signing.Signer(salt=SALT).unsign(token).split(":")
    except (signing.BadSignature, ValueError):
        return None
    org = Org.objects.filter(pk=org_id).first()
    return org and (org, digest)


def make_optional(message, org):
    """Mark an HTML ``message`` to one person as one they can turn off: it is
    not sent to somebody who did, and it says how."""
    (address,) = message.to
    url = unsubscribe_url(org, address)
    message.optional_for_org_id = org.pk
    message.extra_headers["List-Unsubscribe"] = f"<{url}>"
    message.extra_headers["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    footer = (
        '<p style="margin:24px 0;text-align:center;font-size:12px;color:#757575;">'
        f"Sent for {escape(org.name or 'an organization')}. "
        f'<a href="{escape(url)}" style="color:#757575;">Unsubscribe</a></p>'
    )
    head, end, tail = message.body.rpartition("</body>")
    message.body = f"{head}{footer}{end}{tail}" if end else message.body + footer
