<script lang="ts">
  import { resolve } from '$app/paths';
  /**
   * Billing schedules. Each row answers one question: when does this next
   * generate an invoice, and does anyone have to do anything when it does.
   *
   * `auto_send` is the field that decides that, and v1 buried it inside an
   * edit form. A schedule with auto_send off generates a draft and stops, so
   * unless somebody remembers, the customer never gets billed. The failure is
   * silent and looks exactly like success. It is a column here.
   */
  import { page } from '$app/state';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import SectionTabs from '#lib/v2/components/SectionTabs.svelte';
  import StatCard from '#lib/v2/components/StatCard.svelte';
  import FilterBar from '#lib/v2/components/FilterBar.svelte';
  import ViewSwitch from '#lib/v2/components/ViewSwitch.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import { enhance } from '#lib/enhance.js';
  import { scheduleLanes } from '#lib/v2/lanes.js';
  import { todayIn } from '#lib/v2/dates.js';
  import { money, count, shortDate, daysSince, plural } from '#lib/v2/format.js';
  import { RECURRING_FREQUENCY_LABEL, PAYMENT_TERMS_LABEL } from '#lib/v2/enums.js';
  import { CalendarClock, Hand, Pause, Play, Plus, RefreshCw, Table2 } from '@lucide/svelte';
  import type { PageData, PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let totals = $derived(data.totals);
  let lanes = $derived(
    data.view === 'next' ? scheduleLanes(data.schedules, todayIn(data.org.timezone)) : []
  );

  const frequency = (s: { frequency: string; custom_days: number | null }) =>
    s.frequency === 'CUSTOM'
      ? `Every ${plural(s.custom_days, 'day', `${s.custom_days} days`)}`
      : RECURRING_FREQUENCY_LABEL[s.frequency];

  /** Next run, or why there isn't one. A paused schedule has no next run. */
  function nextRun(s: { is_active: boolean; next_generation_date: string | null }) {
    if (!s.is_active) return { text: 'Paused', tone: 'muted' };
    const n = daysSince(s.next_generation_date);
    if (n === null) return { text: shortDate(s.next_generation_date), tone: 'normal' };
    if (n > 0) return { text: `${n}d overdue`, tone: 'late' };
    if (n === 0) return { text: 'Today', tone: 'soon' };
    if (Math.abs(n) <= 7) return { text: `in ${Math.abs(n)}d`, tone: 'soon' };
    return { text: shortDate(s.next_generation_date), tone: 'normal' };
  }

  /** An end date that has nearly arrived stops the schedule without warning. */
  const endingSoon = (s: { is_active: boolean; end_date: string | null }) => {
    if (!s.end_date || !s.is_active) return false;
    const n = daysSince(s.end_date);
    return n !== null && n <= 0 && Math.abs(n) <= 14;
  };
</script>

<PageHeader title="Recurring">
  {#snippet sub()}
    <span class="v2-num">{count(totals.active)}</span> active schedules ·
    <span class="v2-num">{money(totals.monthly_run_rate, data.org.currency)}</span> a month
    {#if data.view === 'next'}
      · <span class="v2-num">{count(totals.due_within_7d)}</span> generating within 7 days
    {/if}
  {/snippet}
  {#snippet actions()}
    <a class="v2-btn v2-btn-primary" href={resolve('invoices/recurring/new')}>
      <Plus />New schedule
    </a>
  {/snippet}
</PageHeader>

<SectionTabs set="invoices" />

{#if page.url.search}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-xs);margin:8px 0 0">
    These numbers describe the filtered list.
  </p>
{/if}

{#if form?.error}
  <div class="v2-pad" style="padding-top:12px;flex:none">
    <p class="rec-error" role="alert">{form.error}</p>
  </div>
{/if}

{#snippet layoutSwitch()}
  <ViewSwitch
    url={page.url}
    current={data.view}
    views={[
      { key: 'next', label: 'Next run', icon: CalendarClock },
      { key: 'table', label: 'Table', icon: Table2 }
    ]}
  />
{/snippet}

<!-- Pause a live schedule or resume a paused one. The API refuses one that
     is not yours. -->
{#snippet toggle(s: PageData['schedules'][number], small = false)}
  {@const act = s.is_active ? 'Pause' : 'Resume'}
  <form method="POST" action="?/toggle" use:enhance>
    <input type="hidden" name="id" value={s.id} />
    <button
      class="v2-btn v2-btn-sm rec-toggle"
      class:mark={small}
      type="submit"
      aria-label="{act} {s.title}"
      title={small ? act : undefined}
    >
      {#if s.is_active}<Pause size={12} />{:else}<Play size={12} />{/if}{small ? '' : act}
    </button>
  </form>
{/snippet}

{#if data.view === 'table'}
  <div class="v2-pad" style="padding-top:16px;flex:none">
    <div class="v2-stats">
      <StatCard
        label="Monthly run rate"
        value={money(totals.monthly_run_rate, data.org.currency)}
        tone="ink"
        detail="Every active schedule, normalised to a month"
      />
      <StatCard label="Active" value={count(totals.active)} tone="moss" />
      <StatCard
        label="Generating within 7 days"
        value={count(totals.due_within_7d)}
        tone="clay"
        detail="Drafts to check before they send"
      />
      <StatCard label="Schedules" value={count(totals.count)} tone="slate" />
    </div>
  </div>
{/if}

<FilterBar
  page="recurring"
  url={page.url}
  meta="Active first, then soonest to generate"
  trailing={layoutSwitch}
/>

<div class="v2-scroll">
  {#if data.schedules.length === 0}
    <EmptyState
      title="Nothing on a schedule"
      body="A recurring invoice is a template plus a cadence. Set one up for anything you bill on the same day every month and stop retyping it."
    >
      {#snippet icon()}<RefreshCw size={21} />{/snippet}
      {#snippet actions()}
        <a class="v2-btn v2-btn-primary" href={resolve('invoices/recurring/new')}>New schedule</a>
      {/snippet}
    </EmptyState>
  {:else if data.view === 'next'}
    <div class="v2-lanes">
      {#each lanes as lane (lane.key)}
        <section aria-labelledby="lane-{lane.key}" style="--tone:var(--v2-{lane.tone})">
          <div class="v2-group-head">
            <h2 id="lane-{lane.key}">{lane.label}</h2>
            <span class="v2-num">{lane.rows.length}</span>
          </div>
          <ul class="v2-lines">
            {#each lane.rows as s (s.id)}
              <li class="v2-line">
                <div class="v2-line-body">
                  <a
                    class="v2-line-title"
                    href={resolve(`accounts/${s.account.id}`)}
                    title={s.title}
                  >
                    {s.account.name}
                  </a>
                  <span class="v2-line-meta">
                    {frequency(s)} · {s.is_active ? nextRun(s).text : 'paused'}
                  </span>
                  <span class="v2-line-meta">
                    {s.auto_send ? 'Sends automatically' : 'Drafts, waits for you'}
                  </span>
                  {#if endingSoon(s)}
                    <span class="v2-line-meta v2-late">Ends {shortDate(s.end_date)}</span>
                  {/if}
                </div>
                <span class="v2-line-end v2-num" style="color:var(--v2-ink);font-weight:600">
                  {money(s.total_amount, s.currency)}
                </span>
                {@render toggle(s, true)}
              </li>
            {/each}
          </ul>
        </section>
      {/each}
    </div>
  {:else}
    <div class="v2-table-wrap">
      <table class="v2-table v2-rows">
        <thead>
          <tr>
            <th>Schedule</th>
            <th>Account</th>
            <th>Every</th>
            <th>When it generates</th>
            <th class="v2-r">Amount</th>
            <th class="v2-r">Next</th>
          </tr>
        </thead>
        <tbody>
          {#each data.schedules as s (s.id)}
            {@const next = nextRun(s)}
            <tr class:v2-off={!s.is_active}>
              <td>
                <span class="v2-table-primary">{s.title}</span>
                <span class="v2-table-secondary" style="display:block">
                  {PAYMENT_TERMS_LABEL[s.payment_terms]} ·
                  <span class="v2-num">{s.invoices_generated}</span> raised so far
                </span>
              </td>
              <td>
                <a href={resolve(`accounts/${s.account.id}`)} style="color:inherit">
                  {s.account.name}
                </a>
                <span class="v2-table-secondary" style="display:block">{s.contact}</span>
              </td>
              <td>{frequency(s)}</td>
              <td>
                <!-- Sends itself, or waits for a person. Two different jobs,
                     and the row says which one this is. -->
                {#if s.auto_send}
                  <Pill tone="moss" dot>Sends automatically</Pill>
                {:else}
                  <span style="display:inline-flex;gap:6px;align-items:center">
                    <Hand size={13} style="color:var(--v2-clay)" />
                    <span style="font-size:var(--v2-text-sm)">Drafts, waits for you</span>
                  </span>
                {/if}
                {#if endingSoon(s)}
                  <span class="v2-table-secondary" style="display:block;color:var(--v2-clay)">
                    Ends {shortDate(s.end_date)}, last invoice after that
                  </span>
                {/if}
              </td>
              <td class="v2-r v2-num" style="font-weight:600">
                {money(s.total_amount, s.currency)}
              </td>
              <td class="v2-r">
                <div class="rec-next">
                  <span
                    style={next.tone === 'late'
                      ? 'color:var(--v2-rust);font-weight:600'
                      : next.tone === 'soon'
                        ? 'color:var(--v2-clay);font-weight:600'
                        : next.tone === 'muted'
                          ? 'color:var(--v2-slate)'
                          : ''}
                  >
                    {next.text}
                  </span>
                  {@render toggle(s)}
                </div>
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    <p class="v2-sub v2-pad" style="font-size:var(--v2-text-sm);padding-bottom:24px">
      Showing <span class="v2-num">{data.schedules.length}</span> of
      <span class="v2-num">{count(totals.count)}</span>
    </p>
  {/if}
</div>

<style>
  .rec-error {
    margin: 0;
    padding: 8px 12px;
    border: 1px solid color-mix(in srgb, var(--v2-rust) 40%, transparent);
    border-radius: 6px;
    background: color-mix(in srgb, var(--v2-rust) 8%, transparent);
    color: var(--v2-rust);
    font-size: var(--v2-text-md);
  }
  .rec-next {
    display: inline-flex;
    align-items: center;
    gap: 10px;
  }
  .rec-toggle {
    gap: 4px;
  }
  .mark {
    width: 28px;
    padding-inline: 0;
    justify-content: center;
  }
  @media (max-width: 768px) {
    .mark {
      width: 44px;
    }
  }
</style>
