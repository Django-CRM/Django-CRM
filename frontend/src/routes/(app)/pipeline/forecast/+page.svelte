<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { isOrgAdmin } from '#lib/admin.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import StatCard from '#lib/v2/components/StatCard.svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import { count, money, moneyEach } from '#lib/v2/format.js';
  import { TrendingUp } from '@lucide/svelte';
  import type { ForecastFigures } from '#lib/server/v2/forecast.js';
  import type { PageProps } from './$types';

  let { data }: PageProps = $props();

  let forecast = $derived(data.forecast);
  let current = $derived(forecast.months.find((m) => m.month === forecast.this_month)?.figures);
  let empty = $derived(
    [forecast.overdue, forecast.no_date, ...forecast.months.map((m) => m.figures)].every(
      (f) => !f.won_deals && !f.open_deals
    )
  );

  const monthName = (iso: string) =>
    new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(
      new Date(`${iso}T00:00:00Z`)
    );
  const each = (list: { currency: string; amount: number }[] | undefined) =>
    moneyEach(list) || money(0, data.org.currency);
  const deals = (n: number) => `${count(n)} ${n === 1 ? 'deal' : 'deals'}`;
  const made = (f: ForecastFigures) =>
    f.won_deals || f.open_deals
      ? `${count(f.won_deals)} won, ${count(f.open_deals)} open`
      : 'No deals';
</script>

{#snippet figures(f: ForecastFigures)}
  <dl>
    <div>
      <dt>Won</dt>
      <dd class="v2-num" style="color:var(--v2-moss)">{each(f.won)}</dd>
    </div>
    <div>
      <dt>Expected</dt>
      <dd class="v2-num" style="font-weight:650">{each(f.expected)}</dd>
    </div>
    <div>
      <dt>Best case</dt>
      <dd class="v2-num">{each(f.best_case)}</dd>
    </div>
  </dl>
{/snippet}

<PageHeader title="Forecast">
  {#snippet crumb()}<a href={resolve('pipeline')}>Pipeline</a> ›{/snippet}
  {#snippet sub()}Sales expected each month, beside what was won{/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad" style="padding-top:16px;padding-bottom:32px">
    {#if empty}
      <EmptyState
        title="Nothing to forecast yet"
        body="Give a deal an amount and an expected close date, and it shows here in the month it should close."
      >
        {#snippet icon()}<TrendingUp size={21} />{/snippet}
        {#snippet actions()}
          <a class="v2-btn" href={resolve('pipeline')}>Back to pipeline</a>
        {/snippet}
      </EmptyState>
    {:else}
      <div class="v2-stats">
        <StatCard
          label="Won this month"
          value={each(current?.won)}
          tone="moss"
          detail={deals(current?.won_deals ?? 0)}
        />
        <StatCard
          label="Expected this month"
          value={each(current?.expected)}
          tone="ink"
          detail="Won, plus open deals at their probability"
        />
        <StatCard
          label="Best case this month"
          value={each(current?.best_case)}
          tone="slate"
          detail="If every open deal is won"
        />
      </div>

      {#if forecast.overdue.open_deals || forecast.no_date.open_deals}
        <p class="v2-sub note">
          Not counted in any month:
          {#if forecast.overdue.open_deals}
            <strong>{deals(forecast.overdue.open_deals)}</strong> still open after the month they
            were due ({each(forecast.overdue.best_case)}){forecast.no_date.open_deals
              ? ', and'
              : '.'}
          {/if}
          {#if forecast.no_date.open_deals}
            <strong>{deals(forecast.no_date.open_deals)}</strong> with no close date ({each(
              forecast.no_date.best_case
            )}).
          {/if}
          Update their close dates to include them.
        </p>
      {/if}

      <h2 class="v2-label">By month</h2>
      <ul class="v2-card">
        {#each forecast.months as m (m.month)}
          <li class:now={m.month === forecast.this_month}>
            <div class="who">
              <div>
                {#if isOrgAdmin(data)}
                  <a
                    href={resolve(asInternalPath(`/pipeline/forecast?month=${m.month}`))}
                    data-sveltekit-noscroll
                    aria-current={m.month === forecast.people_month ? 'true' : undefined}
                  >
                    {monthName(m.month)}
                  </a>
                {:else}
                  <span class="name">{monthName(m.month)}</span>
                {/if}
                <div class="v2-sub">
                  {made(m.figures)}{m.month === forecast.this_month ? ' · this month' : ''}
                </div>
              </div>
            </div>
            {@render figures(m.figures)}
            {#if isOrgAdmin(data) && m.month === forecast.people_month}
              <ul class="people" aria-label="{monthName(m.month)} by person">
                {#each forecast.people as p (p.user?.id ?? 'nobody')}
                  <li>
                    <div class="who">
                      {#if p.user}<Avatar name={p.user.name} size={26} />{/if}
                      <div style="min-width:0">
                        <span class="name">{p.user?.name ?? 'Nobody assigned'}</span>
                        <div class="v2-sub">{made(p.figures)}</div>
                      </div>
                    </div>
                    {@render figures(p.figures)}
                  </li>
                {:else}
                  <li class="v2-sub">No deals this month, so nobody to show.</li>
                {/each}
              </ul>
            {/if}
          </li>
        {/each}
      </ul>

      <p class="v2-sub note">
        {#if isOrgAdmin(data)}
          Pick a month to see its people. A deal shared by two people counts in full for both, so
          their rows can add up to more than the month.
        {:else}
          These figures cover the deals you can open.
        {/if}
      </p>
    {/if}
  </div>
</div>

<style>
  h2 {
    margin: 22px 0 10px;
  }

  .note {
    font-size: var(--v2-text-sm);
    margin: 12px 0 0;
  }

  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    overflow: hidden;
  }

  li {
    display: grid;
    gap: 6px;
    padding: 10px 15px;
    border-bottom: 1px solid var(--v2-line-soft);
  }

  li:last-child {
    border-bottom: 0;
  }

  .people {
    grid-column: 1 / -1;
    margin-top: 4px;
    border-left: 2px solid var(--v2-line);
  }

  .people li {
    padding-right: 0;
  }

  .now {
    background: var(--v2-hover);
  }

  .who {
    display: flex;
    gap: 10px;
    align-items: center;
    min-width: 0;
    font-size: var(--v2-text-xs);
  }

  .who a,
  .name {
    font-size: var(--v2-text-md);
    font-weight: 600;
    color: var(--v2-ink);
  }

  .who a {
    display: flex;
    align-items: center;
    min-height: var(--v2-tap);
    text-decoration: underline;
    text-decoration-color: var(--v2-line);
    text-underline-offset: 3px;
  }

  .who a[aria-current] {
    text-decoration-color: currentColor;
  }

  dl {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
    margin: 0;
  }

  dt {
    font-size: var(--v2-text-xs);
    color: var(--v2-slate);
  }

  dd {
    margin: 2px 0 0;
    font-size: var(--v2-text-md);
    overflow-wrap: anywhere;
  }

  @media (min-width: 769px) {
    li {
      grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
      align-items: center;
    }

    .who a {
      min-height: 24px;
    }
  }
</style>
