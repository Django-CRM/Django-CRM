"""Shared keys and searches that could reach past the org they started in."""

import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.cache import cache

from common.account_deletion import _clean_audit_log
from common.audit_log import SecurityAuditLog
from common.models import Org, User
from invoices import pdf


@pytest.mark.django_db
def test_deleting_an_account_keeps_longer_addresses_in_the_log():
    org = Org.objects.create(name="Org A")
    smith = User.objects.create_user(email="smith@example.com", password="x")

    def logged(address):
        return SecurityAuditLog.objects.create(
            org=org,
            event_type="LOGIN_FAILURE",
            success=False,
            description=f"Failed login for {address}.",
            metadata={"email": address, "name": smith.name},
        )

    others = ["johnsmith@example.com", "a.smith@example.com", "smith@example.com.au"]
    kept = [(address, logged(address)) for address in others]
    gone = logged("Smith@example.com")
    _clean_audit_log(smith, smith.email, smith.name)
    for address, row in kept:
        row.refresh_from_db()
        assert row.description == f"Failed login for {address}."
        assert row.metadata["email"] == address
    gone.refresh_from_db()
    assert "example.com" not in gone.description + gone.metadata["email"]


def test_a_template_too_heavy_in_one_org_still_works_in_another():
    cache.clear()
    ours, theirs = (
        SimpleNamespace(pk=n, org_id=n, template_html="<h1>x</h1>", template_css="")
        for n in (1, 2)
    )
    slow = subprocess.TimeoutExpired("x", 15)
    with patch.object(pdf.subprocess, "run", side_effect=slow):
        with pytest.raises(pdf.PdfRefused):
            pdf._render_apart("<p>huge</p>", "", theirs)
    good = SimpleNamespace(returncode=0, stdout=b"%PDF-1.7", stderr=b"")
    with patch.object(pdf.subprocess, "run", return_value=good):
        assert pdf._render_apart("<p>small</p>", "", ours) == b"%PDF-1.7"
        with pytest.raises(pdf.PdfRefused):
            pdf._render_apart("<p>small</p>", "", theirs)
    cache.clear()
