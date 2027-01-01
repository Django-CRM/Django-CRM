"""Who may change the address a contact's tickets and documents go to."""

from django.db.models import Q

from cases.access import portal_email_refusal
from common.token_access import token_may_read
from invoices.models import Estimate, Invoice, RecurringInvoice
from invoices.permissions import (
    visible_estimates_qs,
    visible_invoices_qs,
    visible_recurring_qs,
)

# What may still be emailed. A document with a client email of its own is not
# sent to the contact's.
_TO_BE_SENT = (
    (Invoice, visible_invoices_qs, ~Q(status__in=("Paid", "Cancelled"))),
    (Estimate, visible_estimates_qs, ~Q(status__in=("Accepted", "Declined"))),
    (RecurringInvoice, visible_recurring_qs, Q(is_active=True)),
)


def email_change_refusal(profile, contact):
    """Why ``profile`` may not decide ``contact``'s email, or None."""
    refusal = portal_email_refusal(profile, contact)
    if refusal:
        return refusal
    for model, visible, unsent in _TO_BE_SENT:
        documents = model.objects.filter(
            unsent, org=profile.org, contact=contact, client_email=""
        )
        if token_may_read("invoices"):
            documents = documents.exclude(pk__in=visible(profile).values("pk"))
        if documents.exists():
            return (
                "This contact has invoices or estimates you can't open, and they "
                "are sent to this email. Ask an admin to make this change."
            )
    return None
