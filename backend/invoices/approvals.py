"""Approval of an estimate before it is sent.

An admin's `EstimateApprovalRule` says which estimates need a second person: a
discount at or over a share, a total at or over an amount, both together, or
every estimate. Each matching rule needs its own approval, so two rules are
two approvals asked for at once. `refusal` is the gate, asked by both ways an
estimate leaves the team: sending it, and raising an invoice from one that was
never sent.

An approval is for the prices it was given for. It stores `fingerprint` of the
account, currency, lines, discount and tax; once any of those change it no
longer counts, and a request nobody has decided can no longer be approved.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from decimal import ROUND_DOWN, Decimal

from django.db import models
from django.db.models import Q

from common.base import BaseModel
from common.models import Org, Profile
from common.permissions import is_manager, is_org_admin, is_theirs
from common.utils import CURRENCY_CODES

APPROVER_ROLE_CHOICES = (("ADMIN", "Admin"), ("MANAGER", "Manager"))

STATE_CHOICES = (
    ("pending", "Pending"),
    ("approved", "Approved"),
    ("rejected", "Rejected"),
    ("cancelled", "Cancelled"),
)


class EstimateApprovalRule(BaseModel):
    """Which estimates need approval, and from whom. A blank condition matches
    every estimate; two conditions must both hold."""

    org = models.ForeignKey(
        Org, on_delete=models.CASCADE, related_name="estimate_approval_rules"
    )
    name = models.CharField(max_length=128)
    min_discount_percent = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True
    )
    min_total = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    # Set with `min_total`: an estimate in another currency does not match,
    # as there are no exchange rates to compare it by.
    currency = models.CharField(
        max_length=3, choices=CURRENCY_CODES, blank=True, default=""
    )
    approver_role = models.CharField(
        max_length=16, choices=APPROVER_ROLE_CHOICES, default="ADMIN"
    )
    approvers = models.ManyToManyField(
        Profile, blank=True, related_name="estimate_approval_rules"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "estimate_approval_rule"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["org", "is_active"], name="est_appr_rule_org_idx")
        ]

    def __str__(self):
        return self.name

    def matches(self, estimate) -> bool:
        if (
            self.min_discount_percent is not None
            and discount_share(estimate) < self.min_discount_percent
        ):
            return False
        return self.min_total is None or (
            estimate.currency == self.currency
            and _figures(estimate)[2] >= self.min_total
        )


class EstimateApproval(BaseModel):
    """One request: an estimate, at its prices when asked, under one rule."""

    org = models.ForeignKey(
        Org, on_delete=models.CASCADE, related_name="estimate_approvals"
    )
    estimate = models.ForeignKey(
        "invoices.Estimate", on_delete=models.CASCADE, related_name="approvals"
    )
    rule = models.ForeignKey(
        EstimateApprovalRule, on_delete=models.PROTECT, related_name="requests"
    )
    fingerprint = models.CharField(max_length=64)
    requested_by = models.ForeignKey(
        Profile, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    approver = models.ForeignKey(
        Profile, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    state = models.CharField(max_length=16, choices=STATE_CHOICES, default="pending")
    note = models.TextField(blank=True, default="")
    decision_note = models.TextField(blank=True, default="")
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "estimate_approval"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["org", "state"], name="est_appr_org_state_idx"),
        ]

    def __str__(self):
        return f"{self.estimate_id} {self.state}"

    def can_be_acted_on_by(self, profile) -> bool:
        """Whether ``profile`` is one of the people this rule asks. An app
        member is not: approving is a person's decision."""
        if profile.is_app:
            return False
        if any(p.pk == profile.pk for p in self.rule.approvers.all()):
            return True
        if self.rule.approver_role == "ADMIN":
            return is_org_admin(profile)
        return is_manager(profile) and is_theirs(profile, self.estimate)

    def can_be_cancelled_by(self, profile) -> bool:
        return self.requested_by_id == profile.pk or is_org_admin(profile)


def _figures(estimate):
    """``(list price, price after every discount, total)`` from the lines as
    they are now, not from the stored totals a line edit may not have reached."""
    from invoices.models import document_totals, line_gross

    lines = estimate.line_items.all()
    gross = sum((line_gross(i.quantity, i.unit_price) for i in lines), Decimal("0"))
    subtotal = sum((i.net_amount for i in lines), Decimal("0"))
    discount, _tax, total = document_totals(
        subtotal, estimate.discount_type, estimate.discount_value, estimate.tax_rate
    )
    return gross, subtotal - discount, total


def discount_share(estimate) -> Decimal:
    """What the line and document discounts take off the list price, in %."""
    gross, net, _total = _figures(estimate)
    if gross <= 0:
        return Decimal("0")
    return (gross - net) * 100 / gross


def discount_label(estimate) -> str:
    """`discount_share` to one decimal, rounded down so it never reads as
    having reached a limit it has not."""
    return str(discount_share(estimate).quantize(Decimal("0.1"), ROUND_DOWN))


def fingerprint(estimate) -> str:
    """Changes when anything an approver agreed to does."""

    def number(value):
        return f"{Decimal(value or 0):.2f}"

    priced = [
        str(estimate.account_id),
        estimate.currency,
        estimate.discount_type,
        number(estimate.discount_value),
        number(estimate.tax_rate),
        sorted(
            [
                str(i.product_id or ""),
                i.name or "",
                i.description,
                number(i.quantity),
                number(i.unit_price),
                i.discount_type,
                number(i.discount_value),
            ]
            for i in estimate.line_items.all()
        ),
    ]
    return hashlib.sha256(json.dumps(priced).encode()).hexdigest()


def _needs_a_look(estimate) -> bool:
    """Whether the client has not been given this estimate yet. Its prices are
    fixed from the first send, so a later send or invoice repeats them. A Draft
    past its date is moved to Expired unsent, so the status alone is not it."""
    return estimate.sent_at is None and estimate.status in ("Draft", "Expired")


def standing(estimates, org) -> dict:
    """``{estimate id: {"state", "rules"}}`` for each unsent estimate a rule
    matches. A fixed number of queries for any number of estimates.

    ``state`` is the one thing left to do: ``rejected`` or ``needed`` (ask),
    ``pending`` (wait) or ``approved`` (send).
    """
    waiting = [e for e in estimates if _needs_a_look(e)]
    if not waiting:
        return {}
    rules = list(EstimateApprovalRule.objects.filter(org=org, is_active=True))
    if not rules:
        return {}
    models.prefetch_related_objects(waiting, "line_items")
    matched = {
        e.pk: hits for e in waiting if (hits := [r for r in rules if r.matches(e)])
    }
    asked = defaultdict(list)
    for row in EstimateApproval.objects.filter(estimate_id__in=matched).exclude(
        state="cancelled"
    ):
        asked[row.estimate_id, row.rule_id, row.fingerprint].append(row)

    result = {}
    for estimate in waiting:
        if estimate.pk not in matched:
            continue
        prices = fingerprint(estimate)
        rows = [
            _rule_standing(rule, asked[estimate.pk, rule.pk, prices])
            for rule in matched[estimate.pk]
        ]
        states = {row["state"] for row in rows}
        result[estimate.pk] = {
            "state": next(
                s for s in ("rejected", "needed", "pending", "approved") if s in states
            ),
            "rules": rows,
        }
    return result


def _rule_standing(rule, requests):
    """``requests`` are at the current prices, newest first."""
    states = [r.state for r in requests]
    if "approved" in states:
        state = "approved"
    else:
        state = states[0] if states else "needed"
    return {
        "id": str(rule.pk),
        "name": rule.name,
        "state": state,
        "reason": requests[0].decision_note if state == "rejected" else "",
    }


def refusal(estimate, action):
    """Why ``estimate`` may not be sent or invoiced yet, or None."""
    current = standing([estimate], estimate.org).get(estimate.pk)
    if current is None or current["state"] == "approved":
        return None
    names = ", ".join(r["name"] for r in current["rules"] if r["state"] != "approved")
    return f"This estimate needs approval before it can be {action} (rule: {names})."


def people_to_ask(approval):
    """The active people who may decide ``approval``: never its requester."""
    rule = approval.rule
    role = Q(role=rule.approver_role)
    if rule.approver_role == "ADMIN":
        role |= Q(user__is_superuser=True)
    pool = (
        Profile.objects.filter(
            role | Q(pk__in=rule.approvers.values("pk")),
            org_id=approval.org_id,
            is_active=True,
            user__is_active=True,
            is_app=False,
        )
        .exclude(pk=approval.requested_by_id)
        .select_related("user", "org")
        .distinct()
    )
    return [p for p in pool if approval.can_be_acted_on_by(p)]
