<script lang="ts">
  /**
   * What was changed on this record, by whom and when. Closed until someone
   * opens it, so a page never waits for it. Asked for again when the page's
   * load hands over a new `record`, since that can be a change.
   */
  import { resolve } from '$app/paths';
  import type { components } from '#lib/api-schema.js';
  import { changedBy, historyTime, historyValue } from '#lib/v2/history.js';

  type History = components['schemas']['RecordHistoryResponse'];

  let { object, record }: { object: string; record: { id: string } } = $props();

  let open = $state(false);
  let field = $state('');
  let entries = $state.raw<History['results']>([]);
  let fields = $state.raw<History['fields']>([]);
  let next = $state<number | null>(null);
  let status = $state<'loading' | 'ready' | 'failed'>('loading');
  let asked = 0;

  $effect(() => {
    void record;
    if (open) void load(object, record.id, field, 0);
  });

  async function load(key: string, id: string, only: string, offset: number) {
    const mine = ++asked;
    if (!offset) status = 'loading';
    let page: History | null = null;
    try {
      const query = new URLSearchParams({ field: only, offset: String(offset) });
      const path = resolve(`api/record-history/${encodeURIComponent(key)}/${id}`);
      const response = await fetch(`${path}?${query}`);
      if (response.ok) page = await response.json();
    } catch {
      // Reads as failed below.
    }
    // A newer question was asked meanwhile.
    if (mine !== asked) return;
    if (!page) {
      status = 'failed';
      return;
    }
    entries = offset ? [...entries, ...page.results] : page.results;
    fields = page.fields;
    next = page.next;
    status = 'ready';
  }
</script>

<!-- Not `bind:open`, which would shut it on someone who opened it before the
     page's scripts were ready. -->
<details
  class="rh"
  ontoggle={(e) => (open = e.currentTarget.open)}
  {@attach (node) => {
    open = node.open;
  }}
>
  <summary class="v2-label">Change history</summary>
  {#if fields.length > 1}
    <select class="v2-input" aria-label="Show changes of" bind:value={field}>
      <option value="">All fields</option>
      {#each fields as f (f.field)}<option value={f.field}>{f.label}</option>{/each}
    </select>
  {/if}
  {#if status === 'failed'}
    <p class="v2-error" role="alert">Could not load the change history. Try again later.</p>
  {:else if status === 'loading' && !entries.length}
    <p class="v2-sub">Loading…</p>
  {:else if !entries.length}
    <p class="v2-sub">No changes recorded yet.</p>
  {:else}
    <ol class="v2-card">
      {#each entries as entry (entry.id)}
        <li>
          {#each entry.changes as change (change.field)}
            <div class="rh-change">
              <span class="rh-label">{change.label}</span>
              <span class="rh-old">{historyValue(change.type, change.old)}</span>
              <span aria-label="changed to">→</span>
              <span>{historyValue(change.type, change.new)}</span>
            </div>
          {/each}
          <div class="v2-sub rh-meta">{changedBy(entry)} · {historyTime(entry.created_at)}</div>
        </li>
      {/each}
    </ol>
    {#if next !== null}
      <button
        class="v2-btn v2-btn-sm"
        type="button"
        onclick={() => load(object, record.id, field, next ?? 0)}
      >
        Show more
      </button>
    {/if}
  {/if}
</details>

<style>
  .rh {
    margin-top: 22px;
  }
  .rh summary {
    padding: 6px 0;
    cursor: pointer;
  }
  .rh select {
    max-width: 260px;
    margin: 4px 0 10px;
  }
  .rh ol {
    margin: 4px 0 10px;
    padding: 0;
    list-style: none;
  }
  .rh li {
    padding: 11px 15px;
  }
  .rh li + li {
    border-top: 1px solid var(--v2-line-soft);
  }
  .rh-change {
    font-size: var(--v2-text-md);
    line-height: 1.55;
    overflow-wrap: anywhere;
    white-space: pre-line;
  }
  .rh-label {
    margin-right: 6px;
    font-weight: 600;
  }
  .rh-old {
    color: var(--v2-slate);
  }
  .rh-meta {
    margin-top: 3px;
    font-size: var(--v2-text-xs);
  }
  .rh p {
    margin: 6px 0;
    font-size: var(--v2-text-sm);
  }
  @media (max-width: 768px) {
    .rh summary {
      display: list-item;
      padding: 15px 0;
    }
    .rh select,
    .rh button {
      min-height: 44px;
    }
  }
</style>
