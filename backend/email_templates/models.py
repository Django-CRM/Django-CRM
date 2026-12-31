from django.db import models

from common.base import BaseOrgModel
from common.models import Profile

# The filled-in email travels inside a `mailto:` link, and some mail apps cut
# a longer one short.
MAX_BODY_LENGTH = 2000


class EmailTemplate(BaseOrgModel):
    """An email people send often, filled in for a lead or a contact and opened
    in their own mail app. Nothing is sent from here.

    With no owner it is shared with the whole org; with one, only the owner
    sees it.
    """

    name = models.CharField(max_length=100)
    subject = models.CharField(max_length=200, blank=True, default="")
    body = models.TextField(max_length=MAX_BODY_LENGTH)
    owner = models.ForeignKey(
        Profile,
        on_delete=models.CASCADE,
        related_name="email_templates",
        null=True,
        blank=True,
    )

    class Meta:
        db_table = "email_template"
        ordering = ("name", "id")
        indexes = [models.Index(fields=["org", "-created_at"])]

    def __str__(self):
        return self.name
