/** Editor logic for lead scoring rules. Browser-safe. */
import type { CatalogueObject, Field, RuleCondition } from '#lib/v2/automation.js';
import type { components } from '#lib/api-schema.js';

type Rule = components['schemas']['ScoringRule'];

export type ScoringDraft = {
  name: string;
  match: string;
  conditions: RuleCondition[];
  /** Null while the number box is empty. */
  points: number | null;
  is_active: boolean;
};

export type ScoringForm =
  | {
      save?: { general?: string | null; rows?: Record<string, string> };
      saved?: boolean;
      remove?: { general?: string };
    }
  | null
  | undefined;

/** What the condition rows read their fields from: a lead, as scoring sees it. */
export function scoredLead(fields: Field[]): CatalogueObject {
  return {
    key: 'lead',
    label: 'Lead',
    label_plural: 'Leads',
    fields,
    parent: null,
    links: [],
    events: [],
    has_tags: true,
    date_fields: [],
    repeats: false
  };
}

export function draftOf(rule: Rule | null): ScoringDraft {
  const stored: unknown = rule?.conditions;
  return {
    name: rule?.name ?? '',
    match: rule?.match ?? 'all',
    conditions: Array.isArray(stored)
      ? (structuredClone(stored) as RuleCondition[])
      : [{ field: '', op: '', value: null }],
    points: rule?.points ?? 10,
    is_active: rule?.is_active ?? true
  };
}

/** Points with their sign, since a rule can take some away. */
export function pointsText(points: number): string {
  return points > 0 ? `+${points}` : `\u2212${Math.abs(points)}`;
}
