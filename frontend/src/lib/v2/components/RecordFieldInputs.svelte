<script lang="ts">
  /**
   * The inputs below a record's name, shared by the new and edit pages: one
   * per custom field, one picker per link field, and the assignees (only when
   * `people` is given). The `__was` inputs tell the server what the page
   * showed, so it sends only a change. `typed` restores what a refused save
   * carried; `errors` holds the server's message per field key. `form` ties
   * the custom field inputs to a form they sit outside of, by its id.
   *
   * `tags` (the org's active tags) draws the tag picker; leave it out when
   * the list could not be loaded, and the form sends no `tags` at all.
   * `selectedTags` are the record's own, and one that is no longer active
   * stays on offer, checked, so a save never drops it unseen.
   */
  import { inactiveOptionLabel, missingOptions } from '#lib/v2/pickers.js';
  import RecordPicker from '#lib/v2/components/RecordPicker.svelte';
  import type { linkFieldsForEdit, pairForEdit } from '#lib/server/v2/record-fields.js';

  let {
    fields,
    linkFields = [],
    people,
    assignees = [],
    tags = undefined,
    selectedTags = [],
    savedTags = undefined,
    edit = false,
    typed = null,
    errors = null,
    heading = '',
    form: formId = undefined
  }: {
    fields: ReturnType<typeof pairForEdit>;
    linkFields?: ReturnType<typeof linkFieldsForEdit>;
    people?: { id: string; name: string }[];
    assignees?: { id: string; name: string }[];
    tags?: { id: string; name: string }[];
    selectedTags?: { id: string; name: string }[];
    /** What the record holds, when `selectedTags` is a refused save's choice instead. */
    savedTags?: { id: string; name: string }[];
    edit?: boolean;
    typed?: unknown;
    errors?: Record<string, string> | null;
    heading?: string;
    form?: string;
  } = $props();

  // What a refused save carried: the `custom_fields` it sent, a key to value object.
  let carried = $derived(
    typed && typeof typed === 'object' ? (typed as Record<string, unknown>) : null
  );
  let shown = $derived(
    fields.map((f) => {
      if (!carried || !(f.key in carried)) return f;
      const v = carried[f.key];
      return { ...f, value: f.field_type === 'checkbox' ? Boolean(v) : v == null ? '' : String(v) };
    })
  );
  let stale = $derived(missingOptions(people ?? [], assignees));
  let assigned = $derived(new Set(assignees.map((a) => a.id)));
  let was = $derived(assignees.map((a) => a.id).join(','));
  let staleTags = $derived(missingOptions(tags ?? [], selectedTags));
  let pickedTags = $derived(new Set(selectedTags.map((t) => t.id)));
  let tagsWas = $derived((savedTags ?? selectedTags).map((t) => t.id).join(','));
</script>

<input type="hidden" name="cf__rendered" form={formId} value={fields.map((f) => f.key).join(',')} />

{#if heading && fields.length > 0}
  <div class="v2-label ri-heading">{heading}</div>
{/if}

{#each shown as f (f.key)}
  {@const problem = errors?.[f.key] ?? ''}
  <div class="v2-field">
    {#if f.field_type === 'checkbox'}
      <label class="ri-check">
        <input
          type="checkbox"
          name="cf_{f.key}"
          form={formId}
          checked={f.value === true}
          aria-invalid={problem ? 'true' : undefined}
        />
        <span>{f.label}</span>
      </label>
    {:else}
      <label for="cf-{f.key}">
        {f.label}{#if f.is_required}<span class="ri-req">required</span>{/if}
      </label>
      {#if f.field_type === 'textarea'}
        <textarea
          id="cf-{f.key}"
          name="cf_{f.key}"
          form={formId}
          class="v2-input"
          rows="4"
          required={f.is_required}
          aria-invalid={problem ? 'true' : undefined}>{f.value}</textarea
        >
      {:else if f.field_type === 'dropdown'}
        <select
          id="cf-{f.key}"
          name="cf_{f.key}"
          form={formId}
          class="v2-input"
          value={f.value}
          required={f.is_required}
          aria-invalid={problem ? 'true' : undefined}
        >
          <option value="">None</option>
          {#each f.options as o (o.value)}
            <option value={o.value}>{o.label}</option>
          {/each}
        </select>
      {:else}
        <input
          id="cf-{f.key}"
          name="cf_{f.key}"
          form={formId}
          class="v2-input"
          class:v2-num={f.field_type === 'number'}
          type={f.field_type === 'number' ? 'number' : f.field_type === 'date' ? 'date' : 'text'}
          step={f.field_type === 'number' ? 'any' : undefined}
          value={f.value}
          required={f.is_required}
          aria-invalid={problem ? 'true' : undefined}
        />
      {/if}
    {/if}
    {#if problem}<p class="v2-error">{problem}</p>{/if}
  </div>
{/each}

{#each linkFields as l (l.key)}
  <div class="v2-field">
    <span class="ri-label" id="lf-{l.key}">{l.label}</span>
    {#if l.readOnly}
      <p>
        {l.records.map((r) => r.name).join(', ')}{#if l.hidden > 0}
          {l.records.length > 0 ? ' and ' : ''}{l.hidden} you can't open{/if}
      </p>
    {:else}
      <input
        type="hidden"
        name="link_{l.key}__was"
        value={edit ? l.records.map((r) => r.id).join(',') : ''}
      />
      <RecordPicker
        name="link_{l.key}"
        target={l.target ?? ''}
        multiple={l.many}
        selected={l.records}
        label={l.label}
      />
      {#if l.many && l.hidden > 0}
        <p class="v2-hint">and {l.hidden} you can't open</p>
      {/if}
    {/if}
  </div>
{/each}

{#if tags}
  <fieldset class="v2-field ri-people">
    <legend class="ri-label">Tags</legend>
    <input type="hidden" name="tags__was" value={edit ? tagsWas : ''} form={formId} />
    <div class="ri-tags">
      {#each staleTags as t (t.id)}
        <label class="ri-tag">
          <input type="checkbox" name="tags" value={t.id} checked form={formId} />
          <span>{inactiveOptionLabel(t.name)}</span>
        </label>
      {/each}
      {#each tags as t (t.id)}
        <label class="ri-tag">
          <input
            type="checkbox"
            name="tags"
            value={t.id}
            checked={pickedTags.has(t.id)}
            form={formId}
          />
          <span>{t.name}</span>
        </label>
      {/each}
    </div>
    {#if tags.length === 0 && staleTags.length === 0}
      <p class="v2-hint">No tags yet.</p>
    {/if}
  </fieldset>
{/if}

{#if people}
  <fieldset class="v2-field ri-people">
    <legend class="ri-label">Assigned to</legend>
    {#if edit}<input type="hidden" name="assigned_to__was" value={was} />{/if}
    {#each stale as s (s.id)}
      <label class="ri-person">
        <input type="checkbox" name="assigned_to" value={s.id} checked />
        <span>{inactiveOptionLabel(s.name)}</span>
      </label>
    {/each}
    {#each people as p (p.id)}
      <label class="ri-person">
        <input type="checkbox" name="assigned_to" value={p.id} checked={assigned.has(p.id)} />
        <span>{p.name}</span>
      </label>
    {/each}
    {#if people.length === 0 && stale.length === 0}
      <p class="v2-hint">No one to assign.</p>
    {/if}
  </fieldset>
{/if}

<style>
  .ri-heading {
    margin: 22px 0 10px;
  }
  .ri-req {
    margin-left: 6px;
    font-size: var(--v2-text-sm);
    font-weight: 500;
    color: var(--v2-clay);
  }
  .ri-label {
    display: block;
    font-size: var(--v2-text-sm);
    font-weight: 600;
    margin-bottom: 5px;
    padding: 0;
  }
  .ri-people {
    border: 0;
    padding: 0;
    min-width: 0;
  }
  .ri-check,
  .ri-person {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: var(--v2-tap);
    font-size: var(--v2-text-md);
    cursor: pointer;
  }
  .ri-check input,
  .ri-person input {
    width: 18px;
    height: 18px;
    flex: none;
  }
  .ri-person {
    font-weight: 400;
  }
  .ri-tags {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .ri-tag {
    display: inline-flex;
    align-items: center;
    min-height: var(--v2-tap);
    padding: 0 13px;
    border: 1px solid var(--v2-line);
    border-radius: 999px;
    font-size: var(--v2-text-md);
    font-weight: 400;
    cursor: pointer;
  }
  .ri-tag:has(input:checked) {
    border-color: var(--v2-ink);
    background: var(--v2-ink);
    color: var(--v2-paper);
  }
  /* The chip is the affordance; the box stays focusable but is not drawn. */
  .ri-tag input {
    position: absolute;
    width: 1px;
    height: 1px;
    opacity: 0;
    pointer-events: none;
  }
  .ri-tag:has(input:focus-visible) {
    outline: 2px solid var(--v2-accent);
    outline-offset: 1px;
  }
  .ri-person span {
    overflow-wrap: anywhere;
  }
</style>
