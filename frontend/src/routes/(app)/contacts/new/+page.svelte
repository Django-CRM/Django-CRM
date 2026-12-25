<script lang="ts">
  import ConsentSelect from '#lib/v2/components/ConsentSelect.svelte';
  import { resolve } from '$app/paths';
  /**
   * Adding a person.
   *
   * Deliberately shorter than the edit form. Everything optional is left off
   * until there is a record to hang it on: address, LinkedIn, notes and the
   * inactive flag are all on the edit page, and a new contact is by definition
   * somebody who still works there.
   *
   * `?account=<id>` preselects the company, so "add somebody at this account"
   * arrives with the account already chosen.
   */
  import { tick, untrack } from 'svelte';
  import { enhance } from '#lib/enhance.js';
  import { beginSubmit } from '#lib/v2/submission.js';
  import RecordFieldInputs from '#lib/v2/components/RecordFieldInputs.svelte';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import MoreDetails from '#lib/v2/components/MoreDetails.svelte';
  import DuplicateNotice from '#lib/v2/components/DuplicateNotice.svelte';
  import { ChevronRight, TriangleAlert } from '@lucide/svelte';
  import type { PageProps, SubmitFunction } from './$types';

  let { data, form: result }: PageProps = $props();

  // `untrack` so a re-render after a failed save does not throw away what the
  // person typed; `result.values` is the server's echo of the same fields.
  let form = $state(
    untrack(() => ({
      first_name: '',
      last_name: '',
      email: '',
      phone: '',
      title: '',
      department: '',
      organization: '',
      account: data.defaults.account ?? '',
      assigned_to: '',
      do_not_call: false,
      marketing_consent: '',
      ...(result?.values ?? {})
    }))
  );
  let touched = $state<Record<string, boolean>>({});
  let submitted = $state(false);

  const submission = $state({ busy: false });

  let errors = $derived.by(() => {
    const e: Record<string, string> = {};
    if (!form.first_name.trim()) e.first_name = 'A person needs a first name.';
    if (!form.last_name.trim()) e.last_name = 'A person needs a last name.';

    if (form.email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.email))
      e.email = 'That does not look like an email address.';

    // The exact regex from `flexible_phone_validator`. Extensions like "x123"
    // are rejected by the model, so they are caught at the field rather than
    // as an opaque whole-form refusal after the save.
    if (form.phone && !/^[\d\s\-()+.]{7,25}$/.test(form.phone))
      e.phone = '7 to 25 characters: digits, spaces, brackets, dots, dashes. No extensions.';

    return e;
  });

  let valid = $derived(Object.keys(errors).length === 0);
  const show = (field: string) => (touched[field] || submitted) && errors[field];

  const check: SubmitFunction = async ({ cancel }) => {
    submitted = true;
    if (!valid) {
      cancel();
      await tick();
      const first: HTMLElement | null = document.querySelector('[aria-invalid="true"]');
      first?.focus();
      return;
    }
    return beginSubmit(submission, cancel);
  };

  let chosenAccount = $derived(data.accounts.find((a) => a.id === form.account) ?? null);
</script>

<PageHeader title="New contact" center>
  {#snippet crumb()}
    <a href={resolve('contacts')}>Contacts</a>
    <ChevronRight size={12} />
    <span>New</span>
  {/snippet}
  {#snippet sub()}
    A first and a last name is enough. The rest can wait.
  {/snippet}
</PageHeader>

<div class="v2-scroll v2-pad" style="padding-top:18px">
  <form class="v2-form" method="POST" action="?/create" use:enhance={check} novalidate>
    {#if result?.error}
      <div
        class="v2-next"
        style="background:color-mix(in srgb, var(--v2-rust) 9%, transparent);border-color:color-mix(in srgb, var(--v2-rust) 28%, transparent);margin-bottom:18px"
        role="alert"
      >
        <TriangleAlert size={17} style="color:var(--v2-rust);flex:none" />
        <div class="v2-next-body">
          <div style="font-weight:600">The server refused this contact</div>
          <div class="v2-sub" style="margin-top:2px">{result.error}</div>
        </div>
      </div>
    {/if}

    {#if submitted && !valid}
      <div
        class="v2-next"
        style="background:color-mix(in srgb, var(--v2-rust) 9%, transparent);border-color:color-mix(in srgb, var(--v2-rust) 28%, transparent);margin-bottom:18px"
        role="alert"
      >
        <TriangleAlert size={17} style="color:var(--v2-rust);flex:none" />
        <div class="v2-next-body">
          <div style="font-weight:600">
            {Object.keys(errors).length} field{Object.keys(errors).length === 1 ? '' : 's'} still need{Object.keys(
              errors
            ).length === 1
              ? 's'
              : ''} you
          </div>
          <div class="v2-sub" style="margin-top:2px">Nothing has been created.</div>
        </div>
      </div>
    {/if}

    <div class="pair">
      <div class="v2-field">
        <label for="f-first">First name</label>
        <input
          id="f-first"
          name="first_name"
          class="v2-input"
          bind:value={form.first_name}
          onblur={() => (touched.first_name = true)}
          aria-invalid={show('first_name') ? 'true' : undefined}
        />
        {#if show('first_name')}<p class="v2-error">{errors.first_name}</p>{/if}
      </div>
      <div class="v2-field">
        <label for="f-last">Last name</label>
        <input
          id="f-last"
          name="last_name"
          class="v2-input"
          bind:value={form.last_name}
          onblur={() => (touched.last_name = true)}
          aria-invalid={show('last_name') ? 'true' : undefined}
        />
        {#if show('last_name')}<p class="v2-error">{errors.last_name}</p>{/if}
      </div>
    </div>

    <div class="pair">
      <div class="v2-field">
        <label for="f-email">Email</label>
        <input
          id="f-email"
          name="email"
          class="v2-input"
          type="email"
          bind:value={form.email}
          onblur={() => (touched.email = true)}
          aria-invalid={show('email') ? 'true' : undefined}
        />
        {#if show('email')}
          <p class="v2-error">{errors.email}</p>
        {:else}
          <p class="v2-hint">Has to be unique in this organisation, ignoring capitals.</p>
        {/if}
      </div>
      <div class="v2-field">
        <label for="f-phone">Phone</label>
        <input
          id="f-phone"
          name="phone"
          class="v2-input"
          bind:value={form.phone}
          onblur={() => (touched.phone = true)}
          aria-invalid={show('phone') ? 'true' : undefined}
        />
        {#if show('phone')}<p class="v2-error">{errors.phone}</p>{/if}
      </div>
    </div>

    <div class="v2-field">
      <label for="f-account">Account</label>
      <select id="f-account" name="account" class="v2-input" bind:value={form.account}>
        <option value="">Not linked</option>
        {#each data.accounts as a (a.id)}
          <option value={a.id}>{a.name}</option>
        {/each}
      </select>
      {#if chosenAccount}
        <p class="v2-hint">Also adds them to {chosenAccount.name}'s people.</p>
      {:else if data.account_total > data.accounts.length}
        <p class="v2-hint">
          Showing <span class="v2-num">{data.accounts.length}</span> of
          <span class="v2-num">{data.account_total}</span> accounts.
        </p>
      {:else}
        <p class="v2-hint">Can be left empty and set later.</p>
      {/if}
    </div>

    <MoreDetails problem={Boolean(result?.error)}>
      <div class="pair">
        <div class="v2-field">
          <label for="f-title">Job title</label>
          <input id="f-title" name="title" class="v2-input" bind:value={form.title} />
        </div>
        <div class="v2-field">
          <label for="f-dept">Department</label>
          <input id="f-dept" name="department" class="v2-input" bind:value={form.department} />
        </div>
      </div>

      <div class="v2-field">
        <label for="f-owner">Owner</label>
        <select id="f-owner" name="assigned_to" class="v2-input" bind:value={form.assigned_to}>
          <option value="">Nobody</option>
          {#each data.owners as o (o.id)}
            <option value={o.id}>{o.name}</option>
          {/each}
        </select>
      </div>

      <div class="v2-field">
        <label for="f-org">Company typed in</label>
        <input id="f-org" name="organization" class="v2-input" bind:value={form.organization} />
        <p class="v2-hint">
          Only needed when there is no account to link, an imported record, or a company nobody has
          created yet.
        </p>
      </div>

      <ConsentSelect bind:value={form.marketing_consent} />

      <label class="flag">
        <input type="checkbox" name="do_not_call" bind:checked={form.do_not_call} />
        <span>
          <strong>Do not call</strong>
          <span class="v2-sub">Tick if they have already asked not to be phoned.</span>
        </span>
      </label>
    </MoreDetails>

    <RecordFieldInputs
      fields={data.customFields ?? []}
      typed={result?.values?.custom_fields}
      errors={result?.fieldErrors}
      heading="Details"
    />

    <DuplicateNotice
      module="contacts"
      values={{
        email: form.email,
        phone: form.phone,
        first_name: form.first_name,
        last_name: form.last_name
      }}
    />

    <div class="actions">
      <button class="v2-btn v2-btn-primary" type="submit" disabled={submission.busy}>
        Create contact
      </button>
      <a class="v2-btn" href={resolve('contacts')}>Cancel</a>
    </div>
  </form>
</div>

<style>
  .pair {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
  }
  .flag {
    display: flex;
    gap: 9px;
    align-items: flex-start;
    font-size: 13px;
    margin: 4px 0 18px;
  }
  .flag span {
    display: block;
  }
  .flag .v2-sub {
    display: block;
    font-size: 11.5px;
    margin-top: 2px;
  }
  .actions {
    display: flex;
    align-items: center;
    gap: 9px;
    margin-top: 22px;
    padding-bottom: 40px;
  }
  @media (max-width: 720px) {
    .pair {
      grid-template-columns: 1fr;
    }
  }
</style>
