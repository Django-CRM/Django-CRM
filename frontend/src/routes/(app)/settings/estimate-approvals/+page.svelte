<script lang="ts">
  /**
   * Which estimates need a second person before they are sent. Every rule an
   * estimate matches has to be approved, unlike the ticket rules, where only
   * the closest one counts.
   */
  import { resolve } from '$app/paths';
  import { enhance } from '#lib/enhance.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import SettingsCrumb from '#lib/v2/components/SettingsCrumb.svelte';
  import SettingsFormPanel from '#lib/v2/components/SettingsFormPanel.svelte';
  import ConfirmAction from '#lib/v2/components/ConfirmAction.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import { count } from '#lib/v2/format.js';
  import { missingOptions, inactiveOptionLabel } from '#lib/v2/pickers.js';
  import { approverText, ruleText } from '#lib/v2/estimates.js';
  import { CURRENCY_CODES } from '#lib/constants/filters.js';
  import { Plus, ShieldCheck } from '@lucide/svelte';
  import type { PageProps } from './$types';
  import type { EstimateRule } from '#lib/server/v2/estimate-approvals.js';

  let { data, form }: PageProps = $props();

  let editing = $state<'new' | EstimateRule | null>(null);
  let rule = $derived(editing && editing !== 'new' ? editing : null);
  /** Named approvers whose account is off: kept on offer, or saving drops them. */
  let gone = $derived(rule ? missingOptions(data.people, rule.approvers) : []);

  const currencies = CURRENCY_CODES.filter((c) => c.value);
</script>

<PageHeader title="Estimate approvals">
  {#snippet crumb()}<SettingsCrumb />{/snippet}
  {#snippet sub()}
    <span class="v2-num">{count(data.totals.active)}</span> active ·
    <a class="v2-hit" href={resolve('invoices/approvals')} style="color:inherit;margin-top:0">
      <span class="v2-num">{count(data.totals.pending)}</span> waiting
    </a>
  {/snippet}
  {#snippet actions()}
    {#if data.can_edit && !editing}
      <button class="v2-btn v2-btn-primary" type="button" onclick={() => (editing = 'new')}>
        <Plus />New rule
      </button>
    {/if}
  {/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad" style="padding-top:18px;padding-bottom:32px">
    {#if editing}
      {#key editing}
        <SettingsFormPanel
          title={rule ? `Edit ${rule.name}` : 'New rule'}
          action="?/save"
          error={form?.saveError}
          submitLabel={rule ? 'Save rule' : 'Add rule'}
          oncancel={() => (editing = null)}
          ondone={() => (editing = null)}
        >
          {#snippet fields()}
            {#if rule}<input type="hidden" name="id" value={rule.id} />{/if}
            {#if !data.options_failed}<input type="hidden" name="people_loaded" value="1" />{/if}

            <div class="v2-field v2-sfp-wide">
              <label for="r-name">Name</label>
              <input
                id="r-name"
                class="v2-input"
                name="name"
                maxlength="128"
                required
                value={rule?.name ?? ''}
              />
            </div>

            <div class="v2-field">
              <label for="r-discount">Discount of at least (%)</label>
              <input
                id="r-discount"
                class="v2-input"
                name="min_discount_percent"
                type="number"
                inputmode="decimal"
                min="0.01"
                max="100"
                step="0.01"
                value={rule?.min_discount_percent ?? ''}
              />
              <p class="v2-hint">Everything taken off the list price, on lines and overall.</p>
            </div>

            <div class="v2-field">
              <label for="r-total">Total of at least</label>
              <div style="display:flex;gap:8px">
                <input
                  id="r-total"
                  class="v2-input"
                  style="flex:1;min-width:0"
                  name="min_total"
                  type="number"
                  inputmode="decimal"
                  min="0.01"
                  step="0.01"
                  value={rule?.min_total ?? ''}
                />
                <select
                  class="v2-input"
                  style="width:92px"
                  name="currency"
                  aria-label="Currency of the total"
                >
                  {#each currencies as c (c.value)}
                    <option
                      value={c.value}
                      selected={c.value === (rule?.currency || data.org.currency)}
                    >
                      {c.value}
                    </option>
                  {/each}
                </select>
              </div>
              <p class="v2-hint">Only estimates in this currency are compared.</p>
            </div>

            <p class="v2-hint v2-sfp-wide" style="margin:0">
              Fill in both and an estimate must meet both. Leave both empty and every estimate needs
              approval.
            </p>

            <div class="v2-field">
              <label for="r-role">Approved by</label>
              <select id="r-role" class="v2-input" name="approver_role">
                <option value="ADMIN" selected={rule?.approver_role !== 'MANAGER'}>
                  Any admin
                </option>
                <option value="MANAGER" selected={rule?.approver_role === 'MANAGER'}>
                  A manager of their team
                </option>
              </select>
            </div>

            <div class="v2-field">
              <label for="r-people">Or by any of these people</label>
              {#if data.options_failed}
                <p class="v2-hint" role="alert">
                  The people list did not load. Saving keeps the approvers as they are; reload the
                  page to change them.
                </p>
              {:else}
                <select
                  id="r-people"
                  class="v2-input"
                  name="approver_ids"
                  multiple
                  style="height:96px"
                >
                  {#each gone as p (p.id)}
                    <option value={p.id} selected>{inactiveOptionLabel(p.email)}</option>
                  {/each}
                  {#each data.people as p (p.id)}
                    <option value={p.id} selected={rule?.approvers.some((a) => a.id === p.id)}>
                      {p.name}
                    </option>
                  {/each}
                </select>
              {/if}
              <p class="v2-hint">Nobody can approve a request they made themselves.</p>
            </div>
          {/snippet}
        </SettingsFormPanel>
      {/key}
    {/if}

    {#if form?.rowError}
      <p class="v2-error" role="alert" style="margin-bottom:12px">{form.rowError}</p>
    {:else if form?.turned_off}
      <p class="v2-sub" role="status" style="margin:0 0 12px;white-space:normal">
        That rule has been used, so it was turned off instead of deleted. Its past approvals still
        name it.
      </p>
    {/if}

    {#if data.rules.length === 0 && !editing}
      <EmptyState
        title="No approval rules"
        body="Estimates go straight to the client. Add a rule to have large discounts or large totals checked by someone else first."
      >
        {#snippet icon()}<ShieldCheck size={21} />{/snippet}
      </EmptyState>
    {/if}

    <ul>
      {#each data.rules as r (r.id)}
        <li class="v2-card" class:v2-off={!r.is_active}>
          <div class="body">
            <b>{r.name}</b>
            {#if !r.is_active}<Pill tone="slate">Off</Pill>{/if}
            <p class="v2-sub">{ruleText(r)}. Approved by {approverText(r)}.</p>
            {#if r.pending_count}
              <p class="v2-sub"><span class="v2-num">{count(r.pending_count)}</span> waiting</p>
            {/if}
          </div>
          {#if data.can_edit}
            <div class="controls">
              <button class="v2-btn v2-btn-sm" type="button" onclick={() => (editing = r)}>
                Edit
              </button>
              <form method="POST" action="?/active" use:enhance>
                <input type="hidden" name="id" value={r.id} />
                <input type="hidden" name="is_active" value={String(!r.is_active)} />
                <button class="v2-btn v2-btn-sm" type="submit">
                  {r.is_active ? 'Turn off' : 'Turn on'}
                </button>
              </form>
              <ConfirmAction
                action="?/remove"
                label="Delete"
                confirmLabel="Delete"
                explain="A rule that has been used is turned off instead, so past approvals keep its name."
                hidden={{ id: r.id }}
              />
            </div>
          {/if}
        </li>
      {/each}
    </ul>
  </div>
</div>

<style>
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 9px;
  }
  li {
    display: flex;
    flex-wrap: wrap;
    gap: 11px;
    align-items: flex-start;
    padding: 14px 16px;
  }
  .body {
    flex: 1 1 240px;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .body p {
    margin: 5px 0 0;
    font-size: var(--v2-text-sm);
    white-space: normal;
  }
  .controls {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
  }
  @media (max-width: 768px) {
    .controls :global(.v2-btn) {
      min-height: 44px;
    }
  }
</style>
