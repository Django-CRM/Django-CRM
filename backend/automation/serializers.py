from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from automation.capture import BUTTON, DATE, SCHEDULE
from automation.limits import MAX_ANSWER
from automation.models import AutomationRule, AutomationRun
from automation.objects import switched_off_module
from automation.validation import new_task_step_errors, validate_rule

# What `validate_rule` reads; a partial update is checked with the rest of the rule.
RULE_KEYS = ("object_key", "trigger", "match", "conditions", "actions")


class RuleOwnerSerializer(serializers.Serializer):
    """Response-only: `RuleSerializer.owner`."""

    id = serializers.CharField()
    name = serializers.CharField()


class AutomationStepSerializer(serializers.Serializer):
    """Response-only: one step of a run or of a try (`engine._step`)."""

    action = serializers.IntegerField()
    type = serializers.CharField(allow_null=True)
    status = serializers.CharField(help_text="planned, done, undone, failed or skipped")
    text = serializers.CharField()


@extend_schema_field(AutomationStepSerializer(many=True))
class _StepsField(serializers.JSONField):
    """`AutomationRun.steps` as ModelSerializer builds it, typed in the schema."""


class RunTriggeredBySerializer(serializers.Serializer):
    """Response-only: `RunSerializer.triggered_by`."""

    id = serializers.CharField()
    rule_name = serializers.CharField()


class ButtonQuerySerializer(serializers.Serializer):
    object = serializers.CharField(max_length=64)
    record = serializers.UUIDField()


class ClickSerializer(serializers.Serializer):
    record_id = serializers.UUIDField()
    answer = serializers.CharField(
        max_length=MAX_ANSWER, required=False, allow_blank=True, default=""
    )


class ButtonSerializer(serializers.Serializer):
    """Response-only: one button of a record (`views._button`)."""

    id = serializers.CharField()
    label = serializers.CharField()
    confirm = serializers.BooleanField()
    ask = serializers.CharField(allow_null=True)


class RuleSerializer(serializers.ModelSerializer):
    """A rule as an admin edits it. Takes the org as `context["org"]`.

    `org`, `owner`, `switched_on_at`, `paused_reason` and
    `last_failure_notice_at` are set by the server and never read from input.
    """

    owner = serializers.SerializerMethodField()

    class Meta:
        model = AutomationRule
        fields = (
            "id",
            "name",
            "object_key",
            "trigger",
            "match",
            "conditions",
            "actions",
            "is_active",
            "position",
            "stop_processing",
            "wait_hours",
            "owner",
            "switched_on_at",
            "paused_reason",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "switched_on_at",
            "paused_reason",
            "created_at",
            "updated_at",
        )

    @extend_schema_field(RuleOwnerSerializer(allow_null=True))
    def get_owner(self, rule) -> dict | None:
        owner = rule.owner
        if owner is None:
            return None
        return {"id": str(owner.id), "name": owner.user.name}

    def validate(self, attrs):
        self._check_wait(attrs)
        # A rule that broke after saving must still be renamed or switched off.
        if (
            self.instance is not None
            and not set(RULE_KEYS) & set(attrs)
            and attrs.get("is_active") is not True
        ):
            return attrs
        current = self.instance or AutomationRule()
        if self._parked_on_off_module(current, attrs):
            return attrs
        org = self.context["org"]
        rule = {key: attrs.get(key, getattr(current, key)) for key in RULE_KEYS}
        errors = validate_rule(org, rule)
        if "actions" in attrs:
            refused = new_task_step_errors(org, attrs["actions"], current.actions)
            for path, messages in refused.items():
                errors.setdefault(path, []).extend(messages)
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def _check_wait(self, attrs):
        current = self.instance or AutomationRule()
        trigger = attrs.get("trigger", current.trigger)
        event = trigger.get("event") if isinstance(trigger, dict) else None
        if attrs.get("wait_hours", current.wait_hours) and event in (
            BUTTON,
            DATE,
            SCHEDULE,
        ):
            raise serializers.ValidationError(
                {"wait_hours": ["Only a rule set off by a change can wait."]}
            )

    def _parked_on_off_module(self, current, attrs):
        """A stored rule on an off module, saved with none of its rule fields.

        Its fields cannot be checked while the module is off and it lists as
        Paused, so a switch-on or a rename goes through. Any rule field in the
        PATCH is validated and refused with the module message.
        """
        return (
            self.instance is not None
            and not set(RULE_KEYS) & set(attrs)
            and switched_off_module(self.context["org"], current.object_key) is not None
        )

    def create(self, validated_data):
        return super().create({**validated_data, "org": self.context["org"]})


class RuleRowSerializer(RuleSerializer):
    """Response-only: one row of the rule list, a rule with its status."""

    status = serializers.CharField(
        read_only=True, help_text="off, paused, over_limit, needs_attention or on"
    )
    status_text = serializers.CharField(read_only=True)
    failures_7d = serializers.IntegerField(read_only=True)
    runs_7d = serializers.IntegerField(read_only=True)
    waiting = serializers.IntegerField(
        read_only=True, help_text="Records the rule is waiting to act on"
    )

    class Meta(RuleSerializer.Meta):
        fields = (
            *RuleSerializer.Meta.fields,
            "status",
            "status_text",
            "failures_7d",
            "runs_7d",
            "waiting",
        )


class RunSerializer(serializers.ModelSerializer):
    """One run as the rule's history shows it. Read only."""

    triggered_by = serializers.SerializerMethodField()
    clicked_by = serializers.SerializerMethodField()
    steps = _StepsField(read_only=True, style={"base_template": "textarea.html"})

    class Meta:
        model = AutomationRun
        fields = (
            "id",
            "created_at",
            "record_id",
            "record_name",
            "object_key",
            "status",
            "reason",
            "steps",
            "skipped_count",
            "depth",
            "answer",
            "triggered_by",
            "clicked_by",
        )
        read_only_fields = fields[:-2]

    @extend_schema_field(RunTriggeredBySerializer(allow_null=True))
    def get_triggered_by(self, run) -> dict | None:
        cause = run.triggered_by
        if cause is None:
            return None
        return {"id": str(cause.id), "rule_name": cause.rule.name}

    @extend_schema_field(RuleOwnerSerializer(allow_null=True))
    def get_clicked_by(self, run) -> dict | None:
        person = run.clicked_by
        if person is None:
            return None
        return {"id": str(person.id), "name": person.user.name}
