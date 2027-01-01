<script lang="ts">
  /** Write a reply or an internal note, with a file, a saved reply or both. */
  import { untrack } from 'svelte';
  import type { SubmitFunction } from '$app/forms';
  import { enhance } from '#lib/enhance.js';
  import MentionTextarea from '#lib/v2/components/MentionTextarea.svelte';
  import { insertAtCaret } from './composer.js';
  import { MessageSquareQuote, Paperclip, X } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let {
    data,
    form,
    replying = $bindable(false)
  }: Pick<PageProps, 'data' | 'form'> & { replying?: boolean } = $props();

  /*
   * The composer owns its own text rather than reading it back from `data`, so
   * a revalidation cannot wipe a half-written reply. It is cleared only on a
   * send that actually succeeded; `update({ reset: false })` below leaves it
   * alone otherwise, which is what makes a rejected send recoverable.
   */
  let body = $state(untrack(() => form?.macroText ?? ''));
  let internal = $state(false);
  let sending = $state(false);

  // The picked file's name, mirrored out of the input so the composer can show
  // and clear it. `fileInput` is the element itself. A file input's value can
  // only be cleared through the DOM, not by rebinding.
  let fileName = $state('');
  let fileInput: HTMLInputElement | undefined = $state();

  function pickFile(e: Event) {
    fileName = (e.currentTarget as HTMLInputElement).files?.[0]?.name ?? '';
  }
  function clearFile() {
    if (fileInput) fileInput.value = '';
    fileName = '';
  }

  // A ticket accepts a file on its own, the API saves the attachment in a block
  // separate from the comment, so the composer sends when there is either text
  // or a file.
  let canSend = $derived(Boolean(body.trim() || fileName));

  // Tells colleagues a reply to the customer is being written. A note is not one.
  $effect(() => {
    replying = Boolean(body.trim()) && !internal;
  });

  /** The reply box, so a saved reply lands at the caret. */
  let replyBox: HTMLTextAreaElement | undefined = $state();
  let macroBusy = $state(false);
  let macroError = $state('');

  /*
   * Macro actions. The macro chosen in the picker (`pickedId`) decides the
   * button: one with text is inserted, one without is applied at once. An
   * inserted macro that carries actions puts them on the composer as chips
   * (`composerMacro`, with `kept` the chips still on); the reply form sends
   * the kept ones and they apply right after the reply posts. The composer is
   * shown only to someone who may change the ticket (`canReply`, the API's
   * write rule), and the API checks it again on apply.
   */
  let pickedId = $state('');
  let picked = $derived(data.macros?.find((m) => m.id === pickedId) ?? null);

  function macroWithActions(id: string | null | undefined) {
    const m = data.macros?.find((x) => x.id === id);
    return m?.chips?.length ? m : null;
  }
  let composerMacro = $state(untrack(() => macroWithActions(form?.macroId)));
  let kept: string[] = $state(
    untrack(() => (macroWithActions(form?.macroId)?.chips ?? []).map((c: { key: string }) => c.key))
  );
  let keptChips = $derived((composerMacro?.chips ?? []).filter((c) => kept.includes(c.key)));

  function dropMacro() {
    composerMacro = null;
    kept = [];
  }

  /*
   * SvelteKit keeps this component when only `[id]` changes (a link to
   * another ticket), and the composer's state is its own rather than read
   * from `data`. Without this, a half-written reply, its macro chips and its
   * file would follow the person onto the next ticket and be sent there. The
   * id it last belonged to is kept so the first run (hydration, possibly with
   * a no-script `form.macroText` in the box) resets nothing.
   */
  let composerFor = untrack(() => data.ticket.id);
  $effect.pre(() => {
    const id = data.ticket.id;
    if (id === composerFor) return;
    composerFor = id;
    untrack(() => {
      body = '';
      internal = false;
      clearFile();
      dropMacro();
      pickedId = '';
      macroError = '';
    });
  });

  /*
   * A saved reply is expanded on the server (placeholders, the ticket's read
   * rule, the usage count) and only ever typed into the box: the person reads
   * it and sends it through the ordinary reply, or does not. Without script
   * the form posts and the page comes back with `form.macroText`, which seeds
   * the box; the picker then shows only Insert, and the server applies a
   * macro with no text instead. Apply (a macro with no text) reloads the
   * page, since it changed the ticket.
   */
  const insertMacro: SubmitFunction = ({ formData, action }) => {
    const id = String(formData.get('macro_id') ?? '');
    const applying = action.search.includes('applyMacro');
    macroBusy = true;
    macroError = '';
    return async ({ result, update }) => {
      macroBusy = false;
      if (result.type === 'failure') {
        macroError = result.data?.macroError ?? 'Could not use this saved reply.';
        return;
      }
      if (result.type !== 'success') return;
      // Insert on a macro with no text is applied by the server (the list
      // may have changed since this page loaded), so it reloads like Apply.
      if (applying || result.data?.macroApplied) {
        await update({ reset: false });
        return;
      }
      if (typeof result.data?.macroText === 'string') {
        const next = insertAtCaret(
          body,
          replyBox?.selectionStart ?? null,
          replyBox?.selectionEnd ?? null,
          result.data.macroText
        );
        body = next.text;
        composerMacro = macroWithActions(id);
        kept = (composerMacro?.chips ?? []).map((c) => c.key);
        requestAnimationFrame(() => {
          replyBox?.focus();
          replyBox?.setSelectionRange(next.caret, next.caret);
        });
      }
    };
  };

  const send: SubmitFunction = () => {
    sending = true;
    return async ({ result, update }) => {
      sending = false;
      // `sent` also rides on a failure that came after the reply went out (a
      // refused status change or macro action), so the box clears then too
      // rather than inviting the same reply a second time.
      if (result.type === 'success' || (result.type === 'failure' && result.data?.sent)) {
        body = '';
        clearFile();
        dropMacro();
      }
      await update({ reset: false });
    };
  };
</script>

{#if data.macros?.length}
  <!-- Its own form, outside the reply: picking a saved reply must not
                 post the reply, its attachment or its status. -->
  <form method="POST" action="?/renderMacro" use:enhance={insertMacro} class="macro-pick">
    <label for="macro-id" class="v2-sub macro-label">
      <MessageSquareQuote size={13} />Saved reply
    </label>
    <select
      id="macro-id"
      name="macro_id"
      class="v2-input macro-select"
      required
      bind:value={pickedId}
    >
      <option value="">Choose one…</option>
      {#each data.macros as m (m.id)}
        <option value={m.id}>{m.title}</option>
      {/each}
    </select>
    {#if picked && !picked.has_body}
      <!-- Nothing to insert, so nothing to wait for: its actions
                     are the whole macro, and they apply now. -->
      <button class="v2-btn" formaction="?/applyMacro" disabled={macroBusy}>Apply</button>
    {:else}
      <button class="v2-btn" disabled={macroBusy}>Insert</button>
    {/if}
  </form>
  {#if picked && !picked.has_body && picked.chips.length}
    <p class="v2-sub macro-note">
      Applies now: {picked.chips.map((c) => c.label).join(' · ')}
    </p>
  {/if}
  {#if macroError || form?.macroError}
    <p class="v2-error macro-error">{macroError || form?.macroError}</p>
  {/if}
  {#if form?.macroApplied}
    <p class="v2-sub macro-note">{form.macroApplied}</p>
  {/if}
{/if}
<form method="POST" action="?/reply" enctype="multipart/form-data" use:enhance={send}>
  <div class="v2-card" style="padding:13px 14px;margin-top:{data.macros?.length ? 10 : 18}px">
    {#if composerMacro}
      <input type="hidden" name="macro_id" value={composerMacro.id} />
    {/if}
    {#if keptChips.length}
      <!-- The macro's actions, applied right after this reply posts.
                     Each can be taken off; what is left is what applies. -->
      <div class="macro-chips">
        <span class="v2-sub macro-chips-label">Also on send</span>
        {#each keptChips as chip (chip.key)}
          <span class="v2-chip">
            {chip.label}
            <input type="hidden" name="macro_action" value={chip.key} />
            <button
              type="button"
              aria-label="Do not apply {chip.label}"
              title="Do not apply this"
              onclick={() => (kept = kept.filter((k) => k !== chip.key))}
            >
              <X size={12} />
            </button>
          </span>
        {/each}
      </div>
    {/if}
    <MentionTextarea
      bind:ref={replyBox}
      bind:value={body}
      people={data.mentionPeople}
      name="body"
      rows={3}
      aria-label={internal ? 'Internal note' : 'Reply'}
      placeholder={internal ? 'Note for the team…' : 'Write a reply…'}
      style="width:100%;border:none;background:transparent;resize:vertical;font:inherit;font-size:var(--v2-text-md);line-height:1.55;color:var(--v2-ink);outline:none"
    />
    <div
      style="display:flex;gap:9px;align-items:center;border-top:1px solid var(--v2-line);padding-top:12px;flex-wrap:wrap"
    >
      <label
        class="v2-sub"
        style="display:flex;align-items:center;gap:5px;min-height:28px;font-size:var(--v2-text-sm);cursor:pointer"
      >
        <input type="checkbox" name="internal" bind:checked={internal} />
        Internal note
      </label>
      <!-- The whole chip is the click target: a label wrapping a hidden
                     input. A file may ride with the reply or go on its own. -->
      <label class="attach" class:has-file={fileName}>
        <Paperclip size={13} />
        <span class="attach-label">{fileName || 'Attach'}</span>
        <input bind:this={fileInput} type="file" name="attachment" onchange={pickFile} hidden />
      </label>
      {#if fileName}
        <button type="button" class="clear-file" onclick={clearFile} title="Remove file">
          <X size={12} />
        </button>
      {/if}
      {#if kept.includes('status')}
        <!-- The macro's status chip sets it; two status controls
                       on one send would contradict each other. -->
        <span class="v2-sub" style="margin-left:auto;font-size:var(--v2-text-xs)">
          Status set by the macro
        </span>
      {:else}
        <span class="v2-sub" style="margin-left:auto;font-size:var(--v2-text-xs)">
          Status on send
        </span>
        <!-- Answering and moving the ticket is one decision, so it is
                       one submit. Empty means "leave the status alone". -->
        <select
          name="status"
          class="v2-input"
          style="width:auto;font-size:var(--v2-text-sm)"
          aria-label="Status on send"
        >
          <option value="">Unchanged</option>
          <option value="Assigned">Assigned</option>
          <option value="Pending">Pending</option>
        </select>
      {/if}
      <button class="v2-btn v2-btn-primary" disabled={sending || !canSend}>
        {sending
          ? 'Sending…'
          : body.trim()
            ? internal
              ? 'Add note'
              : 'Send reply'
            : fileName
              ? 'Attach file'
              : internal
                ? 'Add note'
                : 'Send reply'}
      </button>
    </div>
  </div>
  {#if form?.macroNote}
    <p class="v2-sub macro-note">{form.macroNote}</p>
  {/if}
  {#if internal}
    <p class="v2-sub" style="margin:8px 2px 0;font-size:var(--v2-text-xs)">
      A note stays inside the team and does not stop the first-reply clock.
    </p>
  {:else}
    <p class="v2-sub" style="margin:8px 2px 0;font-size:var(--v2-text-xs)">
      A reply is emailed to the contacts on this ticket and shown in their portal.
    </p>
  {/if}
</form>

<style>
  /* The composer's attach control, sized to sit in the action row beside the
     Internal-note toggle. */
  .attach {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    min-height: 28px;
    padding: 5px 9px;
    font-size: var(--v2-text-sm);
    color: var(--v2-slate);
    border: 1px solid var(--v2-line);
    border-radius: 6px;
    cursor: pointer;
  }
  .attach:hover,
  .attach.has-file {
    color: var(--v2-ink);
    border-color: var(--v2-slate);
  }
  .attach .attach-label {
    max-width: 140px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .clear-file {
    display: grid;
    place-items: center;
    padding: 4px;
    border: none;
    background: transparent;
    color: var(--v2-slate);
    cursor: pointer;
    border-radius: 6px;
  }
  .clear-file:hover {
    color: var(--v2-rust);
    background: var(--v2-hover);
  }
  .macro-pick {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    margin-top: 18px;
  }
  .macro-label {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: var(--v2-text-sm);
  }
  .macro-select {
    flex: 1 1 12rem;
    min-width: 0;
    width: auto;
  }
  .macro-error {
    margin: 8px 2px 0;
    font-size: var(--v2-text-sm);
  }
  .macro-note {
    margin: 8px 2px 0;
    font-size: var(--v2-text-xs);
  }
  .macro-chips {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    margin-bottom: 10px;
  }
  .macro-chips-label {
    font-size: var(--v2-text-xs);
  }
  /* A long assignee list must wrap inside the chip, not push the composer
     wider than a phone. */
  .macro-chips .v2-chip {
    max-width: 100%;
    overflow-wrap: anywhere;
  }
  @media (max-width: 768px) {
    .macro-pick .v2-btn,
    .macro-select {
      min-height: 44px;
    }
  }
</style>
