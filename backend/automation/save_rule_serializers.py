from rest_framework import serializers

from automation.limits import MAX_VALIDATION_RULES
from automation.models import ValidationRule
from automation.validation import validate_save_rule

# What `validate_save_rule` reads; a partial update is checked with the rest.
CHECKED = ("object_key", "match", "conditions", "field")


class ValidationRuleSerializer(serializers.ModelSerializer):
    """A validation rule as an admin edits it. Takes the org as `context["org"]`."""

    problem = serializers.SerializerMethodField(
        help_text="Why the rule is skipped while switched on, or null"
    )

    class Meta:
        model = ValidationRule
        fields = (
            "id",
            "name",
            "object_key",
            "match",
            "conditions",
            "message",
            "field",
            "is_active",
            "problem",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_problem(self, rule) -> str | None:
        errors = validate_save_rule(
            rule.org, {name: getattr(rule, name) for name in CHECKED}
        )
        return next(iter(errors.values()))[0] if errors else None

    def validate(self, attrs):
        org, current = self.context["org"], self.instance
        if current is not None and attrs.get("object_key", current.object_key) != (
            current.object_key
        ):
            raise serializers.ValidationError(
                {"object_key": ["A rule stays on its kind of record."]}
            )
        # A rule that broke after saving must still be renamed or switched off.
        if (
            current is not None
            and not set(CHECKED) & set(attrs)
            and attrs.get("is_active") is not True
        ):
            return attrs
        current = current or ValidationRule()
        errors = validate_save_rule(
            org, {name: attrs.get(name, getattr(current, name)) for name in CHECKED}
        )
        if errors:
            raise serializers.ValidationError(errors)
        if (
            self.instance is None
            and ValidationRule.objects.filter(
                org=org, object_key=attrs["object_key"]
            ).count()
            >= MAX_VALIDATION_RULES
        ):
            raise serializers.ValidationError(
                {
                    "object_key": [
                        f"At most {MAX_VALIDATION_RULES} rules on one kind of record."
                    ]
                }
            )
        return attrs

    def create(self, validated_data):
        return super().create({**validated_data, "org": self.context["org"]})
