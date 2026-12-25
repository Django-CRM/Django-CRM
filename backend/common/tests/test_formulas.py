"""The formula language: what it answers, what it leaves blank, what it refuses."""

from datetime import date
from decimal import Decimal

import pytest

from common.formulas import MAX_SOURCE, MAX_TEXT, FormulaError, parse

FIELDS = {
    "amount": "number",
    "zero": "number",
    "blank": "number",
    "start": "date",
    "end": "date",
    "first": "text",
    "nothing": "text",
    "vip": "checkbox",
}
VALUES = {
    "amount": Decimal("250.50"),
    "zero": Decimal(0),
    "start": date(2026, 1, 31),
    "end": date(2026, 3, 2),
    "first": "Ada",
    "vip": True,
}


def value(source):
    return parse(source, FIELDS).value(VALUES)


@pytest.mark.parametrize(
    ("source", "answer"),
    [
        ("1 + 2 * 3", 7),
        ("(1 + 2) * 3", 9),
        ("10 - 2 - 3", 5),
        ("-{amount} + .5", -250),
        ("{amount} * 40 / 100", Decimal("100.2")),
        ("0.1 + 0.2", Decimal("0.3")),
        ("{end} - {start}", 30),
        ("{start} + 1", date(2026, 2, 1)),
        ("{end} - 2", date(2026, 2, 28)),
        ('{first} & " " & {amount}', "Ada 250.5"),
        ("{first} & {nothing} & 100 & {start} & {vip}", "Ada1002026-01-31Yes"),
        ('IF({amount} > 100, "Big", "Small")', "Big"),
        ('if({amount} <= 100, "Big", "Small")', "Small"),
        ('{first} = "Ada"', True),
        ('{first} <> "Ada"', False),
        ("{start} < {end}", True),
        ("AND({vip}, {amount} > 1000)", False),
        ("OR({vip}, {amount} > 1000)", True),
        ("NOT({vip})", False),
        ("{vip} = TRUE", True),
        ("ISBLANK({blank})", True),
        ("ISBLANK({amount})", False),
        ("ROUND(2.5)", 3),
        ("ROUND({amount} / 7, 2)", Decimal("35.79")),
        ("ABS(-4)", 4),
        ("MIN(3, 1, 2)", 1),
        ("MAX({start}, {end})", date(2026, 3, 2)),
    ],
)
def test_answers(source, answer):
    assert value(source) == answer


@pytest.mark.parametrize(
    "source",
    [
        "{amount} / {zero}",
        "{zero} / {zero}",
        "{amount} + {blank}",
        "{nothing}",
        "{nothing} & {nothing}",
        "{start} + 99999999",
        "{start} + 999999999999999 * 1",
        "999999999999999 * 10",
        "ROUND({blank}, 2)",
        "MAX(1, {blank})",
    ],
)
def test_no_answer_is_blank_and_not_an_error(source):
    assert value(source) is None


def test_a_blank_in_a_condition_takes_the_second_result():
    assert value("IF({blank} > 1, 1, 2)") == 2
    assert value("IF(ISBLANK({blank}), 0, {blank})") == 0


def test_the_type_and_the_fields_it_reads():
    formula = parse("IF({vip}, {end} - {start}, 0)", FIELDS)
    assert formula.type == "number"
    assert formula.fields == {"vip", "end", "start"}
    assert parse('"a" & 1', {}).type == "text"
    assert parse("1 = 1", {}).type == "checkbox"
    assert parse("{start} + 1", FIELDS).type == "date"


@pytest.mark.parametrize(
    "source",
    [
        None,
        "",
        "  ",
        "1 +",
        "1 2",
        "(1",
        "1)",
        "{missing}",
        "{amount",
        '"open',
        "__import__('os')",
        "{amount}.real",
        "amount",
        "EXEC(1)",
        "FN_IF(1)",
        "2 ** 9",
        "2 ^ 9",
        "{first} + 1",
        "{start} * 2",
        "{start} + {end}",
        "-{first}",
        "{first} > 1",
        "{vip} > {vip}",
        "1 < 2 < 3",
        "IF(1, 2, 3)",
        'IF({vip}, 1, "x")',
        "IF({vip}, 1)",
        "AND()",
        "NOT(1)",
        "MIN(1)",
        'MAX(1, "a")',
        "ROUND()",
        "ISBLANK()",
        "1 = 1; 2",
        "(" * 30 + "1" + ")" * 30,
        "1" + "+1" * MAX_SOURCE,
    ],
)
def test_refused(source):
    with pytest.raises(FormulaError):
        parse(source, FIELDS)


def test_joined_text_has_a_ceiling():
    long = parse("&".join(["{first}"] * 90), FIELDS).value({"first": "x" * 5000})
    assert len(long) == MAX_TEXT
