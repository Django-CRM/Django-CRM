<script lang="ts">
  import { tick, untrack } from 'svelte';
  import type { SubmitFunction } from '$app/forms';
  import { enhance } from '#lib/enhance.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import NextAction from '#lib/v2/components/NextAction.svelte';
  import ConfirmAction from '#lib/v2/components/ConfirmAction.svelte';
  import ConditionRows from './ConditionRows.svelte';
  import ScoringCrumb from './ScoringCrumb.svelte';
  import { editorErrors, sentRows, type Catalogue, type Field } from '#lib/v2/automation.js';
  import { draftOf, scoredLead, type ScoringForm } from '#lib/v2/scoring-rules.js';
  import type { components } from '#lib/api-schema.js';

  /**
   * The editor both `settings/scoring-rules/new` and `[id]` render. The draft
   * outlives a refused save, so nothing the admin typed is lost.
   */
  let {
    catalogue,
    fields,
    rule = null,
    form
  }: {
    catalogue: Catalogue;
    fields: Field[];
    rule?: components['schemas']['ScoringRule'] | null;
    form: ScoringForm;
  } = $props();

  let draft = $state(untrack(() => draftOf(rule)));
  let busy = $state(false);
  let sent = $state.raw(sentRows({}));

  let object = $derived(scoredLead(fields));
  let rows = $derived(form?.save?.rows ?? {});
  let placed = $derived(editorErrors({ rows }, sent, draft));

  const save: SubmitFunction = () => {
    busy = true;
    const asSent = sentRows(draft);
    return async ({ update }) => {
      sent = asSent;
      await update({ reset: false });
      busy = false;
      await tick();
      (document.querySelector('.se [aria-invalid="true"]') as HTMLElement | null)?.focus();
    };
  };
</script>

<PageHeader title={rule?.name || 'New scoring rule'}>
  {#snippet crumb()}<ScoringCrumb />{/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad se">
    {#if rule?.is_active && rule.problem}
      <div class="se-gap">
        <NextAction
          label="Not counted"
          tone="rust"
          text="This rule is skipped until it is fixed: {rule.problem}"
        />
      </div>
    {/if}

    <form method="POST" action="?/save" use:enhance={save}>
      <div class="v2-field">
        <label for="sr-name">Name</label>
        <input
          id="sr-name"
          class="v2-input"
          maxlength="120"
          autocomplete="off"
          placeholder="Came from a referral"
          bind:value={draft.name}
          aria-invalid={rows.name ? 'true' : undefined}
          aria-describedby={rows.name ? 'sr-name-error' : 'sr-name-hint'}
        />
        <p class="v2-hint" id="sr-name-hint">
          Everyone who opens a lead sees this beside its points.
        </p>
        {#if rows.name}<p class="v2-error" id="sr-name-error">{rows.name}</p>{/if}
      </div>

      <section class="v2-card se-sec" aria-labelledby="se-when">
        <h2 class="v2-label" id="se-when">For leads where</h2>
        <ConditionRows
          {catalogue}
          {object}
          event=""
          bind:match={draft.match}
          bind:conditions={draft.conditions}
          none="Add at least one condition."
          errors={{
            match: rows.match ?? null,
            list: rows.conditions ?? null,
            rows: placed.conditions
          }}
        />
      </section>

      <div class="v2-field se-points">
        <label for="sr-points">Points</label>
        <input
          id="sr-points"
          class="v2-input"
          type="number"
          step="1"
          min="-100"
          max="100"
          bind:value={draft.points}
          aria-invalid={rows.points ? 'true' : undefined}
          aria-describedby={rows.points ? 'sr-points-error' : 'sr-points-hint'}
        />
        <p class="v2-hint" id="sr-points-hint">From -100 to 100. Below 0 takes points away.</p>
        {#if rows.points}<p class="v2-error" id="sr-points-error">{rows.points}</p>{/if}
      </div>

      <label class="se-on">
        <input type="checkbox" bind:checked={draft.is_active} />
        <span>Count this rule</span>
      </label>

      <input type="hidden" name="rule" value={JSON.stringify(draft)} />

      {#if form?.save?.general}
        <div class="se-gap">
          <NextAction label="Not saved" text={form.save.general} tone="rust" />
        </div>
      {/if}

      <div class="se-buttons">
        <button type="submit" class="v2-btn v2-btn-primary" disabled={busy}>Save</button>
        {#if form?.saved}<span class="v2-sub" role="status">Saved.</span>{/if}
      </div>
    </form>

    {#if rule}
      <div class="se-delete">
        {#if form?.remove?.general}
          <p class="v2-error" role="alert">{form.remove.general}</p>
        {/if}
        <ConfirmAction
          action="?/remove"
          label="Delete rule"
          confirmLabel="Delete permanently"
          explain="Leads lose these points straight away."
        />
      </div>
    {/if}
  </div>
</div>

<style>
  .se {
    max-width: 880px;
    padding-top: 16px;
    padding-bottom: 32px;
  }
  .se-sec {
    padding: 12px 15px 14px;
    margin-bottom: 14px;
  }
  .se-sec h2 {
    margin: 0;
  }
  .se-points {
    max-width: 200px;
  }
  .se-gap {
    margin-bottom: 12px;
  }
  .se-on {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 14px;
    font-size: var(--v2-text-md);
  }
  .se-on input {
    width: 18px;
    height: 18px;
  }
  .se-buttons {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .se-delete {
    margin-top: 28px;
    padding-top: 14px;
    border-top: 1px solid var(--v2-line-soft);
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 8px;
  }
  @media (max-width: 768px) {
    .se-on {
      min-height: 44px;
    }
    .se-buttons .v2-btn {
      flex: 1 1 100%;
      justify-content: center;
      min-height: 44px;
    }
    .se-delete :global(.v2-btn),
    .se .v2-field :global(.v2-input) {
      min-height: 44px;
    }
  }
</style>
