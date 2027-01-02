"""What was paid for ads, by campaign and day, from the ad network's own report.

A row counts beside the leads whose `utm_campaign` is exactly the campaign's
name (`leads.campaigns`). Loading a day again replaces it, so reports may
overlap. The whole file is loaded or none of it.
"""

import re
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from common.money import org_currency
from common.spreadsheet import SpreadsheetError, Table
from leads.models import AdSpend

MAX_ROWS = 20_000
MAX_AMOUNT = Decimal("9999999999.99")
# A few lines of title come before Google's header.
_HEADER_WITHIN = 10
_HEADER_LENGTH = 100
_HEADERS = {
    "campaign": ("campaign", "campaign name", "utm_campaign"),
    "day": ("day", "date", "reporting starts"),
    "end": ("reporting ends",),
    "amount": ("cost", "spend", "amount", "amount spent"),
    "currency": ("currency", "currency code"),
}
_MONEY_HEADER = re.compile(r"^(.*?)\s*\(([A-Za-z]{3})\)$")


def _columns(headers):
    """`({part: index}, currency named by the amount's header or None)`."""
    found, currency = {}, None
    for index, header in enumerate(headers):
        # The pattern below is slow on a very long cell.
        if len(header) > _HEADER_LENGTH:
            continue
        name = header.strip().casefold()
        in_header = _MONEY_HEADER.match(name)
        if in_header:
            name = in_header[1]
        for part, names in _HEADERS.items():
            if name in names and part not in found:
                found[part] = index
                if part == "amount" and in_header:
                    currency = in_header[2].upper()
    return found, currency


def _find_header(table):
    lines = [table.headers, *table.rows]
    for index, line in enumerate(lines[:_HEADER_WITHIN]):
        columns, currency = _columns(line)
        if {"campaign", "day", "amount"} <= columns.keys():
            return columns, currency, index
    raise SpreadsheetError(
        "The file needs a column for the campaign, the day and the amount."
    )


def _day(text):
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        pass
    for pattern in ("%b %d, %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    # 03/04/2026 is two different days, so it is not guessed at.
    raise SpreadsheetError("write the day as 2026-12-31")


def _amount(text):
    plain = re.sub(r"[^\d.,\-]", "", text)
    if re.fullmatch(r"-?\d{1,3}(,\d{2,3})*(\.\d+)?|-?\d+(\.\d+)?", plain) is None:
        raise SpreadsheetError("write the amount as 1234.50")
    try:
        amount = Decimal(plain.replace(",", "")).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise SpreadsheetError("write the amount as 1234.50") from None
    if not 0 <= amount <= MAX_AMOUNT:
        raise SpreadsheetError("the amount is out of range")
    return amount


def read_spend(table: Table, currency: str) -> dict[tuple[str, date], Decimal]:
    """`{(campaign, day): amount}`, or `SpreadsheetError` naming the line."""
    columns, in_header, start = _find_header(table)
    rows = [table.headers, *table.rows][start + 1 :]
    spend = defaultdict(Decimal)
    for number, row in enumerate(rows, start=1):
        cells = {
            part: row[index].strip() if index < len(row) else ""
            for part, index in columns.items()
        }
        # Report totals have no day, or no campaign.
        if not cells["campaign"] or not cells["day"]:
            continue
        try:
            day = _day(cells["day"])
            if cells.get("end") and _day(cells["end"]) != day:
                raise SpreadsheetError("export the report by day")
            named = cells.get("currency", "").upper() or in_header
            if named and named != currency:
                raise SpreadsheetError(f"the amount is not in {currency}")
            if len(cells["campaign"]) > 500:
                raise SpreadsheetError("the campaign name is too long")
            spend[cells["campaign"], day] += _amount(cells["amount"] or "0")
        except SpreadsheetError as problem:
            raise SpreadsheetError(f"Row {number}: {problem}.") from None
    if not spend:
        raise SpreadsheetError("The file has no rows with a campaign and a day.")
    if max(spend.values()) > MAX_AMOUNT:
        raise SpreadsheetError("The amount is out of range.")
    return dict(spend)


@transaction.atomic
def load(org, user, table):
    """Store a report. Gives how many days of campaigns it held."""
    currency = org_currency(org)
    spend = read_spend(table, currency)
    AdSpend.objects.bulk_create(
        [
            AdSpend(
                org=org,
                campaign=campaign,
                day=day,
                currency=currency,
                amount=amount,
                created_by=user,
                updated_at=timezone.now(),
            )
            for (campaign, day), amount in spend.items()
        ],
        update_conflicts=True,
        unique_fields=["org", "campaign", "day", "currency"],
        update_fields=["amount", "updated_at"],
        batch_size=500,
    )
    return len(spend)


def spend_since(org, since) -> dict[str, Decimal]:
    """`{campaign: amount}` from the day `since`, in the org's currency."""
    rows = (
        AdSpend.objects.filter(org=org, currency=org_currency(org), day__gte=since)
        .order_by()
        .values_list("campaign")
        .annotate(Sum("amount"))
    )
    return dict(rows)
