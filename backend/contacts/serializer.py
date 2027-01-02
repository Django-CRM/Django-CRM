from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from accounts.access import has_account_access
from common.client_version import is_legacy_phone
from common.email_match import fold_email
from common.marketing_consent import ConsentStampMixin
from common.serializer import (
    OrganizationSerializer,
    ProfileSerializer,
    TeamsSerializer,
)
from contacts.email_access import email_change_refusal
from contacts.models import Contact
from leads.campaigns import CampaignTagsField
from leads.source_rules import check_source

# Note: Removed unused serializer properties that were computed but never used by frontend:
# - get_team_users, get_team_and_assigned_users, get_assigned_users_not_in_teams
# - created_on_arrow (frontend computes its own humanized timestamps)


class ContactAccountRefSerializer(serializers.Serializer):
    """An account a contact is linked to, as `ContactSerializer` names it."""

    id = serializers.UUIDField()
    name = serializers.CharField()


class ContactSerializer(serializers.ModelSerializer):
    """Serializer for reading Contact data"""

    campaign_tags = CampaignTagsField()
    teams = TeamsSerializer(read_only=True, many=True)
    assigned_to = ProfileSerializer(read_only=True, many=True)
    org = OrganizationSerializer()
    account_detail = serializers.SerializerMethodField()
    linked_accounts = serializers.SerializerMethodField()

    @extend_schema_field(ContactAccountRefSerializer(allow_null=True))
    def get_account_detail(self, obj):
        """The `account` FK, resolved to something a page can print.

        The bare field is a UUID, so every caller that wanted to show which
        company somebody works for had to either fetch the account separately
        or fall back to `organization` -- which is free text and is frequently
        a *different* company from the linked one.
        """
        if not obj.account_id:
            return None
        return {"id": str(obj.account.id), "name": obj.account.name}

    @extend_schema_field(ContactAccountRefSerializer(many=True))
    def get_linked_accounts(self, obj):
        """Membership of `Account.contacts`, which is the other account link.

        A Contact is joined to an Account twice over: this many-to-many, and
        the `account` FK the model calls "primary". They are independent, and
        in practice it is this one that carries the data -- the accounts page
        builds its people list from it. A caller that reads only the FK shows
        nobody an account; one that reads only the M2M cannot say which of two
        or three is the main one. Both are published so the choice is the
        reader's and is made in the open.
        """
        return [
            {"id": str(account.id), "name": account.name}
            for account in obj.account_contacts.all()
        ]

    class Meta:
        model = Contact
        fields = (
            "id",
            # Core Contact Information
            "first_name",
            "last_name",
            "email",
            "phone",
            "phone_e164",
            # Where the person came from
            "source",
            "source_detail",
            "source_ref",
            "campaign_tags",
            # Professional Information
            "organization",
            "title",
            "department",
            # Communication Preferences
            "do_not_call",
            "marketing_consent",
            "marketing_consent_at",
            "marketing_consent_source",
            "linkedin_url",
            # Address
            "address_line",
            "city",
            "state",
            "postcode",
            "country",
            # Assignment
            "assigned_to",
            "teams",
            # Tags
            "tags",
            # Notes
            "description",
            # System
            "created_by",
            "created_at",
            "updated_at",
            "is_active",
            "org",
            "account",
            "account_detail",
            "linked_accounts",
            # Per-org custom fields (validated via common.custom_fields)
            "custom_fields",
        )
        read_only_fields = ("phone_e164",)


class ContactPickerSerializer(serializers.ModelSerializer):
    """A contact as an option in a form's contact select.

    The `contacts_list` catalogues on `/api/cases/`, `/api/opportunities/` and
    `/api/tasks/` used the full `ContactSerializer`, one row per contact in
    reach, each with its email, phone, address, notes and assignees. The web
    builds the option label from the name and mobile does not read them at
    all. The twin of `accounts.serializer.AccountPickerSerializer`.
    """

    class Meta:
        model = Contact
        fields = ("id", "first_name", "last_name")


class ContactLinkSerializer(ContactPickerSerializer):
    """A person linked to a ticket, deal or task: the picker's name, plus email.

    Those records nested the full `ContactSerializer`, so opening one handed
    over every linked person's phone, address and notes, contact access or
    not. The clients read the name and the email (mobile's deal screen shows
    it; its ticket model and the web's task page fall back to it when the
    name is blank), and the rest is on `/api/contacts/<id>/`.
    """

    class Meta(ContactPickerSerializer.Meta):
        fields = ContactPickerSerializer.Meta.fields + ("email",)


class CreateContactSerializer(ConsentStampMixin, serializers.ModelSerializer):
    """Serializer for creating/updating Contact data"""

    def __init__(self, *args, **kwargs):
        request_obj = kwargs.pop("request_obj", None)
        super().__init__(*args, **kwargs)
        # Always defined, so that a caller who forgets `request_obj` gets a
        # refusal from the org checks below rather than an AttributeError --
        # or, worse, a check that quietly passes because there was nothing to
        # compare against.
        self.org = request_obj.profile.org if request_obj else None
        self.profile = request_obj.profile if request_obj else None
        self.legacy_phone = is_legacy_phone(request_obj)
        # An id that matches no account at all reads the same as one the
        # caller may not open; see `validate_account`.
        self.fields["account"].error_messages["does_not_exist"] = "No such account."

    def validate_source(self, value):
        try:
            return check_source(
                value,
                self.org,
                getattr(self.instance, "source", None),
                self.legacy_phone,
            )
        except ValueError as exc:
            raise serializers.ValidationError(str(exc))

    def validate_account(self, account):
        """An account the caller may not open is not a valid link.

        `account` is a plain ModelSerializer field, so DRF resolved it against
        `Account.objects.all()` -- every account in the database, not the ones
        this org can see. Passing a stranger's UUID attached one org's contact
        to another org's account and returned 200. Row-level security stops
        that in a correctly configured deployment, because the lookup runs
        under the tenant policy; it did not stop it here, where the dev role is
        a superuser. The org filter is the contract either way.

        Nor is an account in this org that the caller may not open. Linking a
        contact to one hands the contact to that account's assignees (see
        `contacts.access.has_contact_access`), so a member could push a person
        into a company they cannot see. The rule is `has_account_access`, the
        one the account detail view applies, and an unknown id, another org's
        account and a hidden one all get the same message, so a response never
        confirms that a hidden account exists.

        The account the contact is already linked to is kept whoever saves.
        The caller's form never had a choice about it, and re-sending it (the
        mobile form always does) is not a new link.
        """
        if account is None:
            return account
        if self.instance is not None and account.id == self.instance.account_id:
            return account
        if (
            self.org is None
            or account.org_id != self.org.id
            or not has_account_access(self.profile, account)
        ):
            raise serializers.ValidationError("No such account.")
        return account

    def validate_email(self, email):
        if (
            self.instance
            and self.profile
            and fold_email(email) != fold_email(self.instance.email)
        ):
            refusal = email_change_refusal(self.profile, self.instance)
            if refusal:
                raise serializers.ValidationError(refusal)
        if email:
            if self.instance:
                if (
                    Contact.objects.filter(email__iexact=email, org=self.org)
                    .exclude(id=self.instance.id)
                    .exists()
                ):
                    raise serializers.ValidationError(
                        "Contact already exists with this email"
                    )
            else:
                if Contact.objects.filter(email__iexact=email, org=self.org).exists():
                    raise serializers.ValidationError(
                        "Contact already exists with this email"
                    )
        return email

    class Meta:
        model = Contact
        fields = (
            # Core Contact Information
            "first_name",
            "last_name",
            "email",
            "phone",
            "source",
            "source_detail",
            "source_ref",
            # Professional Information
            "organization",
            "title",
            "department",
            # Communication Preferences
            "do_not_call",
            "marketing_consent",
            "linkedin_url",
            # Address
            "address_line",
            "city",
            "state",
            "postcode",
            "country",
            # Notes
            "description",
            # Account
            "account",
            # Status
            "is_active",
        )


class ContactWriteSerializer(CreateContactSerializer):
    """The contact write body, for the schema: `CreateContactSerializer`'s
    fields plus the relations and custom fields the views apply themselves."""

    assigned_to = serializers.ListField(child=serializers.UUIDField(), required=False)
    tags = serializers.ListField(child=serializers.UUIDField(), required=False)
    teams = serializers.ListField(child=serializers.UUIDField(), required=False)
    custom_fields = serializers.DictField(required=False)

    class Meta(CreateContactSerializer.Meta):
        fields = (
            *CreateContactSerializer.Meta.fields,
            "assigned_to",
            "tags",
            "teams",
            "custom_fields",
        )


class ContactDetailEditSwaggerSerializer(serializers.Serializer):
    # A comment, a file, or both.
    comment = serializers.CharField(required=False)
    contact_attachment = serializers.FileField(required=False)


class ContactCommentEditSwaggerSerializer(serializers.Serializer):
    comment = serializers.CharField()
