"""The formula language of calculated custom fields.

``parse(source, fields)`` checks a formula against the fields it may read and
answers a ``Formula``, whose ``value(values)`` works it out for one record.
Nothing is ever handed to Python: the parser knows the operators and functions
below and refuses the rest.

    {amount} * {probability} / 100
    {closed_on} - {created_at}                 days between two dates
    IF({hours} > 40, "Over", "Within")
    {first_name} & " " & {last_name}

Every expression has one type, ``number``, ``text``, ``date`` or ``checkbox``,
found while parsing, so a formula that adds text to a date is refused when an
admin writes it and not when a record is saved. A blank field, a division by
zero or a number too large to keep makes the result blank (``None``), never an
error. The length and nesting limits bound the work for one record.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, DecimalException, localcontext

MAX_SOURCE = 1000
MAX_DEPTH = 20
MAX_TEXT = 1000
MAX_NUMBER = Decimal("1e15")

NUMBER, TEXT, DATE, CHECKBOX = "number", "text", "date", "checkbox"

# The type a field of each kind is read as.
FIELD_TYPES = {
    "number": NUMBER,
    "text": TEXT,
    "textarea": TEXT,
    "dropdown": TEXT,
    "date": DATE,
    "checkbox": CHECKBOX,
}

_TOKEN = re.compile(
    r"""\s*(?:
        (?P<number>\d+(?:\.\d+)?|\.\d+)
      | "(?P<text>[^"]*)"
      | \{\s*(?P<field>[A-Za-z0-9_-]+)\s*\}
      | (?P<name>[A-Za-z]+)
      | (?P<op><=|>=|<>|!=|[-+*/&=<>(),])
    )""",
    re.VERBOSE | re.ASCII,
)


class FormulaError(ValueError):
    """Why a formula was refused, in words for the admin who wrote it."""


@dataclass(frozen=True)
class Formula:
    type: str
    fields: frozenset
    _node: object

    def value(self, values):
        """The result for a record's ``values`` by field key, or None when it
        has none. A number is a ``Decimal`` and a date a ``date``."""
        with localcontext() as context:
            context.prec = 28
            return _clean(self._node(values))


def parse(source, fields):
    """``source`` as a ``Formula``. ``fields`` is the type of each field it may
    read, by key. Raises ``FormulaError``."""
    if not isinstance(source, str) or not source.strip():
        raise FormulaError("Write a formula.")
    if len(source) > MAX_SOURCE:
        raise FormulaError(f"Keep the formula under {MAX_SOURCE} characters.")
    parser = _Parser(_tokens(source), fields)
    kind, node = parser.comparison(0)
    if parser.kind != "end":
        raise FormulaError(f"Did not expect {parser.shown()} there.")
    return Formula(kind, frozenset(parser.used), node)


def _tokens(source):
    tokens, at = [], 0
    source = source.rstrip()
    while at < len(source):
        match = _TOKEN.match(source, at)
        if match is None:
            raise FormulaError(
                f"Could not read the formula at “{source[at:].strip()[:20]}”."
            )
        tokens.append((match.lastgroup, match.group(match.lastgroup)))
        at = match.end()
    tokens.append(("end", ""))
    return tokens


def _clean(value):
    """A result worth keeping, else None."""
    if isinstance(value, Decimal):
        return value if value.is_finite() and abs(value) < MAX_NUMBER else None
    if isinstance(value, str):
        return value[:MAX_TEXT] or None
    return value


def _strict(work):
    """``work`` on values that are all there: blank in, blank out, and blank
    when the sum has no answer."""

    def node(*parts):
        def run(values):
            found = []
            for part in parts:
                value = _clean(part(values))
                if value is None:
                    return None
                found.append(value)
            try:
                return work(*found)
            except (DecimalException, OverflowError, ValueError):
                return None

        return run

    return node


def _shown(value):
    """A value as joined text: 5 and not 5.0, and nothing for a blank."""
    if value is None:
        return ""
    if value is True or value is False:
        return "Yes" if value else "No"
    if isinstance(value, Decimal):
        text = f"{value:f}"
        return text.rstrip("0").rstrip(".") if "." in text else text
    return value.isoformat() if isinstance(value, date) else value


def _days(number):
    return timedelta(days=int(number))


# (operator, left type, right type): (result type, work)
_ARITHMETIC = {
    ("+", NUMBER, NUMBER): (NUMBER, lambda a, b: a + b),
    ("-", NUMBER, NUMBER): (NUMBER, lambda a, b: a - b),
    ("*", NUMBER, NUMBER): (NUMBER, lambda a, b: a * b),
    ("/", NUMBER, NUMBER): (NUMBER, lambda a, b: a / b),
    ("+", DATE, NUMBER): (DATE, lambda a, b: a + _days(b)),
    ("-", DATE, NUMBER): (DATE, lambda a, b: a - _days(b)),
    ("-", DATE, DATE): (NUMBER, lambda a, b: Decimal((a - b).days)),
}
_ORDER = {
    "<": lambda a, b: a < b,
    ">": lambda a, b: a > b,
    "<=": lambda a, b: a <= b,
    ">=": lambda a, b: a >= b,
}


class _Parser:
    def __init__(self, tokens, fields):
        self.tokens, self.at = tokens, 0
        self.fields, self.used = fields, set()

    @property
    def kind(self):
        return self.tokens[self.at][0]

    def shown(self):
        kind, text = self.tokens[self.at]
        return "the end" if kind == "end" else f"“{text}”"

    def take(self, *operators):
        """The next token's operator if it is one of these, stepping past it."""
        kind, text = self.tokens[self.at]
        if kind == "op" and text in operators:
            self.at += 1
            return text
        return None

    def need(self, operator):
        if not self.take(operator):
            raise FormulaError(f"Expected “{operator}” before {self.shown()}.")

    def comparison(self, depth):
        if depth > MAX_DEPTH:
            raise FormulaError("The formula is nested too deeply.")
        left_type, left = self.sum(depth)
        operator = self.take("=", "<>", "!=", *_ORDER)
        if not operator:
            return left_type, left
        right_type, right = self.sum(depth)
        if left_type != right_type:
            raise FormulaError(f"Cannot compare a {left_type} with a {right_type}.")
        if operator in _ORDER:
            if left_type == CHECKBOX:
                raise FormulaError("A checkbox is only equal or not equal.")
            return CHECKBOX, _strict(_ORDER[operator])(left, right)
        same = operator == "="
        return (
            CHECKBOX,
            lambda values: (_clean(left(values)) == _clean(right(values))) is same,
        )

    def sum(self, depth):
        kind, node = self.product(depth)
        while operator := self.take("+", "-", "&"):
            right_kind, right = self.product(depth)
            if operator == "&":
                kind, node = TEXT, self._joined(node, right)
            else:
                kind, node = self._worked(operator, kind, node, right_kind, right)
        return kind, node

    def product(self, depth):
        kind, node = self.unary(depth)
        while operator := self.take("*", "/"):
            right_kind, right = self.unary(depth)
            kind, node = self._worked(operator, kind, node, right_kind, right)
        return kind, node

    def unary(self, depth):
        if not self.take("-"):
            return self.primary(depth)
        kind, node = self.primary(depth)
        if kind != NUMBER:
            raise FormulaError(f"Cannot put a minus before a {kind}.")
        return NUMBER, _strict(lambda a: -a)(node)

    @staticmethod
    def _joined(left, right):
        return lambda values: (_shown(left(values)) + _shown(right(values)))[:MAX_TEXT]

    @staticmethod
    def _worked(operator, left_kind, left, right_kind, right):
        rule = _ARITHMETIC.get((operator, left_kind, right_kind))
        if rule is None:
            raise FormulaError(
                f"“{operator}” does not work on a {left_kind} and a {right_kind}."
            )
        return rule[0], _strict(rule[1])(left, right)

    def primary(self, depth):
        kind, text = self.tokens[self.at]
        if self.take("("):
            inner = self.comparison(depth + 1)
            self.need(")")
            return inner
        self.at += 1
        if kind == "number":
            number = Decimal(text)
            return NUMBER, lambda values: number
        if kind == "text":
            return TEXT, lambda values: text
        if kind == "field":
            if text not in self.fields:
                raise FormulaError(f"There is no field “{text}” to use here.")
            self.used.add(text)
            return self.fields[text], lambda values: values.get(text)
        if kind == "name":
            return self.call(text.upper(), depth)
        self.at -= 1
        if kind == "end":
            raise FormulaError("The formula stops too early.")
        raise FormulaError(f"Did not expect {self.shown()} there.")

    def call(self, name, depth):
        if name in ("TRUE", "FALSE"):
            answer = name == "TRUE"
            return CHECKBOX, lambda values: answer
        build = getattr(self, f"_fn_{name.lower()}", None)
        if build is None:
            raise FormulaError(f"There is no function “{name}”.")
        self.need("(")
        args = []
        if not self.take(")"):
            args.append(self.comparison(depth + 1))
            while self.take(","):
                args.append(self.comparison(depth + 1))
            self.need(")")
        return build(args)

    @staticmethod
    def _expect(name, args, *kinds):
        if [kind for kind, _ in args] != list(kinds):
            raise FormulaError(f"{name} takes {', '.join(kinds)}.")
        return [node for _, node in args]

    def _fn_if(self, args):
        if len(args) != 3 or args[0][0] != CHECKBOX:
            raise FormulaError("IF takes a condition and two results.")
        (_, test), (kind, yes), (other, no) = args
        if kind != other:
            raise FormulaError("Both results of IF must be the same type.")
        return kind, lambda values: yes(values) if test(values) else no(values)

    def _fn_and(self, args):
        return CHECKBOX, self._conditions("AND", args, all)

    def _fn_or(self, args):
        return CHECKBOX, self._conditions("OR", args, any)

    def _conditions(self, name, args, combine):
        if not args or any(kind != CHECKBOX for kind, _ in args):
            raise FormulaError(f"{name} takes one or more conditions.")
        nodes = [node for _, node in args]
        return lambda values: combine(bool(node(values)) for node in nodes)

    def _fn_not(self, args):
        (test,) = self._expect("NOT", args, CHECKBOX)
        return CHECKBOX, lambda values: not test(values)

    def _fn_isblank(self, args):
        if len(args) != 1:
            raise FormulaError("ISBLANK takes one value.")
        node = args[0][1]
        return CHECKBOX, lambda values: _clean(node(values)) is None

    def _fn_abs(self, args):
        return NUMBER, _strict(abs)(*self._expect("ABS", args, NUMBER))

    def _fn_round(self, args):
        if len(args) == 1:
            args = [*args, (NUMBER, lambda values: Decimal(0))]
        nodes = self._expect("ROUND", args, NUMBER, NUMBER)
        return NUMBER, _strict(
            lambda number, places: number.quantize(
                Decimal(1).scaleb(-max(0, min(int(places), 10))), "ROUND_HALF_UP"
            )
        )(*nodes)

    def _fn_min(self, args):
        return self._extreme("MIN", args, min)

    def _fn_max(self, args):
        return self._extreme("MAX", args, max)

    @staticmethod
    def _extreme(name, args, pick):
        kinds = {kind for kind, _ in args}
        if len(args) < 2 or len(kinds) != 1 or not kinds <= {NUMBER, DATE}:
            raise FormulaError(f"{name} takes two or more numbers, or dates.")
        return kinds.pop(), _strict(lambda *found: pick(found))(
            *(node for _, node in args)
        )
