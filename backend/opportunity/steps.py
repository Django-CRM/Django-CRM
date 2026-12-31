"""What has to be done in a stage before a deal moves on (#902).

An admin lists the steps on an open stage and anyone who may open the deal
ticks them off. Moving the deal forward needs every step of the stage it is in
and of any open stage it skips. Moving back, to a lost stage or to another
pipeline is never held up, and neither is a deal reopened from a closed stage.

`Opportunity.save` calls `check_move`, so the form, the board, bulk edits,
automation and the API all meet it. As with the validation rules, a move with
nobody to show the message to goes through.
"""

from opportunity.workflow import LOST, OPEN, WON


def check_move(deal, old_code, old_pipeline_id):
    """Raise `RuleBroken` when `deal`, about to be saved in a new stage, leaves
    steps undone behind it."""
    from automation.save_rules import RuleBroken, enforced
    from opportunity.models import DealStage, DealStepDone

    if old_pipeline_id != deal.pipeline_id or not enforced():
        return
    stages = list(DealStage.objects.filter(pipeline_id=deal.pipeline_id))
    codes = [stage.code for stage in stages]
    if old_code not in codes or deal.stage not in codes:
        return
    start, end = codes.index(old_code), codes.index(deal.stage)
    target = stages[end]
    if stages[start].kind != OPEN or target.kind == LOST:
        return
    if target.kind == WON:
        # Winning passes every open stage, wherever the won one is listed.
        end = len(stages)
    asked = [
        (stage, step)
        for stage in stages[start:end]
        if stage.kind == OPEN
        for step in stage.steps
    ]
    if not asked:
        return
    done = {
        str(pk)
        for pk in DealStepDone.objects.filter(deal=deal).values_list("step", flat=True)
    }
    left = [
        step["label"] if stage.code == old_code else f"{step['label']} ({stage.label})"
        for stage, step in asked
        if step["id"] not in done
    ]
    if left:
        raise RuleBroken(
            {"stage": [f"Before {target.label}, finish: {'; '.join(left)}."]}
        )


def steps_of(deal):
    """The steps of the stage `deal` is in, as the API returns them."""
    from opportunity.models import DealStepDone

    stage = deal.current_stage()
    if stage is None or not stage.steps:
        return []
    ticks = {
        str(tick.step): tick
        for tick in DealStepDone.objects.filter(deal=deal).select_related(
            "done_by__user"
        )
    }
    rows = []
    for step in stage.steps:
        tick = ticks.get(step["id"])
        user = tick.done_by.user if tick and tick.done_by else None
        rows.append(
            {
                **step,
                "done": tick is not None,
                "done_by": (user.name or user.email) if user else "",
                "done_at": tick.created_at if tick else None,
            }
        )
    return rows
