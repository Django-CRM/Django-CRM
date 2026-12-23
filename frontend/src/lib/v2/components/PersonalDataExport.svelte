<script lang="ts">
  /** An admin's answers to a data request: download all that is held about this
   * person, or erase it. */
  import { resolve } from '$app/paths';
  import { enhance } from '#lib/enhance.js';
  import { keptText } from '#lib/v2/personal-erasure.js';
  import { Download } from '@lucide/svelte';

  let { object, id }: { object: 'contact' | 'lead'; id: string } = $props();

  let open = $state(false);
  let typed = $state('');
  let busy = $state(false);
  let failed = $state('');
  let done = $state('');
</script>

<div class="v2-label v2-rail-head">Data request</div>
{#if done}
  <div role="status">
    <p class="v2-hint"><strong>This person was erased.</strong> {done}</p>
    <a class="v2-btn" href={resolve(object === 'lead' ? 'leads' : 'contacts')}>
      Back to the list
    </a>
  </div>
{:else}
  <a class="v2-btn" href={resolve(`api/personal-data/${object}/${id}`)} download>
    <Download />Export personal data
  </a>
  <p class="v2-hint">
    A ZIP of everything held about this person. It can name other people, so check it before you
    send it.
  </p>
  {#if open}
    <form
      method="POST"
      action="?/erase"
      use:enhance={() => {
        busy = true;
        failed = '';
        return async ({ result }) => {
          busy = false;
          // No `update()`: it reloads a page whose record is gone.
          if (result.type === 'success' && result.data?.erased) {
            done = keptText(result.data.erased as Parameters<typeof keptText>[0]);
          } else if (result.type === 'failure') {
            failed = String(result.data?.eraseError ?? 'Could not erase this person.');
          } else {
            failed = 'Could not erase this person.';
          }
        };
      }}
    >
      <p class="v2-hint">
        This deletes every contact and lead with this email address, their messages, files, form
        submissions and history. Tickets stay without their text. Invoices, estimates and orders
        stay as they are. It cannot be undone.
      </p>
      <label class="v2-label" for="erase-confirm">Type ERASE to confirm</label>
      <input
        id="erase-confirm"
        class="v2-input"
        name="confirm"
        autocomplete="off"
        autocapitalize="characters"
        bind:value={typed}
      />
      {#if failed}<p class="v2-error" role="alert">{failed}</p>{/if}
      <div class="buttons">
        <button class="v2-btn" type="submit" disabled={busy || typed.trim() !== 'ERASE'}>
          {busy ? 'Erasing…' : 'Erase for good'}
        </button>
        <button class="v2-btn" type="button" disabled={busy} onclick={() => (open = false)}>
          Cancel
        </button>
      </div>
    </form>
  {:else}
    <button class="v2-btn" type="button" onclick={() => (open = true)}>
      Erase personal data
    </button>
  {/if}
{/if}

<style>
  .v2-hint {
    margin: 8px 0;
  }
  label {
    display: block;
    margin: 12px 0 6px;
  }
  .buttons {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 8px;
  }
  @media (max-width: 768px) {
    .v2-btn,
    .v2-input {
      min-height: 44px;
    }
  }
</style>
