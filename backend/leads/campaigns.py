"""Which ad or campaign brought a lead: the tags on the link the person
followed, kept as they arrived.

Only the intake writes them (web forms and lead webhooks), and conversion
copies them. They come from a stranger's browser, so only the keys below are
kept, each as plain text cut to `MAX_LENGTH`.
"""

from django.db.models import Count, Q
from django.db.models.fields.json import KeyTextTransform
from rest_framework import serializers

from leads.models import Lead

TAGS = (
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "gclid",
    "fbclid",
    "msclkid",
)
# Google Ads' lead form webhook writes its click id this way.
ALIASES = {"gcl_id": "gclid"}
MAX_LENGTH = 500
MAX_ROWS = 50


def read_tags(body) -> dict[str, str]:
    """The tags in a form's or a webhook's post, by its top-level names."""
    found = {}
    for name in (*TAGS, *ALIASES):
        value = body.get(name)
        if not isinstance(value, str):
            continue
        text = value.replace("\x00", "").strip()[:MAX_LENGTH]
        if text:
            found.setdefault(ALIASES.get(name, name), text)
    return found


class CampaignTagsField(serializers.DictField):
    """`campaign_tags` on a lead, contact or deal, which no client may set."""

    child = serializers.CharField()

    def __init__(self, **kwargs):
        kwargs["read_only"] = True
        super().__init__(**kwargs)


def campaign_outcomes(org, start, since) -> list[dict]:
    """Each campaign's leads that arrived, were won or were lost since
    `start`, and what it cost from the day `since`, the busiest first. One that
    cost money and brought nobody has a row too."""
    from leads.ad_spend import spend_since

    won, lost, new = (
        Q(won_at__gte=start),
        Q(lost_at__gte=start),
        Q(created_at__gte=start),
    )
    counted = (
        Lead.objects.filter(won | lost | new, org=org)
        .annotate(campaign=KeyTextTransform("utm_campaign", "campaign_tags"))
        .exclude(campaign=None)
        .order_by()
        .values("campaign")
        .annotate(
            won=Count("pk", filter=won),
            lost=Count("pk", filter=lost),
            new_leads=Count("pk", filter=new),
        )
    )
    spend = spend_since(org, since)
    rows = {row["campaign"]: row for row in counted.iterator()}
    for campaign in spend:
        rows.setdefault(
            campaign, {"campaign": campaign, "won": 0, "lost": 0, "new_leads": 0}
        )
    busiest = sorted(
        rows.values(),
        key=lambda row: (
            -row["new_leads"],
            -row["won"],
            -spend.get(row["campaign"], 0),
            row["campaign"],
        ),
    )
    return [
        {
            **row,
            "win_rate": round(100 * row["won"] / (row["won"] + row["lost"]))
            if row["won"] + row["lost"]
            else None,
            "spend": _money(spend.get(row["campaign"])),
            "cost_per_lead": _money(spend.get(row["campaign"]), row["new_leads"]),
            "cost_per_win": _money(spend.get(row["campaign"]), row["won"]),
        }
        for row in busiest[:MAX_ROWS]
    ]


def _money(amount, share=1):
    return None if amount is None or not share else f"{amount / share:.2f}"
