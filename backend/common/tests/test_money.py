from decimal import Decimal
from types import SimpleNamespace

import pytest

from common.money import (
    _COUNTRY_CURRENCY,
    currency_block,
    currency_for_timezone,
    org_currency,
)
from common.utils import CURRENCY_CODES


def test_currency_block_empty_groups():
    assert currency_block({}, money=("total", "tax"), counts=("count",)) == {
        "total": "0",
        "tax": "0",
        "count": 0,
        "by_currency": [],
    }


def test_currency_block_one_currency_keeps_the_amount():
    groups = {"USD": {"total": Decimal("12.50"), "count": 2}}

    assert currency_block(groups, money=("total",), counts=("count",)) == {
        "total": "12.50",
        "count": 2,
        "by_currency": [{"currency": "USD", "total": "12.50", "count": 2}],
    }


def test_currency_block_keeps_mixed_amounts_separate_but_adds_counts():
    groups = {
        "USD": {"total": Decimal("12.50"), "count": 2},
        "EUR": {"total": Decimal("8.75"), "count": 3},
    }

    assert currency_block(groups, money=("total",), counts=("count",)) == {
        "total": None,
        "count": 5,
        "by_currency": [
            {"currency": "EUR", "total": "8.75", "count": 3},
            {"currency": "USD", "total": "12.50", "count": 2},
        ],
    }


def test_currency_block_treats_missing_fields_as_zero():
    groups = {"USD": {"total": Decimal("12.50")}}

    assert currency_block(groups, money=("total", "tax"), counts=("count",)) == {
        "total": "12.50",
        "tax": "0",
        "count": 0,
        "by_currency": [
            {"currency": "USD", "total": "12.50", "tax": "0", "count": 0},
        ],
    }


@pytest.mark.parametrize(
    ("default_currency", "expected"), [("EUR", "EUR"), ("", "USD"), (None, "USD")]
)
def test_org_currency(default_currency, expected):
    assert org_currency(SimpleNamespace(default_currency=default_currency)) == expected


@pytest.mark.parametrize(
    ("zone", "expected"),
    [
        ("Asia/Kolkata", "INR"),
        ("Asia/Calcutta", "INR"),
        ("Europe/London", "GBP"),
        ("Europe/Berlin", "EUR"),
        ("Australia/Perth", "AUD"),
        ("America/Sao_Paulo", "BRL"),
        # An alias of Europe/Berlin in the tz database, and no euro.
        ("Europe/Oslo", "USD"),
        ("America/New_York", "USD"),
        ("UTC", "USD"),
        ("nonsense", "USD"),
    ],
)
def test_a_new_org_starts_in_the_currency_where_it_is(zone, expected):
    assert currency_for_timezone(zone) == expected


def test_every_starting_currency_is_one_the_app_offers():
    assert set(_COUNTRY_CURRENCY.values()) <= {code for code, _ in CURRENCY_CODES}
