import { isOrgAdmin } from '#lib/admin.js';
import { listLeads } from '#lib/server/v2/leads.js';
import { listDeals } from '#lib/server/v2/deals.js';
import { listTickets, OPEN_STATUSES } from '#lib/server/v2/tickets.js';
import { listTasks } from '#lib/server/v2/tasks.js';
import { listInvoices } from '#lib/server/v2/invoices.js';
import { countAwaitingApprovals } from '#lib/server/v2/approvals.js';
import { countUnread } from '#lib/server/v2/notifications.js';
import { getOrgTerminology } from '#lib/server/v2/organization.js';
import { getCustomObjects, type ObjectList } from '#lib/server/v2/custom-objects.js';
import { getBilling, type Billing } from '#lib/server/v2/billing.js';
import { getModules } from '#lib/server/v2/modules.js';
import { isOn, type ModuleRow } from '#lib/v2/modules.js';
import type { LayoutServerLoad, LayoutServerLoadEvent } from './$types';

/**
 * Counts for migrated modules, fetched for real and merged over the fixtures.
 *
 * Leaving a migrated module on its fixture count puts "Leads 24" in the
 * sidebar beside "18 open" in the page, and a nav badge that disagrees with
 * the page it links to is worse than no badge.
 *
 * Add a line here in the same change that adds a prefix to `migrated.js`.
 * Each key's module (`COUNT_MODULES`) must be on for its count to be asked.
 */
const LIVE_COUNTS = {
  leads: async (event: LayoutServerLoadEvent) =>
    (await listLeads(event, new URLSearchParams({ limit: '1' }))).totals.count,
  /**
   * Open deals only, same rule as tickets and tasks below: a badge counting
   * closed deals would never go down. `listDeals` no longer assumes this on
   * its own (`#lib/server/v2/deals.js`'s FILTER_FIELDS note), so it is spelled
   * out here.
   */
  pipeline: async (event: LayoutServerLoadEvent) =>
    (await listDeals(event, new URLSearchParams({ open: 'true', limit: '1' }))).totals.count,
  /**
   * Open tickets only. A support badge counting closed ones would never go
   * down, which is the same objection as the accounts note below.
   */
  tickets: async (event: LayoutServerLoadEvent) => {
    const params = new URLSearchParams({ limit: '1' });
    for (const status of OPEN_STATUSES) params.append('status', status);
    return (await listTickets(event, params)).totals.open;
  },
  /**
   * Open tasks only, and the API already counts them per requester. An
   * admin's badge covers the org, a member's covers their own list. Same
   * argument as tickets: a badge counting completed tasks would only ever go
   * up.
   */
  tasks: async (event: LayoutServerLoadEvent) =>
    (await listTasks(event, new URLSearchParams({ limit: '1' }))).totals.open,
  /**
   * Invoices waiting on this person: drafts to send plus anything overdue to
   * chase, counted by the API per requester. Not the total invoice count.
   * That is inventory, the same objection as the accounts note below, and not
   * the outstanding *amount*, which the pills on the page already show. The
   * shell has always carried a needs-action invoice badge; this keeps it real.
   */
  invoices: async (event: LayoutServerLoadEvent) =>
    (await listInvoices(event, new URLSearchParams({ limit: '1' }))).totals.action_needed,
  /**
   * Approvals waiting on *this* person: the ones only they can clear (the
   * inbox scopes `mine=true&state=pending` to the actionable set, and a
   * requester's own rows are excluded by the self-approval rule). This is work,
   * not inventory: it goes down as they decide, so it earns a badge.
   */
  approvals: async (event: LayoutServerLoadEvent) => await countAwaitingApprovals(event),
  /**
   * Unread notifications waiting on this person; `GET /notifications/` scopes
   * to `recipient=request.profile` and reports `unread_count` over the whole
   * feed, so the badge matches the page it links to (which was the point of
   * this map). This is work, not inventory: it goes to zero as you read, so it
   * earns a badge. Was the fixture `notificationTotals.unread` until now.
   */
  notifications: async (event: LayoutServerLoadEvent) => await countUnread(event)
  /*
   * No `accounts` entry, deliberately, even though the module is wired.
   *
   * These badges count work: leads to call, deals to move, tickets to answer.
   * "Accounts 10" counts inventory. It never goes down, nothing about it is
   * ever waiting on you, and a badge you learn to ignore teaches you to ignore
   * the ones beside it. The nav has never had an accounts count and should not
   * gain one just because the number became available.
   *
   * No `team` entry either. A people count is the same inventory objection, and
   * the one actionable number there, live tokens on deactivated accounts, is
   * admin-only (the count endpoint 403s a member) and the page already surfaces
   * it prominently. A badge only some roles can compute does not fit a shell
   * that is the same for everyone.
   */
};

/** The module each count belongs to; `notifications` has none and is always asked. */
const COUNT_MODULES = {
  leads: 'leads',
  pipeline: 'deals',
  tickets: 'tickets',
  approvals: 'tickets',
  tasks: 'tasks',
  invoices: 'invoices'
} as Record<string, string | undefined>;

/**
 * The shell: nav counts, the org name, and vertical-pack terminology.
 *
 * The org name is display-only and comes from the JWT via `locals.org`, never
 * the client, never a fixture. The module list, terminology, custom objects and
 * billing start together, then the counts of available modules only (an off
 * module's list answers 404). Calls in a step run concurrently and start empty: every
 * badge the sidebar renders is in LIVE_COUNTS, so a count that fails just shows
 * no badge rather than a stale number. `terminology` joins the same fan-out.
 * A failed fetch there just leaves the sidebar's hard-coded labels in place
 * (every consumer reads it through `#lib/terminology.js#t()`, which always
 * takes an explicit fallback), the same "missing, not stale or broken" contract
 * as a missing count badge.
 *
 * Still worth fixing: each count builds an entire page context: accounts,
 * tags, users, industries, to answer a question about one integer. One counts
 * endpoint covering every module is the right shape; N list calls is not.
 */
export const load: LayoutServerLoad = async (event) => {
  const shell = {
    counts: {} as Record<string, number>,
    org: {
      name: event.locals.org?.name || 'BottleCRM',
      terminology: undefined as Record<string, string> | undefined,
      // The currency for figures that are sums rather than one record: pipeline
      // totals, invoice ageing, goal progress. A per-record currency cannot
      // label a sum, and `money()` falls back to a hardcoded USD when it is not
      // told, which printed a dollar sign over a euro figure on every page that
      // forgot. It lives here rather than in each page loader because 17 of
      // them needed it and copying the same line 17 times is how the first one
      // fell out of step.
      //
      // This does not make a mixed-currency sum correct: the API adds `amount`
      // across rows regardless of currency, so an org running more than one
      // gets an addition that should not have happened, and no symbol repairs
      // it. Read from the JWT's org settings, which is also where a new deal's
      // currency comes from.
      currency: event.locals.org_settings?.default_currency || 'USD',
      // The org's IANA zone, from the same claim, for a form's "today"
      // default (`todayIn`, `#lib/v2/dates.js`). UTC only for a token minted
      // before the claim existed; the next refresh carries it.
      timezone: event.locals.org_settings?.timezone || 'UTC'
    },
    // Who is signed in, from the JWT, for the sidebar's account menu.
    viewer: {
      name: event.locals.user?.name || '',
      email: event.locals.user?.email || ''
    },
    slimNav: event.cookies.get('nav') === 'slim',
    // Server-derived from the JWT (never the client), and read only through
    // `isOrgAdmin` (`#lib/admin.js`). Display-only: it lets the shell hide
    // destinations a member can only reach to be turned away. The backend
    // still enforces every one of those gates, so this is UX, not a security
    // control. The non-admin view when the claim is absent.
    is_organization_admin: isOrgAdmin(event.locals.profile),
    // The `/objects/` answer, or null on a self-hosted install or any failure.
    customObjects: null as ObjectList | null,
    // The `/billing/` answer, or null where billing is not offered or on any
    // failure; read through `#lib/v2/billing.js`.
    billing: null as Billing | null,
    // The `/org/modules/` rows, or null on an older API or any failure; read
    // only through `isOn` and `labelOf` (`#lib/v2/modules.js`).
    modules: null as ModuleRow[] | null
  };

  // The module list, terminology, custom objects and billing start together;
  // each count starts once the list answers, and only for a module that is on.
  const modulesCall = getModules(event);
  const countsCall = modulesCall.then((answer) => {
    const modules = answer?.modules ?? null;
    const keys = Object.keys(LIVE_COUNTS).filter((key) => {
      const module = COUNT_MODULES[key];
      return !module || isOn(modules, module);
    });
    return Promise.allSettled(
      keys.map(async (key) => {
        const entry: [string, number] = [
          key,
          await LIVE_COUNTS[key as keyof typeof LIVE_COUNTS](event)
        ];
        return entry;
      })
    );
  });
  const [modulesResult, terminologyResult, objectsResult, billingResult, countsResult] =
    await Promise.allSettled([
      modulesCall,
      getOrgTerminology(event),
      getCustomObjects(event),
      getBilling(event),
      countsCall
    ]);

  if (modulesResult.status === 'fulfilled') shell.modules = modulesResult.value?.modules ?? null;
  if (objectsResult.status === 'fulfilled') shell.customObjects = objectsResult.value ?? null;
  if (billingResult.status === 'fulfilled') shell.billing = billingResult.value;
  if (terminologyResult.status === 'fulfilled') {
    shell.org.terminology = terminologyResult.value.terminology;
  }
  if (countsResult.status === 'fulfilled') {
    for (const result of countsResult.value) {
      if (result.status === 'fulfilled') shell.counts[result.value[0]] = result.value[1];
    }
  }

  return shell;
};
