/** What the bulk bar offers on each list, and how it reports what happened. */
import {
  CASE_PRIORITIES,
  CASE_STATUSES,
  CASE_TYPES,
  LEAD_STATUSES,
  LEAD_STATUS_LABEL,
  TASK_STATUS
} from './enums.js';

export type BulkOption = { id: string; name: string };

export type BulkAction = {
  /** The API's field name; `delete` is its own form action. */
  key: string;
  label: string;
  /** Names the picker, and its blank first option. */
  prompt: string;
  options: BulkOption[];
  multiple?: boolean;
  /** Options that also take an optional `closed_on`, and what an empty one means. */
  dated?: { ids: string[]; hint: string };
};

type Pickers = { people: BulkOption[]; tags: BulkOption[]; teams: BulkOption[] };
type DealStage = { code: string; label: string; kind: string };

const plain = (values: string[]) => values.map((v) => ({ id: v, name: v }));

/** An action with nothing to pick from is left out. */
const usable = (actions: BulkAction[]) => actions.filter((a) => a.options.length > 0);

const assign = (people: BulkOption[]): BulkAction => ({
  key: 'assigned_to',
  label: 'Reassign',
  prompt: 'Choose a person',
  options: people
});

/** Leads, contacts, accounts, deals and tasks: `move` is the module's status or stage. */
function recordActions({ people, tags, teams }: Pickers, move: BulkAction[] = []): BulkAction[] {
  return usable([
    assign(people),
    ...move,
    { key: 'add_tags', label: 'Add tags', prompt: 'Tags', options: tags, multiple: true },
    { key: 'remove_tags', label: 'Remove tags', prompt: 'Tags', options: tags, multiple: true },
    { key: 'add_teams', label: 'Add to a team', prompt: 'Choose a team', options: teams }
  ]);
}

export const contactBulkActions = (pickers: Pickers) => recordActions(pickers);
export const accountBulkActions = (pickers: Pickers) => recordActions(pickers);

export const leadBulkActions = (pickers: Pickers) =>
  recordActions(pickers, [
    {
      key: 'status',
      label: 'Set status',
      prompt: 'Choose a status',
      // A lead is converted from its own page; the bulk endpoint refuses it.
      options: LEAD_STATUSES.filter((v) => v !== 'converted').map((v) => ({
        id: v,
        name: LEAD_STATUS_LABEL[v]
      }))
    }
  ]);

export const taskBulkActions = (pickers: Pickers) =>
  recordActions(pickers, [
    {
      key: 'status',
      label: 'Set status',
      prompt: 'Choose a status',
      options: plain(TASK_STATUS)
    }
  ]);

/** Stages by code, one entry each: pipelines made from the defaults repeat them. */
export function dealBulkActions(pickers: Pickers, stages: DealStage[]) {
  const byCode = new Map<string, DealStage>();
  for (const stage of stages) if (!byCode.has(stage.code)) byCode.set(stage.code, stage);
  const unique = [...byCode.values()];
  return recordActions(pickers, [
    {
      key: 'stage',
      label: 'Set stage',
      prompt: 'Choose a stage',
      options: unique.map((s) => ({ id: s.code, name: s.label })),
      dated: {
        ids: unique.filter((s) => s.kind !== 'open').map((s) => s.code),
        hint: 'Empty: the closing date each deal has, or today.'
      }
    }
  ]);
}

export function ticketBulkActions({ people, tags }: Omit<Pickers, 'teams'>): BulkAction[] {
  return usable([
    assign(people),
    {
      key: 'priority',
      label: 'Set priority',
      prompt: 'Choose a priority',
      options: plain(CASE_PRIORITIES)
    },
    {
      key: 'status',
      label: 'Set status',
      prompt: 'Choose a status',
      // Duplicate is reached only by merging; the bulk endpoint refuses it.
      options: plain(CASE_STATUSES.filter((v) => v !== 'Duplicate')),
      dated: { ids: ['Closed'], hint: 'Empty: dated today in the org timezone.' }
    },
    { key: 'case_type', label: 'Set type', prompt: 'Choose a type', options: plain(CASE_TYPES) },
    { key: 'tags', label: 'Add tags', prompt: 'Tags', options: tags, multiple: true }
  ]);
}

const REASONS: [status: string, words: string][] = [
  ['no_access', 'skipped (no access)'],
  ['approval_required', 'need approval'],
  ['merged', 'merged (unmerge first)'],
  ['blocked', 'kept (other records depend on them)'],
  ['invalid', 'invalid']
];

/** `reason` is the first one the API gave for refusing a record. */
export function bulkSummaryText(
  kind: 'update' | 'delete',
  counts: Record<string, number>,
  reason?: string
) {
  const done = kind === 'delete' ? 'deleted' : 'updated';
  const parts = [`${counts[done] ?? 0} ${done}`];
  for (const [status, words] of REASONS) {
    if (counts[status]) parts.push(`${counts[status]} ${words}`);
  }
  return reason ? `${parts.join(' · ')}. ${reason}` : parts.join(' · ');
}
