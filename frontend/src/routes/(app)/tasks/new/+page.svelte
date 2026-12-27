<script lang="ts">
  import { resolve } from '$app/paths';
  /**
   * A new task.
   *
   * "Attached to" is one question, not four. The model allows exactly one
   * parent and now enforces it on every path, so a form with four separate
   * pickers would let somebody fill two and learn about the rule from a 400.
   * Pick the kind, then pick the record.
   */
  import RecordFieldInputs from '#lib/v2/components/RecordFieldInputs.svelte';
  import RecordPicker from '#lib/v2/components/RecordPicker.svelte';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import { enhance } from '#lib/enhance.js';
  import { beginSubmit } from '#lib/v2/submission.js';
  import { untrack } from 'svelte';
  import { ChevronRight } from '@lucide/svelte';
  import { isOn } from '#lib/v2/modules.js';
  import type { TaskValues } from '#lib/server/v2/tasks.js';
  import type { PageProps, SubmitFunction } from './$types';

  let { data, form }: PageProps = $props();
  const submission = $state({ busy: false });

  const KINDS = [
    { key: '', label: 'Nothing' },
    { key: 'account', label: 'An account' },
    { key: 'opportunity', label: 'A deal', module: 'deals' },
    { key: 'case', label: 'A ticket', module: 'tickets' },
    { key: 'lead', label: 'A lead', module: 'leads' },
    { key: 'project', label: 'A project', module: 'projects' }
  ];
  let kinds = $derived(KINDS.filter((k) => !k.module || isOn(data.modules, k.module)));

  let values: Partial<TaskValues> = $derived(form?.values ?? data.prefill ?? {});
  let kind = $state(untrack(() => form?.values?.parent_kind ?? data.prefill?.parent_kind ?? ''));
  let options = $derived(kind ? (data.parents[kind] ?? []) : []);

  const check: SubmitFunction = ({ cancel }) => beginSubmit(submission, cancel);
</script>

<PageHeader title="New task" record center width="62ch">
  {#snippet crumb()}
    <a href={resolve('tasks')}>Tasks</a>
    <ChevronRight size={12} />
    <span>New</span>
  {/snippet}
</PageHeader>

<div class="v2-scroll">
  <form
    method="POST"
    action="?/create"
    use:enhance={check}
    class="v2-pad"
    style="padding-top:18px;padding-bottom:36px;max-width:62ch;margin-left:auto;margin-right:auto"
  >
    {#if form?.error}
      <p style="color:var(--v2-rust);font-size:var(--v2-text-sm);margin:0 0 14px" role="alert">
        {form.error}
      </p>
    {/if}

    <label class="v2-field">
      <span class="v2-label">Task</span>
      <input
        class="v2-input"
        name="title"
        required
        maxlength="200"
        value={values.title ?? ''}
        placeholder="Send the security addendum to Northwind"
      />
    </label>

    <div class="v2-field">
      <span class="v2-label">Who it is about</span>
      <RecordPicker name="contacts" target="contact" multiple label="people" />
    </div>

    <div style="display:flex;gap:12px;flex-wrap:wrap">
      <label class="v2-field" style="flex:1;min-width:150px">
        <span class="v2-label">Priority</span>
        <select class="v2-input" name="priority" value={values.priority ?? 'Medium'}>
          <option value="Low">Low</option>
          <option value="Medium">Medium</option>
          <option value="High">High</option>
        </select>
      </label>
      <label class="v2-field" style="flex:1;min-width:150px">
        <span class="v2-label">Status</span>
        <select class="v2-input" name="status" value={values.status ?? 'New'}>
          <option value="New">New</option>
          <option value="In Progress">In Progress</option>
          <option value="Completed">Completed</option>
        </select>
      </label>
      <label class="v2-field" style="flex:1;min-width:150px">
        <span class="v2-label">Due</span>
        <input class="v2-input" type="date" name="due_date" value={values.due_date ?? ''} />
      </label>
    </div>
    <p class="v2-sub" style="font-size:var(--v2-text-xs);margin:-6px 0 16px">
      A task with no due date never becomes overdue and never appears in "due this week". It is a
      real choice, not a blank you forgot.
    </p>

    <label class="v2-field">
      <span class="v2-label">Attached to</span>
      <select class="v2-input" name="parent_kind" bind:value={kind}>
        {#each kinds as k (k.key)}
          <option value={k.key}>{k.label}</option>
        {/each}
      </select>
    </label>

    {#if kind}
      <label class="v2-field">
        <span class="v2-label">Which one</span>
        <select class="v2-input" name="parent_{kind}" required>
          <option value="">Choose…</option>
          {#each options as option (option.id)}
            <option value={option.id} selected={values[kind] === option.id}>{option.name}</option>
          {/each}
        </select>
        {#if options.length === 0}
          <span class="v2-sub" style="font-size:var(--v2-text-xs)">
            Nothing to pick. Either there are none, or that list did not load.
          </span>
        {/if}
      </label>
    {/if}

    <label class="v2-field">
      <span class="v2-label">Assign to</span>
      <select
        class="v2-input"
        name="assigned_to"
        multiple
        size={Math.min(data.owners.length || 1, 5)}
      >
        {#each data.owners as person (person.id)}
          <option value={person.id}>{person.name}</option>
        {/each}
      </select>
      <span class="v2-sub" style="font-size:var(--v2-text-xs)">
        Optional, and more than one is allowed. Leave it empty and the task is yours to pick up.
      </span>
    </label>

    <label class="v2-field">
      <span class="v2-label">Note</span>
      <textarea
        class="v2-input"
        name="description"
        rows="4"
        placeholder="Context anyone picking this up would need."
        >{values.description ?? ''}</textarea
      >
    </label>

    <RecordFieldInputs
      fields={data.customFields ?? []}
      typed={form?.values?.custom_fields}
      errors={form?.fieldErrors}
      heading="Details"
    />

    <div style="display:flex;gap:9px;margin-top:6px">
      <button class="v2-btn v2-btn-primary" type="submit" disabled={submission.busy}>
        Create task
      </button>
      <a class="v2-btn" href={resolve('tasks')}>Cancel</a>
    </div>
  </form>
</div>
