<script lang="ts">
  /**
   * Emails people send often. A template is filled in for a lead or a contact
   * by the API and opened in the reader's own mail app (`EmailMenu`).
   */
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import SettingsCrumb from '#lib/v2/components/SettingsCrumb.svelte';
  import SettingsFormPanel from '#lib/v2/components/SettingsFormPanel.svelte';
  import ConfirmAction from '#lib/v2/components/ConfirmAction.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import { EXAMPLES } from '#lib/v2/email-templates.js';
  import { Plus } from '@lucide/svelte';
  import type { PageData, PageProps } from './$types';

  type Template = PageData['results'][number];
  type Draft = { id: string; name: string; subject: string; body: string; shared: boolean };

  let { data, form }: PageProps = $props();

  let draft = $state<Draft | null>(null);
  let bodyEl: HTMLTextAreaElement | undefined = $state();

  function write(from: { name: string; subject: string; body: string } | null = null) {
    draft = {
      id: '',
      name: from?.name ?? '',
      subject: from?.subject ?? '',
      body: from?.body ?? '',
      shared: data.can_share
    };
  }

  function edit(t: Template) {
    draft = {
      id: t.id,
      name: t.name,
      subject: t.subject ?? '',
      body: t.body,
      shared: t.shared ?? false
    };
  }

  /** Puts a field where the cursor is in the message. */
  function insert(token: string) {
    if (!draft || !bodyEl) return;
    const { selectionStart: from, selectionEnd: to } = bodyEl;
    draft.body = draft.body.slice(0, from) + token + draft.body.slice(to);
    const cursor = from + token.length;
    requestAnimationFrame(() => {
      bodyEl?.focus();
      bodyEl?.setSelectionRange(cursor, cursor);
    });
  }
</script>

<PageHeader title="Email templates">
  {#snippet crumb()}<SettingsCrumb />{/snippet}
  {#snippet sub()}
    Filled in for the person, and opened in your own email app.
  {/snippet}
  {#snippet actions()}
    {#if !draft}
      <button class="v2-btn v2-btn-primary" onclick={() => write()}><Plus />New template</button>
    {/if}
  {/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad" style="padding-top:16px;padding-bottom:32px">
    {#if draft}
      {#key draft.id}
        <SettingsFormPanel
          title={draft.id ? 'Edit template' : 'New template'}
          action="?/save"
          error={form?.saveError}
          submitLabel="Save template"
          oncancel={() => (draft = null)}
          ondone={() => (draft = null)}
        >
          {#snippet fields()}
            {#if draft}
              <input type="hidden" name="id" value={draft.id} />
              <div class="v2-field">
                <label for="t-name">Name</label>
                <input
                  id="t-name"
                  class="v2-input"
                  name="name"
                  maxlength="100"
                  required
                  bind:value={draft.name}
                />
              </div>
              <div class="v2-field">
                <label for="t-shared">Who sees it</label>
                <select
                  id="t-shared"
                  class="v2-input"
                  name="shared"
                  value={String(draft.shared)}
                  onchange={(e) => draft && (draft.shared = e.currentTarget.value === 'true')}
                >
                  <option value="false">Just me</option>
                  {#if data.can_share}<option value="true">Everyone</option>{/if}
                </select>
                {#if !data.can_share}
                  <p class="v2-hint">Only an admin can share a template with everyone.</p>
                {/if}
              </div>
              <div class="v2-field v2-sfp-wide">
                <label for="t-subject">Subject</label>
                <input
                  id="t-subject"
                  class="v2-input"
                  name="subject"
                  maxlength="200"
                  bind:value={draft.subject}
                />
              </div>
              <div class="v2-field v2-sfp-wide">
                <label for="t-body">Message</label>
                <textarea
                  id="t-body"
                  class="v2-input"
                  name="body"
                  rows="9"
                  maxlength="2000"
                  required
                  bind:this={bodyEl}
                  bind:value={draft.body}></textarea>
                <div class="insert" role="group" aria-label="Add to the message">
                  {#each data.fields as f (f.token)}
                    <button class="v2-btn v2-btn-sm" type="button" onclick={() => insert(f.token)}>
                      {f.resolves}
                    </button>
                  {/each}
                </div>
                <p class="v2-hint">
                  Press one to add it to the message. The words between percent signs also work in
                  the subject.
                </p>
              </div>
            {/if}
          {/snippet}
        </SettingsFormPanel>
      {/key}
    {/if}

    {#if form?.deleteError}
      <p class="v2-error" role="alert" style="margin-bottom:12px">{form.deleteError}</p>
    {/if}

    {#each data.results as t (t.id)}
      <article class="v2-card template">
        <div class="top">
          <b>{t.name}</b>
          <Pill tone="slate">{t.shared ? 'Everyone' : 'Just me'}</Pill>
        </div>
        {#if t.subject}<p class="subject">{t.subject}</p>{/if}
        <p class="body">{t.body}</p>
        {#if t.can_edit}
          <div class="acts">
            <button class="v2-btn v2-btn-sm" type="button" onclick={() => edit(t)}>
              Edit<span class="v2-sr-only">&nbsp;{t.name}</span>
            </button>
            <ConfirmAction
              action="?/delete"
              label="Delete"
              confirmLabel="Delete"
              explain="Deletes it for good{t.shared ? ', for everyone' : ''}."
              hidden={{ id: t.id }}
            />
          </div>
        {/if}
      </article>
    {:else}
      {#if !draft}
        <EmptyState
          title="No templates yet"
          body="Write an email once, then open it from any lead or contact with their name filled in. Start from one of these:"
        >
          {#snippet actions()}
            <div class="examples">
              {#each EXAMPLES as example (example.name)}
                <button class="v2-btn" type="button" onclick={() => write(example)}>
                  {example.name}
                </button>
              {/each}
            </div>
          {/snippet}
        </EmptyState>
      {/if}
    {/each}
  </div>
</div>

<style>
  .template {
    padding: 14px 16px;
    margin-bottom: 10px;
  }
  .top {
    display: flex;
    gap: 10px;
    align-items: center;
    flex-wrap: wrap;
    overflow-wrap: anywhere;
  }
  .subject {
    margin: 8px 0 0;
    font-weight: 500;
    overflow-wrap: anywhere;
  }
  .body {
    margin: 6px 0 0;
    white-space: pre-line;
    overflow-wrap: anywhere;
    color: var(--v2-slate);
    font-size: var(--v2-text-sm);
    line-height: 1.55;
  }
  .acts {
    display: flex;
    gap: 6px;
    align-items: center;
    justify-content: flex-end;
    margin-top: 10px;
  }
  .insert,
  .examples {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .insert {
    margin-top: 8px;
  }
  .examples {
    justify-content: center;
  }
</style>
