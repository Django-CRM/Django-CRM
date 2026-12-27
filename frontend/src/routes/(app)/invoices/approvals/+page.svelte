<script lang="ts">
  /**
   * Estimates waiting for a second person before the client sees them. A row
   * carries the figures to decide on, since an approver need not be able to
   * open the estimate, and the decision itself.
   */
  import { enhance } from '#lib/enhance.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import SectionTabs from '#lib/v2/components/SectionTabs.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import { count, money, shortAge, relativeDays } from '#lib/v2/format.js';
  import { APPROVAL_STATE_LABEL, APPROVAL_STATE_TONE } from '#lib/v2/enums.js';
  import { discountText } from '#lib/v2/estimates.js';
  import { ShieldCheck } from '@lucide/svelte';
  import type { PageData, PageProps } from './$types';

  let { data, form }: PageProps = $props();

  /** The one row whose reason box is open. */
  let rejecting = $state('');
  const focusIt = (node: HTMLElement) => node.focus();

  let first = $derived(data.pending.find((a) => a.can_act)?.id);
</script>

{#snippet facts(a: PageData['pending'][number])}
  <span class="title">{a.estimate.title}</span>
  <span class="v2-sub meta">
    <span class="v2-num">{a.estimate.estimate_number}</span>
    {#if a.estimate.account_name}
      · {a.estimate.account_name}{/if} · {a.rule.name}
  </span>
{/snippet}

<PageHeader title="Estimate approvals">
  {#snippet sub()}
    <span class="v2-num">{count(data.awaiting_you)}</span> waiting on you ·
    <span class="v2-num">{count(data.pending.length)}</span> waiting in all
  {/snippet}
</PageHeader>

<SectionTabs set="invoices" />

<div class="v2-scroll">
  <div class="v2-pad" style="padding-top:16px;padding-bottom:30px">
    {#if form?.error}
      <p class="v2-error" role="alert" style="margin:0 0 12px">{form.error}</p>
    {/if}

    {#if data.pending.length === 0}
      <EmptyState
        title="Nothing waiting"
        body="An estimate lands here when an approval rule covers it and someone asks to send it."
      >
        {#snippet icon()}<ShieldCheck size={21} />{/snippet}
      </EmptyState>
    {:else}
      <h2 class="v2-label">Waiting</h2>
      <ul class="requests">
        {#each data.pending as a (a.id)}
          <li class="v2-card request">
            <div class="top">
              <div class="who">{@render facts(a)}</div>
              <div class="figures">
                <b class="v2-num">{money(Number(a.estimate.total_amount), a.estimate.currency)}</b>
                <span class="v2-sub meta">{discountText(a.estimate.discount_percent)}</span>
              </div>
            </div>
            <p class="v2-sub meta">
              Asked by {a.requested_by} · {shortAge(a.created_at)}
            </p>
            {#if a.note}<p class="quote">“{a.note}”</p>{/if}
            {#if !a.is_current}
              <p class="v2-sub meta">
                The estimate changed after this was asked for, so it has to be asked for again.
              </p>
            {/if}

            {#if rejecting === a.id}
              <form
                method="POST"
                action="?/reject"
                class="actions"
                use:enhance={() =>
                  async ({ result, update }) => {
                    await update();
                    if (result.type === 'success') rejecting = '';
                  }}
              >
                <input type="hidden" name="id" value={a.id} />
                <input
                  class="v2-input reason"
                  name="reason"
                  aria-label="Why it is rejected"
                  placeholder="What should change?"
                  maxlength="2000"
                  required
                  {@attach focusIt}
                />
                <button class="v2-btn" type="submit">Reject</button>
                <button class="v2-btn v2-btn-quiet" type="button" onclick={() => (rejecting = '')}>
                  Back
                </button>
              </form>
            {:else if a.can_act || a.can_cancel}
              <div class="actions">
                {#if a.can_act}
                  <form method="POST" action="?/approve" use:enhance>
                    <input type="hidden" name="id" value={a.id} />
                    <button class="v2-btn" class:v2-btn-primary={a.id === first} type="submit">
                      Approve
                    </button>
                  </form>
                  <button class="v2-btn" type="button" onclick={() => (rejecting = a.id)}>
                    Reject
                  </button>
                {/if}
                {#if a.can_cancel}
                  <form method="POST" action="?/cancel" use:enhance>
                    <input type="hidden" name="id" value={a.id} />
                    <button class="v2-btn v2-btn-quiet" type="submit">Withdraw</button>
                  </form>
                {/if}
              </div>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}

    {#if data.decided.length}
      <h2 class="v2-label">Decided</h2>
      <ul class="v2-card decided">
        {#each data.decided as a (a.id)}
          <li>
            <div class="who">
              {@render facts(a)}
              <span class="v2-sub meta">
                {a.state === 'cancelled' ? 'Withdrawn' : `By ${a.approver}`}
                {#if a.decided_at}· {relativeDays(a.decided_at)}{/if}
              </span>
              {#if a.decision_note}<p class="quote">“{a.decision_note}”</p>{/if}
            </div>
            <Pill tone={APPROVAL_STATE_TONE[a.state]}>{APPROVAL_STATE_LABEL[a.state]}</Pill>
          </li>
        {/each}
      </ul>
    {/if}
  </div>
</div>

<style>
  h2 {
    margin: 0 0 10px;
  }
  ul {
    list-style: none;
    margin: 0 0 26px;
    padding: 0;
  }
  .requests {
    display: grid;
    gap: 10px;
  }
  .request {
    padding: 14px 16px;
  }
  .top,
  .decided li {
    display: flex;
    gap: 12px;
    align-items: flex-start;
    justify-content: space-between;
  }
  .decided li {
    padding: 12px 15px;
  }
  .decided li + li {
    border-top: 1px solid var(--v2-line-soft);
  }
  .who {
    flex: 1;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .title {
    display: block;
    font-weight: 600;
  }
  .meta {
    display: block;
    margin: 4px 0 0;
    font-size: var(--v2-text-xs);
    white-space: normal;
  }
  .figures {
    flex: none;
    text-align: right;
  }
  .quote {
    margin: 8px 0 0;
    font-size: var(--v2-text-sm);
    white-space: pre-line;
    overflow-wrap: anywhere;
  }
  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
    margin-top: 12px;
  }
  .reason {
    flex: 1 1 200px;
    min-width: 0;
  }
  @media (max-width: 768px) {
    .actions .v2-btn,
    .reason {
      min-height: 44px;
    }
  }
</style>
