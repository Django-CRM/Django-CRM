<script lang="ts">
  /** The ticket's parent and tree, and the picker that links it under one. */
  import { resolve } from '$app/paths';
  import { enhance } from '#lib/enhance.js';
  import Pill from '#lib/v2/components/Pill.svelte';
  import { CASE_STATUS_TONE } from '#lib/v2/enums.js';
  import { GitBranch, Unlink } from '@lucide/svelte';
  import type { PageData, PageProps } from './$types';
  import './panels.css';

  let { data }: Pick<PageProps, 'data'> = $props();

  let { ticket, canReply } = $derived(data);
  let linkTarget = $state<PageData['link']['candidates'][number] | null>(null);
  let confirmDetach = $state(false);
</script>

<!--
          Parent and child tickets, as the phone shows them: the parent this
          ticket sits under, then the whole tree it is part of (from the top,
          which is what `/tree/` returns), this ticket in bold. A ticket the
          viewer may not open keeps its place and its status but no name and no
          link. Everything stacks, so it holds at 390px.
        -->

<section class="v2-card tree-panel">
  <div class="tree-head">
    <div class="v2-label" style="display:flex;align-items:center;gap:6px">
      <GitBranch size={12} />Linked tickets
      {#if ticket.is_problem}<Pill tone="rust">Problem</Pill>{/if}
    </div>
    {#if canReply && !data.link.open}
      <a class="v2-btn v2-btn-sm" href={resolve(`tickets/${ticket.id}?link=1`)}>
        {ticket.parent ? 'Change parent' : 'Link parent…'}
      </a>
    {/if}
  </div>

  {#if ticket.parent}
    <div class="tree-parent">
      <div style="min-width:0;flex:1">
        <div class="v2-sub" style="font-size:var(--v2-text-xs)">Parent</div>
        {#if ticket.parent.restricted}
          <span class="tree-name tree-restricted">{ticket.parent.name}</span>
        {:else}
          <a class="tree-name" href={resolve(`tickets/${ticket.parent.id}`)}>
            {ticket.parent.name}
          </a>
        {/if}
      </div>
      {#if ticket.parent.status}
        <Pill tone={CASE_STATUS_TONE[ticket.parent.status]}>{ticket.parent.status}</Pill>
      {/if}
      {#if canReply && !confirmDetach}
        <button class="v2-btn v2-btn-sm" type="button" onclick={() => (confirmDetach = true)}>
          <Unlink size={11} />Detach
        </button>
      {/if}
    </div>
    {#if confirmDetach}
      <form
        method="POST"
        action="?/detachParent"
        use:enhance={() =>
          async ({ update }) => {
            await update();
            confirmDetach = false;
          }}
        class="merge-confirm"
      >
        <p style="margin:0;font-size:var(--v2-text-sm);line-height:1.5">
          This ticket will no longer sit under {ticket.parent.restricted
            ? 'its parent'
            : `"${ticket.parent.name}"`}. Neither ticket is otherwise changed.
        </p>
        <div class="merge-actions">
          <button class="v2-btn v2-btn-primary" type="submit">Detach</button>
          <button class="v2-btn" type="button" onclick={() => (confirmDetach = false)}>
            Cancel
          </button>
        </div>
      </form>
    {/if}
  {/if}

  {#if data.tree && data.tree.rows.length > 1}
    <ul class="tree-list" aria-label="Ticket tree">
      {#each data.tree.rows as row (row.id)}
        <li class="tree-row" class:tree-focus={row.focus} style="--depth:{row.depth}">
          {#if row.restricted || row.focus}
            <span class="tree-name" class:tree-restricted={row.restricted}>
              {row.name}
            </span>
          {:else}
            <a class="tree-name" href={resolve(`tickets/${row.id}`)}>{row.name}</a>
          {/if}
          {#if row.status}
            <Pill tone={CASE_STATUS_TONE[row.status]}>{row.status}</Pill>
          {/if}
        </li>
        {#if row.truncated}
          <li class="v2-sub tree-row" style="--depth:{row.depth + 1};font-size:var(--v2-text-xs)">
            More tickets further down are not shown.
          </li>
        {/if}
      {/each}
    </ul>
  {:else if ticket.child_count > 0}
    <p class="v2-sub" style="font-size:var(--v2-text-sm);margin:10px 0 0">
      {ticket.child_count} linked {ticket.child_count === 1 ? 'ticket' : 'tickets'} under this one. The
      tree could not be loaded.
    </p>
  {:else if !ticket.parent}
    <p class="v2-sub" style="font-size:var(--v2-text-sm);margin:10px 0 0">
      Not linked to another ticket yet.
    </p>
  {/if}

  {#if data.link.open}
    <div class="tree-picker">
      <div style="font-weight:600;font-size:var(--v2-text-md)">
        Link {ticket.name} under a parent
      </div>
      <form method="GET" class="merge-search">
        <input type="hidden" name="link" value="1" />
        <input
          class="v2-input"
          type="search"
          name="lq"
          value={data.link.q}
          maxlength="200"
          placeholder="Search by subject"
          aria-label="Search tickets to link under"
        />
        <button class="v2-btn">Search</button>
        <a class="v2-btn" href={resolve(`tickets/${ticket.id}`)}>Cancel</a>
      </form>

      {#if data.link.error}
        <p class="v2-error" style="margin:12px 0 0">{data.link.error}</p>
      {:else if data.link.candidates.length === 0}
        <p class="v2-sub" style="font-size:var(--v2-text-sm);margin:12px 0 0">
          {data.link.q
            ? 'No ticket you could link this under matches that search.'
            : 'There is no ticket you could link this under.'}
        </p>
      {:else}
        <ul class="merge-list">
          {#each data.link.candidates as candidate (candidate.id)}
            <li>
              <button
                type="button"
                class="merge-option"
                class:picked={linkTarget?.id === candidate.id}
                onclick={() => (linkTarget = candidate)}
              >
                <span class="merge-option-name">{candidate.name}</span>
                <span class="v2-sub" style="font-size:var(--v2-text-xs)">
                  {candidate.status} · {candidate.priority}
                </span>
              </button>
            </li>
          {/each}
        </ul>
      {/if}

      {#if linkTarget}
        <form
          method="POST"
          action="?/linkParent"
          use:enhance={() =>
            async ({ update }) => {
              await update();
              linkTarget = null;
            }}
          class="merge-confirm"
        >
          <input type="hidden" name="parent_id" value={linkTarget.id} />
          <p style="margin:0;font-size:var(--v2-text-sm);line-height:1.5">
            "{ticket.name}" will sit under "{linkTarget.name}"{ticket.parent
              ? ', instead of its current parent'
              : ''}. A tree is at most three levels deep.
          </p>
          <div class="merge-actions">
            <button class="v2-btn v2-btn-primary" type="submit">Link</button>
            <button class="v2-btn" type="button" onclick={() => (linkTarget = null)}>
              Cancel
            </button>
          </div>
        </form>
      {/if}
    </div>
  {/if}
</section>

<style>
  .tree-head {
    display: flex;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
  }
  .tree-parent {
    display: flex;
    gap: 8px;
    align-items: center;
    flex-wrap: wrap;
    margin-top: 10px;
  }
  .tree-list {
    list-style: none;
    margin: 12px 0 0;
    padding: 10px 0 0;
    border-top: 1px solid var(--v2-line);
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .tree-row {
    display: flex;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
    padding-left: calc(var(--depth, 0) * 14px);
  }
  .tree-name {
    min-width: 0;
    font-size: var(--v2-text-sm);
    font-weight: 550;
    color: inherit;
    overflow-wrap: anywhere;
  }
  .tree-focus .tree-name {
    font-weight: 700;
  }
  .tree-restricted {
    font-style: italic;
    font-weight: 450;
    color: var(--v2-slate);
  }
  .tree-picker {
    margin-top: 14px;
    padding-top: 12px;
    border-top: 1px solid var(--v2-line);
  }
  @media (max-width: 768px) {
    .tree-row {
      min-height: 44px;
    }
  }
</style>
