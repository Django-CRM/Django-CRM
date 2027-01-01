"""What a client has to get right to sign an estimate: the code emailed to the
estimate's own address, and the text being the text they read.

The code is kept hashed on the estimate itself (`Estimate.signing_secret`), so
the row lock the public views already hold also counts wrong guesses one at a
time.
"""

import hashlib
import json
import secrets
from datetime import datetime, timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone

CODE_TTL = timedelta(minutes=10)
MAX_ATTEMPTS = 5
MAX_PER_HOUR = 5
MAX_PER_DAY = 10

WRONG_CODE = "That code is not right or has expired. Check it, or ask for a new one."
CODE_NEEDED = "Enter the code we emailed to confirm your email address."
TOO_MANY_CODES = "Too many codes were sent for this estimate. Please try again later."
CHANGED = (
    "This estimate was changed after you opened it. Please read it again before "
    "you accept."
)


def confirm_address(estimate):
    """The address a code goes to before this estimate can be accepted, or ""
    when none is asked for: the org has it off, or the estimate has no address
    (a link shared by hand)."""
    return estimate.recipient_email if estimate.org.confirm_signer_email else ""


def masked(email):
    """`d•••@buyer.example`: enough for its owner to know where to look."""
    name, _, domain = email.partition("@")
    return f"{name[:1]}•••@{domain}" if domain else ""


def fingerprint(body):
    """Names the text a client is shown, so accepting can refuse a changed one.
    `body` is the public payload; what accepting itself changes is left out."""
    shown = {
        key: value
        for key, value in body.items()
        if key not in ("status", "acceptance", "template", "version")
    }
    text = json.dumps(shown, sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()


def _sent_since(secret, age):
    since = timezone.now() - age
    return [at for at in secret.get("sent", []) if datetime.fromisoformat(at) > since]


def new_code(estimate):
    """A fresh code for ``estimate``, or None when it has had too many. Replaces
    the one before. The caller holds the row lock and sends the code."""
    secret = estimate.signing_secret or {}
    sent = _sent_since(secret, timedelta(days=1))
    if (
        len(sent) >= MAX_PER_DAY
        or len(_sent_since(secret, timedelta(hours=1))) >= MAX_PER_HOUR
    ):
        return None
    code = f"{secrets.randbelow(10**6):06d}"
    now = timezone.now()
    estimate.signing_secret = {
        "code": make_password(code),
        "email": confirm_address(estimate),
        "expires": (now + CODE_TTL).isoformat(),
        "attempts": 0,
        "sent": [*sent, now.isoformat()],
    }
    estimate.save(update_fields=["signing_secret"])
    return code


def code_is_right(estimate, code):
    """Whether ``code`` is the live one for the estimate's address as it is now.
    A wrong guess is counted, and the code is spent after `MAX_ATTEMPTS`. The
    caller holds the row lock."""
    secret = estimate.signing_secret or {}
    if (
        not secret.get("code")
        or secret["email"] != confirm_address(estimate)
        or datetime.fromisoformat(secret["expires"]) <= timezone.now()
    ):
        return False
    if check_password(code, secret["code"]):
        return True
    secret["attempts"] += 1
    if secret["attempts"] >= MAX_ATTEMPTS:
        secret["code"] = ""
    estimate.signing_secret = secret
    estimate.save(update_fields=["signing_secret"])
    return False
