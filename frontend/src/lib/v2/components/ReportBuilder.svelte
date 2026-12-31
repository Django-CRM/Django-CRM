<script lang="ts">
  import { untrack } from 'svelte';
  import { navigating, page } from '$app/state';
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { enhance } from '#lib/enhance.js';
  import FilterBar from '#lib/v2/components/FilterBar.svelte';
  import ReportFigures from '#lib/v2/components/ReportFigures.svelte';
  import {
    DISPLAYS,
    LIST_PAGE,
    MEASURES,
    builderParams,
    describeReport,
    firstGroups,
    leavesOutConverted,
    reportDescriptor,
    type Definition,
    type FilterOptions,
    type ReportData,
    type ReportList,
    type ReportModule
  } from '#lib/v2/custom-reports.js';

  /**
   * The form behind a new report and a changed one. Every choice is a parameter
   * of the page's URL and the server draws the preview from it, so a choice is a
   * page load and Save posts to that same URL: what is saved is what was shown.
   */
  let {
    data,
    result = null,
    saved = null,
    cancelHref
  }: {
    data: {
      lists: ReportList[];
      list: ReportList;
      def: Definition;
      options: FilterOptions & { meId: string | null };
      preview: { figures: ReportData | null; refused: string | null };
      kept: number;
    };
    result?: { error?: string; values?: { name: string; is_shared: boolean } } | null;
    /** The report being changed, or null for a new one. */
    saved?: { name: string; is_shared: boolean } | null;
    cancelHref: string;
  } = $props();

  let { list, def, options } = $derived(data);
  let module = $derived(list.module as ReportModule);
  let url = $derived(page.url);
  let descriptor = $derived(reportDescriptor(module, url.searchParams, options.pipelines));

  // Until somebody types a name, it follows the choices above it.
  let typed: string | null = $state(untrack(() => result?.values?.name ?? saved?.name ?? null));
  let name = $derived(typed ?? describeReport(def, list));
  let shared = $state(untrack(() => result?.values?.is_shared ?? saved?.is_shared ?? false));
  let busy = $state(false);

  const OWN = ['by', 'then', 'measure', 'figure', 'show', 'converted', '/save'];
  let carried = $derived([...url.searchParams].filter(([k]) => !OWN.includes(k) && k !== 'list'));
  let number = $derived(def.display === 'number');
  let clearHref = $derived(`${url.pathname}?${new URLSearchParams(builderParams(def))}`);

  const submit = (e: Event & { currentTarget: HTMLSelectElement | HTMLInputElement }) =>
    e.currentTarget.form?.requestSubmit();
</script>

<div class="v2-scroll">
  <div class="v2-pad settings">
    <!-- On its own, because another list has other filters and other groupings. -->
    <form method="GET" data-sveltekit-keepfocus data-sveltekit-noscroll>
      <label>
        <span class="v2-label">List</span>
        <select class="v2-input" name="list" disabled={!!saved} onchange={submit}>
          {#each data.lists as l (l.module)}
            <option value={l.module} selected={l.module === list.module}>{l.label}</option>
          {/each}
        </select>
      </label>
      {#if !saved}<noscript>
          <button class="v2-btn" type="submit">Use this list</button>
        </noscript>{/if}
    </form>

    <form class="choices" method="GET" data-sveltekit-keepfocus data-sveltekit-noscroll>
      <input type="hidden" name="list" value={list.module} />
      {#each carried as [key, value], i (i)}<input type="hidden" name={key} {value} />{/each}
      <label>
        <span class="v2-label">Show as</span>
        <select class="v2-input" name="show" onchange={submit}>
          {#each DISPLAYS as d (d.key)}
            <option value={d.key} selected={d.key === def.display}>{d.label}</option>
          {/each}
        </select>
      </label>
      {#if number}
        {#each ['by', 'then'] as key (key)}
          {#if url.searchParams.get(key)}
            <input type="hidden" name={key} value={url.searchParams.get(key)} />
          {/if}
        {/each}
      {:else}
        <label>
          <span class="v2-label">Group by</span>
          <select class="v2-input" name="by" onchange={submit}>
            {#each firstGroups(list, def.display) as g (g.key)}
              <option value={g.key} selected={g.key === def.group_by[0]}>{g.label}</option>
            {/each}
          </select>
        </label>
        {#if def.display === 'pie'}
          <input type="hidden" name="then" value={url.searchParams.get('then') ?? ''} />
        {:else}
          <label>
            <span class="v2-label">Then by</span>
            <select class="v2-input" name="then" onchange={submit}>
              <option value="">Nothing else</option>
              {#each list.group_by.filter((g) => g.key !== def.group_by[0]) as g (g.key)}
                <option value={g.key} selected={g.key === def.group_by[1]}>{g.label}</option>
              {/each}
            </select>
          </label>
        {/if}
      {/if}
      {#if list.amounts.length > 0}
        <label>
          <span class="v2-label">Work out</span>
          <select class="v2-input" name="measure" onchange={submit}>
            {#each MEASURES.filter((m) => def.display !== 'pie' || m.key !== 'average') as m (m.key)}
              <option value={m.key} selected={m.key === def.measure}>{m.label}</option>
            {/each}
          </select>
        </label>
        {#if def.measure !== 'count'}
          <label>
            <span class="v2-label">Amount</span>
            <select class="v2-input" name="figure" onchange={submit}>
              {#each list.amounts as a (a.key)}
                <option value={a.key} selected={a.key === def.amount_field}>{a.label}</option>
              {/each}
            </select>
          </label>
        {/if}
      {/if}
      {#if module === 'leads'}
        <label class="tick">
          <input
            type="checkbox"
            name="converted"
            value="true"
            checked={url.searchParams.get('converted') === 'true'}
            onchange={submit}
          />
          Include converted leads
        </label>
      {/if}
      <noscript><button class="v2-btn" type="submit">Update the preview</button></noscript>
    </form>
  </div>

  {#key list.module}
    <FilterBar
      page={LIST_PAGE[module]}
      {descriptor}
      {url}
      people={options.people}
      tags={options.tags}
      accounts={options.accounts}
      stages={options.stages}
      sources={options.sources}
      meId={options.meId}
      {clearHref}
    />
  {/key}
  {#if data.kept > 0}
    <p class="v2-pad v2-hint">
      {data.kept === 1 ? '1 more filter was' : `${data.kept} more filters were`} set outside this page.
      This page cannot change {data.kept === 1 ? 'it' : 'them'}, and saving keeps
      {data.kept === 1 ? 'it' : 'them'}.
    </p>
  {/if}

  <section class="preview" aria-label="Preview" aria-busy={!!navigating.to}>
    {#if data.preview.figures}
      <ReportFigures
        data={data.preview.figures}
        display={def.display}
        convertedLeft={leavesOutConverted(module, url.searchParams.get('converted'))}
        limit={20}
      />
    {:else}
      <p class="v2-pad v2-error" role="alert">{data.preview.refused}</p>
    {/if}
  </section>

  <div class="v2-pad">
    <form
      class="v2-form save"
      method="POST"
      action="?/save&{url.searchParams}"
      use:enhance={() => {
        busy = true;
        return async ({ update }) => {
          await update({ reset: false });
          busy = false;
        };
      }}
    >
      {#if result?.error}<p class="v2-error" role="alert">{result.error}</p>{/if}
      <div class="v2-field">
        <label for="report-name">Name</label>
        <input
          id="report-name"
          class="v2-input"
          name="name"
          maxlength="100"
          required
          value={name}
          oninput={(e) => (typed = e.currentTarget.value)}
        />
      </div>
      <div class="v2-field">
        <label class="tick">
          <input type="checkbox" name="is_shared" value="true" bind:checked={shared} />
          Share with everyone in the organization
        </label>
        <p class="v2-hint">
          {shared
            ? 'Anyone can open it, and each person sees figures for the records they can see. Only you can change it.'
            : 'Only you can see it.'}
        </p>
      </div>
      <div class="buttons">
        <button class="v2-btn v2-btn-primary" type="submit" disabled={busy || !!navigating.to}>
          {busy ? 'Saving…' : 'Save report'}
        </button>
        <a class="v2-btn" href={resolve(asInternalPath(cancelHref))}>Cancel</a>
      </div>
    </form>
  </div>
</div>

<style>
  .settings,
  .choices {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
    gap: 10px 12px;
  }
  .settings {
    padding-top: 14px;
  }
  /* The two forms read as one row of choices. */
  .settings {
    grid-template-columns: minmax(150px, 1fr) minmax(0, 5fr);
  }
  label > .v2-label {
    display: block;
    margin-bottom: 4px;
  }
  .preview {
    padding-top: 14px;
    transition: opacity 120ms;
  }
  .preview[aria-busy='true'] {
    opacity: 0.5;
  }
  .save {
    margin-inline: 0;
  }
  .tick {
    display: flex;
    min-height: var(--v2-tap);
    align-items: center;
    gap: 8px;
    font-weight: 400;
  }
  .choices .tick {
    align-self: end;
  }
  .buttons {
    display: flex;
    gap: 8px;
  }
  @media (max-width: 768px) {
    .settings {
      grid-template-columns: minmax(0, 1fr);
    }
    .choices {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .tick {
      grid-column: 1 / -1;
      min-height: 44px;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .preview {
      transition: none;
    }
  }
</style>
