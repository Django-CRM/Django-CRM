import json

from django.contrib.contenttypes.models import ContentType
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import (
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from cases.access import visible_cases_qs
from common import recycle_bin
from common.alerts import not_self_assigned
from common.custom_fields import custom_field_filter
from common.custom_fields import validate_payload as validate_custom_fields_payload
from common.email_blocks import clear_bounce, contact_block, may_clear_bounce
from common.lookups import get_on_visible_record_or_404
from common.marketing_consent import with_consent
from common.models import (
    Attachments,
    Comment,
    CustomFieldDefinition,
    Profile,
    Tags,
    Teams,
)
from common.modules import only_available
from common.money import currency_block, deal_currency, group_by_currency
from common.pagination import CappedLimitOffsetPagination
from common.permissions import HasOrgContext, is_org_admin, may_configure
from common.serializer import (
    AttachmentsSerializer,
    CommentSerializer,
    CustomFieldDefinitionSerializer,
)
from common.token_access import refuse_token
from common.utils import COUNTRIES, create_attachment, validate_attachment
from common.validators import date_param, payload_id_list, uuid_list_param
from contacts import access, swagger_params
from contacts.models import Contact
from contacts.serializer import (
    ContactCommentEditSwaggerSerializer,
    ContactDetailEditSwaggerSerializer,
    ContactSerializer,
    ContactWriteSerializer,
    CreateContactSerializer,
)
from contacts.services.account_link import link_primary_account
from contacts.tasks import send_email_to_assigned_user
from contacts.updates import notify_newly_assigned, update_contact
from opportunity.access import visible_deals_qs
from opportunity.models import Opportunity, stage_kind_q
from opportunity.stages import stage_index
from opportunity.workflow import CLOSED_KINDS
from tasks.access import visible_tasks_qs
from tasks.serializer import TaskSerializer


def contact_list_queryset(profile, params):
    """The contacts ``GET /api/contacts/`` lists for this caller and query.

    Returns ``(matching, rows)``: ``matching`` is every contact the read rule
    and the filters admit, which the list counts as its active and inactive
    totals; ``rows`` is that narrowed by ``?is_active``, which is what the list
    pages through and what the CSV export writes. One function for both, so
    the file holds exactly the rows the page would show.
    """
    # The list form of `access.has_contact_access`. This filter was a
    # second, inline copy of the rule that knew neither superusers nor
    # account assignment, so the list hid contacts their detail page
    # would open.
    #
    # `-id` is a random UUID, so "the list" was in no order at all -- a page
    # that says "most recent first" was shuffling people. The model's own
    # Meta.ordering is `-created_at`; this now agrees.
    queryset = access.visible_contacts_qs(profile).order_by("-created_at", "-id")
    if params.get("name"):
        name = params.get("name")
        queryset = queryset.filter(
            Q(first_name__icontains=name) | Q(last_name__icontains=name)
        )
    if params.get("city"):
        # Contact keeps a flat `city`; there has been no related address
        # object to traverse since the model was flattened, so `address__city`
        # raised FieldError and the filter answered 500.
        queryset = queryset.filter(city__icontains=params.get("city"))
    if params.get("phone"):
        queryset = queryset.filter(phone__icontains=params.get("phone"))
    if params.get("email"):
        queryset = queryset.filter(email__icontains=params.get("email"))
    assigned_to = uuid_list_param(params, "assigned_to")
    if assigned_to:
        # `getlist` to ask and `get` to read gave `__in` a single string,
        # which Django iterates character by character -- each character then
        # failed to parse as a UUID, so filtering by an owner answered 500.
        queryset = queryset.filter(assigned_to__id__in=assigned_to)
    tags = uuid_list_param(params, "tags")
    if tags:
        queryset = queryset.filter(tags__id__in=tags)
    queryset = with_consent(queryset, params)
    if params.get("search"):
        search = params.get("search")
        queryset = queryset.filter(
            Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(email__icontains=search)
            | Q(phone__icontains=search)
        )
    created_at_gte = date_param(params, "created_at__gte")
    if created_at_gte:
        queryset = queryset.filter(created_at__date__gte=created_at_gte)
    created_at_lte = date_param(params, "created_at__lte")
    if created_at_lte:
        queryset = queryset.filter(created_at__date__lte=created_at_lte)
    queryset = queryset.filter(custom_field_filter("Contact", profile.org, params))
    matching = queryset.distinct()
    rows = matching
    if params.get("is_active") in ("true", "false"):
        rows = matching.filter(is_active=params.get("is_active") == "true")
    return matching, rows


def _choice_pairs():
    """A choices list such as COUNTRIES, sent as `[value, label]` pairs."""
    return serializers.ListField(
        child=serializers.ListField(child=serializers.CharField())
    )


class ContactsListView(APIView, CappedLimitOffsetPagination):
    permission_classes = (IsAuthenticated, HasOrgContext)
    model = Contact

    def get_context_data(self, **kwargs):
        matching, queryset = contact_list_queryset(
            self.request.profile, self.request.query_params
        )
        queryset = queryset.select_related("account").prefetch_related(
            "account_contacts", "assigned_to__user", "teams", "tags"
        )

        context = {}
        # Both halves counted before the split, so a list showing one of them
        # can say how many it is holding back. There was no way to ask for
        # either: `is_active` was stored, shown and never filterable, so a page
        # that wanted "people who still work there" had to fetch everyone and
        # discard rows -- which quietly lies as soon as there is a second page.
        context["active_count"] = matching.filter(is_active=True).count()
        context["inactive_count"] = matching.filter(is_active=False).count()

        results_contact = self.paginate_queryset(
            queryset.distinct(), self.request, view=self
        )
        contacts = ContactSerializer(results_contact, many=True).data
        offset = self.next_offset(results_contact)
        context["per_page"] = 10
        page_number = int(self.offset / 10) + 1
        context["page_number"] = page_number
        # Standard DRF pagination format for frontend compatibility
        context["count"] = self.count
        context["results"] = contacts
        # Legacy format for backwards compatibility
        context["contacts_count"] = self.count
        context["offset"] = offset
        context["contact_obj_list"] = contacts
        context["countries"] = COUNTRIES
        users = Profile.objects.filter(
            is_active=True, org=self.request.profile.org
        ).values("id", "user__email")
        context["users"] = users

        return context

    @extend_schema(
        operation_id="contacts_list",
        tags=["contacts"],
        parameters=swagger_params.contact_list_get_params,
        responses={
            200: inline_serializer(
                name="ContactListResponse",
                fields={
                    "count": serializers.IntegerField(),
                    "results": ContactSerializer(many=True),
                    "per_page": serializers.IntegerField(),
                    "page_number": serializers.IntegerField(),
                    "contacts_count": serializers.IntegerField(),
                    "offset": serializers.IntegerField(allow_null=True),
                    "contact_obj_list": ContactSerializer(many=True),
                    "active_count": serializers.IntegerField(),
                    "inactive_count": serializers.IntegerField(),
                    "countries": _choice_pairs(),
                    "users": inline_serializer(
                        name="ContactListUser",
                        fields={
                            "id": serializers.UUIDField(),
                            "user__email": serializers.EmailField(),
                        },
                        many=True,
                    ),
                },
            )
        },
    )
    def get(self, request, *args, **kwargs):
        context = self.get_context_data(**kwargs)
        return Response(context)

    @extend_schema(
        operation_id="contacts_create",
        tags=["contacts"],
        parameters=swagger_params.organization_params,
        request=ContactWriteSerializer,
        responses={
            200: inline_serializer(
                name="ContactCreateResponse",
                fields={
                    "error": serializers.BooleanField(),
                    "message": serializers.CharField(),
                    "id": serializers.UUIDField(),
                },
            )
        },
    )
    def post(self, request, *args, **kwargs):
        params = request.data
        contact_serializer = CreateContactSerializer(data=params, request_obj=request)

        if not contact_serializer.is_valid():
            return Response(
                {"error": True, "errors": contact_serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        cf_payload = params.get("custom_fields")
        if isinstance(cf_payload, str):
            try:
                cf_payload = json.loads(cf_payload)
            except (TypeError, ValueError):
                cf_payload = None
        cleaned_cf, cf_errors = validate_custom_fields_payload(
            "Contact", cf_payload or {}, request.profile.org
        )
        if cf_errors:
            return Response(
                {"error": True, "errors": {"custom_fields": cf_errors}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Every id list, and the file, is checked before the first write, so a
        # bad one is a 400 with no half-created contact behind it.
        team_ids = payload_id_list(params.get("teams"), "teams")
        assigned_ids = payload_id_list(params.get("assigned_to"), "assigned_to")
        tag_ids = payload_id_list(params.get("tags"), "tags")
        validate_attachment(request.FILES.get("contact_attachment"))
        # Contact model uses flat address fields, no separate Address object needed
        contact_obj = contact_serializer.save(
            org=request.profile.org, custom_fields=cleaned_cf
        )
        link_primary_account(contact_obj)

        if team_ids:
            teams = Teams.objects.filter(id__in=team_ids, org=request.profile.org)
            contact_obj.teams.add(*teams)

        if assigned_ids:
            profiles = Profile.objects.filter(
                id__in=assigned_ids, org=request.profile.org, is_active=True
            )
            contact_obj.assigned_to.add(*profiles)

        if tag_ids:
            tag_objs = Tags.objects.filter(
                id__in=tag_ids, org=request.profile.org, is_active=True
            )
            contact_obj.tags.add(*tag_objs)

        recipients = not_self_assigned(
            contact_obj.assigned_to.values_list("id", flat=True), contact_obj.org_id
        )
        send_email_to_assigned_user.delay(
            recipients,
            contact_obj.id,
            str(request.profile.org.id),
        )

        if request.FILES.get("contact_attachment"):
            create_attachment(
                request.FILES.get("contact_attachment"),
                contact_obj,
                request.profile,
            )
        return Response(
            # The id, so that whatever created the contact can go to it. Without
            # it a caller has to guess -- list the org and hope the newest row
            # is the one it just made.
            {
                "error": False,
                "message": "Contact created Successfuly",
                "id": str(contact_obj.id),
            },
            status=status.HTTP_200_OK,
        )


class ContactDetailView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)
    model = Contact

    def get_object(self, pk):
        """The contact, or 404 when it is missing or the caller may not open it.

        Looked up through the read rule (`contacts.access.visible_contacts_qs`)
        in the same query, so a same-org contact the caller cannot open
        answers every verb exactly as an id that does not exist. Fetching
        org-wide and checking afterwards answered 403, which confirmed it.
        """
        profile = self.request.profile
        return get_object_or_404(
            Contact.objects.select_related("account").prefetch_related(
                "account_contacts", "assigned_to__user", "teams", "tags"
            ),
            pk=pk,
            org=profile.org,
            id__in=access.visible_contacts_qs(profile).values("id"),
        )

    @staticmethod
    def account_ids(contact):
        """Every account this contact is joined to, by either route."""
        return access.contact_account_ids(contact)

    def related_deals(self, contact):
        """The deals naming this contact, each in its own currency.

        The page totals the open ones per currency, so a row with no currency
        is sent as the org's default, the rule the deal serializer applies on
        create (see `common.money.deal_currency`). Only deals the viewer may
        open are listed, as on every related list on this page.
        """
        org = self.request.profile.org
        deals = list(self._deals(contact).order_by("-created_at")[:10])
        # Label and kind from the deal's own pipeline, read once for the list.
        stages = stage_index(org.id) if deals else {}
        rows = []
        for deal in deals:
            stage = deal.current_stage(stages)
            rows.append(
                {
                    "id": str(deal.id),
                    "name": deal.name,
                    "stage": deal.stage,
                    "stage_label": stage.label if stage else deal.stage,
                    "stage_kind": stage.kind if stage else None,
                    "amount": deal.amount,
                    "currency": deal.currency or org.default_currency or "USD",
                    "closed_on": deal.closed_on,
                }
            )
        return rows

    def open_deal_summary(self, contact):
        """Count and value of every open deal naming this contact, per currency.

        The list above stops at 10 rows, so the page cannot total it. Summed
        over an id subquery: the visibility filter joins the assignees, and a
        deal with two of them would otherwise count twice.
        """
        org = self.request.profile.org
        visible_ids = (
            self._deals(contact).exclude(stage_kind_q(*CLOSED_KINDS)).values("id")
        )
        groups = group_by_currency(
            Opportunity.objects.filter(org=org, id__in=visible_ids),
            currency=deal_currency(org),
            count=Count("id"),
            amount=Sum("amount"),
        )
        return currency_block(groups, money=("amount",), counts=("count",))

    def _deals(self, contact):
        """Deals naming this contact that the viewer may open, while Deals is on."""
        profile = self.request.profile
        return only_available(
            profile.org, "deals", visible_deals_qs(profile).filter(contacts=contact)
        )

    def related_cases(self, contact):
        profile = self.request.profile
        cases = only_available(
            profile.org, "tickets", visible_cases_qs(profile).filter(contacts=contact)
        )
        return [
            {
                "id": str(case.id),
                "name": case.name,
                "status": case.status,
                "priority": case.priority,
                "created_at": case.created_at,
            }
            for case in cases.order_by("-created_at")[:10]
        ]

    def related_colleagues(self, contact):
        """Other people at the same company.

        Matched on the account link rather than on `organization`, which is free
        text and, across the seeded org, frequently names a different company
        from the account the person is actually attached to.
        """
        accounts = self.account_ids(contact)
        if not accounts:
            return []
        colleagues = (
            access.visible_contacts_qs(self.request.profile)
            .filter(Q(account_contacts__id__in=accounts) | Q(account_id__in=accounts))
            .exclude(id=contact.id)
            .distinct()
            .order_by("first_name", "last_name")[:8]
        )
        return [
            {
                "id": str(person.id),
                "first_name": person.first_name,
                "last_name": person.last_name,
                "title": person.title or "",
            }
            for person in colleagues
        ]

    @extend_schema(
        operation_id="contacts_update",
        tags=["contacts"],
        parameters=swagger_params.contact_create_post_params,
        request=ContactWriteSerializer,
        responses={
            200: inline_serializer(
                name="ContactUpdateResponse",
                fields={
                    "error": serializers.BooleanField(),
                    "message": serializers.CharField(),
                },
            )
        },
    )
    def put(self, request, pk, format=None):
        data = request.data
        contact_obj = self.get_object(pk=pk)

        contact_serializer = CreateContactSerializer(
            data=data, instance=contact_obj, request_obj=request
        )
        if not contact_serializer.is_valid():
            return Response(
                {"error": True, "errors": contact_serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        save_kwargs = {}
        if "custom_fields" in data:
            cf_payload = data.get("custom_fields")
            if isinstance(cf_payload, str):
                try:
                    cf_payload = json.loads(cf_payload)
                except (TypeError, ValueError):
                    cf_payload = None
            cleaned_cf, cf_errors = validate_custom_fields_payload(
                "Contact",
                cf_payload or {},
                request.profile.org,
                existing=contact_obj.custom_fields or {},
            )
            if cf_errors:
                return Response(
                    {"error": True, "errors": {"custom_fields": cf_errors}},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            save_kwargs["custom_fields"] = cleaned_cf

        # Parsed before the first write, so a malformed id or an oversized file
        # leaves the contact exactly as it was.
        team_ids = payload_id_list(data.get("teams"), "teams")
        assigned_ids = payload_id_list(data.get("assigned_to"), "assigned_to")
        tag_ids = payload_id_list(data.get("tags"), "tags")
        validate_attachment(request.FILES.get("contact_attachment"))

        previous_assigned_to_users = list(
            contact_obj.assigned_to.all().values_list("id", flat=True)
        )
        contact_obj = contact_serializer.save(**save_kwargs)
        link_primary_account(contact_obj)
        contact_obj.teams.clear()
        if team_ids:
            teams = Teams.objects.filter(id__in=team_ids, org=request.profile.org)
            contact_obj.teams.add(*teams)

        contact_obj.assigned_to.clear()
        if assigned_ids:
            profiles = Profile.objects.filter(
                id__in=assigned_ids, org=request.profile.org, is_active=True
            )
            contact_obj.assigned_to.add(*profiles)

        contact_obj.tags.clear()
        if tag_ids:
            tag_objs = Tags.objects.filter(
                id__in=tag_ids, org=request.profile.org, is_active=True
            )
            contact_obj.tags.add(*tag_objs)

        notify_newly_assigned(request, contact_obj, previous_assigned_to_users)
        if request.FILES.get("contact_attachment"):
            create_attachment(
                request.FILES.get("contact_attachment"),
                contact_obj,
                request.profile,
            )
        return Response(
            {"error": False, "message": "Contact Updated Successfully"},
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        operation_id="contacts_retrieve",
        tags=["contacts"],
        parameters=swagger_params.organization_params,
        responses={
            200: inline_serializer(
                name="ContactDetailResponse",
                fields={
                    "contact_obj": ContactSerializer(),
                    "address_obj": inline_serializer(
                        name="ContactAddress",
                        fields={
                            name: serializers.CharField(allow_null=True)
                            for name in (
                                "address_line",
                                "city",
                                "state",
                                "postcode",
                                "country",
                            )
                        },
                    ),
                    "countries": _choice_pairs(),
                    "comments": CommentSerializer(many=True),
                    "attachments": AttachmentsSerializer(many=True),
                    "assigned_data": inline_serializer(
                        name="ContactAssignee",
                        fields={
                            "id": serializers.UUIDField(),
                            "name": serializers.EmailField(),
                        },
                        many=True,
                    ),
                    "tasks": TaskSerializer(many=True),
                    "users_mention": inline_serializer(
                        name="ContactMentionUser",
                        fields={"user__email": serializers.EmailField()},
                        many=True,
                    ),
                    "opportunities": inline_serializer(
                        name="ContactDeal",
                        fields={
                            "id": serializers.UUIDField(),
                            "name": serializers.CharField(),
                            "stage": serializers.CharField(),
                            "stage_label": serializers.CharField(),
                            "stage_kind": serializers.CharField(allow_null=True),
                            # A Decimal through the JSON encoder: a number.
                            "amount": serializers.FloatField(allow_null=True),
                            "currency": serializers.CharField(),
                            "closed_on": serializers.DateField(allow_null=True),
                        },
                        many=True,
                    ),
                    "open_deals": inline_serializer(
                        name="ContactOpenDeals",
                        fields={
                            "amount": serializers.CharField(allow_null=True),
                            "count": serializers.IntegerField(),
                            "by_currency": inline_serializer(
                                name="ContactOpenDealsCurrency",
                                fields={
                                    "currency": serializers.CharField(),
                                    "count": serializers.IntegerField(),
                                    "amount": serializers.CharField(),
                                },
                                many=True,
                            ),
                        },
                    ),
                    "opportunity_count": serializers.IntegerField(),
                    "cases": inline_serializer(
                        name="ContactCase",
                        fields={
                            "id": serializers.UUIDField(),
                            "name": serializers.CharField(),
                            "status": serializers.CharField(),
                            "priority": serializers.CharField(),
                            "created_at": serializers.DateTimeField(),
                        },
                        many=True,
                    ),
                    "colleagues": inline_serializer(
                        name="ContactColleague",
                        fields={
                            "id": serializers.UUIDField(),
                            "first_name": serializers.CharField(),
                            "last_name": serializers.CharField(),
                            "title": serializers.CharField(),
                        },
                        many=True,
                    ),
                    "custom_field_definitions": CustomFieldDefinitionSerializer(
                        many=True
                    ),
                    "can_delete": serializers.BooleanField(),
                    # Why email does not reach them, or null.
                    "email_blocked": serializers.ChoiceField(
                        choices=["undeliverable", "unsubscribed"], allow_null=True
                    ),
                    "can_unblock_email": serializers.BooleanField(),
                },
            )
        },
    )
    def get(self, request, pk, format=None):
        context = {}
        contact_obj = self.get_object(pk)
        context["contact_obj"] = ContactSerializer(contact_obj).data
        assigned_data = []
        for each in contact_obj.assigned_to.all():
            assigned_dict = {}
            assigned_dict["id"] = each.user.id
            assigned_dict["name"] = each.user.email
            assigned_data.append(assigned_dict)

        if is_org_admin(self.request.profile):
            users_mention = list(
                Profile.objects.filter(is_active=True, org=request.profile.org).values(
                    "user__email"
                )
            )
        elif self.request.profile.user_id != contact_obj.created_by_id:
            # `created_by` is a User, so `.user` was an attribute that never
            # existed and this line raised AttributeError. Every non-admin who
            # was allowed to open a contact got a 500 at the last step -- which
            # is to say the detail page has never worked for a non-admin at
            # all, since the other branch was unreachable for the same
            # Profile-versus-User reason. The key is `user__email` to match the
            # admin branch above; it was `username`, so the two shapes
            # disagreed even in the case that did run.
            users_mention = (
                [{"user__email": contact_obj.created_by.email}]
                if contact_obj.created_by_id
                else []
            )
        else:
            users_mention = list(contact_obj.assigned_to.all().values("user__email"))

        # Address is now flat fields on Contact model
        context["address_obj"] = {
            "address_line": contact_obj.address_line,
            "city": contact_obj.city,
            "state": contact_obj.state,
            "postcode": contact_obj.postcode,
            "country": contact_obj.country,
        }
        context["countries"] = COUNTRIES
        contact_content_type = ContentType.objects.get_for_model(Contact)
        comments = Comment.objects.filter(
            content_type=contact_content_type,
            object_id=contact_obj.id,
            org=request.profile.org,
        ).order_by("-created_at", "-id")
        attachments = Attachments.objects.filter(
            content_type=contact_content_type,
            object_id=contact_obj.id,
            org=request.profile.org,
        ).order_by("-created_at", "-id")
        context.update(
            {
                "comments": CommentSerializer(comments, many=True).data,
                "attachments": AttachmentsSerializer(attachments, many=True).data,
                "assigned_data": assigned_data,
                "tasks": TaskSerializer(
                    only_available(
                        request.profile.org,
                        "tasks",
                        visible_tasks_qs(request.profile).filter(contacts=contact_obj),
                    ),
                    many=True,
                ).data,
                "users_mention": users_mention,
                # What this person is involved in. Contact is on the far side of
                # a many-to-many from Opportunity and from Case, so a page that
                # wanted "their deals" had no way to ask for them and had to
                # settle for the account's -- which is a different question, and
                # the wrong one on an account with four people and eight deals.
                #
                # Deliberately hand-built rather than run through the module
                # serializers: OpportunitySerializer nests its account, its
                # contacts and every assignee, which is several hundred lines of
                # JSON per row to render a name and an amount.
                "opportunities": self.related_deals(contact_obj),
                "open_deals": self.open_deal_summary(contact_obj),
                # Uncapped, unlike `opportunities`: the edit form says how many
                # deals it is not editing.
                "opportunity_count": self._deals(contact_obj).count(),
                "cases": self.related_cases(contact_obj),
                "colleagues": self.related_colleagues(contact_obj),
            }
        )

        custom_field_defs = CustomFieldDefinition.objects.filter(
            org=self.request.profile.org,
            target_model="Contact",
            is_active=True,
        ).order_by("display_order", "label")
        context["custom_field_definitions"] = CustomFieldDefinitionSerializer(
            custom_field_defs, many=True
        ).data
        # So a client offers Delete only to someone the delete rule admits.
        # The DELETE itself asks the same rule again.
        context["email_blocked"] = contact_block(contact_obj.email, request.profile.org)
        context["can_unblock_email"] = may_configure(
            request.profile
        ) and may_clear_bounce(contact_obj.email)
        context["can_delete"] = access.may_delete_contact(
            self.request.profile, contact_obj
        )

        return Response(context)

    @extend_schema(
        operation_id="contacts_destroy",
        tags=["contacts"],
        parameters=swagger_params.organization_params,
        responses={
            200: inline_serializer(
                name="ContactDetailDeleteResponse",
                fields={
                    "error": serializers.BooleanField(),
                    "message": serializers.CharField(),
                },
            )
        },
    )
    def delete(self, request, pk, format=None):
        self.object = self.get_object(pk)
        # Deliberately narrower than reading: an assignee may work on a
        # contact, only an admin, a superuser or the person who entered it may
        # destroy the record. The caller can open it by now, so this refusal
        # is an honest 403. The account and deal delete
        # rules let superusers through; this one alone refused them.
        if not access.may_delete_contact(self.request.profile, self.object):
            return Response(
                {
                    "error": True,
                    "errors": "You don't have permission to perform this action.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        recycle_bin.delete(self.object)
        return Response(
            {"error": False, "message": "Contact Deleted Successfully."},
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        operation_id="contacts_comment_attachment",
        tags=["contacts"],
        parameters=swagger_params.organization_params,
        request=ContactDetailEditSwaggerSerializer,
        responses={
            200: inline_serializer(
                name="ContactCommentAttachmentResponse",
                fields={
                    "contact_obj": ContactSerializer(),
                    "comments": CommentSerializer(many=True),
                    "attachments": AttachmentsSerializer(many=True),
                },
            )
        },
    )
    def post(self, request, pk, **kwargs):
        params = request.data
        context = {}
        # Was `Contact.objects.get(pk=pk)`: no org filter, so an admin of any
        # org could post to any contact id in the database and get that
        # contact's name, email, phone and address back in the response. It
        # also raised DoesNotExist -- a 500 -- for an id that was merely gone.
        self.contact_obj = self.get_object(pk)
        # Before the comment is saved, so a refused file does not leave it posted.
        validate_attachment(self.request.FILES.get("contact_attachment"))
        if params.get("comment"):
            # Comments on a contact have never been recorded. `Comment` is a
            # generic relation with no `contact` field, so `save(contact_id=)`
            # raised TypeError; and because `object_id` and `org` are required
            # on the serializer and the client is not supposed to send them,
            # `is_valid()` was False anyway and the whole block was skipped in
            # silence -- 200, with the comment dropped. Both halves are fixed
            # here: the target and the author come from the server, and a
            # comment that cannot be saved says so.
            comment_serializer = CommentSerializer(
                data={
                    "comment": params.get("comment"),
                    "is_internal": str(params.get("is_internal", "")).lower()
                    in ("true", "1"),
                }
            )
            if not comment_serializer.is_valid():
                return Response(
                    {"error": True, "errors": comment_serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # Which record and which org are the server's to say, not the
            # caller's. They now travel through `save()` rather than the
            # `data=` dict, because they are read-only on the serializer and a
            # read-only field supplied in `data=` is discarded without comment.
            comment_serializer.save(
                content_type=ContentType.objects.get_for_model(Contact),
                object_id=self.contact_obj.id,
                org=request.profile.org,
                commented_by=self.request.profile,
            )

        if self.request.FILES.get("contact_attachment"):
            create_attachment(
                self.request.FILES.get("contact_attachment"),
                self.contact_obj,
                self.request.profile,
            )

        contact_content_type = ContentType.objects.get_for_model(Contact)
        comments = Comment.objects.filter(
            content_type=contact_content_type,
            object_id=self.contact_obj.id,
            org=self.request.profile.org,
        ).order_by("-created_at", "-id")
        attachments = Attachments.objects.filter(
            content_type=contact_content_type,
            object_id=self.contact_obj.id,
            org=self.request.profile.org,
        ).order_by("-created_at", "-id")
        context.update(
            {
                "contact_obj": ContactSerializer(self.contact_obj).data,
                "attachments": AttachmentsSerializer(attachments, many=True).data,
                "comments": CommentSerializer(comments, many=True).data,
            }
        )
        return Response(context)

    @extend_schema(
        tags=["contacts"],
        parameters=swagger_params.organization_params,
        request=ContactWriteSerializer,
        description="Partial Contact Update",
        responses={
            200: inline_serializer(
                name="ContactPatchResponse",
                fields={
                    "error": serializers.BooleanField(),
                    "message": serializers.CharField(),
                },
            )
        },
    )
    def patch(self, request, pk, format=None):
        """Handle partial updates to a contact.

        The write itself is `contacts.updates.update_contact`, shared with
        automation rules.
        """
        contact_obj = self.get_object(pk=pk)
        errors = update_contact(request, contact_obj, request.data)
        if errors is not None:
            return Response(
                {"error": True, "errors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            {"error": False, "message": "Contact Updated Successfully"},
            status=status.HTTP_200_OK,
        )


class ContactUnblockEmailView(ContactDetailView):
    """`POST /api/contacts/<id>/unblock-email/`: try an address that bounced
    again. An admin's, once per address."""

    http_method_names = ("post", "options")

    @extend_schema(
        operation_id="contacts_unblock_email",
        tags=["contacts"],
        parameters=swagger_params.organization_params,
        request=None,
        responses={
            200: inline_serializer(
                name="ContactUnblockEmailResponse",
                fields={
                    "error": serializers.BooleanField(),
                    "message": serializers.CharField(),
                },
            )
        },
    )
    def post(self, request, pk, **kwargs):
        refuse_token("An API token cannot unblock an address.")
        contact = self.get_object(pk)
        if not may_configure(request.profile):
            raise PermissionDenied("Only an admin can unblock an address.")
        if not contact.email or not clear_bounce(contact.email):
            return Response(
                {"error": True, "errors": "This address cannot be unblocked."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            {"error": False, "message": "Email will be sent to this address again."}
        )


class ContactCommentView(APIView):
    model = Comment
    permission_classes = (IsAuthenticated, HasOrgContext)

    def get_object(self, pk):
        """404, like a missing id, for a comment on a contact the caller cannot open."""
        return get_on_visible_record_or_404(
            self.model,
            pk,
            self.request.profile.org,
            access.visible_contacts_qs(self.request.profile),
        )

    @extend_schema(
        tags=["contacts"],
        parameters=swagger_params.organization_params,
        request=ContactCommentEditSwaggerSerializer,
        responses={
            200: inline_serializer(
                name="ContactCommentUpdateResponse",
                fields={
                    "error": serializers.BooleanField(),
                    "message": serializers.CharField(),
                },
            )
        },
    )
    def put(self, request, pk, format=None):
        params = request.data
        obj = self.get_object(pk)
        if is_org_admin(request.profile) or request.profile == obj.commented_by:
            serializer = CommentSerializer(obj, data=params)
            if serializer.is_valid():
                serializer.save()
                return Response(
                    {"error": False, "message": "Comment Submitted"},
                    status=status.HTTP_200_OK,
                )
            return Response(
                {"error": True, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            {
                "error": True,
                "errors": "You don't have permission to edit this Comment",
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    @extend_schema(
        tags=["contacts"],
        parameters=swagger_params.organization_params,
        request=ContactCommentEditSwaggerSerializer,
        description="Partial Comment Update",
        responses={
            200: inline_serializer(
                name="ContactCommentPatchResponse",
                fields={
                    "error": serializers.BooleanField(),
                    "message": serializers.CharField(),
                },
            )
        },
    )
    def patch(self, request, pk, format=None):
        """Handle partial updates to a comment."""
        params = request.data
        obj = self.get_object(pk)
        if is_org_admin(request.profile) or request.profile == obj.commented_by:
            serializer = CommentSerializer(obj, data=params, partial=True)
            if serializer.is_valid():
                serializer.save()
                return Response(
                    {"error": False, "message": "Comment Updated"},
                    status=status.HTTP_200_OK,
                )
            return Response(
                {"error": True, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            {
                "error": True,
                "errors": "You don't have permission to edit this Comment",
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    @extend_schema(
        tags=["contacts"],
        parameters=swagger_params.organization_params,
        responses={
            200: inline_serializer(
                name="ContactCommentDeleteResponse",
                fields={
                    "error": serializers.BooleanField(),
                    "message": serializers.CharField(),
                },
            )
        },
    )
    def delete(self, request, pk, format=None):
        self.object = self.get_object(pk)
        if is_org_admin(request.profile) or request.profile == self.object.commented_by:
            self.object.delete()
            return Response(
                {"error": False, "message": "Comment Deleted Successfully"},
                status=status.HTTP_200_OK,
            )
        return Response(
            {
                "error": True,
                "errors": "You don't have permission to perform this action",
            },
            status=status.HTTP_403_FORBIDDEN,
        )


class ContactAttachmentView(APIView):
    model = Attachments
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["contacts"],
        parameters=swagger_params.organization_params,
        responses={
            200: inline_serializer(
                name="ContactAttachmentDeleteResponse",
                fields={
                    "error": serializers.BooleanField(),
                    "message": serializers.CharField(),
                },
            )
        },
    )
    def delete(self, request, pk, format=None):
        # Two defects in one line, both proven against a running server:
        #
        # `Attachments` is a single generic table shared by every module, and
        # this lookup had no org filter -- so this endpoint deleted any
        # attachment in the database, belonging to any org, hanging off any
        # kind of record. As MicroPyramid's admin I deleted another org's file
        # and got a 200. Row-level security blocks that in a deployment whose
        # DB role is not a superuser, which the dev one is; the ORM filter is
        # the contract, RLS is the net.
        #
        # And `request.profile == self.object.created_by` compares a Profile to
        # a User, so it was always False: the person who uploaded a file could
        # not delete it unless they were an admin.
        #
        # A file on a contact the caller cannot open is the same 404 as a
        # missing id.
        self.object = get_on_visible_record_or_404(
            self.model,
            pk,
            request.profile.org,
            access.visible_contacts_qs(request.profile),
        )
        if (
            is_org_admin(request.profile)
            or request.profile.user_id == self.object.created_by_id
        ):
            self.object.delete()
            return Response(
                {"error": False, "message": "Attachment Deleted Successfully"},
                status=status.HTTP_200_OK,
            )
        return Response(
            {
                "error": True,
                "errors": "You don't have permission to delete this Attachment",
            },
            status=status.HTTP_403_FORBIDDEN,
        )
