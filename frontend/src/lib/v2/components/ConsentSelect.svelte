<script lang="ts">
  /** `original` is what the record held when the page loaded; leave it out on
   *  a new record. */
  import { CONSENT_LABELS } from '#lib/v2/marketing-consent.js';

  let { value = $bindable(''), original }: { value?: string; original?: string } = $props();
</script>

<div class="v2-field">
  <label for="f-marketing-consent">Marketing consent</label>
  {#if original !== undefined}
    <input type="hidden" name="marketing_consent_original" value={original} />
  {/if}
  <select id="f-marketing-consent" name="marketing_consent" class="v2-input" bind:value>
    {#each Object.entries(CONSENT_LABELS) as [key, label] (key)}
      <option value={key}>{label}</option>
    {/each}
  </select>
  <p class="v2-hint">Whether they agreed to marketing. A change saves today's date.</p>
</div>
