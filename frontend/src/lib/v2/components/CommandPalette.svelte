<script lang="ts">
  import { resolve } from '$app/paths';
  import { goto } from '$app/navigation';
  import { asInternalPath } from '#lib/utils/paths.js';
  import {
    Search,
    Columns3,
    Building2,
    ChartColumn,
    Users,
    Target,
    LifeBuoy,
    Receipt,
    BookOpen,
    Boxes,
    Plus,
    Sun,
    CircleCheck,
    X,
    CornerDownLeft
  } from '@lucide/svelte';
  import { paletteActions, searchPlaceholder, noHitsText } from '#lib/v2/nav.js';
  import type { ModuleRow } from '#lib/v2/modules.js';
  import type { SearchHit } from '#lib/server/v2/search.js';

  /**
   * One search across every record type, opened with ⌘K.
   *
   * v1 had a search box per list, each scoped to that list, so finding a
   * ticket meant knowing it was a ticket first. This asks once.
   *
   * Empty query shows actions rather than an empty box. The fastest way to
   * start a new deal is ⌘K, "new", Enter, and that only works if the actions
   * are there before you type.
   */
  let {
    open = false,
    onclose,
    modules = null
  }: { open: boolean; onclose: () => void; modules?: ModuleRow[] | null } = $props();

  let actions = $derived(
    paletteActions(modules).map((a) => ({ ...a, icon: ACTION_ICONS[a.icon] }))
  );

  const ACTION_ICONS: Record<string, typeof Plus> = {
    Plus,
    Sun,
    CircleCheck,
    Receipt,
    ChartColumn
  };

  const ICON: Record<string, typeof Plus> = {
    Deals: Columns3,
    Accounts: Building2,
    Contacts: Users,
    Leads: Target,
    Tickets: LifeBuoy,
    Invoices: Receipt,
    'Knowledge base': BookOpen,
    Actions: Plus
  };

  let query = $state('');
  /** A palette row: a search hit or an action. */
  type PaletteRow = SearchHit & { icon?: typeof Plus };
  let hits = $state<PaletteRow[]>([]);
  let cursor = $state(0);
  let input: HTMLInputElement | undefined = $state();
  let width = $state(1024);

  let rows = $derived(query.trim() ? hits : actions);

  type Group = { kind: string; rows: PaletteRow[] };
  /** Grouped for display, but `rows` stays flat so ↑/↓ crosses group borders. */
  let groups = $derived(
    rows.reduce((acc: Group[], r) => {
      const g = acc.find((x) => x.kind === r.kind);
      if (g) g.rows.push(r);
      else acc.push({ kind: r.kind, rows: [r] });
      return acc;
    }, [] as Group[])
  );

  // Re-runs whenever the query changes. `seq` drops out-of-order responses,
  // which matters now that this is a network call rather than a filter. The
  // request goes to /api/search, a server route that scopes to the org and
  // keeps the httpOnly token off the client.
  let seq = 0;
  $effect(() => {
    const q = query;
    const mine = ++seq;
    if (!q.trim()) {
      hits = [];
      cursor = 0;
      return;
    }
    fetch(`/api/search?q=${encodeURIComponent(q)}`)
      .then((r) => r.json() as Promise<{ results?: SearchHit[] }>)
      .then((r) => {
        if (mine !== seq) return;
        hits = r.results || [];
        cursor = 0;
      })
      .catch(() => {
        if (mine !== seq) return;
        hits = [];
        cursor = 0;
      });
  });

  // Focus goes back to whatever opened the search when it closes.
  $effect(() => {
    if (!open) return;
    const opener = document.activeElement;
    input?.focus();
    return () => {
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  });

  function onkeydown(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      e.preventDefault();
      onclose();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      cursor = rows.length ? (cursor + 1) % rows.length : 0;
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      cursor = rows.length ? (cursor - 1 + rows.length) % rows.length : 0;
    } else if (e.key === 'Tab') {
      // The field is the dialog's only stop; Tab would leave for the page behind.
      e.preventDefault();
    } else if (e.key === 'Enter') {
      e.preventDefault();
      choose(rows[cursor]);
    }
  }

  function choose(row: { href: string } | undefined) {
    if (!row) return;
    onclose();
    query = '';
    goto(resolve(asInternalPath(row.href)));
  }
</script>

<svelte:window bind:innerWidth={width} />

{#if open}
  <!--
    A backdrop click closes; that is a convenience, not the only way out, so
    the keyboard handler on the dialog carries Escape. Nothing here is
    reachable by mouse alone that is not also reachable by key alone.
  -->
  <div
    class="v2-scrim"
    role="presentation"
    onclick={(e) => {
      if (e.target === e.currentTarget) onclose();
    }}
  >
    <div
      class="v2-palette"
      role="dialog"
      aria-modal="true"
      aria-label="Search"
      tabindex="-1"
      {onkeydown}
    >
      <div class="v2-palette-input">
        <Search size={17} style="color:var(--v2-slate);flex:none" />
        <input
          bind:this={input}
          bind:value={query}
          type="text"
          role="combobox"
          aria-expanded="true"
          aria-controls="palette-results"
          aria-activedescendant={rows.length ? `palette-${cursor}` : undefined}
          placeholder={width <= 768 ? 'Search records' : searchPlaceholder(modules)}
          aria-label="Search"
          aria-autocomplete="list"
          autocomplete="off"
          spellcheck="false"
        />
        <!-- For a finger; a keyboard has Escape, so Tab need not stop here. -->
        <button
          class="v2-btn v2-btn-quiet"
          type="button"
          tabindex="-1"
          aria-label="Close search"
          onclick={onclose}
        >
          <X />
        </button>
      </div>

      <div class="v2-palette-list" id="palette-results" role="listbox" aria-label="Results">
        {#each groups as group (group.kind)}
          <div class="v2-palette-group v2-label">{group.kind}</div>
          {#each group.rows as row (row.id)}
            {@const i = rows.indexOf(row)}
            {@const Icon =
              row.icon ?? ICON[row.kind] ?? (row.href.startsWith('/objects/') ? Boxes : Search)}
            <button
              class="v2-palette-row"
              type="button"
              role="option"
              id="palette-{i}"
              tabindex="-1"
              aria-selected={i === cursor}
              onmouseenter={() => (cursor = i)}
              onclick={() => choose(row)}
            >
              <Icon />
              <span class="v2-palette-title">
                {row.title}
              </span>
              {#if row.meta}<span class="v2-palette-meta">{row.meta}</span>{/if}
            </button>
          {/each}
        {:else}
          <p class="v2-sub" style="padding:22px 15px;text-align:center;margin:0">
            {noHitsText(query, modules)}
          </p>
        {/each}
      </div>

      <div class="v2-palette-foot">
        <span><kbd class="v2-kbd">↑</kbd> <kbd class="v2-kbd">↓</kbd> move</span>
        <span><CornerDownLeft size={11} style="vertical-align:-1px" /> open</span>
        <span><kbd class="v2-kbd">esc</kbd> close</span>
        {#if query.trim()}
          <span style="margin-left:auto" class="v2-num">{hits.length} found</span>
        {/if}
      </div>
    </div>
  </div>
{/if}
