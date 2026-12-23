"""Buttons on a record: rules whose trigger is a click.

A button shows to people who can edit the record, only to admins when the rule
says so, and only while the rule's conditions hold. Clicking it runs the rule's
actions as the person who clicked (`automation.engine.click`), so it reaches
nothing they could not change by hand.
"""

from automation.capture import BUTTON
from automation.conditions import conditions_match
from automation.engine import _may_act, _rules, _values
from automation.validation import EVERYONE
from common.permissions import is_org_admin

NOT_FINISHED = (
    "This could not be finished, so nothing was changed. "
    "An admin can see why in the rule's run history."
)
# Steps that only ever touch the record itself, whose errors name nothing else.
OWN_RECORD = ("assign", "change_tags")


def buttons_for(profile, adapter, record):
    """The rules `profile` may click on `record`, in list order.

    The caller has checked that they can edit the record.
    """
    admin = is_org_admin(profile)
    found = []
    for rule in _rules(profile.org, adapter.entry.key):
        trigger = rule.trigger
        if trigger.get("event") != BUTTON or not _may_act(rule):
            continue
        if trigger.get("who") != EVERYONE and not admin:
            continue
        values = _values(adapter, record, rule.conditions)
        if conditions_match(rule.match, rule.conditions, values, {}):
            found.append(rule)
    return found


def refusal(run) -> str:
    """Why a failed run failed, as the person who clicked may read it.

    A step on a parent or a linked record names it, and they may not be allowed
    to open that record, so only errors about the record itself are told.
    """
    failed = next((s for s in run.steps if s["status"] == "failed"), None)
    if failed is None:
        return NOT_FINISHED
    action = run.rule.actions[failed["action"]]
    own = failed["type"] in OWN_RECORD or (
        failed["type"] == "set_field" and action.get("target") == "record"
    )
    return failed["text"] if own else NOT_FINISHED
