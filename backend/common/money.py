"""Money totals that never add two currencies together.

Invoices, estimates and deals each carry their own currency and there is no
exchange-rate data, so a figure over several records is only meaningful per
currency. Every endpoint that totals money shapes it the same way, through
``currency_block``: the plain figure it has always returned when at most one
currency is present, ``None`` when there are several, and a ``by_currency``
list either way.
"""

from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from importlib.resources import files

from django.db.models import F, Value
from django.db.models.functions import Coalesce, NullIf

from common.org_time import canonical_timezone

CENT = Decimal("0.01")


def org_currency(org):
    """The org's default currency, or USD for an org that has none set."""
    return org.default_currency or "USD"


def deal_currency(org):
    """The currency a deal counts in: its own, or the org's default when blank.

    The deal serializer fills a missing currency from the org's default on
    create, so a blank one on an older row means the same thing.
    """
    return Coalesce(NullIf("currency", Value("")), Value(org_currency(org)))


def line_gross(quantity, unit_price):
    """Quantity x unit price, to the cent."""
    return (Decimal(quantity) * Decimal(unit_price)).quantize(CENT, ROUND_HALF_UP)


def line_discount(gross, discount_type, discount_value):
    """The discount a line takes off its ``gross`` (quantity x unit price).

    PERCENTAGE takes that share of the gross. Any other type, blank included,
    takes ``discount_value`` as a flat amount: that is how these lines and
    ``OpportunityLineItem`` have always read it, and keeping the two the same
    is what makes an invoice raised from a deal total what the deal does.
    Rounded to the cent the way the database stores it.
    """
    value = Decimal(discount_value or 0)
    amount = gross * value / Decimal("100") if discount_type == "PERCENTAGE" else value
    return amount.quantize(CENT, ROUND_HALF_UP)


def group_by_currency(queryset, groups=None, currency=None, **aggregates):
    """Fold ``aggregates`` over ``queryset`` into ``{currency: {name: value}}``.

    ``currency`` is the expression to group on, the row's own ``currency``
    field by default. Pass ``groups`` to merge a second queryset's figures into
    the same map.
    """
    groups = {} if groups is None else groups
    code = F("currency") if currency is None else currency
    rows = queryset.values(currency_code=code).annotate(**aggregates).order_by()
    for row in rows:
        groups.setdefault(row.pop("currency_code"), {}).update(row)
    return groups


def currency_block(groups, money=(), counts=()):
    """Shape ``{currency: {name: value}}`` for a response.

    The block holds ``by_currency`` (one entry per currency, ordered by code)
    and, for each money field, the amount itself when at most one currency is
    present and ``None`` when there are several. Count fields are totalled,
    since a count has no currency.
    """
    rows = [
        {
            "currency": code,
            **{f: groups[code].get(f) or 0 for f in counts},
            **{f: str(groups[code].get(f) or 0) for f in money},
        }
        for code in sorted(groups)
    ]
    block = {
        f: rows[0][f] if len(rows) == 1 else (None if rows else "0") for f in money
    }
    block.update({f: sum(row[f] for row in rows) for f in counts})
    block["by_currency"] = rows
    return block


# Where a currency the app offers is the everyday one, by ISO country code.
_COUNTRY_CURRENCY = {
    "IN": "INR",
    "GB": "GBP",
    "CA": "CAD",
    "AU": "AUD",
    "JP": "JPY",
    "CN": "CNY",
    "CH": "CHF",
    "SG": "SGD",
    "AE": "AED",
    "BR": "BRL",
    "MX": "MXN",
    "ZA": "ZAR",
    "QA": "QAR",
    **dict.fromkeys(
        "AT BE BG CY DE EE ES FI FR GR HR IE IT LT LU LV MT NL PT SI SK".split(),
        "EUR",
    ),
}


@lru_cache(maxsize=1)
def _zone_countries():
    """Each zone's country, from the tz database's own table."""
    text = (files("tzdata.zoneinfo") / "zone.tab").read_text(encoding="utf-8")
    rows = (line.split("\t") for line in text.splitlines() if line[:1] != "#")
    return {row[2]: row[0] for row in rows}


def currency_for_timezone(name):
    """What a new org starts with: the currency where it is, or USD."""
    zones = _zone_countries()
    # An alias is followed only when it is no zone of its own: Europe/Oslo
    # points at Europe/Berlin, and Norway has no euro.
    country = zones.get(name) or zones.get(canonical_timezone(name))
    return _COUNTRY_CURRENCY.get(country, "USD")
