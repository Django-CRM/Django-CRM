"""Automation rules, a record of each time one ran, and per-action rotation state."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from automation.capture import DATE, SCHEDULE
from automation.limits import MAX_WAIT_HOURS
from common.base import BaseOrgModel
from common.models import Org

ALL = "all"
ANY = "any"
MATCH_MODES = ((ALL, "All"), (ANY, "Any"))

DONE = "done"
FAILED = "failed"
SKIPPED = "skipped"
RUN_STATUSES = ((DONE, "Done"), (FAILED, "Failed"), (SKIPPED, "Skipped"))


class AutomationRule(BaseOrgModel):
    name = models.CharField(max_length=120)
    object_key = models.CharField(max_length=64)
    # {"event": see `automation.capture`, "field": str | None, "to": value | None}
    trigger = models.JSONField(default=dict)
    match = models.CharField(max_length=3, choices=MATCH_MODES, default=ALL)
    conditions = models.JSONField(default=list)
    actions = models.JSONField(default=list)
    is_active = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)
    stop_processing = models.BooleanField(default=False, db_default=False)
    # Hours between the change and the actions; null acts at once.
    wait_hours = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(MAX_WAIT_HOURS)],
    )
    owner = models.ForeignKey(
        "common.Profile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="automation_rules",
    )
    switched_on_at = models.DateTimeField(null=True, blank=True)
    paused_reason = models.CharField(max_length=32, blank=True, default="")
    last_failure_notice_at = models.DateTimeField(null=True, blank=True)
    # How far a scheduled rule has got: the org's day it last looked at records,
    # and the last one it looked at, or null once that day is finished.
    swept_on = models.DateField(null=True, blank=True)
    swept_to = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "automation_rule"
        ordering = ("position", "created_at")
        # Restated: a subclass Meta replaces BaseOrgModel's, index included.
        indexes = [
            models.Index(fields=["org", "-created_at"]),
            models.Index(fields=["org", "is_active", "object_key", "position"]),
        ]

    # Rules `engine.run_due` runs, rather than a change to a record.
    TIMED = Q(wait_hours__isnull=False) | Q(trigger__event__in=[DATE, SCHEDULE])

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # After the row, so `tasks.run_waiting_rules` cannot miss it.
        if self.wait_hours or self.trigger.get("event") in (DATE, SCHEDULE):
            Org.objects.filter(pk=self.org_id, has_timed_rules=False).update(
                has_timed_rules=True
            )

    def __str__(self):
        return self.name


class ValidationRule(BaseOrgModel):
    """A record that must not be saved, and what to say. See `automation.save_rules`."""

    name = models.CharField(max_length=120)
    object_key = models.CharField(max_length=64)
    match = models.CharField(max_length=3, choices=MATCH_MODES, default=ALL)
    conditions = models.JSONField(default=list)
    message = models.CharField(max_length=200)
    # The catalogue field the message is shown on, or blank for the whole form.
    field = models.CharField(max_length=80, blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "validation_rule"
        ordering = ("object_key", "created_at")
        # Restated: a subclass Meta replaces BaseOrgModel's, index included.
        indexes = [
            models.Index(fields=["org", "-created_at"]),
            models.Index(fields=["org", "is_active", "object_key"]),
        ]

    def __str__(self):
        return self.name


class ScoringRule(BaseOrgModel):
    """Points a lead gets while its conditions hold. See `automation.scoring`."""

    name = models.CharField(max_length=120)
    match = models.CharField(max_length=3, choices=MATCH_MODES, default=ALL)
    conditions = models.JSONField(default=list)
    points = models.SmallIntegerField()
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "scoring_rule"
        ordering = ("created_at",)
        # Restated: a subclass Meta replaces BaseOrgModel's, index included.
        indexes = [models.Index(fields=["org", "-created_at"])]

    def __str__(self):
        return self.name


class AutomationRun(BaseOrgModel):
    rule = models.ForeignKey(
        AutomationRule, on_delete=models.CASCADE, related_name="runs"
    )
    object_key = models.CharField(max_length=64)
    record_id = models.UUIDField()
    record_name = models.CharField(max_length=255)
    status = models.CharField(max_length=8, choices=RUN_STATUSES)
    reason = models.CharField(max_length=255, blank=True, default="")
    chain_id = models.UUIDField()
    depth = models.PositiveSmallIntegerField(default=1)
    triggered_by = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True
    )
    # [{"action": int, "type": str, "status": "done" | "undone" | "failed" | "skipped",
    #   "text": str}]; "undone" was applied, then rolled back with its failed rule.
    steps = models.JSONField(default=list)
    # Set on a run a button started: who clicked it and what they answered.
    clicked_by = models.ForeignKey(
        "common.Profile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    answer = models.CharField(max_length=500, blank=True, default="", db_default="")
    skipped_count = models.PositiveIntegerField(default=0)
    window_start = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "automation_run"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["org", "-created_at"]),
            models.Index(fields=["rule", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["rule", "window_start"],
                condition=Q(status=SKIPPED),
                name="uniq_automation_skip_window",
            )
        ]

    def __str__(self):
        return f"{self.rule_id} {self.status}"


class AutomationWait(BaseOrgModel):
    """A record a rule with `wait_hours` will act on at `due_at`, if it still
    matches then. One per rule and record: set off again, the wait starts over."""

    rule = models.ForeignKey(
        AutomationRule, on_delete=models.CASCADE, related_name="waits"
    )
    record_id = models.UUIDField()
    due_at = models.DateTimeField()
    # The old values the change replaced, which `was` conditions read.
    previous = models.JSONField(default=dict)
    depth = models.PositiveSmallIntegerField(default=1)
    triggered_by = models.ForeignKey(
        AutomationRun, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        db_table = "automation_wait"
        ordering = ("due_at",)
        indexes = [
            models.Index(fields=["org", "-created_at"]),
            models.Index(fields=["org", "due_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["rule", "record_id"], name="uniq_automation_wait"
            )
        ]

    def __str__(self):
        return f"{self.rule_id} {self.due_at}"


class AutomationRotation(BaseOrgModel):
    rule = models.ForeignKey(AutomationRule, on_delete=models.CASCADE)
    action_index = models.PositiveSmallIntegerField()
    next_index = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "automation_rotation"
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["org", "-created_at"])]
        constraints = [
            models.UniqueConstraint(
                fields=["rule", "action_index"], name="uniq_automation_rotation"
            )
        ]
