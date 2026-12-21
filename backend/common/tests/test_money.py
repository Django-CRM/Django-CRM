from decimal import Decimal
from types import SimpleNamespace

import pytest

from common.money import currency_block, org_currency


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
