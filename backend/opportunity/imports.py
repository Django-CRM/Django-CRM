"""Deals from a spreadsheet. See `common.record_import`."""

import re

from django.db.models.functions import Lower
from rest_framework import serializers

from accounts.access import visible_accounts_qs
from accounts.models import Account
from automation.save_rules import row_problem
from common.custom_fields import validate_payload as validate_custom_fields_payload
from common.record_import import (
    PEOPLE_FIELDS,
    RecordImport,
    choice_map,
    import_views,
    split_multi,
)
from contacts.access import visible_contacts_qs
from contacts.services.csv_import import CONTACT_SYNONYMS
from leads.sources import org_sources
from opportunity.models import DealPipeline, Opportunity
from opportunity.serializer import OpportunityCreateSerializer
from opportunity.workflow import CLOSED_KINDS, LOST, OPEN, WON


def _plain(text):
    return re.sub(r"[^\w]+", "", str(text).lower())


# What other CRMs call the end of a deal, whatever the stages here are named.
_OUTCOMES = {
    **dict.fromkeys(("won", "closedwon", "dealwon"), WON),
    **dict.fromkeys(("lost", "closedlost", "deallost"), LOST),
    **dict.fromkeys(("open", "inprogress", "active"), OPEN),
}


class _Known(serializers.PrimaryKeyRelatedField):
    """A link the importer has already looked up, so it is not fetched again."""

    def to_internal_value(self, data):
        return data


class _DealRowSerializer(OpportunityCreateSerializer):
    """The create serializer, less the lookups `DealImport` did for the whole
    file: whether the name is taken, and the pipeline and the company, chosen
    from the org's own and from those the importer may open."""

    pipeline = _Known(queryset=DealPipeline.objects.none())
    account = _Known(queryset=Account.objects.none(), required=False)

    def validate_name(self, name):
        return name

    def validate_account(self, account):
        return account


class DealImport(RecordImport):
    model = Opportunity
    serializer_class = _DealRowSerializer
    custom_fields_entity = "Opportunity"
    numbers = ("amount", "probability")
    dates = ("closed_on",)
    required_message = "A deal needs a name"
    taken_message = "A deal with this name already exists in your organization"
    fields = (
        ("name", "Deal name", True),
        ("account_name", "Company (added if it is new)", False),
        ("contact_emails", "Contacts (emails)", False),
        ("stage", "Stage", False),
        ("outcome", "Open, won or lost", False),
        ("pipeline", "Pipeline", False),
        ("amount", "Amount", False),
        ("currency", "Currency", False),
        ("probability", "Win probability (%)", False),
        ("closed_on", "Close date", False),
        ("opportunity_type", "Type", False),
        ("lead_source", "Lead source", False),
        ("description", "Notes", False),
        *PEOPLE_FIELDS,
    )
    # The names HubSpot, Salesforce, Zoho CRM and Pipedrive exports use.
    synonyms = {
        "name": (
            "deal name",
            "opportunity name",
            "deal title",
            "deal",
            "opportunity",
            "title",
        ),
        "account_name": (
            "account name",
            "company name",
            "associated company",
            "organization name",
            "deal organization",
            "organization",
            "organisation",
            "company",
            "account",
            "customer",
            "client",
        ),
        "contact_emails": ("contact email", "contact emails", "email"),
        "stage": ("deal stage", "sales stage", "pipeline stage"),
        "outcome": ("deal status", "status"),
        "pipeline": ("deal pipeline", "sales pipeline"),
        "amount": (
            "deal value",
            "deal amount",
            "value",
            "opportunity amount",
            "expected revenue",
        ),
        "currency": ("deal currency", "deal currency of value", "currency of value"),
        "probability": ("probability (%)", "win probability", "deal probability"),
        "closed_on": (
            "close date",
            "closing date",
            "expected close date",
            "deal expected close date",
            "closed date",
        ),
        "opportunity_type": ("deal type", "opportunity type", "type"),
        "lead_source": ("lead source", "source", "deal source"),
        "description": (*CONTACT_SYNONYMS["description"], "deal description"),
        "assigned_emails": (),
        "team_names": CONTACT_SYNONYMS["team_names"],
        "tags": (*CONTACT_SYNONYMS["tags"], "labels", "deal label"),
    }

    _types = choice_map(Opportunity, "opportunity_type")

    def prepare(self, records):
        default = DealPipeline.default_for(self.org)
        self.pipelines, self.stages = {}, {}
        for pipeline in DealPipeline.objects.filter(org=self.org).prefetch_related(
            "stages"
        ):
            self.pipelines.setdefault(_plain(pipeline.name), pipeline)
            if pipeline.id == default.id:
                self.default_pipeline = pipeline
            self.stages[pipeline.id] = sorted(
                pipeline.stages.all(), key=lambda s: (s.order, s.created_at)
            )
        self.sources = {}
        for source in org_sources(self.org, create=False):
            if source.is_active:
                self.sources.setdefault(source.label.lower(), source.key)
                self.sources[source.key.lower()] = source.key

        names = {r["account_name"].lower() for r in records if r.get("account_name")}
        self.accounts, self.unusable = {}, set()
        if names:
            named = {"key": Lower("name")}
            self.accounts = {
                account.key: account
                for account in visible_accounts_qs(self.profile)
                .annotate(**named)
                .filter(key__in=names)
            }
            # The name is taken by a company this person cannot open, so the
            # deal can neither join it nor add another.
            self.unusable = (
                set(
                    Account.objects.filter(org=self.org)
                    .annotate(**named)
                    .filter(key__in=names)
                    .values_list("key", flat=True)
                )
                - self.accounts.keys()
            )
        _, missing = validate_custom_fields_payload("Account", {}, self.org)
        self.may_add_accounts = not missing

        emails = {
            e.lower() for r in records for e in split_multi(r.get("contact_emails"))
        }
        self.people = {}
        if emails:
            self.people = dict(
                visible_contacts_qs(self.profile)
                .annotate(key=Lower("email"))
                .filter(key__in=emails)
                .values_list("key", "id")
            )

    def clean(self, data, record, problems):
        pipeline = self.default_pipeline
        if "pipeline" in record:
            pipeline = self.pipelines.get(_plain(record["pipeline"]))
            if pipeline is None:
                problems["pipeline"] = "There is no pipeline with that name"
                pipeline = self.default_pipeline
        data["pipeline"] = pipeline
        self._place(data, record, pipeline, problems)
        if "opportunity_type" in data:
            data["opportunity_type"] = self._types.get(
                data["opportunity_type"].lower(), data["opportunity_type"]
            )
        if "lead_source" in data:
            data["lead_source"] = self.sources.get(
                data["lead_source"].lower(), data["lead_source"]
            )

        extra = {"contacts": [], "new_account": None}
        for email in split_multi(record.get("contact_emails")):
            pk = self.people.get(email.lower())
            if pk is None:
                problems["contact_emails"] = "No contact you can open has that email"
            else:
                extra["contacts"].append(pk)
        name = record.get("account_name")
        if name:
            key = name.lower()
            if key in self.accounts:
                data["account"] = self.accounts[key]
            elif (
                key in self.unusable
                or not self.may_add_accounts
                or len(name) > Account._meta.get_field("name").max_length
                or row_problem(Account, self.org, {"name": name})
            ):
                problems["account_name"] = "That company cannot be used"
            else:
                extra["new_account"] = name
        return extra

    def _place(self, data, record, pipeline, problems):
        """Choose the stage from the stage and the outcome columns.

        "Won" or "Lost" in either wins, and an "Open" outcome keeps a deal out
        of the closed stages.
        """
        stages = self.stages[pipeline.id]
        data.pop("stage", None)
        stage = None
        if "stage" in record:
            wanted = _plain(record["stage"])
            stage = next(
                (s for s in stages if wanted in (_plain(s.label), _plain(s.code))), None
            )
            kind = _OUTCOMES.get(wanted)
            if stage is None and kind in CLOSED_KINDS:
                stage = next((s for s in stages if s.kind == kind), None)
            if stage is None:
                problems["stage"] = "That is not a stage of the pipeline"
        if "outcome" in record:
            kind = _OUTCOMES.get(_plain(record["outcome"]))
            if kind is None:
                problems["outcome"] = "Use open, won or lost"
            elif stage is None or stage.kind != kind:
                stage = next((s for s in stages if s.kind == kind), None)
        if stage is not None:
            data["stage"] = stage.code

    def summarize(self, data, extra):
        account = data.get("account")
        stage = next(
            (
                s.label
                for s in self.stages[data["pipeline"].id]
                if s.code == data.get("stage")
            ),
            None,
        )
        amount = data.get("amount")
        return {
            "name": data["name"],
            "company": account.name if account else extra["new_account"],
            "stage": stage,
            "amount": None if amount is None else str(amount),
        }

    def saved_with(self, row):
        values = {}
        name = row.extra["new_account"]
        if name:
            key = name.lower()
            if key not in self.accounts:
                account = Account.objects.create(
                    name=name, org=self.org, created_by=self.profile.user
                )
                if row.assigned_ids:
                    account.assigned_to.add(*row.assigned_ids)
                self.accounts[key] = account
            values["account"] = self.accounts[key]
        if row.serializer.closing:
            # The person the deal belonged to closed it, when the file names
            # just one. Goals count wins by who closed them.
            values["closed_by_id"] = (
                row.assigned_ids[0] if len(row.assigned_ids) == 1 else self.profile.id
            )
        return values

    def created(self, record, row):
        if row.extra["contacts"]:
            record.contacts.add(*row.extra["contacts"])


DealImportPreviewView, DealImportCommitView = import_views(
    DealImport, "Deal", "Opportunities", ("name", "company", "stage", "amount")
)
