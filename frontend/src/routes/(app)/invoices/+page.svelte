<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { page } from '$app/state';
  import { makeReportHref } from '#lib/v2/custom-reports.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import SectionTabs from '#lib/v2/components/SectionTabs.svelte';
  import ActionMenu from '#lib/v2/components/ActionMenu.svelte';
  import FilterBar from '#lib/v2/components/FilterBar.svelte';
  import ViewSwitch from '#lib/v2/components/ViewSwitch.svelte';
  import StatCard from '#lib/v2/components/StatCard.svelte';
  import CurrencySwitch from '#lib/v2/components/CurrencySwitch.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import {
    money,
    moneyEach,
    sumByCurrency,
    count,
    plural,
    shortDate,
    daysSince
  } from '#lib/v2/format.js';
  import { todayIn } from '#lib/v2/dates.js';
  import { dueText, invoiceLanes } from '#lib/v2/lanes.js';
  import { INVOICE_STATUS_TONE, invoiceStatusLabel } from '#lib/v2/enums.js';
  import { enhance } from '#lib/enhance.js';
  import {
    ChartColumn,
    Columns3,
    Download,
    Ellipsis,
    Plus,
    Receipt,
    Send,
    Table2
  } from '@lucide/svelte';
  import { isOn } from '#lib/v2/modules.js';
  import { rememberQueue } from '#lib/v2/record-queue.js';
  import type { PageData, PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let invoices = $derived(data.invoices);
  let totals = $derived(data.totals);

  /**
   * The money is per currency: there are no exchange rates, so the header
   * shows one currency at a time with a switch when there are several. The
   * picked one, else the org's own, else the first one invoiced in.
   */
  let picked: string | null = $state(null);
  let cur = $derived(
    picked !== null && totals.currencies.includes(picked)
      ? picked
      : totals.currencies.includes(data.org.currency)
        ? data.org.currency
        : (totals.currencies[0] ?? data.org.currency)
  );
  let m = $derived(totals.byCurrency[cur] ?? totals.blank);

  /** Rows with a send in flight, so the button can show it is working. */
  let sending = $state<Record<string, boolean>>({});

  /**
   * Days past due, or days remaining. A settled invoice has no age, once it
   * is Paid or Cancelled the due date stops meaning anything, and showing
   * "4d late" against a paid invoice is just wrong.
   */
  const SETTLED = ['Paid', 'Cancelled'];

  type Dated = { status: string; due_date: string | null };

  function ageLabel(inv: Dated) {
    if (SETTLED.includes(inv.status)) return '—';
    const n = daysSince(inv.due_date);
    if (n === null) return '—';
    if (n > 0) return `${n}d late`;
    if (n === 0) return 'due today';
    return `${Math.abs(n)}d left`;
  }

  const isLate = (inv: Dated) =>
    !SETTLED.includes(inv.status) && inv.due_date && (daysSince(inv.due_date) ?? 0) > 0;

  const sendLabel = (inv: { status: string; invoice_number: string }) =>
    inv.status === 'Overdue'
      ? `Send a reminder for ${inv.invoice_number}`
      : `Send ${inv.invoice_number}`;

  let today = $derived(todayIn(data.org.timezone));
  let lanes = $derived(data.view === 'due' ? invoiceLanes(invoices, today) : []);

  $effect(() =>
    rememberQueue(
      {
        label: 'Invoices',
        back: page.url.pathname + page.url.search,
        hrefs: (data.view === 'due' ? lanes.flatMap((l) => l.rows) : data.invoices).map(
          (row) => `/invoices/${row.id}`
        )
      },
      sessionStorage
    )
  );
</script>

{#snippet send(inv: PageData['invoices'][number], small = false)}
  {#if inv.status === 'Overdue' || inv.status === 'Draft'}
    <form
      method="POST"
      action="?/send"
      use:enhance={() => {
        sending[inv.id] = true;
        return async ({ update }) => {
          await update();
          sending[inv.id] = false;
        };
      }}
    >
      <input type="hidden" name="id" value={inv.id} />
      <button
        class="v2-btn v2-btn-sm"
        class:mark={small}
        disabled={sending[inv.id]}
        aria-label={small ? sendLabel(inv) : undefined}
        title={small ? sendLabel(inv) : undefined}
      >
        {#if small}<Send />{:else if sending[inv.id]}Sending…{:else if inv.status === 'Overdue'}Send
          a reminder{:else}Send{/if}
      </button>
    </form>
  {/if}
{/snippet}

{#snippet footer()}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-sm);padding-bottom:24px">
    Showing <span class="v2-num">{invoices.length}</span> of
    <span class="v2-num">{count(totals.count)}</span>
  </p>
{/snippet}

{#snippet layoutSwitch()}
  <ViewSwitch
    url={page.url}
    current={data.view}
    views={[
      { key: 'due', label: 'Due dates', icon: Columns3 },
      { key: 'table', label: 'Table', icon: Table2 }
    ]}
  />
{/snippet}

<PageHeader title="Invoices">
  {#snippet sub()}
    <!--
      These aggregates come from the API over the whole result set. v1 summed
      the loaded page, so a 50-row list showed pills adding up to 10.
    -->
    <span class="v2-num">{count(totals.count)}</span>
    {plural(totals.count, 'invoice', 'invoices')} ·
    <span class="v2-num">{money(m.outstanding, cur)}</span> outstanding
    {#if data.view === 'due'}
      · <span class="v2-num">{money(m.paid_this_quarter, cur)}</span> paid this quarter
    {/if}
  {/snippet}
  {#snippet actions()}
    <!-- The page's own query string: the export rebuilds the same API query
         from it, so the file holds every row this list would page through. -->
    <ActionMenu label="More" icon={Ellipsis}>
      <li>
        <a href="{resolve('api/invoices/export')}?{page.url.searchParams}" data-sveltekit-reload>
          <Download />Export
        </a>
      </li>
      <li>
        <a href={resolve(asInternalPath(makeReportHref('invoices', page.url.searchParams)))}>
          <ChartColumn />Make a report
        </a>
      </li>
    </ActionMenu>
    <a class="v2-btn v2-btn-primary" href={resolve('invoices/new')}><Plus />New invoice</a>
  {/snippet}
</PageHeader>

<!-- Estimates and Recurring were buttons in this header that went nowhere,
     while /invoices/estimates existed in v1 and was reachable only from a
     dropdown elsewhere. They are sibling pages; a tab strip says so. -->
<SectionTabs set="invoices" />

<div
  class="v2-pad"
  style="padding-top:{data.view === 'table' || totals.currencies.length > 1 ? 16 : 0}px;flex:none"
>
  <CurrencySwitch currencies={totals.currencies} current={cur} onpick={(c) => (picked = c)} />
  <!-- The columns below total what is owed, so only the table needs these above it. -->
  {#if data.view === 'table'}
    <div class="v2-stats">
      <StatCard
        label="Overdue"
        value={money(m.overdue, cur)}
        tone="rust"
        detail="Chase these first"
      />
      <StatCard label="Due this month" value={money(m.due_this_month, cur)} tone="clay" />
      <StatCard label="Paid this quarter" value={money(m.paid_this_quarter, cur)} tone="moss" />
      <StatCard label="Draft" value={money(m.draft, cur)} tone="slate" detail="Not sent yet" />
    </div>
  {/if}
</div>

<!-- No "filtered list" line here, unlike the other v2 list pages: the pills
     above come from `totals`, which the API deliberately computes over the
     whole role-scoped queryset regardless of the active filter (see the note
     on `listInvoices` in `#lib/server/v2/invoices.js`). Saying "these numbers
     describe the filtered list" would be false for this page. -->
<FilterBar
  page="invoices"
  url={page.url}
  people={data.people}
  accounts={data.accounts}
  meId={data.meId}
  saved={data.savedViews}
  meta="Oldest due first"
  trailing={layoutSwitch}
/>

{#if form?.error}
  <p
    class="v2-sub v2-pad"
    style="color:var(--v2-rust);font-size:var(--v2-text-sm);padding-top:10px"
  >
    {form.error}
  </p>
{/if}

<div class="v2-scroll">
  {#if invoices.length === 0}
    <EmptyState
      title="Nothing billed yet"
      body={isOn(data.modules, 'deals')
        ? 'Invoices show up here once you raise one. A won deal is usually the place to start. The amount and the account are already there.'
        : 'Invoices show up here once you raise one.'}
    >
      {#snippet icon()}<Receipt size={21} />{/snippet}
      {#snippet actions()}
        <a class="v2-btn v2-btn-primary" href={resolve('invoices/new')}>New invoice</a>
        {#if isOn(data.modules, 'deals')}
          <a class="v2-btn" href={resolve('pipeline')}>Go to pipeline</a>
        {/if}
      {/snippet}
    </EmptyState>
  {:else if data.view === 'due'}
    <div class="v2-lanes">
      {#each lanes as lane (lane.key)}
        <section aria-labelledby="lane-{lane.key}" style="--tone:var(--v2-{lane.tone})">
          <div class="v2-group-head">
            <h2 id="lane-{lane.key}">{lane.label}</h2>
            <span class="v2-num">{lane.rows.length}</span>
            <span class="v2-num">
              {moneyEach(
                sumByCurrency(lane.rows, lane.key === 'settled' ? 'total_amount' : 'amount_due')
              )}
            </span>
          </div>
          <ul class="v2-lines">
            {#each lane.rows as inv (inv.id)}
              <li class="v2-line">
                <div class="v2-line-body">
                  <a
                    class="v2-line-title"
                    href={resolve(`invoices/${inv.id}`)}
                    title={inv.account.name}
                  >
                    {inv.account.name}
                  </a>
                  <span class="v2-line-meta v2-num">
                    {inv.invoice_number}{SETTLED.includes(inv.status)
                      ? ` · ${invoiceStatusLabel(inv.status)}`
                      : ` · ${dueText(inv.due_date, today)}`}
                  </span>
                </div>
                <span class="v2-line-end v2-num" style="color:var(--v2-ink);font-weight:600">
                  {money(
                    SETTLED.includes(inv.status) ? inv.total_amount : inv.amount_due,
                    inv.currency
                  )}
                </span>
                {@render send(inv, true)}
              </li>
            {/each}
          </ul>
        </section>
      {/each}
    </div>
    {@render footer()}
  {:else}
    <div class="v2-table-wrap">
      <table class="v2-table v2-rows">
        <thead>
          <tr>
            <th>Invoice</th>
            <th>Account</th>
            <th>Status</th>
            <th class="v2-r">Amount</th>
            <th>Due</th>
            <th class="v2-r" data-from="1280">Age</th>
            <th style="width:130px"></th>
          </tr>
        </thead>
        <tbody>
          {#each invoices as inv (inv.id)}
            {@const late = isLate(inv)}
            <tr>
              <td>
                <a class="v2-row-link" href={resolve(`invoices/${inv.id}`)}>
                  <span class="v2-table-primary v2-num" style="font-size:var(--v2-text-md)">
                    {inv.invoice_number}
                  </span>
                </a>
              </td>
              <td>{inv.account.name}</td>
              <td data-m="tag">
                <Pill tone={INVOICE_STATUS_TONE[inv.status]}>{invoiceStatusLabel(inv.status)}</Pill>
              </td>
              <td class="v2-r v2-num" style="font-weight:600">
                {money(inv.total_amount, inv.currency)}
              </td>
              <td>{shortDate(inv.due_date)}</td>
              <td
                data-m={late ? undefined : 'hide'}
                data-from="1280"
                class="v2-r v2-num"
                class:v2-muted={!late}
                style={late ? 'color:var(--v2-rust);font-weight:600' : ''}
              >
                {ageLabel(inv)}
              </td>
              <td>
                {@render send(inv)}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    {@render footer()}
  {/if}
</div>

<style>
  .mark {
    width: 30px;
    padding-inline: 0;
    justify-content: center;
  }
  @media (max-width: 768px) {
    .mark {
      width: 44px;
    }
  }
</style>
