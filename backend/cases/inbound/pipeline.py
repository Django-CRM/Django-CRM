"""End-to-end inbound-email processing.

Given a parsed email and the mailbox it arrived on, decide:
  1. Should we drop it (spam/bounce/auto-reply)?
  2. Does it belong to an existing Case (threading match)?
  3. Otherwise: who's the contact, and we create a new Case.

Records one `EmailMessage` row per email, drops included, so admins have a
forensic trail; past an address's limits (`limits.py`) nothing is recorded.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from django.core.exceptions import SuspiciousFileOperation
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils.text import get_valid_filename

from automation.capture import CUSTOMER_REPLIED, note_event
from cases.models import Case, EmailMessage, InboundMailbox
from common.email_match import with_email
from common.models import Attachments
from common.utils import ATTACHMENT_MAX_BYTES, fit_attachment_file_name

from .contacts import resolve_contact
from .limits import daily_limit_reached, may_record_drop, sender_limit_reached
from .parser import ParsedEmail
from .spam import may_acknowledge, should_drop
from .threading import _SUBJECT_FALLBACK_RE as _SUBJECT_TAG_RE
from .threading import find_existing_case

logger = logging.getLogger(__name__)


@dataclass
class IngestResult:
    """Returned by `ingest`. Telemetry-shaped: tests assert on the fields."""

    email_message: Optional[EmailMessage]
    case: Optional[Case]
    created_case: bool
    dropped: bool
    drop_reason: str = ""


def _record_email_message(
    *,
    parsed: ParsedEmail,
    mailbox: InboundMailbox,
    case: Optional[Case],
    drop_reason: str = "",
) -> tuple[EmailMessage, bool]:
    """Create the audit row for this email, or return the one already there,
    with whether it was created.

    Never updates: a later email that reuses a Message-ID must not rewrite or
    detach the row an earlier one left on its ticket.
    """
    defaults = {
        "case": case,
        "mailbox": mailbox,
        "direction": "inbound",
        "in_reply_to": parsed.in_reply_to[:512],
        "references": " ".join(parsed.references)[:65535],
        "from_address": parsed.from_address,
        "to_addresses": ", ".join(parsed.to_addresses)[:65535],
        "cc_addresses": ", ".join(parsed.cc_addresses)[:65535],
        "subject": (parsed.subject or "")[:512],
        "body_text": parsed.body_text or "",
        "body_html": parsed.body_html or "",
        "received_at": parsed.received_at,
        "drop_reason": drop_reason,
    }
    return EmailMessage.objects.get_or_create(
        org=mailbox.org,
        message_id=parsed.message_id,
        defaults=defaults,
    )


class _AlreadyRecorded(Exception):
    """A concurrent delivery of the same email recorded it first. Raised inside
    the transaction so the case this delivery began is rolled back."""

    def __init__(self, row: EmailMessage):
        super().__init__(row.message_id)
        self.row = row


def _received_before(row: EmailMessage) -> IngestResult:
    return IngestResult(
        email_message=row,
        case=row.case,
        created_case=False,
        dropped=bool(row.drop_reason),
        drop_reason=row.drop_reason,
    )


def _store_attachments(parsed: ParsedEmail, case: Case) -> None:
    """Save the email's files on the case, under the same limits as an upload.

    A file over the size cap is skipped rather than failing the email: the
    ticket still opens, and refusing would only make the provider retry.
    """
    label_length = Attachments._meta.get_field("file_name").max_length
    for parsed_file in parsed.attachments:
        if len(parsed_file.payload) > ATTACHMENT_MAX_BYTES:
            logger.warning(
                "Skipped inbound attachment of %d bytes on case %s",
                len(parsed_file.payload),
                case.id,
            )
            continue
        label = fit_attachment_file_name(parsed_file.filename, label_length)
        # The sender chose this name. Storage refuses one that cleans down to
        # nothing, and that refusal must not fail the email.
        try:
            storage_name = get_valid_filename(label)
        except SuspiciousFileOperation:
            storage_name = "attachment"
        Attachments.objects.create(
            content_object=case,
            org=case.org,
            file_name=label,
            attachment=ContentFile(parsed_file.payload, name=storage_name),
        )


def _sender_is_on_case(parsed: ParsedEmail, case: Case) -> bool:
    """Whether the From address is already one of the case's contacts.

    A match on the `[Case #...]` subject tag alone is trusted only for these
    senders. Outbound replies carry the tag and the reply text, so anybody who
    sees one subject line could otherwise mail in, be added as a contact and
    receive every later reply on somebody else's ticket.
    """
    if not parsed.from_address:
        return False
    return bool(with_email(case.contacts.all(), parsed.from_address))


def _refused(mailbox: InboundMailbox, reason: str) -> IngestResult:
    logger.info(
        "Inbound email refused unrecorded on mailbox=%s: %s", mailbox.id, reason
    )
    return IngestResult(
        email_message=None,
        case=None,
        created_case=False,
        dropped=True,
        drop_reason=reason,
    )


def ingest(parsed: ParsedEmail, mailbox: InboundMailbox) -> IngestResult:
    """Run the inbound pipeline for one email; returns an `IngestResult`.

    Wraps DB writes in a transaction so a partial run leaves no half-written
    Case behind. Webhooks should ack with 200 even when this returns
    `dropped=True`: the provider already accepted the message and a 4xx
    would just trigger pointless retries.
    """
    if daily_limit_reached(mailbox):
        return _refused(mailbox, "daily_limit")
    if sender_limit_reached(mailbox, parsed.from_address):
        return _refused(mailbox, "sender_limit")

    reason = parsed.spam_verdict or should_drop(parsed)[1]
    if not parsed.message_id:
        # Treat a missing Message-ID as an auto_submitted-style drop. Without
        # one we can't thread or de-dupe, and legitimate human-sent mail always
        # has it. Fabricate a synthetic id for the audit row.
        parsed.message_id = (
            f"missing-msgid-{mailbox.id}-{parsed.received_at.isoformat()}"
        )
        reason = reason or "missing_message_id"
    if reason:
        if not may_record_drop(mailbox):
            return _refused(mailbox, reason)
        with transaction.atomic():
            row, _created = _record_email_message(
                parsed=parsed, mailbox=mailbox, case=None, drop_reason=reason
            )
        return IngestResult(
            email_message=row,
            case=None,
            created_case=False,
            dropped=True,
            drop_reason=reason,
        )

    try:
        return _accept(parsed, mailbox)
    except _AlreadyRecorded as already:
        return _received_before(already.row)


def _queue_acknowledgment(row: EmailMessage) -> None:
    from cases.signals import _enqueue_on_commit
    from cases.tasks import send_ticket_acknowledgment

    row_id, org_id = str(row.id), str(row.org_id)
    _enqueue_on_commit(
        lambda: send_ticket_acknowledgment.delay(row_id, org_id),
        "ticket acknowledgment",
        row_id,
    )


def _accept(parsed: ParsedEmail, mailbox: InboundMailbox) -> IngestResult:
    with transaction.atomic():
        # Idempotency: if we've already processed this message (provider retry),
        # bail early without creating a duplicate Case.
        prior = (
            EmailMessage.objects.filter(org=mailbox.org, message_id=parsed.message_id)
            .select_related("case")
            .first()
        )
        if prior is not None:
            return _received_before(prior)

        match = find_existing_case(parsed, mailbox.org)
        existing_case = None
        if match is not None and (
            match.by_header or _sender_is_on_case(parsed, match.case)
        ):
            existing_case = match.case

        if existing_case is not None:
            row, created = _record_email_message(
                parsed=parsed, mailbox=mailbox, case=existing_case
            )
            if not created:
                raise _AlreadyRecorded(row)
            _store_attachments(parsed, existing_case)
            # The sender is not added to the ticket. Being its contact opens it
            # in the customer portal and gets every later reply, and a copied
            # Message-ID proves neither. Staff add a colleague by hand.
            from cases.signals import (
                emit_email_received_activity,
                maybe_reopen_for_inbound_email,
            )

            maybe_reopen_for_inbound_email(existing_case, row)
            emit_email_received_activity(existing_case, row)
            note_event(
                existing_case.org_id, "ticket", existing_case.pk, CUSTOMER_REPLIED
            )
            return IngestResult(
                email_message=row,
                case=existing_case,
                created_case=False,
                dropped=False,
            )

        contact = resolve_contact(parsed, mailbox.org)
        # New case path. The subject minus any [Case #...] tag becomes the
        # name: a tag here names a case this email was not threaded onto.
        subject = " ".join(_SUBJECT_TAG_RE.sub(" ", parsed.subject or "").split())
        case = Case(
            name=(subject or "(no subject)")[:64],
            status="New",
            priority=mailbox.default_priority,
            case_type=mailbox.default_case_type,
            description=parsed.body_text or parsed.body_html or "",
            org=mailbox.org,
            external_thread_id=parsed.message_id,
        )
        # Attach inbound-only fields the routing engine reads (post_save signal
        # picks these up via getattr).
        case._routing_mailbox_id = mailbox.id
        from_domain = ""
        if parsed.from_address and "@" in parsed.from_address:
            from_domain = parsed.from_address.rsplit("@", 1)[-1].lower()
        case._routing_from_domain = from_domain
        case.save()
        # Only an active member of this org. The stored default outlives the
        # member, and an inactive one cannot sign in to answer the ticket, so
        # it is treated as no default: the ticket is left to routing alone.
        assignee = mailbox.default_assignee
        if (
            assignee is not None
            and assignee.is_active
            and assignee.org_id == mailbox.org_id
        ):
            case.assigned_to.add(assignee)
        if contact is not None:
            case.contacts.add(contact)

        row, created = _record_email_message(parsed=parsed, mailbox=mailbox, case=case)
        if not created:
            raise _AlreadyRecorded(row)
        _store_attachments(parsed, case)

        from cases.signals import emit_email_received_activity

        emit_email_received_activity(case, row)
        if mailbox.send_acknowledgment and may_acknowledge(parsed):
            _queue_acknowledgment(row)

        return IngestResult(
            email_message=row,
            case=case,
            created_case=True,
            dropped=False,
        )


__all__ = ["IngestResult", "ingest"]
