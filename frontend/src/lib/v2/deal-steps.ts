/**
 * How far a board card is through the steps of its stage (see "Steps to
 * finish" in `docs/features/pipeline.md`). The kanban card carries
 * `steps_done` and `steps_total` for the stage the deal is in, counting only
 * ticks for steps that stage still has.
 */

export type CardSteps = { done: number; total: number };

/** The card's progress, or `null` when its stage asks for no steps. */
export function cardSteps(card: { steps_done?: number; steps_total?: number }): CardSteps | null {
  const total = card.steps_total ?? 0;
  return total > 0 ? { done: card.steps_done ?? 0, total } : null;
}

/** What the card says, as words a screen reader reads too: "1 of 3 steps". */
export function stepsLabel({ done, total }: CardSteps) {
  return `${done} of ${total} ${total === 1 ? 'step' : 'steps'}`;
}

/** Whether a value from a form action is a `cardSteps` result. */
export function isCardSteps(value: unknown): value is CardSteps | null {
  if (value === null) return true;
  if (typeof value !== 'object') return false;
  const { done, total } = value as Record<string, unknown>;
  return typeof done === 'number' && typeof total === 'number';
}
