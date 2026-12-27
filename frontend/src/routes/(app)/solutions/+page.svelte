<script lang="ts">
  import { resolve } from '$app/paths';
  /**
   * Status and visibility are two separate facts, and the list shows both.
   * An article can be approved and still not suggested on tickets; v1 showed
   * status alone, so those read as live and nobody published them.
   *
   * Publishing does reach a customer. An article that is both approved and
   * published is readable in the portal by any signed-in contact in the org,
   * and is suggested to them while they file a ticket. It also feeds the agent
   * suggester. Unpublishing withdraws both.
   *
   * Now on the real API, which changed one thing about that claim: publishing
   * is admin-only, so for everybody else the approved-and-unpublished row is
   * information rather than a button. It still says so. Knowing a colleague
   * has to release it is worth more than a control that answers 403.
   */
  import { page } from '$app/state';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import FilterBar from '#lib/v2/components/FilterBar.svelte';
  import ViewSwitch from '#lib/v2/components/ViewSwitch.svelte';
  import StatCard from '#lib/v2/components/StatCard.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import { count, relativeDays } from '#lib/v2/format.js';
  import { SOLUTION_STATUS_LABEL, SOLUTION_STATUS_TONE } from '#lib/v2/enums.js';
  import { enhance } from '#lib/enhance.js';
  import { isNarrowed } from '#lib/v2/filters.js';
  import { BookOpen, Eye, EyeOff, LayoutGrid, Plus, Table2 } from '@lucide/svelte';
  import { isOn } from '#lib/v2/modules.js';
  import type { PageData, PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let articles = $derived(data.articles);
  let totals = $derived(data.totals);
  // With Tickets off the API empties each article's ticket count.
  let ticketsOn = $derived(isOn(data.modules, 'tickets'));
</script>

{#snippet publish(s: PageData['articles'][number])}
  <!--
                  Only the rows that are actually ready get the publish
                  control, and only for somebody who may press it. Offering it
                  on a draft would mean a state transition the server has to
                  reject; offering it to a non-admin would mean a 403.
                -->
  {#if s.awaiting_release && data.canRelease}
    <form method="POST" action="?/publish" use:enhance>
      <input type="hidden" name="id" value={s.id} />
      <button class="v2-btn v2-btn-sm" type="submit">Publish</button>
    </form>
  {/if}
{/snippet}

{#snippet footer()}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-sm);padding-bottom:24px">
    Showing <span class="v2-num">{articles.length}</span> of
    <span class="v2-num">{count(totals.matched)}</span>
    {#if isNarrowed(page.url)}
      · <a href={resolve('solutions')} style="color:inherit">clear filters</a>
    {/if}
  </p>
{/snippet}

{#snippet layoutSwitch()}
  <ViewSwitch
    url={page.url}
    current={data.view}
    views={[
      { key: 'cards', label: 'Cards', icon: LayoutGrid },
      { key: 'table', label: 'Table', icon: Table2 }
    ]}
  />
{/snippet}

{#snippet visibility(s: PageData['articles'][number])}
  {#if s.is_published}
    <span class="seen"><Eye size={13} />Live to customers</span>
  {:else}
    <span class="seen" class:ready={s.awaiting_release}><EyeOff size={13} />Internal only</span>
  {/if}
{/snippet}

<PageHeader title="Knowledge base">
  {#snippet sub()}
    <!-- "Live to customers" rather than "published": the flag's own name says
         nothing about who ends up reading it, and this count is the one number
         on the page with a consequence outside the org. Stays grammatical at
         every count. -->
    <span class="v2-num">{count(totals.count)}</span>
    {totals.count === 1 ? 'article' : 'articles'} ·
    <span class="v2-num">{count(totals.published)}</span> live to customers
    {#if data.view === 'cards'}
      · <span class="v2-num">{count(totals.approved_unpublished)}</span> approved, not published ·
      <span class="v2-num">{count(totals.draft)}</span> draft
    {/if}
  {/snippet}
  {#snippet actions()}
    <a class="v2-btn v2-btn-primary" href={resolve('solutions/new')}><Plus />New article</a>
  {/snippet}
</PageHeader>

<!-- Unconditional, unlike every other v2 list page's "filtered list" caption:
     `solution_views.py:122-132` counts the five cards over the whole base on
     purpose, never the filtered page, because they partition the knowledge
     base and recomputing them inside `?status=draft` would leave the other
     four reading zero. True whether or not a filter is applied, so it always
     renders. -->
{#if data.view === 'table'}
  <p class="v2-sub v2-pad" style="font-size:var(--v2-text-xs);margin:8px 0 0">
    These numbers cover every article, not just the ones shown.
  </p>

  <div class="v2-pad" style="padding-top:14px;flex:none">
    <div class="v2-stats">
      <StatCard
        label="Approved, not published"
        value={count(totals.approved_unpublished)}
        tone={totals.approved_unpublished ? 'clay' : 'slate'}
        detail={totals.approved_unpublished
          ? data.canRelease
            ? 'Ready to go live'
            : 'Waiting on an admin'
          : 'Nothing waiting'}
      />
      <StatCard label="Published" value={count(totals.published)} tone="moss" />
      <StatCard label="Draft" value={count(totals.draft)} tone="slate" />
      <StatCard label="Total" value={count(totals.count)} tone="ink" />
    </div>
  </div>
{/if}

<FilterBar
  page="solutions"
  url={page.url}
  tags={data.tags}
  meta="Published means customers can read it. Approving it is a separate step"
  trailing={layoutSwitch}
/>

{#if form?.error}
  <p class="v2-pad" style="color:var(--v2-rust);font-size:var(--v2-text-sm);padding-top:10px">
    {form.error}
  </p>
{/if}

<div class="v2-scroll">
  {#if articles.length === 0}
    <EmptyState
      title={isNarrowed(page.url) ? 'No articles match that' : 'No articles yet'}
      body={isNarrowed(page.url)
        ? 'Nothing in the knowledge base matches those filters. Clearing them shows everything.'
        : ticketsOn
          ? 'Write the answer once, link it from the tickets that ask for it, and stop retyping it. The first one usually comes straight out of a ticket you just resolved.'
          : 'Write the answer once and stop retyping it. A published article is what customers read in the portal, and in the public help center once it is switched on.'}
    >
      {#snippet icon()}<BookOpen size={21} />{/snippet}
      {#snippet actions()}
        {#if isNarrowed(page.url)}
          <a class="v2-btn" href={resolve('solutions')}>Clear filters</a>
        {/if}
        <a class="v2-btn v2-btn-primary" href={resolve('solutions/new')}>New article</a>
        {#if ticketsOn}
          <a class="v2-btn" href={resolve('tickets')}>Go to tickets</a>
        {/if}
      {/snippet}
    </EmptyState>
  {:else if data.view === 'cards'}
    <ul class="v2-tiles">
      {#each articles as s (s.id)}
        <li class="v2-tile">
          <div class="v2-tile-head">
            <a
              class="v2-line-title v2-line-body"
              href={resolve(`solutions/${s.id}`)}
              title={s.title}
            >
              {s.title}
            </a>
            <Pill tone={SOLUTION_STATUS_TONE[s.status]}>{SOLUTION_STATUS_LABEL[s.status]}</Pill>
          </div>
          {#if s.description}<p class="gist">{s.description}</p>{/if}
          <div class="v2-tile-foot">
            {@render visibility(s)}
            <span style="margin-left:auto">
              {ticketsOn && s.use_count
                ? `${s.use_count} solved`
                : `Edited ${relativeDays(s.updated_at)}`}
            </span>
            {@render publish(s)}
          </div>
        </li>
      {/each}
    </ul>
    {@render footer()}
  {:else}
    <div class="v2-table-wrap">
      <table class="v2-table v2-rows">
        <thead>
          <tr>
            <th>Article</th>
            <th>Status</th>
            <th>Visibility</th>
            {#if ticketsOn}<th class="v2-r">Tickets solved</th>{/if}
            <th>Author</th>
            <th class="v2-r">Edited</th>
            <th style="width:110px"></th>
          </tr>
        </thead>
        <tbody>
          {#each articles as s (s.id)}
            <tr>
              <td style="white-space:normal;max-width:460px" data-m="title">
                <a class="v2-row-link" href={resolve(`solutions/${s.id}`)}>
                  <span class="v2-table-primary">{s.title}</span>
                </a>
              </td>
              <td data-m="tag">
                <Pill tone={SOLUTION_STATUS_TONE[s.status]}>
                  {SOLUTION_STATUS_LABEL[s.status]}
                </Pill>
              </td>
              <td>
                {@render visibility(s)}
              </td>
              <!-- The unit lives in the header, so the cell stays a bare
                   number and the column reads as a column. -->
              {#if ticketsOn}
                <td class="v2-r v2-num" class:v2-muted={!s.use_count} data-m="meta">
                  {s.use_count || '—'}
                </td>
              {/if}
              <td data-m="hide">{s.author || '—'}</td>
              <td class="v2-r v2-muted" data-m="hide">{relativeDays(s.updated_at)}</td>
              <td>
                {@render publish(s)}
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
  .seen {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: var(--v2-text-sm);
    color: var(--v2-slate);
  }
  .seen.ready {
    color: var(--v2-clay);
  }
  .gist {
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    margin: 0;
    font-size: var(--v2-text-sm);
    color: var(--v2-slate);
  }
</style>
