<script lang="ts">
  import type { ComponentProps } from 'svelte';
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import {
    ChevronRight,
    CircleCheck,
    Columns3,
    LifeBuoy,
    Plus,
    Receipt,
    Target
  } from '@lucide/svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import ActionMenu from '#lib/v2/components/ActionMenu.svelte';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import StatCard from '#lib/v2/components/StatCard.svelte';
  import { money, count, longDate, shortDate } from '#lib/v2/format.js';
  import { todayIn } from '#lib/v2/dates.js';
  import { GOAL_STATUS_LABEL, GOAL_STATUS_TONE } from '#lib/v2/enums.js';
  import { quickAdds } from '#lib/v2/nav.js';
  import { todayLayout } from '#lib/v2/today-layout.js';
  import { isOn, todayClearText } from '#lib/v2/modules.js';
  import { secondsSince, spanText } from '#lib/v2/interactions.js';
  import { t } from '#lib/terminology.js';
  import { rememberQueue } from '#lib/v2/record-queue.js';
  import type { PageProps } from './$types';

  let { data }: PageProps = $props();

  const TONE_VAR: Record<string, string> = {
    rust: 'var(--v2-rust)',
    clay: 'var(--v2-clay)',
    slate: 'var(--v2-slate)',
    moss: 'var(--v2-moss)'
  };

  let { queue, summary, later, goals, figures } = $derived(data);

  /** Revenue goals are money in the goal's own currency; the others are counts. */
  const goalValue = (g: { goal_type: string; currency?: string | null }, n: number | string) =>
    g.goal_type === 'REVENUE' ? money(n, g.currency || data.org.currency) : count(n);

  /** The bar takes the server's pace judgement; the pill beside it says it in words. */
  const goalColor = (g: { status: string }) => TONE_VAR[GOAL_STATUS_TONE[g.status] ?? 'slate'];

  /** What kind of work a queue row is, read off the page it opens. */
  const KIND: Record<string, { icon: typeof Receipt; word: string; color: string }> = {
    tickets: { icon: LifeBuoy, word: 'Ticket', color: 'var(--v2-kind-1)' },
    invoices: { icon: Receipt, word: 'Invoice', color: 'var(--v2-kind-2)' },
    pipeline: { icon: Columns3, word: 'Deal', color: 'var(--v2-kind-3)' },
    tasks: { icon: CircleCheck, word: 'Task', color: 'var(--v2-kind-4)' }
  };
  const kindOf = (href: string) => KIND[href.split(/[/?]/)[1]] ?? KIND.tasks;

  const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

  // The queue shows the most urgent 8 of `summary.count`; the bar above it
  // links to the rest by kind, so nothing left out is without a way in.
  let layout = $derived(todayLayout(summary, queue.length));

  // A new workspace has nothing to add up, and a switched-off module has no figures.
  let deals = $derived(isOn(data.modules, 'deals') && !summary.empty_workspace ? figures : null);
  let leads = $derived(isOn(data.modules, 'leads') && !summary.empty_workspace ? figures : null);
  let activity = $derived(figures?.activity ?? []);
  /** Sums hold one currency only, so say when deals were left out of them. */
  let leftOut = $derived(
    deals?.revenue.other_currency_count
      ? `${plural(deals.revenue.other_currency_count, 'deal', 'deals')} in other currencies not included`
      : null
  );
  let adds = $derived(quickAdds(data.modules));
  let hasRail = $derived(Boolean(deals?.stages.length || goals.length));

  // Leads nobody has answered yet. The Today queue does not hold them, so the
  // card sits above it, and neither the header nor the all-clear may say
  // nothing is waiting while it shows.
  let waiting = $derived((data.unanswered?.count ?? 0) > 0 ? data.unanswered : null);
  let terms = $derived(data.org?.terminology);
  let waitingTitle = $derived(
    waiting
      ? `${waiting.count} ${(waiting.count === 1
          ? t(terms, 'lead.singular', 'lead')
          : t(terms, 'lead.plural', 'Leads')
        ).toLowerCase()} waiting for a first reply`
      : ''
  );
  let oldestWait = $derived(waiting ? spanText(secondsSince(waiting.oldest_since)) : '');

  // Built as one string rather than conditional markup: the "quiet deals"
  // clause only makes sense when there are any, and the numbers are often zero
  // in a real org, so the copy adapts instead of reading "0 deals … have gone
  // quiet."
  //
  // It used to close with "Those are first", which was generated from a count
  // rather than from the sort it described. Quiet deals rank below overdue
  // invoices, so on the seeded org all seven of them fell off the end of the
  // list the sentence had just promised to lead with. It promises the import
  // card only on the condition that renders it.
  let subText = $derived(
    layout.importCard
      ? 'Your workspace is new. Start with one person you know.'
      : summary.count === 0
        ? waiting
          ? 'Nothing else is due today.'
          : 'Nothing needs you right now: you’re all clear for today.'
        : summary.quiet_deals === 0
          ? `${plural(summary.count, 'thing wants', 'things want')} you today.`
          : `${plural(summary.count, 'thing wants', 'things want')} you today. ` +
            `${plural(summary.quiet_deals, 'deal', 'deals')} worth ${money(summary.quiet_value, data.org.currency)} ` +
            `${summary.quiet_deals === 1 ? 'has' : 'have'} gone quiet.`
  );

  // Opening one row, or Start, then steps through the rest whatever their kind.
  let work = $derived(queue.map((item) => item.href));
  $effect(() => rememberQueue({ label: 'Today', back: '/', hrefs: work }, sessionStorage));
</script>

<PageHeader title="Today">
  {#snippet sub()}
    {longDate(todayIn(data.org.timezone))} · {subText}
    {#if summary.cleared_yesterday > 0}Yesterday you cleared {summary.cleared_yesterday}.{/if}
  {/snippet}
  {#snippet actions()}
    <!-- On a phone the floating button and the menu already do this. -->
    {#if adds.length}
      <div class="adds">
        <ActionMenu label="New" icon={Plus} primary={!layout.importCard}>
          {#each adds as add (add.href)}
            <li><a href={resolve(asInternalPath(add.href))}>{add.label}</a></li>
          {/each}
        </ActionMenu>
      </div>
    {/if}
  {/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad home">
    {#if layout.importCard}
      <section class="v2-card blank">
        <b>Add your first person</b>
        <p class="v2-sub">
          Someone you spoke to this week is a good start. You can bring in a spreadsheet too.
        </p>
        <a class="v2-btn v2-btn-primary" href={resolve('welcome')}>Add someone</a>
      </section>
    {/if}

    {#if deals || leads}
      <div class="v2-stats">
        {#if deals}
          <StatCard
            label="Open pipeline"
            href="/pipeline"
            value={money(deals.revenue.pipeline_value, deals.revenue.currency)}
            detail={leftOut ??
              plural(deals.revenue.open_opportunities_count, 'open deal', 'open deals')}
          />
          <StatCard
            label="Weighted forecast"
            href="/pipeline/forecast"
            value={money(Math.round(deals.revenue.weighted_pipeline), deals.revenue.currency)}
            detail="by win chance"
          />
          <StatCard
            label="Won this month"
            href="/pipeline"
            value={money(deals.revenue.won_this_month, deals.revenue.currency)}
            tone={deals.revenue.won_this_month > 0 ? 'moss' : 'ink'}
          />
        {/if}
        {#if leads}
          <StatCard
            label="Lead conversion"
            href="/leads/outcomes"
            value={`${leads.revenue.conversion_rate}%`}
            detail="of all leads so far"
          />
        {/if}
      </div>
    {/if}

    <div class="main" class:has-rail={hasRail}>
      <div class="col">
        {#if waiting || queue.length}
          <section class="v2-card" aria-labelledby="needs-you">
            <div class="v2-card-head">
              <h2 class="v2-section" id="needs-you">Needs you</h2>
              <span class="head-note">
                {#if layout.tail === 'more'}
                  {queue.length} most urgent of {count(summary.count)}
                {:else if layout.tail === 'everything'}
                  Everything due today
                {/if}
              </span>
              {#if work.length > 1}
                <a class="v2-btn v2-btn-sm v2-btn-primary" href={resolve(asInternalPath(work[0]))}>
                  Start<span class="v2-sr-only"> with the most urgent</span>
                </a>
              {/if}
            </div>
            {#if summary.sources.length > 1}
              <!-- The bar is the same counts drawn to scale; the links say them. -->
              <div class="split" aria-hidden="true">
                {#each summary.sources as source (source.href)}
                  <i style="flex:{source.count};background:{kindOf(source.href).color}"></i>
                {/each}
              </div>
              <ul class="sources" aria-label="Everything waiting, by kind">
                {#each summary.sources as source (source.href)}
                  <li>
                    <a href={resolve(asInternalPath(source.href))}>
                      <i class="dot" style="background:{kindOf(source.href).color}"></i>
                      <b class="v2-num">{count(source.count)}</b>
                      {source.label}
                    </a>
                  </li>
                {/each}
              </ul>
            {/if}
            <ul class="queue">
              {#if waiting}
                {@render todo({
                  icon: Target,
                  color: 'var(--v2-slate)',
                  title: waitingTitle,
                  detail: 'Longest wait first. A call or message logged on a lead answers it.',
                  href: '/leads?unanswered=true',
                  tone: 'rust',
                  due: oldestWait ? `Waiting ${oldestWait}` : '',
                  action: 'Answer'
                })}
              {/if}
              {#each queue as item (item.id)}
                {@const kind = kindOf(item.href)}
                {@render todo({ ...item, ...kind, detail: `${kind.word} · ${item.detail}` })}
              {/each}
            </ul>
          </section>
        {/if}

        {#if layout.tail === 'clear' && !waiting}
          <section class="v2-card blank">
            <b>Inbox zero for today</b>
            <p class="v2-sub">
              {todayClearText(data.modules)}{later.length ? ' Anything coming up is below.' : ''}
            </p>
            {#if isOn(data.modules, 'tasks')}
              <a class="v2-btn" href={resolve('tasks/new')}>Plan a follow-up</a>
            {/if}
            <a class="v2-btn" href={resolve('contacts/new')}>Add someone</a>
          </section>
        {/if}
      </div>

      {#if hasRail}
        <div class="col">
          {#if deals?.stages.length}
            <section class="v2-card" aria-labelledby="by-stage">
              <div class="v2-card-head">
                <h2 class="v2-section" id="by-stage">Open deals by stage</h2>
                <a href={resolve('pipeline')}>Open pipeline<ChevronRight size={14} /></a>
              </div>
              <!-- Every bar carries its own count and value, so the list reads
                   the same without the bars. -->
              <ul class="stages">
                {#each deals.stages as stage (stage.code)}
                  <li>
                    <a
                      href={resolve(
                        asInternalPath(`/pipeline?stage=${encodeURIComponent(stage.code)}`)
                      )}
                    >
                      <span class="cut">{stage.label}</span>
                      <span class="v2-bar" aria-hidden="true">
                        <i style="width:{stage.share}%;background:var(--v2-accent)"></i>
                      </span>
                      <span class="v2-sub v2-num">{plural(stage.count, 'deal', 'deals')}</span>
                      <b class="v2-num">{money(stage.value, deals.revenue.currency)}</b>
                    </a>
                  </li>
                {/each}
              </ul>
            </section>
          {/if}

          <!-- Only goals running right now, narrowed by the API to the ones the
               reader may see: context for the work, not work. -->
          {#if goals.length}
            <section class="v2-card" aria-labelledby="goals">
              <div class="v2-card-head">
                <h2 class="v2-section" id="goals">Where you stand</h2>
                <a href={resolve('goals')}>All goals<ChevronRight size={14} /></a>
              </div>
              <ul class="goals">
                {#each goals as g (g.id)}
                  <li>
                    <span class="cut">{g.name}</span>
                    <Pill tone={GOAL_STATUS_TONE[g.status]}>
                      {GOAL_STATUS_LABEL[g.status] ?? g.status}
                    </Pill>
                    <span class="v2-bar" aria-hidden="true">
                      <i style="width:{g.progress_percent}%;background:{goalColor(g)}"></i>
                    </span>
                    <span class="v2-sub v2-num">
                      {goalValue(g, g.progress_value)} of {goalValue(g, g.target_value)}
                      <b>{g.progress_percent}%</b>
                    </span>
                  </li>
                {/each}
              </ul>
            </section>
          {/if}
        </div>
      {/if}
    </div>

    <div class="more">
      {#if later.length}
        <section class="v2-card" aria-labelledby="later">
          <div class="v2-card-head"><h2 class="v2-section" id="later">Later this week</h2></div>
          {#each later as row (row.id)}
            <a class="line" href={resolve(asInternalPath(row.href))}>
              <span class="day">{row.day}</span>
              <span class="cut">{row.title}</span>
              <span class="line-end">{row.meta}</span>
            </a>
          {/each}
        </section>
      {/if}

      {#if leads?.hotLeads.length}
        <section class="v2-card" aria-labelledby="hot">
          <div class="v2-card-head">
            <h2 class="v2-section" id="hot">
              Hot {t(terms, 'lead.plural', 'Leads').toLowerCase()}
            </h2>
          </div>
          {#each leads.hotLeads as lead (lead.id)}
            <a class="line" href={resolve(asInternalPath(`/leads/${lead.id}`))}>
              <Avatar name={lead.name} size={24} />
              <span class="cut">
                <b>{lead.name}</b>
                {#if lead.company}<span class="v2-muted">{lead.company}</span>{/if}
              </span>
              <span class="line-end">
                {lead.follow_up ? `Follow up ${shortDate(lead.follow_up)}` : 'No follow-up set'}
              </span>
            </a>
          {/each}
        </section>
      {/if}

      {#if activity.length}
        <section class="v2-card" aria-labelledby="recent">
          <div class="v2-card-head"><h2 class="v2-section" id="recent">Recent activity</h2></div>
          {#each activity as row (row.id)}
            <div class="line">
              <Avatar name={row.who} size={24} />
              <span class="cut">
                <span class="v2-muted">{row.who} {row.what}</span>
                {#if row.href}
                  <a class="row-link" href={resolve(asInternalPath(row.href))}>{row.name}</a>
                {:else}
                  <b>{row.name}</b>
                {/if}
              </span>
              <span class="line-end">{row.when}</span>
            </div>
          {/each}
        </section>
      {/if}
    </div>
  </div>
</div>

{#snippet todo(item: {
  icon: typeof Receipt;
  color: string;
  title: string;
  detail: string;
  href: string;
  tone: ComponentProps<typeof Pill>['tone'];
  due: string;
  action: string;
})}
  <li>
    <span class="kind" style="color:{item.color}" aria-hidden="true"><item.icon size={16} /></span>
    <a class="row-link cut" href={resolve(asInternalPath(item.href))} title={item.title}>
      {item.title}
    </a>
    <span class="meta">
      <span class="v2-sub cut" title={item.detail}>{item.detail}</span>
      {#if item.due}<Pill tone={item.tone}>{item.due}</Pill>{/if}
    </span>
    <a
      class="v2-btn v2-btn-sm"
      href={resolve(asInternalPath(item.href))}
      aria-label="{item.action}: {item.title}"
    >
      {item.action}
    </a>
  </li>
{/snippet}

<style>
  .home {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 14px;
    padding-top: 14px;
    padding-bottom: 16px;
  }
  .home :global(.v2-stats) {
    margin-bottom: 0;
  }
  .main,
  .col,
  .more {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 14px;
    align-items: start;
  }
  @media (min-width: 1100px) {
    .main.has-rail {
      grid-template-columns: minmax(0, 1.7fr) minmax(340px, 1fr);
    }
    .more {
      grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
    }
  }
  @media (max-width: 768px) {
    /* The header's wrapper too, or its padding stays behind as a gap. */
    :global(.v2-actions):has(.adds) {
      display: none;
    }
  }

  .sources,
  .queue,
  .stages,
  .goals {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .cut {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .blank {
    padding: 18px;
    text-align: center;
  }
  .blank p {
    margin: 2px 0 12px;
  }
  .head-note {
    margin-left: auto;
    font-size: var(--v2-text-sm);
    color: var(--v2-slate);
  }

  .split {
    display: flex;
    gap: 2px;
    margin: 12px 14px 0;
  }
  .split i {
    height: 8px;
    border-radius: 2px;
  }
  .sources {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    border-bottom: 1px solid var(--v2-line);
  }
  ul.sources {
    padding: 3px 10px 5px;
  }
  .sources a {
    display: flex;
    align-items: center;
    gap: 6px;
    min-height: 30px;
    padding: 4px;
    border-radius: 6px;
    color: var(--v2-slate);
    font-size: var(--v2-text-sm);
    white-space: nowrap;
    text-decoration: none;
  }
  .sources a:hover {
    background: var(--v2-wash);
    color: var(--v2-ink);
  }
  .sources b {
    font-size: var(--v2-fs);
    font-weight: 650;
    color: var(--v2-ink);
  }
  .dot {
    width: 8px;
    height: 8px;
    border-radius: 2px;
    flex: none;
  }

  .queue li {
    display: grid;
    grid-template-columns: 16px minmax(120px, auto) minmax(0, 1fr) auto;
    align-items: center;
    gap: 0 10px;
    min-height: 37px;
    padding: 4px 8px 4px 14px;
  }
  .queue li + li,
  .goals li + li,
  .line + .line {
    border-top: 1px solid var(--v2-line-soft);
  }
  .queue li:hover,
  a.line:hover,
  .stages a:hover {
    background: var(--v2-hover);
  }
  .kind {
    display: grid;
  }
  .meta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    min-width: 0;
  }
  .queue .v2-btn-sm {
    min-width: 62px;
    justify-content: center;
  }
  .row-link {
    display: inline;
    color: inherit;
    font-weight: 600;
    text-decoration: none;
    padding: 3px 0;
  }
  .row-link:hover {
    text-decoration: underline;
  }
  @media (max-width: 768px) {
    .queue li {
      position: relative;
      grid-template-columns: 16px minmax(0, 1fr) auto;
      padding: 8px 12px 8px 14px;
    }
    /* The row opens the record; its button does the thing asked for. */
    .queue .row-link::after {
      content: '';
      position: absolute;
      inset: 0;
    }
    .queue .v2-btn-sm {
      z-index: 1;
    }
    .queue .meta {
      grid-area: 2 / 2;
      justify-content: flex-start;
    }
    .queue .meta :global(.v2-pill) {
      order: -1;
    }
    .queue .v2-btn-sm {
      grid-area: 1 / 3 / span 2;
    }
    .sources {
      display: grid;
      grid-template-columns: 1fr 1fr;
    }
    .sources a {
      min-height: 44px;
      white-space: normal;
      line-height: 1.25;
    }
  }

  ul.stages {
    padding: 5px 0;
  }
  .stages a {
    display: grid;
    grid-template-columns: minmax(64px, 92px) minmax(28px, 1fr) 48px 72px;
    align-items: center;
    gap: 10px;
    min-height: 30px;
    padding: 0 14px;
    color: inherit;
    font-size: var(--v2-text-md);
    text-decoration: none;
  }
  .stages .v2-sub {
    font-size: var(--v2-text-sm);
    text-align: right;
  }
  .stages b {
    font-weight: 600;
    text-align: right;
  }
  .goals li {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: 5px 12px;
    padding: 8px 14px 9px;
    font-size: var(--v2-text-md);
  }
  .goals li :global(.v2-pill) {
    justify-self: end;
  }
  .goals .v2-sub {
    font-size: var(--v2-text-sm);
  }
  .goals b {
    margin-left: 6px;
    font-weight: 600;
    color: var(--v2-ink);
  }

  .line {
    display: flex;
    gap: 10px;
    align-items: center;
    min-height: 36px;
    padding: 5px 14px;
    color: inherit;
    font-size: var(--v2-text-md);
    text-decoration: none;
  }
  .line b {
    font-weight: 600;
  }
  .line-end {
    flex: none;
    margin-left: auto;
    font-size: var(--v2-text-sm);
    color: var(--v2-slate);
  }
  .day {
    width: 28px;
    flex: none;
    font-size: var(--v2-text-sm);
    font-weight: 600;
    color: var(--v2-slate);
  }
  .sources a:focus-visible,
  .stages a:focus-visible,
  a.line:focus-visible {
    outline-offset: -2px;
  }
  @media (max-width: 768px) {
    .stages a,
    .line {
      min-height: 44px;
    }
  }
</style>
