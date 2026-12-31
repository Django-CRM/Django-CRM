"""A member's private address that logs their own email.

They copy it (Bcc) on an email to a customer, and the email is logged as an
`email` interaction on each lead and contact it was written to. Forwarding a
customer's email to the address logs that one as received.

Only mail from the member's own sign-in address is logged, and only on records
they can open: a matched address they cannot see is treated like one nobody
has. The stored `EmailMessage` row keeps no sender, subject or body, as a lead
address's does not.
"""

from __future__ import annotations

import hashlib
import logging

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from accounts.access import visible_accounts_qs
from cases.models import EmailMessage, InboundMailbox
from common.email_match import same_email, with_email
from common.modules import module_is_available
from contacts.access import visible_contacts_qs
from interactions.access import EMAIL_LOG_ORIGIN
from interactions.service import log_interaction
from leads.access import visible_leads_qs
from leads.workflow import IRREVERSIBLE_STATUSES
from opportunity.access import visible_deals_qs
from opportunity.models import stage_kind_q
from opportunity.workflow import CLOSED_KINDS

from .generated import with_new_address
from .leads import _member_emails, _own_addresses, _plain_text, read_email
from .limits import daily_limit_reached, may_record_drop
from .parser import ParsedEmail
from .spam import lead_drop_reason
from .text import strip_quoted_history

logger = logging.getLogger(__name__)

ROW_PREFIX = "log:"
# Longer than a shared address's: nobody else is ever told this one.
SUFFIX_LENGTH = 12
RECIPIENTS_MAX = 20
SUBJECT_MAX = 200
BODY_MAX = 10_000


def address_of(profile) -> InboundMailbox | None:
    return InboundMailbox.objects.filter(org=profile.org, owner=profile).first()


def replace_address(profile) -> InboundMailbox | None:
    """Give `profile` a new address; the old one stops working. None when no
    free one was found, which leaves the old one alone."""
    with transaction.atomic():
        type(profile).objects.select_for_update().filter(pk=profile.pk).first()

        def make(address):
            InboundMailbox.objects.filter(org=profile.org, owner=profile).delete()
            return InboundMailbox.objects.create(
                org=profile.org,
                owner=profile,
                creates=InboundMailbox.LOGS_EMAIL,
                address=address,
                is_generated=True,
            )

        return with_new_address(profile.org, make, SUFFIX_LENGTH)


def log_email(parsed: ParsedEmail, mailbox: InboundMailbox, reading=None) -> str:
    """Log one email; returns why it was not logged, or ""."""
    org, owner = mailbox.org, mailbox.owner
    reading = reading or read_email(parsed)
    digest = hashlib.sha256(reading.identity.encode()).hexdigest()
    key = f"{ROW_PREFIX}{mailbox.id}:{digest}"
    if EmailMessage.objects.filter(org=org, message_id=key).exists():
        return "already_received"
    if daily_limit_reached(mailbox):
        return "daily_limit"

    own = _own_addresses(org)
    reason = lead_drop_reason(parsed, own)
    matches = []
    if not reason:
        if not (owner.is_active and owner.user.is_active):
            reason = "inactive_owner"
        elif not same_email(parsed.from_address, owner.user.email):
            reason = "not_owner"
    # Forwarded to the address itself, the original is what gets logged. A
    # forward to somebody else that only copies it is the member's own email.
    written_to = _recipients(parsed)
    received = reading.forwarded and (
        not written_to or mailbox.address.lower() in parsed.to_addresses
    )
    if not reason:
        people = [reading.sender] if received else written_to
        matches = _matches(owner, people, own | _member_emails(org))
        reason = "" if matches else "no_match"
    if reason and not may_record_drop(mailbox):
        return reason

    now = timezone.now()
    with transaction.atomic():
        try:
            # Claimed first, so a repeat delivery at the same moment waits here.
            with transaction.atomic():
                EmailMessage.objects.create(
                    org=org,
                    mailbox=mailbox,
                    direction="inbound",
                    message_id=key,
                    from_address="",
                    received_at=now,
                    drop_reason=reason,
                )
        except IntegrityError:
            return "already_received"
        text = reading.text if received else strip_quoted_history(_plain_text(parsed))
        subject = reading.subject if received else (parsed.subject or "")
        for home, record, links in matches:
            log_interaction(
                org,
                home=home,
                record=record,
                kind="email",
                direction="inbound" if received else "outbound",
                # The Date header, unless it says the email is from the future.
                occurred_at=min(parsed.received_at, now),
                logged_by=owner,
                origin=EMAIL_LOG_ORIGIN,
                external_id=f"{mailbox.id}:{digest[:32]}:{record.pk}",
                subject=subject.strip()[:SUBJECT_MAX],
                body=text[:BODY_MAX],
                **links,
            )
    if reason:
        logger.info("Email not logged on mailbox=%s: %s", mailbox.id, reason)
    return reason


def _recipients(parsed):
    return [*parsed.to_addresses, *parsed.cc_addresses]


def _matches(owner, addresses, ignored):
    """`(home, record, links)` for each person written to, once each."""
    found = {}
    wanted = [a for a in dict.fromkeys(addresses) if a.lower() not in ignored]
    leads_on = module_is_available(owner.org, "leads")
    for address in wanted[:RECIPIENTS_MAX]:
        contacts = with_email(visible_contacts_qs(owner), address)
        leads = []
        if leads_on:
            open_leads = visible_leads_qs(owner).exclude(
                status__in=IRREVERSIBLE_STATUSES
            )
            leads = with_email(open_leads, address)
        lead = leads[0] if leads else None
        if contacts:
            contact = contacts[0]
            links = _contact_links(owner, contact)
            if lead is not None:
                links["lead"] = lead
            found.setdefault(contact.pk, ("contact", contact, links))
        elif lead is not None:
            found.setdefault(lead.pk, ("lead", lead, {}))
    return list(found.values())


def _contact_links(owner, contact):
    """The contact's account and open deal, each only when there is exactly
    one: with several, the email does not say which it is about."""
    links = {}
    mine = Q(contacts=contact) | Q(pk=contact.account_id)
    accounts = list(visible_accounts_qs(owner).filter(mine).distinct()[:2])
    if len(accounts) == 1:
        links["account"] = accounts[0]
    if module_is_available(owner.org, "deals"):
        deals = list(
            visible_deals_qs(owner)
            .filter(contacts=contact)
            .exclude(stage_kind_q(*CLOSED_KINDS))[:2]
        )
        if len(deals) == 1:
            links["opportunity"] = deals[0]
    return links
