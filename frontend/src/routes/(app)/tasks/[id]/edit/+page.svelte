<script lang="ts">
  import { resolve } from '$app/paths';
  /**
   * Editing a task.
   *
   * Same single "attached to" question as the new-task form, plus the two
   * hidden originals that let the save tell a real change from a re-send.
   * See the action for why that distinction matters here.
   */
  import RecordFieldInputs from '#lib/v2/components/RecordFieldInputs.svelte';
  import RecordPicker from '#lib/v2/components/RecordPicker.svelte';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import { enhance } from '#lib/enhance.js';
  import { untrack } from 'svelte';
  import { ChevronRight } from '@lucide/svelte';
  import { isOn } from '#lib/v2/modules.js';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();

  const KINDS = [
    { key: '', label: 'Nothing' },
    { key: 'account', label: 'An account' },
    { key: 'opportunity', label: 'A deal', module: 'deals' },
    { key: 'case', label: 'A ticket', module: 'tickets' },
    { key: 'lead', label: 'A lead', module: 'leads' },
    { key: 'project', label: 'A project', module: 'projects' }
  ];
  let kinds = $derived(
    KINDS.filter(
      (k) => !k.module || isOn(data.modules, k.module) || k.key === data.form.parent_kind
    )
  );

  let values = $derived(form?.values ?? data.form);
  let kind = $state(untrack(() => form?.values?.parent_kind ?? data.form.parent_kind ?? ''));
  let options = $derived(kind ? (data.parents[kind] ?? []) : []);
  let currentId = $derived(form?.values?.parent_id ?? data.form.parent_id ?? '');
</script>

<PageHeader title="Edit task" record center width="62ch">
  {#snippet crumb()}
    <a href={resolve('tasks')}>Tasks</a>
    <ChevronRight size={12} />
    <a href={resolve(`tasks/${data.task.id}`)}>{data.task.title}</a>
    <ChevronRight size={12} />
    <span>Edit</span>
  {/snippet}
</PageHeader>

<div class="v2-scroll">
  <form
    method="POST"
    action="?/save"
    use:enhance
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
      <input class="v2-input" name="title" required maxlength="200" value={values.title ?? ''} />
    </label>

    {#each data.contacts as person (person.id)}
      <input type="hidden" name="contacts_original" value={person.id} />
    {/each}
    <div class="v2-field">
      <span class="v2-label">Who it is about</span>
      <RecordPicker
        name="contacts"
        target="contact"
        multiple
        label="people"
        selected={data.contacts}
      />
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

    {#if data.task.parent}
      <p class="v2-sub" style="font-size:var(--v2-text-sm);margin:0 0 16px">
        Part of {data.task.parent.title}, and attached to the same record as that task.
      </p>
    {:else}
      <input type="hidden" name="parent_kind_original" value={data.form.parent_kind} />
      <input type="hidden" name="parent_id_original" value={data.form.parent_id} />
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
              <option value={option.id} selected={currentId === option.id}>{option.name}</option>
            {/each}
          </select>
        </label>
      {/if}
    {/if}

    {#each data.task.assigned_ids as id (id)}
      <input type="hidden" name="assigned_to_original" value={id} />
    {/each}
    <label class="v2-field">
      <span class="v2-label">Assign to</span>
      <select
        class="v2-input"
        name="assigned_to"
        multiple
        size={Math.min(data.owners.length || 1, 5)}
      >
        {#each data.owners as person (person.id)}
          <option value={person.id} selected={data.task.assigned_ids.includes(person.id)}>
            {person.name}
          </option>
        {/each}
      </select>
      <span class="v2-sub" style="font-size:var(--v2-text-xs)">
        Everyone selected here is on the task. Deselecting a name takes them off it.
      </span>
    </label>

    <label class="v2-field">
      <span class="v2-label">Note</span>
      <textarea class="v2-input" name="description" rows="4">{values.description ?? ''}</textarea>
    </label>

    <RecordFieldInputs
      fields={data.customFields ?? []}
      typed={form?.values?.custom_fields}
      errors={form?.fieldErrors}
      heading="Details"
    />

    <div style="display:flex;gap:9px;margin-top:6px">
      <button class="v2-btn v2-btn-primary" type="submit">Save</button>
      <a class="v2-btn" href={resolve(`tasks/${data.task.id}`)}>Cancel</a>
    </div>
  </form>
</div>
