<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { X, Check, ListFilter, ChevronDown } from '@lucide/svelte';
  import {
    descriptorFor,
    activeChips,
    activePresetKey,
    withParams,
    type Descriptor,
    type Field,
    type Preset
  } from '#lib/v2/filters.js';
  import { invoiceStatusLabel } from '#lib/v2/enums.js';
  import { dismissable } from '#lib/v2/menu.js';
  import { isShowing } from '#lib/v2/saved-views.js';
  import SavedViews from '#lib/v2/components/SavedViews.svelte';
  import type { ComponentProps, Snippet } from 'svelte';
  import type { ReadonlyURL } from '$app/state';

  /**
   * One filter system, for every v2 list page.
   *
   * A menu of views (the presets, then the person's saved ones), then Filter,
   * then one removable chip per active filter. Nothing hidden in a dropdown
   * that the row of chips does not already show.
   *
   * Everything here is a link or a `method="GET"` form, which is the browser's
   * native way to write URL params. So the filter bar works on a cold page and
   * survives a failed hydration, and there is no state to keep in sync with the
   * address bar.
   *
   * The component derives its own chips from the URL rather than taking a
   * prebuilt list. That is what makes every chip removable: a chip exists only
   * when its param is actually set. The previous version took a `filters` array
   * that pages built by hand, and several passed chips describing an implicit
   * default, so the X had nothing to remove and did nothing.
   */

  let {
    page,
    descriptor: given = undefined,
    url,
    people = [],
    tags = [],
    accounts = [],
    stages = [],
    sources = [],
    meId = null,
    meta = null,
    onlyFields = undefined,
    onlyPresets = undefined,
    // The page's saved views (`loadSavedViews`), on the six lists that take
    // them. Absent everywhere else, and then no menu is drawn.
    saved = null,
    clearHref = undefined,
    trailing = undefined
  }: {
    page: string;
    /** A descriptor built at run time (a custom object's fields); `page` then only names it. */
    descriptor?: Descriptor;
    url: ReadonlyURL;
    people?: { id: string; name: string }[];
    tags?: { id: string; name: string }[];
    accounts?: { id: string; name: string }[];
    stages?: { id: string; name: string }[];
    sources?: { id: string; name: string }[];
    meId?: string | null;
    meta?: string | null;
    onlyFields?: string[];
    onlyPresets?: string[];
    saved?: ComponentProps<typeof SavedViews>['saved'] | null;
    /** Where "Clear all" goes, on a page whose URL holds more than filters. */
    clearHref?: string;
    /** Sits at the far end of the bar: the layout switch. */
    trailing?: Snippet;
  } = $props();

  let descriptor = $derived(given ?? descriptorFor(page) ?? { presets: [], fields: [] });

  /**
   * Some pages run a second query engine alongside the main one, with a
   * narrower filter vocabulary than the page's own descriptor. Pipeline's
   * board is the first: it renders from `/opportunities/kanban/` and offers
   * only a few of the list's filters. `onlyFields`/`onlyPresets` name the
   * subset that view runs; when passed,
   * the bar offers, and only offers, controls and chips for that subset. A
   * chip for a param the current view cannot honour would sit above rows it
   * did not filter, while a header total computed with the full param set
   * would disagree with what the rows show.
   */
  // A source field with no list to offer (an API without lead sources) is
  // left out rather than drawn as a select holding only "Any".
  let visibleFields = $derived(
    (onlyFields
      ? descriptor.fields.filter((f) => onlyFields.includes(f.key))
      : descriptor.fields
    ).filter((f) => f.type !== 'source' || sources.length > 0)
  );
  let visiblePresets = $derived(
    onlyPresets ? descriptor.presets.filter((p) => onlyPresets.includes(p.key)) : descriptor.presets
  );

  let chips = $derived(
    activeChips(descriptor, url, { people, tags, accounts, stages, sources }).filter(
      (chip) => !onlyFields || onlyFields.includes(chip.key)
    )
  );
  // meId is passed so a "@me" preset matches only the viewer's own id. Without
  // it, filtering by a colleague would light up "Mine".
  let activeKey = $derived(activePresetKey(descriptor, url, meId));
  let activeSaved = $derived(
    saved?.views?.find((v) => isShowing(url.searchParams, v.filters, saved.spec))
  );
  let activeLabel = $derived(
    activeSaved?.name ?? descriptor.presets.find((p) => p.key === activeKey)?.label ?? 'All'
  );

  /**
   * A preset's href. Every param the preset does not set is cleared, so
   * switching view is a fresh start rather than a merge with whatever chips
   * were up.
   *
   * A preset naming `@me` is dropped entirely when the viewer's profile could
   * not be resolved: a "Mine" link that filters to nobody looks like the viewer
   * owns nothing.
   */
  const presetHref = (preset: Preset) => {
    const params: Record<string, string | null> = {};
    for (const field of descriptor.fields) {
      if (field.type === 'date-range' || field.type === 'number-range') {
        if (field.gteKey) params[field.gteKey] = null;
        if (field.lteKey) params[field.lteKey] = null;
      } else params[field.key] = null;
    }
    for (const other of descriptor.presets) {
      for (const key of Object.keys(other.params)) params[key] = null;
    }
    for (const [key, value] of Object.entries(preset.params)) {
      params[key] = value === '@me' ? meId : value;
    }
    return withParams(url, params);
  };

  const usable = (preset: Preset) => !Object.values(preset.params).includes('@me') || Boolean(meId);

  const optionsFor = (field: Field) => {
    if (field.type === 'person') return people;
    if (field.type === 'tag') return tags;
    if (field.type === 'account') return accounts;
    if (field.type === 'stage') return stages;
    if (field.type === 'source') return sources;
    return (field.options ?? []).map((v) => ({
      id: v,
      name: field.labelFor ? field.labelFor(v) : invoiceStatusLabel(v)
    }));
  };
</script>

<div class="v2-filters">
  <details class="v2-view-menu" {@attach dismissable()}>
    <summary class="v2-view">
      <span class="v2-sr-only">View:</span>
      <span class="name">{activeLabel}</span>
      <ChevronDown size={13} style="color:var(--v2-slate);flex:none" />
    </summary>
    <div class="v2-menu">
      {#each visiblePresets.filter(usable) as preset (preset.key)}
        <a
          class="v2-menu-item"
          class:v2-menu-item-on={!activeSaved && preset.key === activeKey}
          aria-current={!activeSaved && preset.key === activeKey ? 'true' : undefined}
          href={resolve(asInternalPath(presetHref(preset)))}
        >
          {preset.label}
          {#if !activeSaved && preset.key === activeKey}
            <Check size={15} style="margin-left:auto" />
          {/if}
        </a>
      {/each}
      {#if saved}
        <SavedViews {saved} {url} />
      {/if}
      {#if meta}<p class="v2-sub note">{meta}</p>{/if}
    </div>
  </details>

  {#if visibleFields.length > 0}
    <details class="v2-filter-menu" {@attach dismissable()}>
      <summary class="v2-view" title="Filter">
        <ListFilter size={14} style="color:var(--v2-slate)" />
        <span class="v2-word-wide">Filter</span>
      </summary>
      <form class="v2-menu v2-filter-form" method="GET">
        <!-- Params the form does not own (the preset's own, plus paging) would
             be dropped by a GET submit, which resets the whole URL. Carrying
             them as hidden inputs keeps the active view when a filter is
             added.

             This checks against the FULL descriptor, not `visibleFields`, on
             purpose: a param that belongs to a field this view is not
             offering (a Stage value left over on the board, say) is exactly
             the kind of param this view cannot honour, so submitting Apply
             here drops it rather than carrying it along as a hidden input. -->
        {#each [...url.searchParams] as [key, value], i (i)}
          {#if !descriptor.fields.some((f) => f.key === key || f.gteKey === key || f.lteKey === key)}
            <input type="hidden" name={key} {value} />
          {/if}
        {/each}

        {#each visibleFields as field (field.key)}
          <label class="v2-filter-row">
            <span class="v2-label">{field.label}</span>
            {#if field.type === 'date-range'}
              <span class="v2-filter-dates">
                <input
                  class="v2-input"
                  type="date"
                  name={field.gteKey}
                  aria-label="{field.label}, from"
                  value={url.searchParams.get(field.gteKey ?? '') ?? ''}
                />
                <input
                  class="v2-input"
                  type="date"
                  name={field.lteKey}
                  aria-label="{field.label}, to"
                  value={url.searchParams.get(field.lteKey ?? '') ?? ''}
                />
              </span>
            {:else if field.type === 'number-range'}
              <span class="v2-filter-dates">
                <input
                  class="v2-input"
                  type="number"
                  min="0"
                  name={field.gteKey}
                  aria-label="{field.label}, at least"
                  value={url.searchParams.get(field.gteKey ?? '') ?? ''}
                  placeholder="Min"
                />
                <input
                  class="v2-input"
                  type="number"
                  min="0"
                  name={field.lteKey}
                  aria-label="{field.label}, at most"
                  value={url.searchParams.get(field.lteKey ?? '') ?? ''}
                  placeholder="Max"
                />
              </span>
            {:else if field.type === 'boolean'}
              <select class="v2-input" name={field.key}>
                <option value="">Any</option>
                <option value="true" selected={url.searchParams.get(field.key) === 'true'}>
                  Yes
                </option>
                <option value="false" selected={url.searchParams.get(field.key) === 'false'}>
                  No
                </option>
              </select>
            {:else if field.type === 'text'}
              <input
                class="v2-input"
                type="text"
                name={field.key}
                value={url.searchParams.get(field.key) ?? ''}
                placeholder="Any"
              />
            {:else if field.multi && url.searchParams.getAll(field.key).length > 1}
              <!-- Several values (a saved view, or the phone's multi-select)
                   cannot sit in one select without losing all but one on
                   Apply, so they ride along as they are; the chip removes them. -->
              {#each url.searchParams.getAll(field.key) as value (value)}
                <input type="hidden" name={field.key} {value} />
              {/each}
              <span class="v2-sub">
                {url.searchParams.getAll(field.key).length} selected. Remove the chip to choose again.
              </span>
            {:else}
              <select class="v2-input" name={field.key}>
                <option value="">Any</option>
                {#each optionsFor(field) as option (option.id)}
                  <option
                    value={option.id}
                    selected={url.searchParams.get(field.key) === option.id}
                  >
                    {option.name}
                  </option>
                {/each}
              </select>
            {/if}
          </label>
        {/each}

        <div class="v2-filter-actions">
          <button class="v2-btn v2-btn-primary v2-btn-sm" type="submit">Apply</button>
          <a class="v2-btn v2-btn-sm" href={resolve(asInternalPath(clearHref ?? url.pathname))}>
            Clear all
          </a>
        </div>
      </form>
    </details>
  {/if}

  {#if chips.length > 0}
    <div class="chips">
      {#each chips as chip (chip.key)}
        <span class="v2-chip">
          <b>{chip.label}</b>
          {chip.value}
          <a href={resolve(asInternalPath(chip.href))} aria-label="Remove the {chip.label} filter">
            <X size={14} />
          </a>
        </span>
      {/each}
    </div>
  {/if}

  {#if meta}
    <span class="v2-sub meta">{meta}</span>
  {/if}
  {#if trailing}
    <div class="trailing">{@render trailing()}</div>
  {/if}
</div>

<style>
  .trailing,
  .meta {
    margin-left: auto;
  }
  @media (min-width: 1024px) {
    .meta + .trailing {
      margin-left: 0;
    }
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .v2-view-menu .name {
    max-width: 240px;
  }
  .note {
    display: none;
    max-width: 280px;
    margin: 6px 0 0;
    padding: 10px 9px 4px;
    border-top: 1px solid var(--v2-line);
  }
  /* No room for the note beside the layouts, so it closes the view menu. */
  @media (max-width: 1023px) {
    .meta {
      display: none;
    }
    .note {
      display: block;
    }
  }
  .v2-view-menu,
  .v2-filter-menu {
    position: relative;
  }
  .v2-view-menu summary,
  .v2-filter-menu summary {
    list-style: none;
    cursor: pointer;
  }
  .v2-view-menu summary::-webkit-details-marker,
  .v2-filter-menu summary::-webkit-details-marker {
    display: none;
  }
  .v2-menu {
    position: absolute;
    top: calc(100% + 5px);
    left: 0;
    z-index: 20;
    min-width: 190px;
    padding: 5px;
    border: 1px solid var(--v2-line);
    border-radius: var(--v2-radius);
    background: var(--v2-card);
    box-shadow: 0 6px 18px rgb(0 0 0 / 8%);
  }
  .v2-menu-item {
    display: flex;
    min-height: var(--v2-tap);
    align-items: center;
    padding: 6px 9px;
    border-radius: 5px;
    color: inherit;
    font-size: var(--v2-text-sm);
    text-decoration: none;
  }
  .v2-menu-item:hover {
    background: var(--v2-wash);
  }
  .v2-menu-item-on {
    font-weight: 600;
  }
  .v2-filter-form {
    display: flex;
    min-width: 260px;
    flex-direction: column;
    gap: 9px;
    padding: 11px;
  }
  .v2-filter-row {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .v2-filter-dates {
    display: flex;
    gap: 6px;
  }
  .v2-filter-dates .v2-input {
    flex: 1;
    min-width: 72px;
  }
  .v2-filter-actions {
    display: flex;
    gap: 6px;
    padding-top: 3px;
  }
  .v2-chip a {
    display: grid;
    place-items: center;
    min-width: 24px;
    min-height: 24px;
    margin-right: -5px;
    color: inherit;
  }

  /* A phone gets one row: the view takes what the icons leave. Its menus rise
     from the bottom edge like every other (`.v2-menu` in v2.css). */
  @media (max-width: 768px) {
    .v2-view-menu {
      flex: 1 1 80px;
      min-width: 0;
    }
    .v2-view-menu summary {
      width: 100%;
      justify-content: space-between;
      padding-inline: 12px;
    }
    .v2-view-menu .name {
      max-width: none;
    }
    .chips {
      order: 1;
      flex-basis: 100%;
    }
    .v2-chip a {
      min-width: 40px;
      min-height: 40px;
      margin: -6px -10px -6px -4px;
    }
    .v2-filter-form {
      padding: 16px;
    }
    .v2-filter-actions > * {
      flex: 1;
      justify-content: center;
    }
  }
</style>
