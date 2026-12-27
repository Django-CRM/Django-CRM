<script lang="ts">
  import { tick, untrack } from 'svelte';
  import type { SubmitFunction } from '$app/forms';
  import { enhance } from '#lib/enhance.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import NextAction from '#lib/v2/components/NextAction.svelte';
  import ConfirmAction from '#lib/v2/components/ConfirmAction.svelte';
  import ConditionRows from './ConditionRows.svelte';
  import ValidationCrumb from './ValidationCrumb.svelte';
  import {
    blankCondition,
    editorErrors,
    objectOf,
    sentRows,
    withStored,
    OBJECT_LABELS,
    type Catalogue
  } from '#lib/v2/automation.js';
  import { draftOf, ruleObjects, type ValidationForm } from '#lib/v2/validation-rules.js';
  import type { components } from '#lib/api-schema.js';

  /**
   * The editor both `settings/validation-rules/new` and `[id]` render. The
   * draft outlives a refused save, so nothing the admin typed is lost.
   */
  let {
    catalogue,
    rule = null,
    form
  }: {
    catalogue: Catalogue;
    rule?: components['schemas']['ValidationRule'] | null;
    form: ValidationForm;
  } = $props();

  let objects = $derived(ruleObjects(catalogue));
  let draft = $state(untrack(() => draftOf(rule, ruleObjects(catalogue)[0]?.key ?? '')));
  let busy = $state(false);
  let sent = $state.raw(sentRows({}));

  let object = $derived(objectOf({ ...catalogue, objects }, draft.object_key));
  let rows = $derived(form?.save?.rows ?? {});
  let placed = $derived(editorErrors({ rows }, sent, draft));
  let shownOn = $derived(
    withStored(
      (object?.fields ?? []).map((f) => ({ value: f.key, label: f.label })),
      draft.field
    )
  );

  /** Another record type has other fields, so the conditions start over. */
  function chooseObject(key: string) {
    draft.object_key = key;
    draft.conditions = [blankCondition()];
    draft.field = '';
  }

  const save: SubmitFunction = () => {
    busy = true;
    const asSent = sentRows(draft);
    return async ({ update }) => {
      sent = asSent;
      await update({ reset: false });
      busy = false;
      await tick();
      (document.querySelector('.ve [aria-invalid="true"]') as HTMLElement | null)?.focus();
    };
  };
</script>

<PageHeader title={rule?.name || 'New validation rule'}>
  {#snippet crumb()}<ValidationCrumb />{/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad ve">
    {#if rule?.is_active && rule.problem}
      <div class="ve-gap">
        <NextAction
          label="Not checked"
          tone="rust"
          text="This rule is skipped until it is fixed: {rule.problem}"
        />
      </div>
    {/if}

    <form method="POST" action="?/save" use:enhance={save}>
      <div class="v2-field">
        <label for="vr-name">Name</label>
        <input
          id="vr-name"
          class="v2-input"
          maxlength="120"
          autocomplete="off"
          bind:value={draft.name}
          aria-invalid={rows.name ? 'true' : undefined}
          aria-describedby={rows.name ? 'vr-name-error' : undefined}
        />
        {#if rows.name}<p class="v2-error" id="vr-name-error">{rows.name}</p>{/if}
      </div>

      <div class="v2-field">
        <label for="vr-object">Record type</label>
        {#if rule}
          <input
            id="vr-object"
            class="v2-input"
            value={object?.label ?? OBJECT_LABELS[draft.object_key] ?? draft.object_key}
            disabled
          />
        {:else}
          <select
            id="vr-object"
            class="v2-input"
            value={draft.object_key}
            onchange={(e) => chooseObject(e.currentTarget.value)}
            aria-invalid={rows.object_key ? 'true' : undefined}
          >
            {#each objects as o (o.key)}<option value={o.key}>{o.label}</option>{/each}
          </select>
        {/if}
        {#if rows.object_key}<p class="v2-error">{rows.object_key}</p>{/if}
      </div>

      <section class="v2-card ve-sec" aria-labelledby="ve-when">
        <h2 class="v2-label" id="ve-when">Do not save when</h2>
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
        <p class="v2-hint">
          Describe the record you do not want. To make a phone number required, choose Phone, is
          empty.
        </p>
      </section>

      <section class="v2-card ve-sec" aria-labelledby="ve-say">
        <h2 class="v2-label" id="ve-say">Then say</h2>
        <div class="v2-field ve-top">
          <label for="vr-message">Message</label>
          <input
            id="vr-message"
            class="v2-input"
            maxlength="200"
            autocomplete="off"
            placeholder="Add a phone number before saving."
            bind:value={draft.message}
            aria-invalid={rows.message ? 'true' : undefined}
            aria-describedby={rows.message ? 'vr-message-error' : undefined}
          />
          {#if rows.message}<p class="v2-error" id="vr-message-error">{rows.message}</p>{/if}
        </div>
        <div class="v2-field">
          <label for="vr-field">Field it is about</label>
          <select
            id="vr-field"
            class="v2-input"
            bind:value={draft.field}
            aria-invalid={rows.field ? 'true' : undefined}
          >
            <option value="">The whole record</option>
            {#each shownOn as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
          </select>
          {#if rows.field}<p class="v2-error">{rows.field}</p>{/if}
        </div>
      </section>

      <label class="ve-on">
        <input type="checkbox" bind:checked={draft.is_active} />
        <span>Check this rule on every save</span>
      </label>

      <input type="hidden" name="rule" value={JSON.stringify(draft)} />

      {#if form?.save?.general}
        <div class="ve-gap">
          <NextAction label="Not saved" text={form.save.general} tone="rust" />
        </div>
      {/if}

      <div class="ve-buttons">
        <button type="submit" class="v2-btn v2-btn-primary" disabled={busy}>Save</button>
        {#if form?.saved}<span class="v2-sub" role="status">Saved.</span>{/if}
      </div>
    </form>

    {#if rule}
      <div class="ve-delete">
        {#if form?.remove?.general}
          <p class="v2-error" role="alert">{form.remove.general}</p>
        {/if}
        <ConfirmAction
          action="?/remove"
          label="Delete rule"
          confirmLabel="Delete permanently"
          explain="Records can be saved without it from then on."
        />
      </div>
    {/if}
  </div>
</div>

<style>
  .ve {
    max-width: 880px;
    padding-top: 16px;
    padding-bottom: 32px;
  }
  .ve-sec {
    padding: 12px 15px 14px;
    margin-bottom: 14px;
  }
  .ve-sec h2 {
    margin: 0;
  }
  .ve-top {
    margin-top: 10px;
  }
  .ve-gap {
    margin-bottom: 12px;
  }
  .ve-on {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 14px;
    font-size: var(--v2-text-md);
  }
  .ve-on input {
    width: 18px;
    height: 18px;
  }
  .ve-buttons {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .ve-delete {
    margin-top: 28px;
    padding-top: 14px;
    border-top: 1px solid var(--v2-line-soft);
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 8px;
  }
  @media (max-width: 768px) {
    .ve-on {
      min-height: 44px;
    }
    .ve-buttons .v2-btn {
      flex: 1 1 100%;
      justify-content: center;
      min-height: 44px;
    }
    .ve-delete :global(.v2-btn),
    .ve .v2-field :global(.v2-input) {
      min-height: 44px;
    }
  }
</style>
