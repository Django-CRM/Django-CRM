<script lang="ts">
  /**
   * The payment reminder settings of one invoice: the new invoice form and the
   * invoice page show the same ones.
   */
  import {
    REMINDER_REPEAT,
    reminderError,
    reminderSummary,
    type Reminders
  } from '#lib/v2/reminders.js';

  let { value = $bindable() }: { value: Reminders } = $props();
  let problem = $derived(reminderError(value));
</script>

<label class="switch">
  <input type="checkbox" bind:checked={value.enabled} />
  <span>Email payment reminders to the customer</span>
</label>
{#if value.enabled}
  <div class="fields">
    <label>
      <span>Days before due</span>
      <input
        class="v2-input v2-num"
        type="number"
        min="0"
        max="365"
        step="1"
        bind:value={value.before}
        aria-invalid={Boolean(problem)}
      />
    </label>
    <label>
      <span>Days after due</span>
      <input
        class="v2-input v2-num"
        type="number"
        min="0"
        max="365"
        step="1"
        bind:value={value.after}
        aria-invalid={Boolean(problem)}
      />
    </label>
    <label class="wide">
      <span>How often</span>
      <select class="v2-input" bind:value={value.repeat}>
        {#each REMINDER_REPEAT as r (r.value)}
          <option value={r.value}>{r.label}</option>
        {/each}
      </select>
    </label>
  </div>
{/if}
{#if problem}
  <p class="note bad" role="alert">{problem}</p>
{:else}
  <p class="note">
    {reminderSummary(value)}
    {value.enabled ? 'Use 0 for no reminder on that side.' : ''}
  </p>
{/if}

<style>
  .switch {
    display: flex;
    gap: 9px;
    align-items: center;
    min-height: 32px;
    font-size: var(--v2-text-sm);
    font-weight: 600;
  }
  .switch input {
    flex: none;
    width: 17px;
    height: 17px;
    margin: 0;
    accent-color: var(--v2-accent);
  }
  .fields {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px 12px;
    margin-top: 8px;
  }
  .fields label {
    min-width: 0;
  }
  .wide {
    grid-column: 1 / -1;
  }
  .fields span {
    display: block;
    margin-bottom: 4px;
    font-size: var(--v2-text-sm);
    font-weight: 600;
    color: var(--v2-slate);
  }
  .fields .v2-input {
    width: 100%;
  }
  .note {
    margin: 10px 0 0;
    font-size: var(--v2-text-xs);
    line-height: 1.5;
    color: var(--v2-slate);
  }
  .bad {
    color: var(--v2-clay);
  }
  @media (max-width: 768px) {
    .switch,
    .fields .v2-input {
      min-height: 44px;
    }
  }
</style>
