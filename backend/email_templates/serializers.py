from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from common.permissions import may_configure
from email_templates.fields import fill, unknown_fields
from email_templates.models import EmailTemplate

ADMINS_SHARE = "Only admins can share a template with everyone."


class FilledEmailSerializer(serializers.Serializer):
    """Response-only: a template filled in for the person asked about."""

    to = serializers.CharField()
    subject = serializers.CharField()
    body = serializers.CharField()
    missing = serializers.ListField(child=serializers.CharField())


class EmailTemplateSerializer(serializers.ModelSerializer):
    """`context` needs `profile`; `person` is `(email, values)` when the list
    was asked for one."""

    shared = serializers.BooleanField(required=False)
    can_edit = serializers.SerializerMethodField()
    filled = serializers.SerializerMethodField()

    class Meta:
        model = EmailTemplate
        fields = (
            "id",
            "name",
            "subject",
            "body",
            "shared",
            "can_edit",
            "filled",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def to_representation(self, instance):
        instance.shared = instance.owner_id is None
        return super().to_representation(instance)

    def get_can_edit(self, obj) -> bool:
        return obj.owner_id is not None or may_configure(self.context["profile"])

    @extend_schema_field(FilledEmailSerializer(allow_null=True))
    def get_filled(self, obj):
        person = self.context.get("person")
        return fill(obj, *person) if person else None

    def _known(self, value):
        unknown = unknown_fields(value)
        if unknown:
            raise serializers.ValidationError(
                f"{', '.join(unknown)} cannot be filled in. Check the spelling."
            )
        return value

    def validate_subject(self, value):
        return self._known(" ".join(value.split()))

    def validate_body(self, value):
        return self._known(value)

    def validate_shared(self, value):
        if value and not may_configure(self.context["profile"]):
            raise serializers.ValidationError(ADMINS_SHARE)
        return value

    def _owner(self, validated_data, default):
        shared = validated_data.pop("shared", default)
        return None if shared else self.context["profile"]

    def create(self, validated_data):
        profile = self.context["profile"]
        owner = self._owner(validated_data, False)
        return EmailTemplate.objects.create(
            org=profile.org, owner=owner, **validated_data
        )

    def update(self, instance, validated_data):
        instance.owner = self._owner(validated_data, instance.owner_id is None)
        return super().update(instance, validated_data)
