<script lang="ts">
  import { tick } from 'svelte';
  import { Plus } from '@lucide/svelte';

  /**
   * Adds the account or contact a form asks for without leaving the form.
   * Its inputs carry no `name` and it is no `<form>`, because it sits inside one.
   */
  let {
    kind,
    account = '',
    onadded
  }: {
    kind: 'account' | 'contact';
    /** The account a new contact belongs to. */
    account?: string;
    onadded: (row: { id: string; name: string }) => void;
  } = $props();

  const uid = $props.id();
  let open = $state(false);
  let busy = $state(false);
  let error = $state('');
  let name = $state('');
  let first = $state('');
  let last = $state('');
  let email = $state('');
  let firstInput = $state<HTMLInputElement>();
  let opener = $state<HTMLButtonElement>();

  async function show() {
    open = true;
    await tick();
    firstInput?.focus();
  }

  async function close() {
    open = false;
    error = name = first = last = email = '';
    await tick();
    opener?.focus();
  }

  async function add() {
    if (busy) return;
    busy = true;
    error = '';
    try {
      const response = await fetch(`/api/quick-add/${kind}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(
          kind === 'account' ? { name } : { first_name: first, last_name: last, email, account }
        )
      });
      const answer = (await response.json()) as { id?: string; name?: string; error?: string };
      if (response.ok && answer.id) {
        onadded({ id: answer.id, name: answer.name ?? '' });
        await close();
      } else {
        error = answer.error ?? `Could not add this ${kind}.`;
      }
    } catch {
      error = 'No answer from the server. Check your connection and try again.';
    } finally {
      busy = false;
    }
  }

  function keys(event: KeyboardEvent) {
    if (event.key === 'Enter') {
      // Enter would otherwise send the form around this.
      event.preventDefault();
      void add();
    } else if (event.key === 'Escape') {
      event.stopPropagation();
      void close();
    }
  }
</script>

{#if open}
  <div class="box" role="group" aria-label="New {kind}">
    {#if kind === 'account'}
      <label for="{uid}-name">Account name</label>
      <input
        id="{uid}-name"
        class="v2-input"
        maxlength="255"
        autocomplete="off"
        bind:this={firstInput}
        bind:value={name}
        onkeydown={keys}
      />
      <p class="v2-hint">The company or person you sell to.</p>
    {:else}
      <label for="{uid}-first">First name</label>
      <input
        id="{uid}-first"
        class="v2-input"
        maxlength="255"
        autocomplete="off"
        bind:this={firstInput}
        bind:value={first}
        onkeydown={keys}
      />
      <label for="{uid}-last">Last name</label>
      <input
        id="{uid}-last"
        class="v2-input"
        maxlength="255"
        autocomplete="off"
        bind:value={last}
        onkeydown={keys}
      />
      <label for="{uid}-email">Email (optional)</label>
      <input
        id="{uid}-email"
        type="email"
        class="v2-input"
        autocomplete="off"
        bind:value={email}
        onkeydown={keys}
      />
      <p class="v2-hint">Where the document is sent. You can add it later.</p>
    {/if}
    {#if error}<p class="v2-error" role="alert">{error}</p>{/if}
    <div class="row">
      <button type="button" class="v2-btn v2-btn-primary" disabled={busy} onclick={add}>
        {busy ? 'Adding…' : `Add ${kind}`}
      </button>
      <button type="button" class="v2-btn" disabled={busy} onclick={close}>Cancel</button>
    </div>
  </div>
{:else}
  <button type="button" class="opener" bind:this={opener} onclick={show}>
    <Plus size={14} />New {kind}
  </button>
{/if}

<style>
  .opener {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    min-height: 32px;
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    font-size: var(--v2-text-sm);
    font-weight: 600;
    cursor: pointer;
  }
  .opener:hover {
    text-decoration: underline;
  }
  .box {
    display: flex;
    flex-direction: column;
    gap: 6px;
    margin-top: 8px;
    padding: 12px;
    border: 1px solid var(--v2-line);
    border-radius: var(--v2-radius);
  }
  .box label {
    font-size: var(--v2-text-sm);
    font-weight: 600;
  }
  .row {
    display: flex;
    gap: 8px;
    margin-top: 4px;
  }
  @media (max-width: 768px) {
    .opener,
    .row .v2-btn {
      min-height: 44px;
    }
  }
</style>
