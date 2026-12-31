"""Companies from a spreadsheet. See `common.record_import`."""

from accounts.models import Account
from accounts.serializer import AccountCreateSerializer
from common.record_import import (
    PEOPLE_FIELDS,
    RecordImport,
    choice_map,
    import_views,
)
from contacts.services.csv_import import CONTACT_SYNONYMS

_ADDRESS = ("address_line", "city", "state", "postcode", "country")


class _AccountRowSerializer(AccountCreateSerializer):
    """The create serializer, less its own look for a taken name:
    `RecordImport` looked for every name in the file at once."""

    def validate_name(self, name):
        return name


class AccountImport(RecordImport):
    model = Account
    serializer_class = _AccountRowSerializer
    custom_fields_entity = "Account"
    numbers = ("number_of_employees", "annual_revenue")
    required_message = "A company needs a name"
    taken_message = "A company with this name already exists in your organization"
    fields = (
        ("name", "Company name", True),
        ("email", "Email", False),
        ("phone", "Phone", False),
        ("website", "Website", False),
        ("industry", "Industry", False),
        ("number_of_employees", "Number of employees", False),
        ("annual_revenue", "Annual revenue", False),
        ("currency", "Currency", False),
        ("address_line", "Address", False),
        ("city", "City", False),
        ("state", "State", False),
        ("postcode", "Postal code", False),
        ("country", "Country", False),
        ("description", "Notes", False),
        *PEOPLE_FIELDS,
    )
    # The names HubSpot, Salesforce, Zoho CRM and Pipedrive exports use. Their
    # owner columns hold a person's name, so nothing guesses assigned_emails.
    synonyms = {
        "name": (
            "company name",
            "account name",
            "organization name",
            "organisation name",
            "business name",
            "customer name",
            "client name",
            "company",
            "account",
            "organization",
            "organisation",
            "customer",
            "client",
        ),
        "email": CONTACT_SYNONYMS["email"],
        "phone": (*CONTACT_SYNONYMS["phone"], "company phone"),
        "website": (
            "website url",
            "web site",
            "web page",
            "company domain name",
            "domain",
            "url",
        ),
        "industry": (),
        "number_of_employees": ("employees", "company size", "headcount"),
        "annual_revenue": ("revenue", "turnover"),
        "currency": (),
        **{
            name: (
                *CONTACT_SYNONYMS[name],
                *(f"organization {n}" for n in CONTACT_SYNONYMS[name]),
            )
            for name in _ADDRESS
        },
        "description": (*CONTACT_SYNONYMS["description"], "about us"),
        "assigned_emails": (),
        "team_names": CONTACT_SYNONYMS["team_names"],
        "tags": (*CONTACT_SYNONYMS["tags"], "labels", "organization labels"),
    }
    for _name, _billing in (
        ("address_line", ("billing street", "billing address", "organization address")),
        ("city", ("billing city",)),
        ("state", ("billing state", "billing state/province")),
        ("postcode", ("billing code", "billing zip", "billing zip/postal code")),
        ("country", ("billing country",)),
    ):
        synonyms[_name] = (*synonyms[_name], *_billing)

    _industries = choice_map(Account, "industry")

    def clean(self, data, record, problems):
        if "website" in data and "://" not in data["website"]:
            data["website"] = f"https://{data['website']}"
        if "industry" in data:
            data["industry"] = self._industries.get(
                data["industry"].lower(), data["industry"]
            )
        return {}

    def summarize(self, data, extra):
        return {name: data.get(name) for name in ("name", "email", "phone", "city")}


AccountImportPreviewView, AccountImportCommitView = import_views(
    AccountImport, "Account", "Accounts", ("name", "email", "phone", "city")
)
