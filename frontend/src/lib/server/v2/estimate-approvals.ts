/**
 * Estimate approvals: the rules behind `/settings/estimate-approvals`, the
 * queue at `/invoices/approvals` and the "ask" on the estimates list.
 *
 * `can_act`, `can_cancel` and `is_current` are the server's answers and are
 * never worked out here: a wrong guess is a button that is refused.
 */
import { apiRequest, type FormBody } from '#lib/api-helpers.js';
import { viewerIsAdmin } from './organization.js';
import type { Cookies } from '@sveltejs/kit';
import type { components } from '#lib/api-schema.js';

type Schemas = components['schemas'];
type Ctx = { cookies: Cookies };

const RULES = '/invoices/approval-rules/';
const APPROVALS = '/invoices/approvals/';

const people = (list: Schemas['ApproverLabel'][] | null | undefined) =>
  (list ?? []).map((p) => ({ id: p.id, email: p.email ?? '' }));

export async function getEstimateApprovalRules({ cookies }: Ctx) {
  const { rules, totals }: Schemas['EstimateApprovalRuleList'] = await apiRequest(
    RULES,
    {},
    { cookies }
  );
  return {
    rules: (rules ?? []).map((r) => ({
      id: r.id,
      name: r.name,
      min_discount_percent: r.min_discount_percent ?? null,
      min_total: r.min_total ?? null,
      currency: r.currency || '',
      approver_role: r.approver_role || 'ADMIN',
      approvers: people(r.approvers),
      is_active: r.is_active !== false,
      pending_count: r.pending_count ?? 0
    })),
    totals: totals ?? { count: 0, active: 0, pending: 0 },
    can_edit: viewerIsAdmin(cookies)
  };
}

export type EstimateRule = Awaited<ReturnType<typeof getEstimateApprovalRules>>['rules'][number];

export type RuleForm = {
  name: string;
  min_discount_percent: string;
  min_total: string;
  currency: string;
  approver_role: string;
  /** Left out when the people list did not load, so the stored ones stay. */
  approver_ids?: string[];
};

function ruleBody(values: RuleForm): FormBody<Schemas['EstimateApprovalRuleRequest']> {
  return {
    ...values,
    min_discount_percent: values.min_discount_percent || null,
    min_total: values.min_total || null,
    currency: values.min_total ? values.currency : ''
  };
}

export async function createEstimateRule(
  { cookies }: Ctx,
  values: RuleForm
): Promise<Schemas['EstimateApprovalRule']> {
  return apiRequest(RULES, { method: 'POST', body: ruleBody(values) }, { cookies });
}

export async function updateEstimateRule(
  { cookies }: Ctx,
  id: string,
  values: RuleForm
): Promise<Schemas['EstimateApprovalRule']> {
  return apiRequest(`${RULES}${id}/`, { method: 'PUT', body: ruleBody(values) }, { cookies });
}

export async function setEstimateRuleActive(
  { cookies }: Ctx,
  id: string,
  is_active: boolean
): Promise<Schemas['EstimateApprovalRule']> {
  return apiRequest(`${RULES}${id}/`, { method: 'PUT', body: { is_active } }, { cookies });
}

/** A rule with requests is turned off rather than deleted; says which. */
export async function deleteEstimateRule({ cookies }: Ctx, id: string) {
  const answer: Schemas['EstimateApprovalRuleTurnedOff'] | null = await apiRequest(
    `${RULES}${id}/`,
    { method: 'DELETE' },
    { cookies }
  );
  return { turned_off: answer?.is_active === false };
}

function toRow(a: Schemas['EstimateApproval']) {
  return {
    id: a.id,
    state: a.state || 'pending',
    note: a.note || '',
    decision_note: a.decision_note || '',
    created_at: a.created_at,
    decided_at: a.decided_at ?? null,
    estimate: a.estimate,
    rule: a.rule,
    requested_by: a.requested_by?.email ?? 'a former member',
    approver: a.approver?.email ?? 'a former member',
    is_current: a.is_current === true,
    can_act: a.can_act === true,
    can_cancel: a.can_cancel === true
  };
}

/** The queue, split into what is waiting and what was decided. */
export async function listEstimateApprovals({ cookies }: Ctx) {
  const response: Schemas['EstimateApprovalList'] = await apiRequest(
    `${APPROVALS}?state=all`,
    {},
    { cookies }
  );
  const rows = (response.approvals ?? []).map(toRow);
  const pending = rows.filter((r) => r.state === 'pending');
  return {
    // Yours to decide first; the rest stay newest first.
    pending: pending.sort((a, b) => Number(b.can_act) - Number(a.can_act)),
    decided: rows.filter((r) => r.state !== 'pending'),
    awaiting_you: pending.filter((r) => r.can_act).length
  };
}

export async function askForApproval(
  { cookies }: Ctx,
  estimateId: string,
  note: string
): Promise<Schemas['EstimateApprovalList']> {
  return apiRequest(
    `/invoices/estimates/${estimateId}/request-approval/`,
    { method: 'POST', body: { note } },
    { cookies }
  );
}

export async function approveEstimate(
  { cookies }: Ctx,
  id: string,
  note: string
): Promise<Schemas['EstimateApproval']> {
  return apiRequest(`${APPROVALS}${id}/approve/`, { method: 'POST', body: { note } }, { cookies });
}

export async function rejectEstimate(
  { cookies }: Ctx,
  id: string,
  reason: string
): Promise<Schemas['EstimateApproval']> {
  return apiRequest(`${APPROVALS}${id}/reject/`, { method: 'POST', body: { reason } }, { cookies });
}

export async function withdrawApproval(
  { cookies }: Ctx,
  id: string
): Promise<Schemas['EstimateApproval']> {
  return apiRequest(`${APPROVALS}${id}/cancel/`, { method: 'POST' }, { cookies });
}
