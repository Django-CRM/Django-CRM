/**
 * Read-only cards on a drag-and-drop board.
 *
 * Every kanban card the API sends carries `can_move`, the server's own answer
 * to whether this viewer may move it (a ticket watcher, for one, can open a
 * ticket but not move it). A card that says false is drawn with `data-locked`
 * and offers no "Move to" menu; this module keeps it from being dragged.
 *
 * svelte-dnd-action has no per-item switch. It listens for `mousedown`,
 * `touchstart` and a Space or Enter `keydown` on every card in a zone, so the
 * zone runs `holdLockedCard` in the capture phase for those three events: an
 * event that starts inside a locked card is stopped before it reaches the
 * card's own listeners. Nothing is `preventDefault`ed, so the card's link
 * still opens. The server refuses the move either way; this only stops the
 * board from offering one it would refuse.
 */

/**
 * How long a finger rests on a card before it lifts, for the zone's
 * `delayTouchStart`. Without a wait every swipe that starts on a card drags it,
 * and a board on a phone is nearly all cards.
 */
export const TOUCH_HOLD_MS = 220;

/** The keys svelte-dnd-action starts a keyboard drag with. */
const DRAG_KEYS = new Set([' ', 'Enter']);

/**
 * Whether a card may be dragged. Anything but an explicit `true` is locked,
 * so a payload without the field offers no drag rather than one the server
 * may refuse.
 */
export function canMoveCard(row: { can_move?: unknown }) {
  return row?.can_move === true;
}

/**
 * Capture-phase handler for a board zone's `mousedown`, `touchstart` and
 * `keydown`. Stops the event when it starts inside a `[data-locked]` card.
 */
export function holdLockedCard(event: {
  type: string;
  key?: string;
  target: unknown;
  stopPropagation: () => void;
}) {
  if (event.type === 'keydown' && !DRAG_KEYS.has(event.key ?? '')) return;
  const target = event.target as { closest?: (selector: string) => unknown } | null | undefined;
  if (target?.closest?.('[data-locked]')) event.stopPropagation();
}
