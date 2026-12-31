"""The `%field%` words an email template may carry, and filling them in."""

import re

_FIELD = re.compile(r"%([a-zA-Z_][a-zA-Z0-9_]*)%")

# What the editors list, in order.
FIELDS = (
    ("first_name", "Their first name"),
    ("last_name", "Their last name"),
    ("full_name", "Their full name"),
    ("company_name", "Their company"),
    ("my_name", "Your name"),
    ("my_email", "Your email"),
    ("org_name", "Your organization's name"),
)
NAMES = frozenset(name for name, _ in FIELDS)


def unknown_fields(text):
    found = dict.fromkeys(_FIELD.findall(text))
    return [f"%{name}%" for name in found if name not in NAMES]


def _one_line(value):
    return " ".join(str(value or "").split())


def _values(person, company, profile):
    first, last = _one_line(person.first_name), _one_line(person.last_name)
    return {
        "first_name": first,
        "last_name": last,
        "full_name": f"{first} {last}".strip(),
        "company_name": _one_line(company),
        "my_name": _one_line(profile.user.name),
        "my_email": profile.user.email,
        "org_name": _one_line(profile.org.name),
    }


def lead_values(lead, profile):
    return _values(lead, lead.company_name, profile)


def contact_values(contact, profile):
    account = contact.account
    return _values(contact, account.name if account else contact.organization, profile)


def fill(template, to, values):
    """The email for one person. `missing` names the fields that came out
    empty, so whoever sends it knows to look."""
    text = f"{template.subject}\n{template.body}"
    used = [name for name in dict.fromkeys(_FIELD.findall(text)) if name in values]

    def swap(match):
        return values.get(match.group(1), match.group(0))

    return {
        "to": to or "",
        "subject": _FIELD.sub(swap, template.subject),
        "body": _FIELD.sub(swap, template.body),
        "missing": [f"%{name}%" for name in used if not values[name]],
    }
