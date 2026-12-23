/** Editor logic for validation rules. Browser-safe. */
import type { Catalogue, CatalogueObject, RuleCondition } from '#lib/v2/automation.js';
import type { Tone } from '#lib/v2/enums.js';
import type { components } from '#lib/api-schema.js';

type Rule = components['schemas']['ValidationRule'];

export type ValidationDraft = {
  name: string;
  object_key: string;
  match: string;
  conditions: RuleCondition[];
  message: string;
  field: string;
  is_active: boolean;
};

export type ValidationForm =
  | {
      save?: { general?: string | null; rows?: Record<string, string> };
      saved?: boolean;
      remove?: { general?: string };
    }
  | null
  | undefined;

/**
 * The record types a rule can sit on, without their people fields: a record's
 * people are stored after it is, so no save can be judged on them.
 */
export function ruleObjects(catalogue: Catalogue | null | undefined): CatalogueObject[] {
  return (catalogue?.objects ?? [])
    .filter((o) => !o.key.startsWith('obj:'))
    .map((o) => ({ ...o, fields: o.fields.filter((f) => f.type !== 'people') }));
}

export function draftOf(rule: Rule | null, objectKey: string): ValidationDraft {
  const stored: unknown = rule?.conditions;
  return {
    name: rule?.name ?? '',
    object_key: rule?.object_key ?? objectKey,
    match: rule?.match ?? 'all',
    conditions: Array.isArray(stored)
      ? (structuredClone(stored) as RuleCondition[])
      : [{ field: '', op: '', value: null }],
    message: rule?.message ?? '',
    field: rule?.field ?? '',
    is_active: rule?.is_active ?? true
  };
}

export function ruleState(rule: { is_active?: boolean; problem?: string | null }): {
  label: string;
  tone: Tone;
} {
  if (!rule.is_active) return { label: 'Off', tone: 'slate' };
  return rule.problem ? { label: 'Not checked', tone: 'rust' } : { label: 'On', tone: 'moss' };
}

/** The settings hub row's value, from the org's rules, or null when unread. */
export function validationHubValue(
  rules: { is_active?: boolean; problem?: string | null }[] | null
): { value: string | null; warn: boolean } {
  if (!rules) return { value: null, warn: false };
  const active = rules.filter((r) => r.is_active);
  return {
    value: active.length
      ? `${active.length} active ${active.length === 1 ? 'rule' : 'rules'}`
      : 'No active rules',
    warn: active.some((r) => r.problem)
  };
}
