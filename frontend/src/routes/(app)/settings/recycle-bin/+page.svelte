<script lang="ts">
  /**
   * What was deleted in the last 30 days. An admin sees everything and may
   * delete it for good; a member sees and restores what they deleted.
   */
  import { resolve } from '$app/paths';
  import { enhance } from '#lib/enhance.js';
  import { isOrgAdmin } from '#lib/admin.js';
  import { asInternalPath } from '#lib/utils/paths.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import SettingsCrumb from '#lib/v2/components/SettingsCrumb.svelte';
  import ConfirmAction from '#lib/v2/components/ConfirmAction.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import NextAction from '#lib/v2/components/NextAction.svelte';
  import { count, longDate, plural, relativeTime } from '#lib/v2/format.js';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();
  let busy = $state(false);
  let admin = $derived(isOrgAdmin(data));
</script>

<PageHeader title="Recycle bin">
  {#snippet crumb()}<SettingsCrumb />{/snippet}
  {#snippet sub()}
    {#if data.bin}
      {admin ? 'Deleted records' : 'Records you deleted'} stay here for {data.bin.days}
      {plural(data.bin.days, 'day', 'days')}
    {/if}
  {/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad" style="padding-top:16px;padding-bottom:32px">
    {#if form && 'error' in form && form.error}
      <div class="rb-note" role="alert">
        <NextAction label="Not done" text={form.error} tone="rust" />
      </div>
    {:else if form && 'restored' in form && form.restored}
      <p class="rb-note" role="status">
        Restored.
        {#if form.restored.path}
          <a href={resolve(asInternalPath(form.restored.path))}>Open it</a>
        {/if}
        {#if form.restored.linksLost}
          Something it was linked to no longer exists, so check its details.
        {/if}
      </p>
    {:else if form && 'removed' in form}
      <p class="rb-note" role="status">Deleted for good.</p>
    {/if}

    {#if !data.bin}
      <EmptyState title="Not available here" body="This server has no recycle bin yet." />
    {:else if !data.bin.results.length}
      <EmptyState
        title="Nothing here"
        body="Leads, contacts, accounts, deals, tickets and tasks come here when they are deleted."
      />
    {:else}
      <div class="v2-table-wrap">
        <table class="v2-table rb-table">
          <thead>
            <tr>
              <th>Record</th>
              <th>Deleted</th>
              <th>Kept until</th>
              <th><span class="v2-sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {#each data.bin.results as r (r.id)}
              <tr>
                <td data-m="title">
                  <div class="v2-table-primary">{r.name || 'No name'}</div>
                  <div class="v2-table-secondary">
                    {r.label}{#if r.also.length}, with {r.also
                        .map((a) => `${count(a.count)} ${a.label}`)
                        .join(' and ')}{/if}
                  </div>
                </td>
                <td data-m="meta">
                  {relativeTime(r.deleted_at)}{r.deleted_by ? ` by ${r.deleted_by}` : ''}
                </td>
                <td data-m="meta" class="v2-muted">
                  <span class="rb-until">Kept until</span>
                  {longDate(r.expires_at)}
                </td>
                <td data-m="bar">
                  <div class="rb-actions">
                    <form
                      method="POST"
                      action="?/restore"
                      use:enhance={() => {
                        busy = true;
                        return async ({ update }) => {
                          await update();
                          busy = false;
                        };
                      }}
                    >
                      <input type="hidden" name="id" value={r.id} />
                      <button
                        class="v2-btn v2-btn-sm"
                        disabled={busy}
                        aria-label="Restore {r.name}"
                      >
                        Restore
                      </button>
                    </form>
                    {#if admin}
                      <ConfirmAction
                        action="?/remove"
                        label="Delete now"
                        confirmLabel="Delete for good"
                        explain="Its notes and files go too."
                        hidden={{ id: r.id }}
                      />
                    {/if}
                  </div>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
      <div class="rb-pages">
        {#if data.offset > 0}
          <a
            class="v2-btn v2-btn-sm"
            href={resolve(
              `settings/recycle-bin?offset=${Math.max(0, data.offset - data.pageSize)}`
            )}
          >
            Newer
          </a>
        {/if}
        {#if data.offset + data.pageSize < data.bin.count}
          <a
            class="v2-btn v2-btn-sm"
            href={resolve(`settings/recycle-bin?offset=${data.offset + data.pageSize}`)}
          >
            Older
          </a>
        {/if}
      </div>
    {/if}
  </div>
</div>

<style>
  .rb-note {
    margin: 0 0 14px;
  }
  .rb-table :global(td) {
    white-space: normal;
  }
  .rb-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: 8px;
  }
  .rb-until {
    display: none;
  }
  .rb-pages {
    display: flex;
    gap: 8px;
    margin-top: 12px;
  }
  @media (max-width: 768px) {
    .rb-until {
      display: inline;
    }
    .rb-actions {
      justify-content: flex-start;
    }
    .rb-actions :global(.v2-btn),
    .rb-pages .v2-btn {
      min-height: 44px;
    }
  }
</style>
