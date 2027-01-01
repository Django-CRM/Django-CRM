"""
PDF Generation for Invoices and Estimates using WeasyPrint.

This module provides functions to generate professional PDF documents
for invoices and estimates with customizable templates.
"""

import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import threading
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.template.loader import render_to_string
from django.utils.html import escape

from invoices.pdf_render import (
    FETCH_SETTINGS,
    OUT_OF_MEMORY,
    WEASYPRINT_AVAILABLE,
)
from invoices.proposals import estimate_deposit
from invoices.signatures import signature_image

logger = logging.getLogger(__name__)

RENDER_SECONDS = 15
RENDER_MEMORY = 1024 * 1024 * 1024
# How long a download waits for the one before it in the same worker.
WAIT_SECONDS = 5
# How long a document that hit a limit is refused without trying. Editing it
# lifts that at once.
TOO_HEAVY_SECONDS = 600
# Far past any real invoice, and small enough to build and hand over.
MAX_HTML = 5_000_000
_render = threading.Lock()

_TEMPLATE_TOO_HEAVY = (
    "This invoice's template takes too long to turn into a PDF. "
    "Simplify its HTML or CSS."
)
_TOO_HEAVY = "This document is too large to turn into a PDF."
_BUSY = "Another PDF is being made. Try again in a few seconds."


class PdfRefused(Exception):
    """Raised with a sentence that is safe to show to anybody."""


def check_weasyprint():
    """Check if WeasyPrint is available."""
    if not WEASYPRINT_AVAILABLE:
        raise ImportError(
            "WeasyPrint is not installed. Install it with: pip install weasyprint"
        )


def get_default_css():
    """Get the default CSS for PDF generation."""
    css_path = os.path.join(
        os.path.dirname(__file__), "templates", "invoices", "pdf", "invoice.css"
    )
    if os.path.exists(css_path):
        with open(css_path, "r", encoding="utf-8") as f:
            return f.read()
    return get_fallback_css()


def get_fallback_css():
    """The estimate's stylesheet: `invoice.css` has none of the classes
    `estimate.html` uses. Also stands in for a missing `invoice.css`."""
    return """
    @page {
        size: A4;
        margin: 1.5cm;
    }

    * {
        box-sizing: border-box;
        margin: 0;
        padding: 0;
    }

    body {
        font-family: 'Helvetica', 'Arial', sans-serif;
        font-size: 10pt;
        line-height: 1.4;
        color: #333;
    }

    .invoice-container {
        width: 100%;
        max-width: 800px;
        margin: 0 auto;
    }

    /* Header */
    .header {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        margin-bottom: 30px;
        padding-bottom: 20px;
        border-bottom: 2px solid #3B82F6;
    }

    .logo {
        max-height: 60px;
        max-width: 200px;
    }

    .invoice-title {
        text-align: right;
    }

    .invoice-title h1 {
        font-size: 28pt;
        color: #3B82F6;
        margin-bottom: 5px;
        text-transform: uppercase;
    }

    .invoice-number {
        font-size: 12pt;
        color: #666;
    }

    /* Addresses */
    .addresses {
        display: flex;
        justify-content: space-between;
        margin-bottom: 30px;
    }

    .address-block {
        width: 45%;
    }

    .address-block h3 {
        font-size: 9pt;
        color: #666;
        text-transform: uppercase;
        margin-bottom: 8px;
        letter-spacing: 0.5px;
    }

    .address-block p {
        margin-bottom: 3px;
    }

    .company-name {
        font-weight: bold;
        font-size: 11pt;
        color: #333;
    }

    /* Invoice Details */
    .invoice-details {
        margin-bottom: 30px;
        padding: 15px;
        background-color: #f8fafc;
        border-radius: 4px;
    }

    .details-row {
        display: flex;
        justify-content: space-between;
        margin-bottom: 8px;
    }

    .details-row:last-child {
        margin-bottom: 0;
    }

    .details-label {
        font-weight: bold;
        color: #666;
    }

    .details-value {
        text-align: right;
    }

    .status-badge {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 12px;
        font-size: 9pt;
        font-weight: bold;
        text-transform: uppercase;
    }

    .status-draft { background-color: #e5e7eb; color: #374151; }
    .status-sent { background-color: #dbeafe; color: #1d4ed8; }
    .status-paid { background-color: #d1fae5; color: #047857; }
    .status-overdue { background-color: #fee2e2; color: #dc2626; }
    .status-cancelled { background-color: #fef3c7; color: #d97706; }

    /* Line Items Table */
    .line-items {
        width: 100%;
        border-collapse: collapse;
        margin-bottom: 30px;
    }

    .line-items th {
        background-color: #3B82F6;
        color: white;
        text-align: left;
        padding: 12px 10px;
        font-size: 9pt;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }

    .line-items th:last-child,
    .line-items td:last-child {
        text-align: right;
    }

    .line-items td {
        padding: 12px 10px;
        border-bottom: 1px solid #e5e7eb;
    }

    .line-items tr:nth-child(even) td {
        background-color: #f9fafb;
    }

    .item-description {
        max-width: 250px;
    }

    /* Totals */
    .totals-section {
        display: flex;
        justify-content: flex-end;
        margin-bottom: 30px;
    }

    .totals-table {
        width: 300px;
    }

    .totals-row {
        display: flex;
        justify-content: space-between;
        padding: 8px 0;
        border-bottom: 1px solid #e5e7eb;
    }

    .totals-row.grand-total {
        border-top: 2px solid #333;
        border-bottom: none;
        font-size: 14pt;
        font-weight: bold;
        color: #3B82F6;
        padding-top: 12px;
    }

    .totals-label {
        color: #666;
    }

    .totals-value {
        text-align: right;
        font-weight: 500;
    }

    /* Notes and Terms */
    .notes-section {
        margin-bottom: 20px;
    }

    .notes-section h3 {
        font-size: 10pt;
        color: #333;
        margin-bottom: 8px;
        text-transform: uppercase;
    }

    .notes-section p {
        color: #666;
        font-size: 9pt;
        line-height: 1.5;
    }

    /* Footer */
    .footer {
        margin-top: 40px;
        padding-top: 20px;
        border-top: 1px solid #e5e7eb;
        text-align: center;
        font-size: 9pt;
        color: #999;
    }

    /* Payment Info */
    .payment-info {
        background-color: #f0f9ff;
        padding: 15px;
        border-radius: 4px;
        margin-bottom: 20px;
    }

    .payment-info h3 {
        color: #0369a1;
        margin-bottom: 10px;
    }
    """


def format_currency(amount, currency="USD"):
    """Format amount with currency symbol."""
    symbols = {
        "USD": "$",
        "EUR": "\u20ac",
        "GBP": "\u00a3",
        "INR": "\u20b9",
        "JPY": "\u00a5",
        "CAD": "C$",
        "AUD": "A$",
        "AED": "AED ",
        "SAR": "SAR ",
        "QAR": "QAR ",
        "KWD": "KWD ",
        "BHD": "BHD ",
        "OMR": "OMR ",
        "CHF": "CHF ",
        "SGD": "S$",
        "HKD": "HK$",
        "NZD": "NZ$",
        "ZAR": "R",
        "MXN": "MX$",
        "BRL": "R$",
        "CNY": "\u00a5",
        "KRW": "\u20a9",
        "THB": "\u0e3f",
        "MYR": "RM",
        "PHP": "\u20b1",
        "IDR": "Rp",
        "VND": "\u20ab",
        "SEK": "kr",
        "NOK": "kr",
        "DKK": "kr",
        "PLN": "z\u0142",
        "CZK": "K\u010d",
        "HUF": "Ft",
        "RUB": "\u20bd",
        "TRY": "\u20ba",
        "ILS": "\u20aa",
        "EGP": "E\u00a3",
        "NGN": "\u20a6",
        "KES": "KSh",
    }
    symbol = symbols.get(currency, currency + " ")
    if amount is None:
        amount = Decimal("0.00")
    # The sign leads ("-$40.00"): a statement's payments and credit balances
    # are negative, and "$-40.00" reads as a typo.
    sign = "-" if amount < 0 else ""
    return f"{sign}{symbol}{abs(amount):,.2f}"


def generate_invoice_pdf(invoice, include_payments=True):
    """
    Generate a PDF for an invoice.

    Args:
        invoice: Invoice model instance
        include_payments: Whether to include payment history

    Returns:
        bytes: PDF file content
    """
    check_weasyprint()

    # Get the template - use invoice's template, or fall back to org's default template
    template = invoice.template
    if not template:
        from invoices.models import InvoiceTemplate

        template = InvoiceTemplate.objects.filter(
            org=invoice.org, is_default=True
        ).first()

    # Pre-format line items with currency
    line_items = []
    for item in invoice.line_items.all().order_by("order"):
        # Use name field if present, otherwise fall back to description
        line_items.append(
            {
                "name": item.name if item.name else item.description,
                "description": (
                    item.description if item.name else ""
                ),  # Show description as subtitle if name is set
                "quantity": item.quantity,
                "unit_price": format_currency(item.unit_price, invoice.currency),
                "tax_rate": item.tax_rate,
                # net_amount, so the column adds up to the subtotal below it.
                "total": format_currency(item.net_amount, invoice.currency),
            }
        )

    # Pre-format payments
    payments = []
    if include_payments:
        for payment in invoice.payments.all().order_by("-payment_date"):
            payments.append(
                {
                    "payment_date": payment.payment_date,
                    "payment_method": payment.payment_method,
                    "get_payment_method_display": payment.get_payment_method_display(),
                    "reference_number": payment.reference_number,
                    "amount": format_currency(payment.amount, invoice.currency),
                }
            )

    # Prepare context with pre-formatted currency values
    context = {
        "invoice": invoice,
        "line_items": line_items,
        "payments": payments,
        "org": invoice.org,
        "status_class": f"status-{invoice.status.lower().replace('_', '-')}",
        # Pre-formatted currency values
        "subtotal": format_currency(invoice.subtotal, invoice.currency),
        "discount_amount": format_currency(invoice.discount_amount, invoice.currency),
        "tax_amount": format_currency(invoice.tax_amount, invoice.currency),
        "shipping_amount": format_currency(invoice.shipping_amount, invoice.currency),
        "total_amount": format_currency(invoice.total_amount, invoice.currency),
        "amount_paid": format_currency(invoice.amount_paid, invoice.currency),
        "amount_due": format_currency(invoice.amount_due, invoice.currency),
    }

    # Check for custom template HTML
    if template and template.template_html:
        html_content = template.template_html
        # Replace placeholders with actual values
        html_content = render_invoice_template(html_content, context)
    else:
        # Use default template
        html_content = render_to_string("invoices/pdf/invoice.html", context)

    # Get CSS
    if template and template.template_css:
        css_content = template.template_css
    else:
        css_content = get_default_css()

    css_content = _with_template_colors(css_content, template)
    if template and (template.template_html or template.template_css):
        return _render_apart(html_content, css_content, template)
    return _render_apart(html_content, css_content)


def _with_template_colors(css_content, template):
    """``css_content`` in ``template``'s colors, when there is a template."""
    if template:
        css_content = css_content.replace("#3B82F6", template.primary_color)
        if template.secondary_color:
            css_content = css_content.replace("#1E40AF", template.secondary_color)
    return css_content


def _default_css_for(org, css_content=None):
    """The default stylesheet, or ``css_content``, in the colors of ``org``'s
    default template."""
    from invoices.models import InvoiceTemplate

    template = InvoiceTemplate.objects.filter(org=org, is_default=True).first()
    return _with_template_colors(css_content or get_default_css(), template)


def _render_apart(html_content, css_content, template=None):
    """Render in a process with a time and a memory limit, one at a time in
    each worker. What a page costs depends on its markup, its rows and its
    logo's pixels, all of which an organization chooses, so nothing cheaper
    can tell. ``template`` is the custom one the HTML or CSS came from."""
    too_heavy = _TEMPLATE_TOO_HEAVY if template else _TOO_HEAVY
    if len(html_content) > MAX_HTML:
        raise PdfRefused(too_heavy)
    if template:
        # Per org, so nobody can switch off a template another org also has.
        source = f"{template.org_id}\0{template.template_html}\0{template.template_css}"
    else:
        source = f"{html_content}\0{css_content}"
    key = f"pdf-too-heavy:{hashlib.sha256(source.encode()).hexdigest()}"
    if cache.get(key):
        raise PdfRefused(too_heavy)
    job = {
        "html": html_content,
        "css": css_content,
        "seconds": RENDER_SECONDS,
        "memory": RENDER_MEMORY,
        "settings": {
            name: str(getattr(settings, name, "") or "") for name in FETCH_SETTINGS
        },
    }
    if not _render.acquire(timeout=WAIT_SECONDS):
        raise PdfRefused(_BUSY)
    try:
        done = subprocess.run(
            [sys.executable, "-m", "invoices.pdf_render"],
            input=json.dumps(job).encode(),
            capture_output=True,
            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            timeout=RENDER_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        done = None
    finally:
        _render.release()
    if done is None or done.returncode < 0 or done.returncode == OUT_OF_MEMORY:
        # Out of time, or killed by one of its own limits.
        cache.set(key, True, TOO_HEAVY_SECONDS)
        logger.warning(
            "A PDF was too heavy to render (template %s)", template and template.pk
        )
        raise PdfRefused(too_heavy)
    if done.returncode or not done.stdout.startswith(b"%PDF-"):
        raise RuntimeError(done.stderr.decode(errors="replace")[-2000:])
    return done.stdout


def generate_estimate_pdf(estimate, signing_record=False):
    """
    Generate a PDF for an estimate.

    Args:
        estimate: Estimate model instance
        signing_record: Add the page saying who accepted it and how. It has
            their email and IP address, so never for the public link.

    Returns:
        bytes: PDF file content
    """
    check_weasyprint()

    # Pre-format line items with currency
    line_items = []
    for item in estimate.line_items.all().order_by("order"):
        # Use name field if present, otherwise fall back to description
        line_items.append(
            {
                "name": item.name if item.name else item.description,
                "description": (
                    item.description if item.name else ""
                ),  # Show description as subtitle if name is set
                "quantity": item.quantity,
                "unit_price": format_currency(item.unit_price, estimate.currency),
                "tax_rate": item.tax_rate,
                # net_amount, so the column adds up to the subtotal below it.
                "total": format_currency(item.net_amount, estimate.currency),
            }
        )

    deposit = estimate_deposit(estimate)
    if deposit is not None:
        deposit = {
            "percent": format(estimate.deposit_percent.normalize(), "f"),
            "amount": format_currency(Decimal(deposit["amount"]), estimate.currency),
        }

    # Prepare context with pre-formatted currency values
    context = {
        "estimate": estimate,
        "line_items": line_items,
        "org": estimate.org,
        "status_class": f"status-{estimate.status.lower().replace('_', '-')}",
        "is_expired": estimate.is_expired,
        "deposit": deposit,
        "signature_image": signature_image(estimate.signature_strokes),
        "signing_record": signing_record and bool(estimate.accepted_by_name),
        # Pre-formatted currency values
        "subtotal": format_currency(estimate.subtotal, estimate.currency),
        "discount_amount": format_currency(estimate.discount_amount, estimate.currency),
        "tax_amount": format_currency(estimate.tax_amount, estimate.currency),
        "total_amount": format_currency(estimate.total_amount, estimate.currency),
    }

    # Use default template, in the org's default template's colors
    html_content = render_to_string("invoices/pdf/estimate.html", context)
    return _render_apart(
        html_content, _default_css_for(estimate.org, get_fallback_css())
    )


def generate_statement_pdf(account, statement):
    """A PDF of ``statement`` (from `invoices.statements.build_statement`)
    for ``account``, in the org's default template's colors.

    Built from the fixed template only, never an org's custom HTML, and through
    Django's autoescape, since the account name and invoice titles are written
    by members.
    """
    check_weasyprint()

    sections = []
    for section in statement["currencies"]:
        code = section["currency"]

        def fmt(amount, code=code):
            return format_currency(amount, code)

        sections.append(
            {
                "currency": code,
                "opening_balance": fmt(section["opening_balance"]),
                "invoiced": fmt(section["invoiced"]),
                "paid": fmt(-section["paid"]),
                "cancelled": fmt(-section["cancelled"]),
                "has_cancelled": section["cancelled"] > 0,
                "closing_balance": fmt(section["closing_balance"]),
                "in_credit": section["closing_balance"] < 0,
                "entries": [
                    {
                        **entry,
                        "amount": fmt(entry["amount"]),
                        "balance": fmt(entry["balance"]),
                    }
                    for entry in section["entries"]
                ],
            }
        )

    context = {
        "org": account.org,
        "account": account,
        "start_date": statement["start_date"],
        "end_date": statement["end_date"],
        "sections": sections,
    }
    html_content = render_to_string("invoices/pdf/statement.html", context)
    return _render_apart(html_content, _default_css_for(account.org))


def render_invoice_template(template_html, context):
    """
    Render a custom invoice template with context variables.

    Supports basic variable substitution like {{invoice.invoice_number}}.
    Every value is HTML-escaped, as the default template's autoescape does:
    the template is admin-authored, but the values are written by any member
    who may create an invoice, and raw markup in them could restyle or cover
    the admin's layout in the PDF.
    """
    invoice = context.get("invoice")
    org = context.get("org")
    currency = invoice.currency if invoice else "USD"

    # Basic variable substitutions
    replacements = {
        "{{invoice.invoice_number}}": invoice.invoice_number,
        "{{invoice.invoice_title}}": invoice.invoice_title,
        "{{invoice.status}}": invoice.status,
        "{{invoice.client_name}}": invoice.recipient_name,
        "{{invoice.client_email}}": invoice.client_email,
        "{{invoice.client_phone}}": invoice.client_phone or "",
        "{{invoice.issue_date}}": str(invoice.issue_date) if invoice.issue_date else "",
        "{{invoice.due_date}}": str(invoice.due_date) if invoice.due_date else "",
        "{{invoice.subtotal}}": format_currency(invoice.subtotal, currency),
        "{{invoice.discount_amount}}": format_currency(
            invoice.discount_amount, currency
        ),
        "{{invoice.tax_amount}}": format_currency(invoice.tax_amount, currency),
        "{{invoice.total_amount}}": format_currency(invoice.total_amount, currency),
        "{{invoice.amount_paid}}": format_currency(invoice.amount_paid, currency),
        "{{invoice.amount_due}}": format_currency(invoice.amount_due, currency),
        "{{invoice.notes}}": invoice.notes or "",
        "{{invoice.terms}}": invoice.terms or "",
        "{{org.name}}": org.name if org else "",
    }

    # Address fields
    address_fields = [
        "billing_address_line",
        "billing_city",
        "billing_state",
        "billing_postcode",
        "billing_country",
        "client_address_line",
        "client_city",
        "client_state",
        "client_postcode",
        "client_country",
    ]
    for field in address_fields:
        replacements[f"{{{{invoice.{field}}}}}"] = getattr(invoice, field, "") or ""

    size = len(template_html)

    def fill(match):
        nonlocal size
        value = escape(replacements.get(match[0], match[0]))
        size += len(value)
        if size > MAX_HTML:
            raise PdfRefused(_TEMPLATE_TOO_HEAVY)
        return value

    return re.sub(r"\{\{[a-z_.]{1,60}\}\}", fill, template_html)


def generate_invoice_filename(invoice):
    """Generate a filename for the invoice PDF."""
    return f"Invoice_{invoice.invoice_number}.pdf"


def generate_estimate_filename(estimate):
    """Generate a filename for the estimate PDF."""
    return f"Estimate_{estimate.estimate_number}.pdf"


def generate_statement_filename(statement):
    """Named for the period only. The account name is member-written text and
    has no place in a Content-Disposition header."""
    return f"Statement_{statement['start_date']}_{statement['end_date']}.pdf"
