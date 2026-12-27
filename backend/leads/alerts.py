"""Lead alerts: an in-app notification, and a phone push where push is on.

Four verbs, each with the lead as its entity and `/leads/<id>` as its link
(but for a converted lead's repeat enquiry, below):

- `lead.assigned` to each member newly put on a lead, from one hook on
  `Lead.assigned_to` (`m2m_changed`, `post_add`), so every path that assigns
  is covered once. Whoever made the change is not told: the request's
  profile, or the one `update_lead` names. A running automation rule is no
  person, so everyone it adds is told.
- `lead.created` to the org's admins, for a lead that arrived through intake
  (a lead webhook, a lead address or a web form) and still has no active
  member on it a minute later (`notify_created`).
- `lead.enquired` to the assignees when a lead enquires again (`notify_enquired`).
  On a converted lead it goes to the owners of the contact the lead became,
  with the contact as its entity and `/contacts/<id>` as its link.
- `lead.waiting` from the waiting reminder (`notify_waiting`).

The shared parts, `quiet()` for bulk writes among them, are in `common.alerts`.
"""

from functools import partial

from celery import shared_task
from django.db import transaction
from django.db.models import Q
from django.db.models.signals import m2m_changed
from django.dispatch import receiver

from common.alerts import is_quiet, members, newly_assigned, one_line, tell
from common.models import Profile
from common.tasks import clear_rls_context, set_rls_context
from leads.models import Lead
from leads.sources import source_labels

ASSIGNED = "lead.assigned"
CREATED = "lead.created"
ENQUIRED = "lead.enquired"
WAITING = "lead.waiting"

PUSH_TEXT = {
    ASSIGNED: "New lead assigned: {name}{source}",
    CREATED: "New lead: {name}{source}",
    ENQUIRED: "{name} enquired again{source}",
    WAITING: "{name} is waiting for a reply",
}
# Long enough for a web form's rotation, and an automation rule, which runs
# after the intake's transaction commits, to put someone on a new lead.
CREATED_DELAY_SECONDS = 60


def display_name(lead):
    """The lead's name on one line, else its company, email or title."""
    full = " ".join(filter(None, (lead.first_name, lead.last_name)))
    name = full or lead.company_name or lead.email or lead.title or "Lead"
    return one_line(name) or "Lead"


def contact_name(contact):
    """The contact's first and last name on one line, as the contact list
    shows it, else its email."""
    full = " ".join(filter(None, (contact.first_name, contact.last_name)))
    return one_line(full or contact.email or "") or "Contact"


def source_label(lead):
    if not lead.source:
        return ""
    return source_labels(lead.org).get(lead.source, lead.source)


def push_body(verb, name, source):
    return PUSH_TEXT[verb].format(name=name, source=f" ({source})" if source else "")


def _admins(org_id):
    """`common.permissions.is_org_admin` as a query."""
    admin = Q(role="ADMIN") | Q(user__is_superuser=True)
    return list(members(Profile.objects.filter(admin, org_id=org_id)))


def _assignees(lead):
    return list(members(lead.assigned_to.filter(org_id=lead.org_id)))


def _lead_alert(recipients, verb, lead, actor=None, pushing=None):
    link = f"/leads/{lead.pk}"
    _alert(recipients, verb, lead, lead, link, display_name(lead), actor, pushing)


def _alert(recipients, verb, lead, record, link, name, actor=None, pushing=None):
    """Tell `recipients` about `record`, named `name` and opened at `link`,
    with `lead`'s source."""
    if is_quiet() or not recipients:
        return
    source = source_label(lead)
    tell(
        recipients,
        verb,
        record,
        link,
        name=name,
        actor=actor,
        data={"source": source},
        push=push_body(verb, name, source),
        pushing=pushing,
    )


@receiver(m2m_changed, sender=Lead.assigned_to.through)
def lead_assigned(sender, instance, action, reverse, pk_set, **kwargs):
    people, assigner = newly_assigned(instance, action, reverse, pk_set)
    _lead_alert(people, ASSIGNED, instance, actor=assigner)


def queue_created(lead):
    """Queue `notify_created` for a new intake lead once it commits."""
    if is_quiet():
        return
    transaction.on_commit(
        partial(
            notify_created.apply_async,
            (str(lead.pk), str(lead.org_id)),
            countdown=CREATED_DELAY_SECONDS,
        ),
        robust=True,
    )


@shared_task
def notify_created(lead_id, org_id):
    """Tell the admins about an intake lead that still has no active member
    on it, unless it has gone."""
    set_rls_context(org_id)
    try:
        lead = (
            Lead.objects.filter(pk=lead_id, org_id=org_id, is_active=True)
            .select_related("org")
            .first()
        )
        if lead is None or _assignees(lead):
            return
        _lead_alert(_admins(org_id), CREATED, lead)
    finally:
        clear_rls_context()


def notify_enquired(lead, contact=None):
    """A repeat enquiry. With `contact`, the contact a converted lead became,
    only that contact's active owners are told, and nobody when it has none."""
    if contact is None:
        _lead_alert(_assignees(lead), ENQUIRED, lead)
        return
    owners = list(members(contact.assigned_to.filter(org_id=lead.org_id)))
    link = f"/contacts/{contact.pk}"
    _alert(owners, ENQUIRED, lead, contact, link, contact_name(contact))


def notify_waiting(lead, pushing=None):
    """The waiting reminder: the lead's members, else the org's admins.
    `pushing` is `push_configured()`, read once by a caller alerting many."""
    recipients = _assignees(lead) or _admins(lead.org_id)
    _lead_alert(recipients, WAITING, lead, pushing=pushing)
