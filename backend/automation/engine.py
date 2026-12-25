"""Running automation rules on the changes `automation.capture` collects.

`process` takes each change, re-reads its record, and runs every matching
rule of the org on that object in list order, up to and including the first
matching rule set to stop processing. Each rule runs in its own
transaction as its owner and is recorded as an `AutomationRun`. A rule's own
writes are changes of the same chain, processed after it one level deeper,
up to `MAX_DEPTH`; a rule acts on a record once per chain and never on its own
run's writes, and an org runs at most `RUNS_PER_HOUR` rules an hour.

A rule with `wait_hours` is held as an `AutomationWait` instead, and `run_due`
runs it when the time comes if the record still matches. `run_due` also runs the
rules on a date, for the records whose date has come, and those on a schedule.

`click` runs one rule whose trigger is a button, as the person who clicked.
"""

import logging
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from datetime import timedelta
from decimal import Decimal

from crum import impersonate
from django.core.cache import cache
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from automation.actions import RunContext, StepFailed, StepSkipped, plan_action
from automation.capture import DATE, SCHEDULE, UPDATED
from automation.conditions import (
    UPDATE_ONLY,
    conditions_match,
    trigger_holds,
    trigger_matches,
)
from automation.limits import (
    DATE_HOUR,
    LOOKS_PER_PASS,
    MAX_DEPTH,
    RUNS_PER_HOUR,
    WAITS_PER_PASS,
)
from automation.models import (
    DONE,
    FAILED,
    SKIPPED,
    AutomationRule,
    AutomationRun,
    AutomationWait,
)
from automation.objects import adapter_for
from automation.plan import runnable
from automation.serializers import RULE_KEYS
from automation.tasks import prune_org_runs
from automation.validation import active_people, validate_rule
from common import notifications
from common.actor import acting_for
from common.models import Org
from common.org_time import org_timezone
from common.permissions import is_org_admin
from common.tasks import set_rls_context

logger = logging.getLogger(__name__)

PLANNED = "planned"
UNDONE = "undone"
SOMETHING_WENT_WRONG = "Something went wrong in this step"
FAILED_VERB = "automation.failed"
LIMIT_VERB = "automation.limit"
SETTINGS_PATH = "/settings/automation"
NOTICE_EVERY = timedelta(hours=24)
PRUNE_EVERY = 24 * 60 * 60
WINDOW_SECONDS = 60 * 60


@dataclass
class Chain:
    """One saved change and every change the rules it sets off go on to make."""

    id: uuid.UUID = field(default_factory=uuid.uuid4)
    # (rule id, record id) pairs a rule has acted on.
    seen: set = field(default_factory=set)
    changes: dict = field(default_factory=dict)
    wrote: bool = False


_chain: ContextVar[Chain | None] = ContextVar("automation_chain", default=None)


class _RuleFailed(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def current_chain():
    """The chain a running rule belongs to, or None when no rule is running.

    Capture merges the changes a rule's own writes make into the chain's
    `changes`, a dict keyed by `(object_key, record_id)` like a request's.
    """
    return _chain.get()


def process(changes) -> None:
    """Run the rules each of `changes` sets off. Never raises."""
    for change in changes:
        try:
            with _as_org(change.org_id):
                _start(change)
        except Exception:
            # Logged without the record's data.
            logger.exception("Automation rules could not run for a change")


def click(rule, record, person, answer) -> AutomationRun:
    """Run `rule`'s actions on `record` as `person`, and answer the run.

    The caller has checked that `person` may click it here
    (`automation.buttons`). A click past the org's hourly limit is counted on
    the rule's skipped run, which is what it answers then.
    """
    org = rule.org
    adapter = adapter_for(org, rule.object_key)
    chain = Chain()
    token = _chain.set(chain)
    try:
        window = timezone.now().replace(minute=0, second=0, microsecond=0)
        if _runs_since(org, window) >= RUNS_PER_HOUR:
            _skip(org, chain, rule, adapter, record, 1, None, window)
            return AutomationRun.objects.get(
                org=org, rule=rule, status=SKIPPED, window_start=window
            )
        chain.seen.add((rule.pk, str(record.pk)))
        ran = _run(org, chain, rule, adapter, record, 1, None, person, answer)
        run = AutomationRun.objects.get(org=org, rule=rule, chain_id=chain.id)
        if ran is not None:
            _follow(org, chain, rule, ran, 1)
        return run
    finally:
        _chain.reset(token)
        if chain.wrote:
            _prune(org)


def _follow(org, chain, rule, ran, depth):
    """Run the rules set off by what `ran` wrote. The run stands whatever they do."""
    run_id, produced = ran
    for later in produced.values():
        try:
            _handle(org, chain, later, depth + 1, run_id, rule.pk)
        except Exception:
            logger.exception("Rules set off by a run could not run")


def run_due(org) -> int:
    """Run the org's waits, dates and schedules whose time has come; how many
    rules ran."""
    return _run_waits(org) + _run_dates(org) + _run_schedules(org)


def _todays(org, event):
    """The org's own time, and its rules on `event` that may act by now."""
    active = AutomationRule.objects.filter(
        org=org, is_active=True, paused_reason="", trigger__event=event
    )
    keys = set(active.values_list("object_key", flat=True))
    with org_timezone(org):
        now = timezone.localtime()
    if not keys or now.hour < DATE_HOUR:
        return now, []
    return now, [
        rule
        for key in sorted(keys)
        for rule in _rules(org, key)
        if rule.trigger.get("event") == event and _may_act(rule)
    ]


def _full(org, now, ran) -> bool:
    window = now.replace(minute=0, second=0, microsecond=0)
    return ran >= WAITS_PER_PASS or _runs_since(org, window) >= RUNS_PER_HOUR


def _run_today(org, rule, adapter, record, now) -> bool:
    """Run `rule` on `record` unless a doubled pass has today; the run itself is
    the lasting mark (`_done_today`)."""
    mark = f"automation-date:{rule.pk}:{record.pk}:{now.date()}"
    if not cache.add(mark, 1, 24 * 60 * 60):
        return False
    _run_alone(org, rule, adapter, record)
    return True


def _done_today(org, rule, now):
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return (
        AutomationRun.objects.filter(org=org, rule=rule, created_at__gte=midnight)
        .exclude(status=SKIPPED)
        .values_list("record_id", flat=True)
    )


def _run_dates(org) -> int:
    """Run the org's rules on a date for the records whose day is today.

    From `DATE_HOUR` in the org's time zone, at most once a day per rule and
    record. The day is looked at again each pass, so a record added or changed
    later that day still counts, and one past the hourly limit is tried again.
    """
    now, rules = _todays(org, DATE)
    ran = 0
    for rule in rules:
        try:
            for adapter, record in _reached(org, rule, now):
                if _full(org, now, ran):
                    return ran
                ran += _run_today(org, rule, adapter, record, now)
        except Exception:
            logger.exception("Automation rule %s could not run", rule.pk)
    return ran


def _run_schedules(org) -> int:
    """Run the org's scheduled rules whose weekday is today, on every match.

    From `DATE_HOUR` in the org's time zone. Each record is looked at once that
    day, `LOOKS_PER_PASS` a pass, and `swept_to` keeps the place in between.
    """
    now, rules = _todays(org, SCHEDULE)
    today, looks, ran = now.date(), LOOKS_PER_PASS, 0
    for rule in rules:
        begun = rule.swept_on == today
        if rule.trigger.get("weekday") not in (None, today.weekday()) or (
            begun and rule.swept_to is None
        ):
            continue
        adapter = adapter_for(org, rule.object_key)
        if adapter is None or _errors(org, rule):
            continue
        ids = adapter.scan(org, rule.swept_to if begun else None, looks)
        done = set(_done_today(org, rule, now).filter(record_id__in=ids))
        last, stopped = None, False
        for pk in ids:
            try:
                record = None if pk in done else adapter.load(org, pk)
                if record is not None and conditions_match(
                    rule.match,
                    rule.conditions,
                    _values(adapter, record, rule.conditions),
                    {},
                ):
                    if _full(org, now, ran):
                        stopped = True
                        break
                    ran += _run_today(org, rule, adapter, record, now)
            except Exception:
                logger.exception("Automation rule %s could not run", rule.pk)
            last = pk
        if not stopped and len(ids) < looks:
            _swept(org, rule, today, None)
        elif last is not None:
            _swept(org, rule, today, last)
        looks -= len(ids)
        if stopped or looks <= 0:
            break
    return ran


def _swept(org, rule, day, to):
    # Not a save: the rule itself has not changed.
    AutomationRule.objects.filter(org=org, pk=rule.pk).update(swept_on=day, swept_to=to)


def _reached(org, rule, now):
    """`(adapter, record)` for each match whose day is today and has no run yet."""
    adapter = adapter_for(org, rule.object_key)
    # A field switched off since keeps its values, and the list says the rule
    # needs attention.
    if adapter is None or _errors(org, rule):
        return
    field = rule.trigger["field"]
    day = now.date() - timedelta(days=rule.trigger["days"])
    records = (
        adapter.on_date(org, field, day)
        .exclude(pk__in=_done_today(org, rule, now))
        .order_by("pk")
    )
    for pk in list(records.values_list("pk", flat=True)):
        record = adapter.load(org, pk)
        if record is None:
            continue
        values = _values(adapter, record, [*rule.conditions, rule.trigger])
        # An earlier run in this pass may have moved the date.
        if values.get(field) == day.isoformat() and conditions_match(
            rule.match, rule.conditions, values, {}
        ):
            yield adapter, record


def _run_waits(org) -> int:
    """Run the org's waits whose time has come; how many rules ran.

    A wait is deleted before its rule runs, so a doubled pass or a crash never
    acts twice. Past the hourly limit the rest stay, for the next hour.
    """
    now = timezone.now()
    due = list(
        AutomationWait.objects.filter(org=org, due_at__lte=now)
        .select_related("rule__owner__user")
        .order_by("due_at")[:WAITS_PER_PASS]
    )
    if not due:
        return 0
    allowed = {key: {r.pk for r in _rules(org, key)} for key in _keys(due)}
    window = now.replace(minute=0, second=0, microsecond=0)
    ran = 0
    for wait in due:
        if _runs_since(org, window) >= RUNS_PER_HOUR:
            break
        claimed, _ = AutomationWait.objects.filter(
            org=org, pk=wait.pk, due_at=wait.due_at
        ).delete()
        if not claimed or wait.rule_id not in allowed[wait.rule.object_key]:
            continue
        try:
            ran += _run_wait(org, wait)
        except Exception:
            logger.exception("Automation rule %s could not run", wait.rule_id)
    return ran


def _keys(waits):
    return {wait.rule.object_key for wait in waits}


def _run_wait(org, wait) -> bool:
    """Run a claimed wait's rule if its record still matches; whether it ran."""
    rule = wait.rule
    adapter = adapter_for(org, rule.object_key)
    record = adapter.load(org, wait.record_id) if adapter is not None else None
    if record is None or not _may_act(rule):
        return False
    values = _values(adapter, record, [*rule.conditions, rule.trigger])
    if not trigger_holds(rule.trigger, values.get(rule.trigger.get("field"))):
        return False
    if not conditions_match(rule.match, rule.conditions, values, wait.previous):
        return False
    _run_alone(org, rule, adapter, record, wait.depth, wait.triggered_by_id)
    return True


def _run_alone(org, rule, adapter, record, depth=1, cause=None):
    """Run `rule` on `record` in a chain of its own, and the rules that sets off."""
    chain = Chain()
    chain.seen.add((rule.pk, str(record.pk)))
    token = _chain.set(chain)
    try:
        done = _run(org, chain, rule, adapter, record, depth, cause)
        if done is not None and depth < MAX_DEPTH:
            _follow(org, chain, rule, done, depth)
    finally:
        _chain.reset(token)
        if chain.wrote:
            _prune(org)


def _hold(org, rule, record, previous, depth, cause):
    """Hold `rule` on `record` for its `wait_hours`, from now if held already."""
    read = {c.get("field") for c in rule.conditions if c.get("op") in UPDATE_ONLY}
    AutomationWait.objects.update_or_create(
        org=org,
        rule=rule,
        record_id=record.pk,
        defaults={
            "due_at": timezone.now() + timedelta(hours=rule.wait_hours),
            "previous": {
                key: float(old) if isinstance(old, Decimal) else old
                for key, old in previous.items()
                if key in read
            },
            "depth": depth,
            "triggered_by_id": cause,
        },
    )


def try_rule(rule, record, owner=None) -> list[dict]:
    """What each of the rule's actions would do on `record`, writing nothing.

    Plans as the rule's owner, or as `owner` (the admin trying it) when nobody
    has switched it on yet. A rule that no longer validates answers every step
    failed, with that step's own error or else the rule's first.
    """
    org = rule.org
    actions = rule.actions if isinstance(rule.actions, list) else []
    errors = _errors(org, rule)
    if errors:
        first = _first_error(errors)
        return [
            _step(i, action, FAILED, _first_error(errors, f"actions[{i}]") or first)
            for i, action in enumerate(actions)
        ]
    adapter = adapter_for(org, rule.object_key)
    ctx = RunContext(org, rule, record, adapter, rule.owner or owner)
    steps = []
    for index, action in enumerate(actions):
        try:
            text = plan_action(ctx, index, action).text
            steps.append(_step(index, action, PLANNED, text))
        except StepSkipped as exc:
            steps.append(_step(index, action, SKIPPED, exc.text))
        except Exception as exc:
            steps.append(_step(index, action, FAILED, _failure(exc, rule, index)))
    return steps


def notify_failure(rule, reason):
    """Tell the rule's owner it failed, at most once a day per rule."""
    owner = rule.owner
    if owner is None:
        return
    now = timezone.now()
    due = Q(last_failure_notice_at__isnull=True) | Q(
        last_failure_notice_at__lt=now - NOTICE_EVERY
    )
    claimed = AutomationRule.objects.filter(due, org_id=rule.org_id, pk=rule.pk).update(
        last_failure_notice_at=now
    )
    if not claimed:
        return
    notifications.create(
        owner,
        FAILED_VERB,
        entity_name=rule.name[:255],
        link=f"{SETTINGS_PATH}/{rule.pk}",
        data={"rule": rule.name, "rule_id": str(rule.pk), "reason": reason},
    )


@contextmanager
def _as_org(org_id):
    """Run the block with the RLS context set to `org_id`, then restore it."""
    if connection.vendor != "postgresql":
        yield
        return
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_setting('app.current_org', true)")
        previous = cursor.fetchone()[0] or ""
    set_rls_context(org_id)
    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('app.current_org', %s, false)", [previous]
            )


def _start(change):
    org = Org.objects.filter(pk=change.org_id).first()
    if org is None:
        return
    chain = Chain()
    token = _chain.set(chain)
    try:
        _handle(org, chain, change, 1, None, None)
    finally:
        _chain.reset(token)
    if chain.wrote:
        _prune(org)


def _prune(org):
    """Queue deleting the org's expired runs, at most once a day per org.

    Queued, never run here: each deleted run first has its `triggered_by`
    children set null, row by row, and a request must not wait on that.
    """
    org_id = str(org.pk)
    try:
        if cache.add(
            f"automation-prune:{org_id}:{timezone.now().date()}", 1, PRUNE_EVERY
        ):
            transaction.on_commit(lambda: _queue_prune(org_id))
    except Exception:
        logger.exception(
            "Could not queue pruning the automation runs of org %s", org_id
        )


def _queue_prune(org_id):
    try:
        prune_org_runs.delay(org_id)
    except Exception:
        # Not the exception: a broker error can carry the broker's URL.
        logger.warning("Could not queue pruning the automation runs of org %s", org_id)


def _handle(org, chain, change, depth, cause, cause_rule):
    """Run the rules `change` sets off, `depth` deep in `chain`, after run
    `cause` of the rule with id `cause_rule`."""
    adapter = adapter_for(org, change.object_key)
    record = adapter.load(org, change.record_id) if adapter is not None else None
    if record is None:
        return
    change = _confirmed(adapter, record, change)
    if change is None:
        return
    for rule in _rules(org, change.object_key):
        try:
            matched = _consider(org, chain, rule, change, depth, cause, cause_rule)
        except Exception:
            logger.exception("Automation rule %s could not run", rule.pk)
            continue
        if matched and rule.stop_processing:
            break


def _confirmed(adapter, record, change):
    """`change` less the fields whose re-read value is not the captured one.

    A write rolled back later in the request, or a save of stale in-memory
    fields, was captured without sticking, so it must not set rules off.
    """
    if change.event != UPDATED:
        return change
    kept = {}
    for key, (old, new) in change.changes.items():
        try:
            if adapter.read(record, key) == new:
                kept[key] = (old, new)
        except KeyError:
            continue
    return replace(change, changes=kept) if kept else None


def _rules(org, object_key):
    """The org's rules on `object_key` that may run, in list order."""
    active = list(
        AutomationRule.objects.filter(org=org, is_active=True, paused_reason="")
        .select_related("owner__user")
        .order_by("position", "created_at")
    )
    allowed = runnable(org, active).rule_ids
    return [r for r in active if r.object_key == object_key and r.id in allowed]


def _may_act(rule):
    """Whether the rule's owner is an active admin of its org."""
    owner = rule.owner
    return (
        owner is not None
        and owner.org_id == rule.org_id
        and owner.is_active
        and owner.user.is_active
        and is_org_admin(owner)
    )


def _consider(org, chain, rule, change, depth, cause, cause_rule):
    """Run `rule` on `change` if its trigger and conditions match, and answer
    True when they do, whatever the run's outcome. A rule that waits is held."""
    if rule.pk == cause_rule:
        return
    if not _may_act(rule) or not trigger_matches(rule.trigger, change):
        return
    if (rule.pk, str(change.record_id)) in chain.seen:
        return
    adapter = adapter_for(org, rule.object_key)
    record = adapter.load(org, change.record_id) if adapter is not None else None
    if record is None:
        return
    # An earlier rule may have moved the record since the change was captured.
    change = _confirmed(adapter, record, change)
    if change is None or not trigger_matches(rule.trigger, change):
        return
    previous = {key: old for key, (old, _) in change.changes.items()}
    values = _values(adapter, record, rule.conditions)
    if not conditions_match(rule.match, rule.conditions, values, previous):
        return
    if rule.wait_hours:
        _hold(org, rule, record, previous, depth, cause)
        return True
    window = timezone.now().replace(minute=0, second=0, microsecond=0)
    if _runs_since(org, window) >= RUNS_PER_HOUR:
        _skip(org, chain, rule, adapter, record, depth, cause, window)
        return True
    chain.seen.add((rule.pk, str(record.pk)))
    ran = _run(org, chain, rule, adapter, record, depth, cause)
    if ran is None or depth >= MAX_DEPTH:
        return True
    run_id, produced = ran
    for later in produced.values():
        _handle(org, chain, later, depth + 1, run_id, rule.pk)
    return True


def _values(adapter, record, conditions):
    """The record's current values of the fields `conditions` read."""
    values = {}
    for condition in conditions:
        key = condition.get("field")
        if isinstance(key, str) and key not in values:
            try:
                values[key] = adapter.read(record, key)
            except KeyError:
                continue
    return values


def _runs_since(org, window):
    return (
        AutomationRun.objects.filter(org=org, created_at__gte=window)
        .exclude(status=SKIPPED)
        .count()
    )


def _skip(org, chain, rule, adapter, record, depth, cause, window):
    """Count one more run of `rule` past the hourly limit on its row for `window`."""
    with transaction.atomic():
        first = not AutomationRun.objects.filter(
            org=org, status=SKIPPED, window_start=window
        ).exists()
        row, created = AutomationRun.objects.select_for_update().get_or_create(
            org=org,
            rule=rule,
            status=SKIPPED,
            window_start=window,
            defaults={
                "object_key": rule.object_key,
                "record_id": record.pk,
                "record_name": adapter.name(record)[:255],
                "chain_id": chain.id,
                "depth": depth,
                "triggered_by_id": cause,
                "skipped_count": 1,
                "reason": _skipped(1),
            },
        )
        if not created:
            row.skipped_count += 1
            row.reason = _skipped(row.skipped_count)
            row.save(update_fields=["skipped_count", "reason", "updated_at"])
    chain.wrote = True
    # The row check misses another process crossing the limit at the same moment.
    key = f"automation-limit:{org.pk}:{window.isoformat()}"
    if first and cache.add(key, 1, WINDOW_SECONDS):
        data = {"window_start": window.isoformat()}
        for person in active_people(org).select_related("user"):
            if is_org_admin(person):
                notifications.create(person, LIMIT_VERB, link=SETTINGS_PATH, data=data)


def _skipped(count):
    return f"{count} runs skipped: the org reached its hourly limit"


def _run(org, chain, rule, adapter, record, depth, cause, clicked_by=None, answer=None):
    """Run `rule` on `record` and record it, as its owner or as `clicked_by`.

    Answers `(run id, the changes its writes made)` when it is done, or None
    when it failed: then nothing it wrote is kept and its owner is told.
    """
    run_id = uuid.uuid4()
    owner = clicked_by or rule.owner

    def write(status, steps, reason=""):
        AutomationRun.objects.create(
            id=run_id,
            org=org,
            rule=rule,
            object_key=rule.object_key,
            record_id=record.pk,
            record_name=adapter.name(record)[:255],
            status=status,
            reason=reason[:255],
            chain_id=chain.id,
            depth=depth,
            triggered_by_id=cause,
            steps=steps,
            clicked_by=clicked_by,
            answer=answer or "",
        )
        chain.wrote = True

    def fail(steps, reason):
        write(FAILED, steps, reason)
        notify_failure(rule, reason)

    errors = _errors(org, rule)
    if errors:
        fail([], _first_error(errors))
        return None
    ctx = RunContext(org, rule, record, adapter, owner, run_id, answer)
    planned = []
    for index, action in enumerate(rule.actions):
        try:
            planned.append((index, action, plan_action(ctx, index, action)))
        except StepSkipped as exc:
            planned.append((index, action, exc))
        except Exception as exc:
            text = _failure(exc, rule, index)
            fail([_step(index, action, FAILED, text)], text)
            return None

    steps = []
    outer, chain.changes = chain.changes, {}
    try:
        with impersonate(owner.user), acting_for(owner, rule.name):
            try:
                # Written last inside the transaction, so the emails it queues
                # for after the commit find their run.
                with transaction.atomic():
                    _apply(rule, planned, steps)
                    write(DONE, steps)
            except _RuleFailed as failure:
                fail(steps, failure.reason)
                return None
        return run_id, chain.changes
    finally:
        chain.changes = outer


def _apply(rule, planned, steps):
    """Apply each planned step, adding its entry to `steps`; `_RuleFailed` on a failure."""
    for index, action, step in planned:
        if isinstance(step, StepSkipped):
            steps.append(_step(index, action, SKIPPED, step.text))
            continue
        try:
            steps.append(_step(index, action, DONE, step.apply()))
        except StepSkipped as exc:
            steps.append(_step(index, action, SKIPPED, exc.text))
        except Exception as exc:
            text = _failure(exc, rule, index)
            # The rule rolls back, so no step before this one stands.
            for entry in steps:
                if entry["status"] == DONE:
                    entry["status"] = UNDONE
            steps.append(_step(index, action, FAILED, text))
            raise _RuleFailed(text) from exc


def _failure(exc, rule, index):
    """What a step's failure says: its own text, or a plain sentence for a bug."""
    if isinstance(exc, StepFailed):
        return exc.text
    logger.exception("Action %s of automation rule %s broke", index, rule.pk)
    return SOMETHING_WENT_WRONG


def _errors(org, rule):
    return validate_rule(org, {key: getattr(rule, key) for key in RULE_KEYS})


def _first_error(errors, prefix=None):
    """The first error as "path: message", the first under `prefix` if given."""
    for path, messages in errors.items():
        if prefix is None or path == prefix or path.startswith(f"{prefix}."):
            return f"{path}: {messages[0]}"
    return None


def _step(index, action, status, text):
    kind = action.get("type") if isinstance(action, dict) else None
    return {"action": index, "type": kind, "status": status, "text": text}
