/**
 * The figures beside the Today queue, from `GET /dashboard/`: pipeline, revenue,
 * hot leads and recent activity. The API scopes every one to what the caller may read.
 */
import { apiRequest } from '#lib/api-helpers.js';
import type { Cookies } from '@sveltejs/kit';
import type { components } from '#lib/api-schema.js';

type Schemas = components['schemas'];

/** Where each logged record type opens. A type not listed has no page of its own. */
const RECORD_PATH: Record<string, string> = {
  Account: 'accounts',
  Case: 'tickets',
  Contact: 'contacts',
  Invoice: 'invoices',
  Lead: 'leads',
  Opportunity: 'pipeline',
  Project: 'projects',
  Solution: 'solutions',
  Task: 'tasks'
};

/** The words this app uses where the API's differ. */
const RECORD_WORD: Record<string, string> = {
  Case: 'ticket',
  Opportunity: 'deal',
  RecurringInvoice: 'recurring invoice',
  Solution: 'article'
};

function activityRow(a: Schemas['DashboardActivity']) {
  const path = RECORD_PATH[a.entity_type];
  // A deleted record's row stays in the feed, and its page is gone.
  const gone = a.action === 'DELETE';
  return {
    id: a.id,
    who: a.user?.name ?? 'System',
    what: `${a.action_display.toLowerCase()} ${RECORD_WORD[a.entity_type] ?? a.entity_type.toLowerCase()}`,
    name: a.entity_name,
    // "22 hours, 7 minutes ago" is more than a glance needs.
    when: a.humanized_time.replace(/,.*(?= ago$)/, ''),
    href: path && !gone ? `/${path}/${a.entity_id}` : null
  };
}

/** Null when it cannot be read: these sit beside the queue and never cost the page. */
export async function getHomeFigures({ cookies }: { cookies: Cookies }) {
  try {
    const resp: Schemas['ApiHomeResponse'] = await apiRequest('/dashboard/', {}, { cookies });
    const open = Object.entries(resp.pipeline_by_stage)
      .filter(([, stage]) => stage.kind === 'open')
      .sort(([, a], [, b]) => a.order - b.order);
    const largest = Math.max(0, ...open.map(([, stage]) => stage.value));
    return {
      revenue: resp.revenue_metrics,
      stages: open.map(([code, stage]) => ({
        code,
        label: stage.label,
        count: stage.count,
        value: stage.value,
        share: largest ? Math.round((stage.value / largest) * 100) : 0
      })),
      hotLeads: resp.hot_leads.slice(0, 5).map((lead) => ({
        id: lead.id,
        name: [lead.first_name, lead.last_name].filter(Boolean).join(' ') || 'Unnamed lead',
        company: lead.company ?? '',
        follow_up: lead.next_follow_up
      })),
      activity: resp.activities.slice(0, 6).map(activityRow)
    };
  } catch (error) {
    console.error('Home figures failed:', error instanceof Error ? error.message : 'unknown');
    return null;
  }
}
