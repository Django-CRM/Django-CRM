<script lang="ts">
  import { untrack } from 'svelte';
  import {
    OBJECT_LABELS,
    objectOf,
    blankTrigger,
    eventOptions,
    fieldOf,
    triggerFields,
    withStored,
    switchObject,
    changeHint,
    dayOptions,
    REPEATS,
    type Catalogue,
    type RuleDraft,
    type RuleValue
  } from '#lib/v2/automation.js';
  import RuleValueInput from './RuleValueInput.svelte';

  /**
   * WHEN: the object (chosen on a new rule, fixed after), what happens to it,
   * and on an update the field and, if asked, the value it moves into.
   */
  let {
    catalogue,
    draft = $bindable(),
    fixed = false,
    error = null
  }: {
    catalogue: Catalogue;
    draft: RuleDraft;
    fixed?: boolean;
    error?: string | null;
  } = $props();

  let object = $derived(objectOf(catalogue, draft.object_key));
  let field = $derived(draft.trigger.field ? fieldOf(object, draft.trigger.field) : null);
  let objects = $derived([
    ...(catalogue?.objects ?? []).filter((o) => !o.key.startsWith('obj:')),
    ...(catalogue?.objects ?? []).filter((o) => o.key.startsWith('obj:'))
  ]);
  let fields = $derived(
    withStored(
      triggerFields(object).map((f) => ({ value: f.key, label: f.label })),
      draft.trigger.field
    )
  );
  let dates = $derived(
    withStored(
      (object?.fields ?? [])
        .filter((f) => object?.date_fields?.includes(f.key))
        .map((f) => ({ value: f.key, label: f.label })),
      draft.trigger.field
    )
  );
  let noun = $derived(
    object?.label ?? `${OBJECT_LABELS[draft.object_key] ?? draft.object_key} (no longer available)`
  );
  let hint = $derived(changeHint(field, draft.trigger.to));
  // The box can be ticked before a value is chosen; the draft holds `to` only once there is one.
  let limited = $state(untrack(() => draft.trigger.to !== undefined && draft.trigger.to !== null));

  function chooseObject(key: string) {
    limited = false;
    draft = switchObject(draft, catalogue, key);
  }

  function chooseEvent(event: string) {
    limited = false;
    asking = false;
    draft.trigger = blankTrigger(event, object);
  }

  /** Unticking drops the question; ticking starts an empty one the save checks. */
  let asking = $state(untrack(() => Boolean(draft.trigger.ask)));
  function ask(on: boolean) {
    asking = on;
    if (!on) draft.trigger.ask = null;
  }

  function chooseField(key: string) {
    limited = false;
    draft.trigger = key ? { event: 'updated', field: key } : { event: 'updated' };
  }

  function limit(on: boolean) {
    limited = on;
    if (!on) delete draft.trigger.to;
  }

  /** An empty "changes to" is no "changes to". */
  function setTo(value: RuleValue | undefined) {
    const empty = value === null || value === undefined || value === '' || Number.isNaN(value);
    if (empty) delete draft.trigger.to;
    else draft.trigger.to = value;
  }
</script>

<div class="tr-line">
  {#if fixed}
    <strong>{noun}</strong>
  {:else}
    <select
      class="v2-input tr-ctl"
      aria-label="Record type"
      value={draft.object_key}
      onchange={(e) => chooseObject(e.currentTarget.value)}
    >
      {#each objects as o (o.key)}<option value={o.key}>{o.label}</option>{/each}
    </select>
  {/if}
  <select
    class="v2-input tr-ctl"
    aria-label="When it runs"
    value={draft.trigger.event}
    onchange={(e) => chooseEvent(e.currentTarget.value)}
    aria-invalid={error ? 'true' : undefined}
    aria-describedby={error ? 'trigger-error' : undefined}
  >
    {#each eventOptions(object, draft.trigger.event) as o (o.value)}
      <option value={o.value}>{o.label}</option>
    {/each}
  </select>
</div>

{#if draft.trigger.event === 'updated'}
  <div class="tr-line">
    <span>and</span>
    <select
      class="v2-input tr-ctl"
      aria-label="Which field changes"
      value={draft.trigger.field ?? ''}
      onchange={(e) => chooseField(e.currentTarget.value)}
      aria-invalid={error ? 'true' : undefined}
      aria-describedby={error ? 'trigger-error' : undefined}
    >
      <option value="">any field</option>
      {#each fields as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
    </select>
    <span>changes</span>
  </div>

  {#if draft.trigger.field}
    <label class="tr-check">
      <input type="checkbox" checked={limited} onchange={(e) => limit(e.currentTarget.checked)} />
      only when it changes to
    </label>
    {#if limited}
      <div class="tr-to">
        {#if field}
          <RuleValueInput
            {field}
            kind={field.type}
            bind:value={() => draft.trigger.to ?? null, setTo}
            people={catalogue?.people ?? []}
            id="trigger-to"
            label="Changes to"
            invalid={Boolean(error)}
            describedby={error ? 'trigger-error' : undefined}
          />
        {:else if draft.trigger.to !== undefined}
          <span class="v2-muted">{String(draft.trigger.to)}</span>
        {/if}
        {#if hint}<p class="v2-hint">{hint}</p>{/if}
      </div>
    {/if}
  {/if}
{/if}

{#if draft.trigger.event === 'date'}
  <div class="tr-line">
    <select
      class="v2-input tr-ctl"
      aria-label="How many days before or after"
      bind:value={draft.trigger.days}
      aria-invalid={error ? 'true' : undefined}
      aria-describedby={error ? 'trigger-error' : undefined}
    >
      {#each dayOptions(draft.trigger.days ?? 0) as o (o.value)}
        <option value={o.value}>{o.label}</option>
      {/each}
    </select>
    <select
      class="v2-input tr-ctl"
      aria-label="Which date"
      bind:value={draft.trigger.field}
      aria-invalid={error ? 'true' : undefined}
      aria-describedby={error ? 'trigger-error' : undefined}
    >
      {#each dates as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
    </select>
  </div>
  <p class="v2-hint">
    Runs from 8:00 in your organization's time zone, once for each record whose date is that day.
  </p>
{/if}

{#if draft.trigger.event === 'schedule'}
  <div class="tr-line">
    <select
      class="v2-input tr-ctl"
      aria-label="How often"
      bind:value={draft.trigger.weekday}
      aria-invalid={error ? 'true' : undefined}
      aria-describedby={error ? 'trigger-error' : undefined}
    >
      {#each REPEATS as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
    </select>
  </div>
  <p class="v2-hint">
    Runs from 8:00 in your organization's time zone, once for each record that matches "Only if".
    Add at least one condition.
  </p>
{/if}

{#if draft.trigger.event === 'button'}
  <div class="tr-grid">
    <div class="v2-field">
      <label for="trigger-label">Button label</label>
      <input
        id="trigger-label"
        class="v2-input"
        maxlength="40"
        autocomplete="off"
        placeholder="Send for approval"
        bind:value={draft.trigger.label}
        aria-invalid={error ? 'true' : undefined}
        aria-describedby={error ? 'trigger-error' : undefined}
      />
    </div>
    <div class="v2-field">
      <label for="trigger-who">Who sees it</label>
      <select id="trigger-who" class="v2-input" bind:value={draft.trigger.who}>
        <option value="everyone">Everyone who can edit the record</option>
        <option value="admins">Admins only</option>
      </select>
    </div>
  </div>
  <label class="tr-check">
    <input type="checkbox" bind:checked={draft.trigger.confirm} />
    ask to confirm before it runs
  </label>
  <br />
  <label class="tr-check">
    <input type="checkbox" checked={asking} onchange={(e) => ask(e.currentTarget.checked)} />
    ask a question first
  </label>
  {#if asking}
    <div class="v2-field tr-to">
      <label for="trigger-ask">Question</label>
      <input
        id="trigger-ask"
        class="v2-input"
        maxlength="120"
        autocomplete="off"
        placeholder="Reason"
        bind:value={draft.trigger.ask}
      />
      <p class="v2-hint">
        An answer is required. Write {'{answer}'} in a message, a task title or a text field to use it.
      </p>
    </div>
  {/if}
  <p class="v2-hint">
    The button shows on the record while "Only if" holds. It acts as the person who clicks, so it
    cannot change what they cannot.
  </p>
{/if}

{#if error}
  <p class="v2-error" id="trigger-error">{error}</p>
{/if}

<style>
  .tr-line {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-top: 8px;
    font-size: var(--v2-text-md);
  }
  .tr-ctl {
    width: auto;
    max-width: 100%;
  }
  .tr-check {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    min-height: var(--v2-tap);
    margin-top: 4px;
    font-size: var(--v2-text-md);
  }
  .tr-check input {
    width: 18px;
    height: 18px;
  }
  .tr-to {
    max-width: 380px;
  }
  .tr-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 0 14px;
    margin-top: 12px;
  }
  @media (max-width: 768px) {
    .tr-ctl {
      flex: 1 1 auto;
      min-width: 0;
      min-height: 44px;
    }
    .tr-to {
      max-width: none;
    }
    .tr-to :global(.v2-input),
    .tr-grid .v2-input {
      min-height: 44px;
    }
  }
</style>
