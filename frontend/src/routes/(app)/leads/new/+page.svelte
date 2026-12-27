<script lang="ts">
  import ConsentSelect from '#lib/v2/components/ConsentSelect.svelte';
  import { resolve } from '$app/paths';
  /**
   * Adding a lead.
   *
   * A brand-new org cannot add its first lead through the web UI without this
   * page. `/leads` has always rendered a "New lead" button; nothing was ever
   * behind it. See CLAUDE.md, "API Validation & Authorization": the checks
   * below are a courtesy that saves a round trip, not the rule. The
   * serializer runs again on everything that arrives, and a curl request or a
   * stale build reaches it without ever loading this file.
   *
   * Nothing here binds to `org`, `created_by`, or an assigned-by field. Those
   * are server-derived; `createLead` never reads them off the form, and the
   * action below only ever forwards keys named in `EDITABLE_FIELDS`.
   */
  import { tick, untrack } from 'svelte';
  import { enhance } from '#lib/enhance.js';
  import { beginSubmit } from '#lib/v2/submission.js';
  import RecordFieldInputs from '#lib/v2/components/RecordFieldInputs.svelte';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import MoreDetails from '#lib/v2/components/MoreDetails.svelte';
  import DuplicateNotice from '#lib/v2/components/DuplicateNotice.svelte';
  import { LEAD_STATUSES, LEAD_STATUS_LABEL, INDUSTRIES, industryLabel } from '#lib/v2/enums.js';
  import { sourceOptions } from '#lib/v2/lead-sources.js';
  import { money } from '#lib/v2/format.js';
  import { TriangleAlert } from '@lucide/svelte';
  import type { PageProps, SubmitFunction } from './$types';

  let { data, form: result }: PageProps = $props();

  // Seeded from the load once, on purpose: a half-typed form must not be
  // wiped if the page data revalidates underneath it. untrack() says that
  // out loud rather than leaving it as an accident.
  let form = $state(
    untrack(() => ({
      first_name: '',
      last_name: '',
      company_name: '',
      email: '',
      assigned_to: data.defaults.assigned_to,
      job_title: '',
      phone: '',
      website: '',
      status: data.defaults.status,
      source: '',
      source_detail: '',
      source_ref: '',
      marketing_consent: '',
      industry: '',
      opportunity_amount: '',
      description: '',
      // A rejected submit comes back with what was typed. Retyping a dozen
      // fields because one collided is how people learn to distrust a create
      // page.
      ...(untrack(() => result?.values) ?? {})
    }))
  );

  let touched = $state<Record<string, boolean>>({});
  let submitted = $state(false);

  const submission = $state({ busy: false });

  let errors = $derived.by(() => {
    const e: Record<string, string> = {};
    // Mirrors the edit form's own rule: a lead needs a name to be findable,
    // but not both halves of one. Neither half is required by the API
    // itself (Lead.first_name/last_name are both nullable), so this is a UX
    // floor, not the boundary; an empty lead would otherwise save silently
    // and be unfindable in the list a moment later.
    if (!form.first_name.trim() && !form.last_name.trim())
      e.last_name = 'A lead needs a name to be findable. First or last will do.';

    if (form.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email))
      e.email = 'That does not look like an email address.';

    // The exact regex from `flexible_phone_validator`. Extensions like "x123"
    // are rejected by the model, so they are caught here rather than as an
    // opaque whole-form refusal after the save.
    if (form.phone && !/^[\d\s\-()+.]{7,25}$/.test(form.phone))
      e.phone = '7 to 25 characters: digits, spaces, brackets, dots, dashes. No extensions.';

    // `createLead` runs `Number(amount)` and the body is JSON-encoded, and
    // `JSON.stringify` turns `NaN` into `null`. Without this check, typing
    // "abc" would not error, it would silently save as no value at all.
    if (form.opportunity_amount !== '') {
      const n = Number(form.opportunity_amount);
      if (!Number.isFinite(n)) e.opportunity_amount = 'Estimated value has to be a number.';
      else if (n < 0) e.opportunity_amount = 'Estimated value cannot be negative.';
    }

    return e;
  });

  let valid = $derived(Object.keys(errors).length === 0);
  const show = (field: string) => (touched[field] || submitted) && errors[field];

  /**
   * On success the action redirects to the new lead, so there is no success
   * state to render here.
   */
  const check: SubmitFunction = async ({ cancel }) => {
    submitted = true;
    if (!valid) {
      // Send focus to the first field that needs work rather than only
      // colouring it. await tick() matters: on the first submit the
      // aria-invalid attributes do not exist until Svelte flushes, so
      // querying now finds nothing.
      cancel();
      await tick();
      const first: HTMLElement | null = document.querySelector('[aria-invalid="true"]');
      first?.focus();
      return;
    }
    return beginSubmit(submission, cancel);
  };
</script>

<PageHeader title="New lead" center>
  {#snippet crumb()}
    <a href={resolve('leads')}>Leads</a> ›
  {/snippet}
  {#snippet sub()}
    A name is enough to start. The rest can wait.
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
          <div style="font-weight:600">The server refused this lead</div>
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
          <div class="v2-sub" style="margin-top:2px">Nothing has been saved.</div>
        </div>
      </div>
    {/if}

    <div class="v2-pair">
      <div class="v2-field">
        <label for="f-first">First name</label>
        <input
          id="f-first"
          name="first_name"
          class="v2-input"
          bind:value={form.first_name}
          onblur={() => (touched.first_name = true)}
        />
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
          aria-describedby={show('last_name') ? 'e-last' : undefined}
        />
        {#if show('last_name')}<p class="v2-error" id="e-last">{errors.last_name}</p>{/if}
      </div>
    </div>
    <div class="v2-field">
      <label for="f-company">Company</label>
      <input id="f-company" name="company_name" class="v2-input" bind:value={form.company_name} />
    </div>
    <div class="v2-pair">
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
          aria-describedby={show('email') ? 'e-email' : undefined}
        />
        {#if show('email')}<p class="v2-error" id="e-email">{errors.email}</p>{/if}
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
          aria-describedby={show('phone') ? 'e-phone' : undefined}
        />
        {#if show('phone')}<p class="v2-error" id="e-phone">{errors.phone}</p>{/if}
      </div>
    </div>
    <div class="v2-field">
      <label for="f-notes">Notes</label>
      <textarea
        id="f-notes"
        name="description"
        class="v2-input"
        rows="4"
        bind:value={form.description}></textarea>
    </div>

    <MoreDetails problem={Boolean(errors.opportunity_amount || result?.error)}>
      <div class="v2-field">
        <label for="f-owner">Owner</label>
        <select id="f-owner" name="assigned_to" class="v2-input" bind:value={form.assigned_to}>
          <option value="">Unassigned</option>
          {#each data.owners as o (o.id)}
            <option value={o.id}>{o.name}</option>
          {/each}
        </select>
      </div>
      <div class="v2-field">
        <label for="f-jobtitle">Job title</label>
        <input id="f-jobtitle" name="job_title" class="v2-input" bind:value={form.job_title} />
      </div>
      <div class="v2-field">
        <label for="f-website">Website</label>
        <input id="f-website" name="website" class="v2-input" bind:value={form.website} />
      </div>
      <div class="v2-field">
        <label for="f-status">Status</label>
        <select id="f-status" name="status" class="v2-input" bind:value={form.status}>
          {#each LEAD_STATUSES.filter((s) => s !== 'converted') as s (s)}
            <option value={s}>{LEAD_STATUS_LABEL[s]}</option>
          {/each}
        </select>
        <p class="v2-hint">You can convert the lead to a contact and a deal once it is real.</p>
      </div>
      <div class="v2-field">
        <label for="f-source">Source</label>
        <select id="f-source" name="source" class="v2-input" bind:value={form.source}>
          <option value="">Not specified</option>
          {#each sourceOptions(data.sources, form.source) as s (s.key)}
            <option value={s.key}>{s.label}</option>
          {/each}
        </select>
      </div>
      <div class="v2-field">
        <label for="f-source-detail">Sub-source</label>
        <input
          id="f-source-detail"
          name="source_detail"
          class="v2-input"
          maxlength="100"
          placeholder="e.g. Zillow, Spring open day"
          bind:value={form.source_detail}
        />
      </div>
      <div class="v2-field">
        <label for="f-source-ref">Reference</label>
        <input
          id="f-source-ref"
          name="source_ref"
          class="v2-input"
          maxlength="255"
          bind:value={form.source_ref}
        />
        <p class="v2-hint">An ad, listing or campaign id, if the lead came with one.</p>
      </div>
      <ConsentSelect bind:value={form.marketing_consent} />
      <div class="v2-field">
        <label for="f-industry">Industry</label>
        <select id="f-industry" name="industry" class="v2-input" bind:value={form.industry}>
          <option value="">Not specified</option>
          {#each INDUSTRIES as ind (ind)}
            <option value={ind}>{industryLabel(ind)}</option>
          {/each}
        </select>
      </div>
      <div class="v2-field">
        <label for="f-amount">Estimated value</label>
        <input
          id="f-amount"
          name="opportunity_amount"
          class="v2-input v2-num"
          type="number"
          step="any"
          bind:value={form.opportunity_amount}
          onblur={() => (touched.opportunity_amount = true)}
          aria-invalid={show('opportunity_amount') ? 'true' : undefined}
          aria-describedby={show('opportunity_amount') ? 'e-amount' : 'h-amount'}
        />
        {#if show('opportunity_amount')}
          <p class="v2-error" id="e-amount">{errors.opportunity_amount}</p>
        {:else}
          <p class="v2-hint" id="h-amount">
            {Number(form.opportunity_amount) > 0
              ? money(Number(form.opportunity_amount), data.org.currency)
              : 'What the deal would be worth if it lands.'}
          </p>
        {/if}
      </div>
    </MoreDetails>

    <RecordFieldInputs
      fields={data.customFields ?? []}
      typed={result?.values?.custom_fields}
      errors={result?.fieldErrors}
      heading="Details"
    />

    <DuplicateNotice
      module="leads"
      values={{
        email: form.email,
        phone: form.phone,
        first_name: form.first_name,
        last_name: form.last_name,
        company_name: form.company_name
      }}
    />

    <div class="actions">
      <button class="v2-btn v2-btn-primary" type="submit" disabled={submission.busy}>
        Create lead
      </button>
      <a class="v2-btn" href={resolve('leads')}>Cancel</a>
    </div>
  </form>
</div>

<style>
  .actions {
    display: flex;
    align-items: center;
    gap: 9px;
    margin-top: 22px;
  }
</style>
