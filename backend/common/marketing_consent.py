"""Whether a person agreed to marketing, when, and how that was learned.

The date and the source are only ever set here, so nobody can type in proof of
a consent that was not given. A withdrawal is final for everything but a member
changing it by hand: a public form takes anyone's address, so it may record
consent but never undo a withdrawal, and a merged record stays withdrawn.
"""

from django.db import models
from django.utils import timezone

GIVEN = "given"
WITHDRAWN = "withdrawn"
CHOICES = ((GIVEN, "Given"), (WITHDRAWN, "Withdrawn"))
FIELDS = (
    "marketing_consent",
    "marketing_consent_at",
    "marketing_consent_source",
)
BY_HAND = "Entered by hand"


class MarketingConsentModel(models.Model):
    # Empty when nobody has recorded either.
    marketing_consent = models.CharField(
        max_length=16, choices=CHOICES, blank=True, default=""
    )
    marketing_consent_at = models.DateTimeField(null=True, blank=True, editable=False)
    marketing_consent_source = models.CharField(
        max_length=255, blank=True, default="", editable=False
    )

    class Meta:
        abstract = True


def _stamped(value, source):
    if not value:
        return dict(zip(FIELDS, ("", None, "")))
    return dict(zip(FIELDS, (value, timezone.now(), source[:255])))


def record_given(record, source):
    """Record consent given on a public form, and return the changed fields.
    Whatever is already recorded stays: a withdrawal, or the first proof."""
    if record.marketing_consent:
        return set()
    for name, value in _stamped(GIVEN, source).items():
        setattr(record, name, value)
    return set(FIELDS)


def take_over(keeper, other):
    """`other`'s consent goes to `keeper`, the same person, when `keeper` has
    none or `other` is withdrawn. Returns the changed fields."""
    if keeper.marketing_consent == WITHDRAWN or not other.marketing_consent:
        return set()
    if keeper.marketing_consent and other.marketing_consent != WITHDRAWN:
        return set()
    for name in FIELDS:
        setattr(keeper, name, getattr(other, name))
    return set(FIELDS)


def with_consent(queryset, params):
    """`queryset` narrowed by `?marketing_consent=`: given, withdrawn or none."""
    asked = params.get("marketing_consent")
    if not asked:
        return queryset
    if asked not in (GIVEN, WITHDRAWN, "none"):
        return queryset.none()
    return queryset.filter(marketing_consent="" if asked == "none" else asked)


class ConsentStampMixin:
    """For a write serializer listing `marketing_consent`: a change stamps the
    date and the source."""

    def _with_stamp(self, data, current):
        value = data.get("marketing_consent", current)
        return data if value == current else {**data, **_stamped(value, BY_HAND)}

    def create(self, validated_data):
        return super().create(self._with_stamp(validated_data, ""))

    def update(self, instance, validated_data):
        return super().update(
            instance, self._with_stamp(validated_data, instance.marketing_consent)
        )
