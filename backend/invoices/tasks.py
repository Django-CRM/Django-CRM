"""
Celery tasks for Invoice module.

Tasks include:
- Email notifications
- Recurring invoice generation
- Overdue invoice checking
- Payment reminders
- Estimate expiry checking
"""

import logging
import math
from datetime import date, timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.db.models import F
from django.template.loader import render_to_string
from django.utils import timezone

from common.alerts import one_line
from common.email_blocks import blocked_reason, make_optional
from common.links import frontend_url
from common.models import Org, Profile
from common.modules import module_is_available, module_on_since
from common.org_time import activate_org_timezone, org_timezone
from common.tasks import clear_rls_context, set_rls_context

logger = logging.getLogger(__name__)

LATEST_REMINDER = timedelta(days=7)


def overdue_candidates(org, today):
    """The invoices ``check_overdue_invoices`` marks Overdue on ``today``."""
    from invoices.models import Invoice

    return Invoice.objects.filter(
        org=org, due_date__lt=today, status__in=["Sent", "Viewed", "Partially_Paid"]
    )


def expiry_candidates(org, today):
    """The estimates ``check_expired_estimates`` marks Expired on ``today``."""
    from invoices.models import Estimate

    return Estimate.objects.filter(
        org=org, expiry_date__lt=today, status__in=["Sent", "Viewed"]
    )


@shared_task
def send_email(invoice_id, recipients, org_id, domain="localhost", protocol="http"):
    """
    Send notification email when invoice is assigned to users.

    Args:
        invoice_id: UUID of the invoice
        recipients: List of user profile IDs
        org_id: UUID of the organization
        domain: Ignored. Kept so a task already queued with this kwarg still
            unpacks after deploy. Links now come from `common.links.frontend_url`,
            because these paths live on the web app and this argument was
            passed `settings.DOMAIN_NAME`, which names the API and carries its
            own scheme. See that module for the four ways it was wrong.
        protocol: Ignored, for the same reason.
    """
    from invoices.models import Invoice

    set_rls_context(org_id)
    invoice = Invoice.objects.select_related("org").filter(id=invoice_id).first()
    if not invoice:
        logger.warning("Invoice %s not found", invoice_id)
        return

    for user_id in recipients:
        profile = Profile.objects.filter(id=user_id, is_active=True).first()
        if profile and profile.user and profile.user.email:
            subject = f"Invoice #{invoice.invoice_number} has been assigned to you"
            context = {
                "invoice": invoice,
                "invoice_title": invoice.invoice_title,
                "invoice_number": invoice.invoice_number,
                "url": frontend_url(f"/invoices/{invoice.id}"),
                "user": profile.user,
                "assigned_by": invoice.created_by.user if invoice.created_by else None,
            }
            html_content = render_to_string(
                "invoices/emails/assigned_to_email.html", context=context
            )
            msg = EmailMessage(
                subject=subject,
                body=html_content,
                to=[profile.user.email],
            )
            msg.content_subtype = "html"
            try:
                msg.send()
                logger.info(
                    "Sent assignment email for invoice %s to %s",
                    invoice_id,
                    profile.user.email,
                )
            except Exception as e:
                logger.error("Failed to send email: %s", e)


@shared_task
def send_invoice_to_client(
    invoice_id, org_id, domain="localhost", protocol="http", include_pdf=True
):
    """
    Send invoice to client via email with optional PDF attachment.

    Args:
        invoice_id: UUID of the invoice
        org_id: UUID of the organization
        domain: Ignored. Kept so a task already queued with this kwarg still
            unpacks after deploy. Links now come from `common.links.frontend_url`,
            because these paths live on the web app and this argument was
            passed `settings.DOMAIN_NAME`, which names the API and carries its
            own scheme. See that module for the four ways it was wrong.
        protocol: Ignored, for the same reason.
        include_pdf: Whether to attach PDF
    """
    from invoices.models import Invoice
    from invoices.pdf import generate_invoice_filename, generate_invoice_pdf

    set_rls_context(org_id)
    invoice = Invoice.objects.filter(id=invoice_id).first()
    if not invoice:
        logger.warning("Invoice %s not found", invoice_id)
        return

    # Queued while Invoices was on; once it is off, the link in the email no
    # longer opens, so nothing is sent.
    if not module_is_available(invoice.org, "invoices"):
        logger.info(
            "Invoices is off for org %s; invoice %s not sent", org_id, invoice_id
        )
        return

    recipient = invoice.recipient_email
    if not recipient:
        logger.warning("Invoice %s has no client email", invoice_id)
        return

    subject = f"Invoice #{invoice.invoice_number} from {invoice.org.name}"

    # Build public URL if enabled
    public_url = None
    if invoice.public_link_enabled and invoice.public_token:
        public_url = frontend_url(f"/portal/invoice/{invoice.public_token}")

    context = {
        "invoice": invoice,
        "public_url": public_url,
        "org": invoice.org,
    }
    html_content = render_to_string(
        "invoices/emails/invoice_to_client.html", context=context
    )

    msg = EmailMessage(
        subject=subject,
        body=html_content,
        to=[recipient],
    )
    msg.content_subtype = "html"

    # Attach PDF if requested
    if include_pdf:
        try:
            # The PDF's copyright year is the org's, not the UTC one.
            with org_timezone(invoice.org):
                pdf_content = generate_invoice_pdf(invoice)
            filename = generate_invoice_filename(invoice)
            msg.attach(filename, pdf_content, "application/pdf")
        except Exception as e:
            logger.error("Failed to generate PDF for invoice %s: %s", invoice_id, e)

    try:
        if msg.send() == 0:
            logger.warning("Invoice %s not sent: its address is blocked", invoice_id)
            return
        # Re-read under a row lock and write only what sending changes: the
        # copy above is as old as the PDF and the SMTP round trip, and saving
        # it whole would write back over any edit or payment made meanwhile.
        with transaction.atomic():
            invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
            invoice.is_email_sent = True
            invoice.sent_at = timezone.now()
            if invoice.status == "Draft":
                invoice.status = "Sent"
            invoice.save(
                update_fields=["is_email_sent", "sent_at", "status", "updated_at"]
            )
        logger.info("Sent invoice %s to %s", invoice_id, recipient)
    except Exception as e:
        logger.error("Failed to send invoice email: %s", e)


@shared_task
def create_invoice_history(invoice_id, updated_by_user_id, changed_fields, org_id):
    """
    Create a history record for invoice changes.

    Args:
        invoice_id: UUID of the invoice
        updated_by_user_id: UUID of the profile who made changes
        changed_fields: List of field names that changed
        org_id: UUID of the organization
    """
    from invoices.models import Invoice, InvoiceHistory

    set_rls_context(org_id)
    invoice = Invoice.objects.filter(id=invoice_id).first()
    if not invoice:
        logger.warning("Invoice %s not found", invoice_id)
        return

    # Every member, app members included: the history credits whoever changed it.
    updated_by = Profile.all_objects.filter(id=updated_by_user_id).first()

    # Format changed fields message
    if changed_fields:
        changed_data = [
            (" ".join(field.split("_")).title()) for field in changed_fields
        ]
        if len(changed_data) > 1:
            changed_data = (
                ", ".join(changed_data[:-1])
                + " and "
                + changed_data[-1]
                + " have changed."
            )
        elif len(changed_data) == 1:
            changed_data = changed_data[0] + " has changed."
        else:
            changed_data = None
    else:
        changed_data = None

    # First history entry
    if invoice.invoice_history.count() == 0:
        changed_data = "Invoice created."

    InvoiceHistory.objects.create(
        invoice=invoice,
        invoice_title=invoice.invoice_title,
        invoice_number=invoice.invoice_number,
        total_amount=invoice.total_amount,
        currency=invoice.currency,
        updated_by=updated_by,
        created_by=invoice.created_by,
        amount_due=invoice.amount_due,
        client_name=invoice.client_name,
        client_email=invoice.client_email,
        status=invoice.status,
        details=changed_data,
        due_date=invoice.due_date,
        org=invoice.org,
    )
    logger.info("Created history entry for invoice %s", invoice_id)


@shared_task
def generate_recurring_invoices():
    """
    Generate invoices from active recurring invoice templates, and return how
    many. Should be scheduled to run daily.
    """
    from invoices.models import RecurringInvoice

    created = 0

    logger.info("Starting recurring invoice generation")

    try:
        for org in Org.objects.filter(is_active=True):
            # Switching Invoices back on moves every schedule past that day
            # (`invoices.schedules.start_fresh`), so nothing here looks back.
            if not module_is_available(org, "invoices"):
                continue
            # Set before any org-scoped query: `recurring_invoice` is
            # org-scoped and a worker runs no middleware, so under an RLS-bound
            # role a lookup made with no context matches nothing.
            set_rls_context(org.id)
            # Due "today" on the org's calendar, not the server's: generating a
            # month's invoice a day early because the server is in a different
            # timezone from the customer is a billing error, not a rounding one.
            activate_org_timezone(org)
            today = timezone.localdate()
            due = RecurringInvoice.objects.filter(
                org=org,
                is_active=True,
                next_generation_date__lte=today,
            )

            for pk in due.values_list("pk", flat=True):
                try:
                    created += _generate_one(due, pk, today)
                except Exception as e:
                    logger.error(
                        "Failed to generate invoice from recurring %s: %s", pk, e
                    )
    finally:
        # Worker threads are reused between tasks; leaving the last org's
        # timezone or RLS context active would hand it to whatever runs next.
        timezone.deactivate()
        clear_rls_context()

    logger.info("Finished recurring invoice generation")
    return created


def _generate_one(due, pk, today):
    """Raise one invoice from schedule `pk`, if it is still due when claimed,
    and say whether it did.

    The schedule is claimed under a row lock and advanced in the transaction
    that creates its invoice. Two runs that overlap (a beat fired twice, a
    retry, a manual run) both list the schedule as due, but the second either
    skips the row while the first holds it or re-reads it already advanced, so
    the period is billed once. A failure rolls back the invoice with the claim.
    """
    from invoices.models import Invoice, InvoiceLineItem

    with transaction.atomic():
        recurring = due.select_for_update(skip_locked=True).filter(pk=pk).first()
        if recurring is None:
            return False

        if recurring.end_date and recurring.end_date < recurring.next_generation_date:
            recurring.is_active = False
            recurring.save()
            logger.info(
                "Deactivated recurring invoice %s: end date reached", recurring.id
            )
            return False

        lines = list(recurring.line_items.all())
        # The serializers refuse auto-send on a schedule with no lines, but a
        # row saved before that rule could still have both. Mailing the client
        # a blank 0.00 invoice is worse than a draft nobody sent, so it is
        # raised as a draft. So is one with nobody to send it to.
        auto_send = recurring.auto_send and bool(lines and recurring.recipient_email)
        if recurring.auto_send and not auto_send:
            logger.warning(
                "Recurring invoice %s has auto-send on but no lines or no client email; "
                "raising a draft instead of sending it",
                recurring.id,
            )

        invoice = Invoice.objects.create(
            invoice_title=recurring.title,
            status="Sent" if auto_send else "Draft",
            account=recurring.account,
            contact=recurring.contact,
            client_name=recurring.client_name,
            client_email=recurring.client_email,
            discount_type=recurring.discount_type,
            discount_value=recurring.discount_value,
            tax_rate=recurring.tax_rate,
            currency=recurring.currency,
            issue_date=today,
            payment_terms=recurring.payment_terms,
            notes=recurring.notes,
            terms=recurring.terms,
            created_by=recurring.created_by,
            org=recurring.org,
        )
        invoice.assigned_to.set(recurring.assigned_to.all())
        invoice.teams.set(recurring.teams.all())

        for item in lines:
            InvoiceLineItem.objects.create(
                invoice=invoice,
                product=item.product,
                name=item.name,
                description=item.description,
                quantity=item.quantity,
                unit_price=item.unit_price,
                discount_type=item.discount_type,
                discount_value=item.discount_value,
                tax_rate=item.tax_rate,
                order=item.order,
                org=recurring.org,
            )

        invoice.recalculate_totals()
        invoice.save()

        recurring.next_generation_date = recurring.calculate_next_date()
        recurring.invoices_generated += 1
        recurring.save()

        logger.info("Created invoice %s from recurring %s", invoice.id, recurring.id)

        # After the commit: a worker picking the send up sooner would not find
        # the invoice, and a rollback must not leave an email behind.
        if auto_send:
            transaction.on_commit(
                lambda: send_invoice_to_client.delay(
                    str(invoice.id),
                    str(recurring.org_id),
                    domain=getattr(settings, "DOMAIN_NAME", "localhost"),
                    protocol="https"
                    if getattr(settings, "USE_HTTPS", False)
                    else "http",
                )
            )
        return True


def _in_each_org(orgs, work):
    """The sum of ``work(org)`` over the ``orgs`` that have Invoices, each with
    its RLS context and its own day. One that fails is logged and the rest go
    on: one org's data must not stop every other org's job."""
    count = 0
    try:
        for org in orgs:
            if not module_is_available(org, "invoices"):
                continue
            # Set before any org-scoped query: `invoice` is org-scoped and a
            # worker runs no middleware, so under an RLS-bound role a lookup
            # made with no context matches nothing.
            set_rls_context(org.id)
            # A daily sweep across every org cannot use one "today": each org's
            # day starts at a different instant.
            activate_org_timezone(org)
            try:
                count += work(org)
            except Exception:
                logger.exception("%s failed for org %s", work.__name__, org.id)
    finally:
        # Worker threads are reused between tasks; leaving the last org's
        # timezone or RLS context active would hand it to whatever runs next.
        timezone.deactivate()
        clear_rls_context()
    return count


@shared_task
def check_overdue_invoices():
    """
    Mark invoices as overdue if past due date.
    Should be scheduled to run daily.
    """
    count = _in_each_org(Org.objects.all(), _mark_overdue)
    logger.info("Marked %d invoices as overdue", count)
    return count


def _mark_overdue(org):
    count = 0
    overdue_invoices = overdue_candidates(org, timezone.localdate())
    for pk in overdue_invoices.values_list("pk", flat=True):
        # Re-checked under a row lock: an invoice paid, cancelled or
        # given a later due date since the list was read is skipped,
        # not marked Overdue over it. A save, not update(), so the
        # invoice.updated webhook still fires.
        with transaction.atomic():
            invoice = overdue_invoices.select_for_update().filter(pk=pk).first()
            if invoice is None:
                continue
            invoice.status = "Overdue"
            invoice.save(update_fields=["status", "updated_at"])
        count += 1
        logger.info("Marked invoice %s as overdue", pk)
    return count


@shared_task
def send_payment_reminder(invoice_id, org_id, domain="localhost", protocol="http"):
    """
    Send a payment reminder for an invoice.

    Args:
        invoice_id: UUID of the invoice
        org_id: UUID of the organization
        domain: Ignored. Kept so a task already queued with this kwarg still
            unpacks after deploy. Links now come from `common.links.frontend_url`,
            because these paths live on the web app and this argument was
            passed `settings.DOMAIN_NAME`, which names the API and carries its
            own scheme. See that module for the four ways it was wrong.
        protocol: Ignored, for the same reason.
    """
    from invoices.models import Invoice

    set_rls_context(org_id)
    invoice = Invoice.objects.filter(id=invoice_id).first()
    if not invoice:
        logger.warning("Invoice %s not found", invoice_id)
        return

    if not module_is_available(invoice.org, "invoices"):
        logger.info(
            "Invoices is off for org %s; no reminder for %s", org_id, invoice_id
        )
        return

    recipient = invoice.recipient_email
    if not recipient:
        logger.warning("Invoice %s has no client email", invoice_id)
        return

    if blocked_reason(recipient, invoice.org):
        logger.info("No reminder for %s: its address is blocked", invoice_id)
        return

    # Marked as sent before it is, so that two runs of the daily job on one day
    # cannot both send it.
    with transaction.atomic():
        invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
        before = invoice.last_reminder_sent
        just_sent = before and before > timezone.now() - timedelta(hours=12)
        if invoice.status in ["Paid", "Cancelled"] or just_sent:
            logger.info("No reminder for %s: paid, cancelled or just sent", invoice_id)
            return
        invoice.last_reminder_sent = timezone.now()
        invoice.reminder_count += 1
        invoice.save(
            update_fields=["last_reminder_sent", "reminder_count", "updated_at"]
        )

    subject = f"Payment Reminder: Invoice #{invoice.invoice_number}"

    public_url = None
    if invoice.public_link_enabled and invoice.public_token:
        public_url = frontend_url(f"/portal/invoice/{invoice.public_token}")

    # Days overdue on the org's calendar: the task runs no middleware, so the
    # worker's day is UTC's.
    days_overdue = 0
    if invoice.due_date:
        with org_timezone(invoice.org):
            days_overdue = (timezone.localdate() - invoice.due_date).days
    context = {
        "invoice": invoice,
        "public_url": public_url,
        "org": invoice.org,
        "days_overdue": days_overdue,
    }
    html_content = render_to_string(
        "invoices/emails/payment_reminder.html", context=context
    )

    msg = EmailMessage(
        subject=subject,
        body=html_content,
        to=[recipient],
    )
    msg.content_subtype = "html"
    make_optional(msg, invoice.org)

    try:
        msg.send()
        logger.info("Sent payment reminder for invoice %s", invoice_id)
    except Exception as e:
        logger.error("Failed to send payment reminder: %s", e)
        # Not sent, so tomorrow's run tries again.
        Invoice.objects.filter(
            pk=invoice.pk, last_reminder_sent=invoice.last_reminder_sent
        ).update(last_reminder_sent=before, reminder_count=F("reminder_count") - 1)


@shared_task
def process_payment_reminders():
    """
    Process all invoices that need payment reminders.
    Should be scheduled to run daily. Returns how many were queued.

    "Once" is one reminder on each side of the due date. Zero days on a side
    is none on that side.
    """
    count = _in_each_org(Org.objects.filter(is_active=True), _queue_reminders)
    logger.info("Queued %d payment reminders", count)
    return count


def _queue_reminders(org):
    from invoices.models import MAX_REMINDER_DAYS, Invoice

    count = 0
    today = timezone.localdate()
    since = module_on_since(org, "invoices")
    back_on = timezone.localdate(since) if since else None

    # Get invoices with reminders enabled
    invoices = Invoice.objects.filter(
        org=org,
        reminder_enabled=True,
        status__in=["Sent", "Viewed", "Partially_Paid", "Overdue"],
    ).select_related("contact")

    for invoice in invoices:
        if not invoice.recipient_email:
            continue
        # A number saved before there was a limit can be past any date.
        before = min(invoice.reminder_days_before, MAX_REMINDER_DAYS)
        after = min(invoice.reminder_days_after, MAX_REMINDER_DAYS)
        # Check if we should send a reminder
        should_send = False
        days_until_due = (invoice.due_date - today).days if invoice.due_date else None

        # Determine reminder interval based on frequency setting
        reminder_interval_days = 7  # default
        if invoice.reminder_frequency == "ONCE":
            reminder_interval_days = 9999  # effectively only once
        elif invoice.reminder_frequency == "WEEKLY":
            reminder_interval_days = 7
        last_sent = (
            timezone.localdate(invoice.last_reminder_sent)
            if invoice.last_reminder_sent
            else None
        )

        # Before due date reminder
        if days_until_due is not None and days_until_due > 0:
            if before and days_until_due <= before:
                first_day = invoice.due_date - timedelta(days=before)
                should_send = today >= _reminder_day(
                    first_day, last_sent, reminder_interval_days, back_on
                )

        # After due date reminder
        elif days_until_due is not None and days_until_due < 0:
            days_overdue = abs(days_until_due)
            if (
                invoice.reminder_frequency == "ONCE"
                and last_sent
                and last_sent <= invoice.due_date
            ):
                last_sent = None  # that was the one before it was due
            if after and days_overdue >= after:
                first_day = invoice.due_date + timedelta(days=after)
                # One that should have gone over a week ago is let go, so the
                # job's first day does not write to every old customer.
                since = max(back_on or date.min, today - LATEST_REMINDER)
                should_send = today >= _reminder_day(
                    first_day, last_sent, reminder_interval_days, since
                )

        if should_send:
            count += 1
            send_payment_reminder.delay(
                str(invoice.id),
                str(org.id),
                domain=getattr(settings, "DOMAIN_NAME", "localhost"),
                protocol="https" if getattr(settings, "USE_HTTPS", False) else "http",
            )
    return count


def _reminder_day(
    first_day: date, last_sent: date | None, interval: int, since: date | None
) -> date:
    """The day the next reminder is due: ``interval`` days after the last one
    sent, else ``first_day``. A day before ``since`` (the day Invoices came back
    on) moves forward by whole intervals, so a reminder that fell due while it
    was off is skipped and the cadence keeps its days."""
    day = last_sent + timedelta(days=interval) if last_sent else first_day
    if since is not None and day < since:
        day += timedelta(days=math.ceil((since - day).days / interval) * interval)
    return day


@shared_task
def check_expired_estimates():
    """
    Mark estimates as expired if past valid_until date.
    Should be scheduled to run daily.
    """
    count = _in_each_org(Org.objects.all(), _mark_expired)
    logger.info("Marked %d estimates as expired", count)
    return count


def _mark_expired(org):
    count = 0
    expired_estimates = expiry_candidates(org, timezone.localdate())
    for pk in expired_estimates.values_list("pk", flat=True):
        # Re-checked under a row lock, as in check_overdue_invoices: an
        # estimate accepted, declined or given a later expiry date
        # since the list was read is skipped, not marked Expired.
        with transaction.atomic():
            estimate = expired_estimates.select_for_update().filter(pk=pk).first()
            if estimate is None:
                continue
            estimate.status = "Expired"
            estimate.save(update_fields=["status", "updated_at"])
        count += 1
        logger.info("Marked estimate %s as expired", pk)
    return count


@shared_task
def send_estimate_to_client(
    estimate_id, org_id, domain="localhost", protocol="http", include_pdf=True
):
    """
    Send estimate to client via email with optional PDF attachment.

    Args:
        estimate_id: UUID of the estimate
        org_id: UUID of the organization
        domain: Ignored. Kept so a task already queued with this kwarg still
            unpacks after deploy. Links now come from `common.links.frontend_url`,
            because these paths live on the web app and this argument was
            passed `settings.DOMAIN_NAME`, which names the API and carries its
            own scheme. See that module for the four ways it was wrong.
        protocol: Ignored, for the same reason.
        include_pdf: Whether to attach PDF
    """
    from invoices.models import Estimate
    from invoices.pdf import generate_estimate_filename, generate_estimate_pdf

    set_rls_context(org_id)
    estimate = Estimate.objects.filter(id=estimate_id).first()
    if not estimate:
        logger.warning("Estimate %s not found", estimate_id)
        return

    if not module_is_available(estimate.org, "invoices"):
        logger.info(
            "Invoices is off for org %s; estimate %s not sent", org_id, estimate_id
        )
        return

    recipient = estimate.recipient_email
    if not recipient:
        logger.warning("Estimate %s has no client email", estimate_id)
        return

    subject = f"Estimate #{estimate.estimate_number} from {estimate.org.name}"

    public_url = None
    if estimate.public_link_enabled and estimate.public_token:
        public_url = frontend_url(f"/portal/estimate/{estimate.public_token}")

    context = {
        "estimate": estimate,
        "public_url": public_url,
        "org": estimate.org,
    }
    html_content = render_to_string(
        "invoices/emails/estimate_to_client.html", context=context
    )

    msg = EmailMessage(
        subject=subject,
        body=html_content,
        to=[recipient],
    )
    msg.content_subtype = "html"

    if include_pdf:
        try:
            # "(Expired)" on the PDF is judged on the org's day.
            with org_timezone(estimate.org):
                pdf_content = generate_estimate_pdf(estimate)
            filename = generate_estimate_filename(estimate)
            msg.attach(filename, pdf_content, "application/pdf")
        except Exception as e:
            logger.error("Failed to generate PDF for estimate %s: %s", estimate_id, e)

    try:
        if msg.send() == 0:
            logger.warning("Estimate %s not sent: its address is blocked", estimate_id)
            return
        # Locked re-read, narrow write: see send_invoice_to_client.
        with transaction.atomic():
            estimate = Estimate.objects.select_for_update().get(pk=estimate.pk)
            estimate.sent_at = timezone.now()
            if estimate.status == "Draft":
                estimate.status = "Sent"
            estimate.save(update_fields=["sent_at", "status", "updated_at"])
        logger.info("Sent estimate %s to %s", estimate_id, recipient)
    except Exception as e:
        logger.error("Failed to send estimate email: %s", e)


@shared_task
def send_signing_code(estimate_id, org_id, email, code):
    """Email the code that confirms a client's address. It is passed in because
    the estimate only holds its hash."""
    from invoices.models import Estimate

    set_rls_context(org_id)
    estimate = Estimate.objects.filter(id=estimate_id).select_related("org").first()
    if not estimate:
        return
    org_name = one_line(estimate.org.name or "")
    msg = EmailMessage(
        subject=f"Your code to accept an estimate from {org_name}",
        body=render_to_string(
            "invoices/emails/signing_code.html",
            {"estimate": estimate, "org_name": org_name, "code": code},
        ),
        to=[email],
    )
    msg.content_subtype = "html"
    msg.send()


@shared_task
def send_signed_copies(estimate_id, org_id):
    """Email the accepted estimate, with its signing record, to whoever accepted
    it and to the estimate's people. Each gets their own message, so one that
    cannot be sent does not stop the rest."""
    from invoices.models import Estimate
    from invoices.pdf import generate_estimate_filename, generate_estimate_pdf
    from invoices.proposals import recipients

    set_rls_context(org_id)
    estimate = Estimate.objects.filter(id=estimate_id).select_related("org").first()
    if not estimate or not estimate.accepted_by_name:
        return

    pdf = None
    try:
        with org_timezone(estimate.org):
            pdf = generate_estimate_pdf(estimate, signing_record=True)
    except Exception:
        logger.exception("No PDF for the signed copy of estimate %s", estimate_id)

    public_url = None
    if estimate.public_link_enabled:
        public_url = frontend_url(f"/portal/estimate/{estimate.public_token}")
    name = one_line(estimate.accepted_by_name)
    org_name = one_line(estimate.org.name or "")
    number = one_line(estimate.estimate_number)
    verb = "signed" if estimate.signature_kind else "accepted"
    client = estimate.accepted_by_email
    messages = [(client, f"Your {verb} copy of estimate #{number} from {org_name}")]
    team = {p.user.email for p in recipients(estimate)} - {client}
    messages += [(to, f"{name} {verb} estimate #{number}") for to in sorted(team)]
    for to, subject in messages:
        # Its dates are the org's.
        with org_timezone(estimate.org):
            body = render_to_string(
                "invoices/emails/signed_copy.html",
                {
                    "estimate": estimate,
                    "org_name": org_name,
                    "verb": verb,
                    "for_client": to == client,
                    "attached": pdf is not None,
                    "public_url": public_url if to == client else None,
                },
            )
        msg = EmailMessage(subject=subject, body=body, to=[to])
        msg.content_subtype = "html"
        if pdf is not None:
            msg.attach(generate_estimate_filename(estimate), pdf, "application/pdf")
        try:
            msg.send()
        except Exception:
            logger.exception("Signed copy of estimate %s was not sent", estimate_id)


@shared_task
def send_estimate_approval_email(approval_id, org_id, profile_ids):
    """Email about one approval: to the people asked while it is pending, to
    whoever asked once it is decided. One request made under several rules at
    once is one email."""
    from invoices.approvals import EstimateApproval, discount_label

    set_rls_context(org_id)
    try:
        approval = (
            EstimateApproval.objects.filter(pk=approval_id)
            .select_related(
                "estimate__account",
                "estimate__org",
                "requested_by__user",
                "approver__user",
            )
            .first()
        )
        if approval is None or approval.state == "cancelled":
            return
        estimate = approval.estimate
        if not module_is_available(estimate.org, "invoices"):
            return
        number = estimate.estimate_number
        if approval.state == "pending":
            asker = approval.requested_by.user.email if approval.requested_by else ""
            subject = f"Approval needed: estimate {number}"
            headline = f"{asker} asked you to approve this estimate before it is sent."
            note = approval.note
        else:
            decider = approval.approver.user.email if approval.approver else ""
            subject = f"Estimate {number} was {approval.state}"
            headline = f"{decider} {approval.state} this estimate."
            note = approval.decision_note
        html = render_to_string(
            "invoices/emails/estimate_approval.html",
            {
                "headline": headline,
                "estimate": estimate,
                "discount": discount_label(estimate),
                "note": note,
                "url": frontend_url("/invoices/approvals"),
            },
        )
        for person in Profile.objects.filter(
            pk__in=profile_ids, org_id=org_id, is_active=True, user__is_active=True
        ).select_related("user"):
            msg = EmailMessage(subject, html, to=[person.user.email])
            msg.content_subtype = "html"
            try:
                msg.send()
            except Exception:
                logger.exception("Estimate approval email failed for %s", person.pk)
    finally:
        clear_rls_context()
