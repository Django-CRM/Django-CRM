<script lang="ts">
  import { tick, untrack } from 'svelte';
  import { resolve } from '$app/paths';
  import '../../../../app.css';
  import '#lib/v2/styles/v2.css';
  import { enhance } from '#lib/enhance.js';
  import imgLogo from '#lib/assets/images/logo.png';
  import { ArrowLeft, AlertCircle, LogOut } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let isSubmitting = $state(false);
  let nameInput: HTMLInputElement;

  // Seeded from a refused submission, which is what keeps the typed values when
  // the page came back without scripts.
  let orgName = $state(untrack(() => form?.values.org_name ?? ''));
  let vertical = $state(untrack(() => form?.values.vertical ?? ''));
  let business = $derived(data.packs.find((pack) => pack.id === vertical));

  // Prefilled from the browser, then corrected against the server's list. The
  // two vocabularies differ on aliases, so a detected name that the list does
  // not carry has to fall back rather than be selected: a select whose value
  // matches no option submits its first entry, which would put a new org in
  // Africa/Abidjan without anyone choosing it.
  //
  // Starts at UTC so the server-rendered form is correct without JavaScript;
  // the effect below narrows it to the user's own zone once the browser runs.
  let timezone = $state(untrack(() => form?.values.timezone || 'UTC'));

  $effect(() => {
    if (untrack(() => form)) return;
    const detected = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (detected && data.timezones.some((z) => z.name === detected)) timezone = detected;
  });
</script>

<svelte:head>
  <title>Create organisation · BottleCRM</title>
</svelte:head>

<div class="v2-root v2-auth">
  <div class="v2-auth-box">
    <a href={resolve('')} class="v2-auth-brand">
      <img src={imgLogo} alt="" />
      <b>BottleCRM</b>
    </a>

    <div class="v2-auth-card">
      <div class="v2-auth-head">
        <h1>Create your organisation</h1>
        <p>
          It holds your contacts, leads and deals.
          {#if !data.hasOrgs}
            If your team already uses BottleCRM, ask an administrator to invite you instead.
          {/if}
        </p>
      </div>

      <form
        action="/org/new"
        method="POST"
        use:enhance={() => {
          isSubmitting = true;
          return async ({ update, result }) => {
            await update();
            isSubmitting = false;
            if (result.type !== 'failure') return;
            await tick();
            if (form?.nameError) nameInput.focus();
          };
        }}
      >
        <div class="v2-field">
          <label for="org_name">Organisation name</label>
          <input
            type="text"
            id="org_name"
            name="org_name"
            class="v2-input"
            placeholder="e.g. Acme Inc."
            required
            maxlength="100"
            autocomplete="organization"
            bind:value={orgName}
            bind:this={nameInput}
            aria-invalid={form?.nameError ? 'true' : undefined}
            aria-describedby={form?.nameError ? 'org_name_error org_name_hint' : 'org_name_hint'}
            disabled={isSubmitting}
          />
          {#if form?.nameError}
            <p class="v2-error" id="org_name_error" role="alert">{form.nameError}</p>
          {/if}
          <p class="v2-hint" id="org_name_hint">
            Your business name, or your own name if you work alone.
          </p>
        </div>

        <div class="v2-field">
          <label for="timezone">Time zone</label>
          <select
            id="timezone"
            name="timezone"
            class="v2-input"
            bind:value={timezone}
            disabled={isSubmitting}
          >
            {#each data.timezones as zone (zone.name)}
              <option value={zone.name}>{zone.label}</option>
            {/each}
          </select>
        </div>

        {#if data.packs.length > 0}
          <div class="v2-field">
            <label for="vertical">Kind of business (optional)</label>
            <select
              id="vertical"
              name="vertical"
              class="v2-input"
              aria-describedby="vertical_hint"
              bind:value={vertical}
              disabled={isSubmitting}
            >
              <option value="">Not listed</option>
              {#each data.packs as pack (pack.id)}
                <option value={pack.id}>{pack.name}</option>
              {/each}
            </select>
            <p class="v2-hint" id="vertical_hint">
              {#if business}
                {business.description} Adds a starter pipeline, tags, fields and sample records.
              {:else}
                Choose one to start with its pipeline, tags and sample records.
              {/if}
              You can change this later in Settings.
            </p>
          </div>
        {/if}

        {#if form?.error}
          <div class="v2-auth-note v2-auth-note-bad" role="alert" style="margin-bottom:14px">
            <AlertCircle />
            <div>{form.error}</div>
          </div>
        {/if}

        <button type="submit" class="v2-btn v2-btn-primary v2-btn-block" disabled={isSubmitting}>
          {#if isSubmitting}
            <span class="v2-spin"></span>
            <span>Creating…</span>
          {:else}
            <span>Create organisation</span>
          {/if}
        </button>
      </form>
    </div>

    <div class="v2-auth-foot">
      {#if data.hasOrgs}
        <a href={resolve('org')} style="display:inline-flex;align-items:center;gap:5px">
          <ArrowLeft size={13} /> Back to organisations
        </a>
      {:else}
        <!-- Reload, or hovering preloads the page, which signs out. -->
        <a
          href={resolve('logout')}
          data-sveltekit-reload
          style="display:inline-flex;align-items:center;gap:5px"
        >
          <LogOut size={13} /> Sign out
        </a>
        <span class="v2-auth-dot"></span>
        <a href={resolve('account/delete')}>Delete account</a>
      {/if}
    </div>
  </div>
</div>

<style>
  @media (max-width: 768px) {
    .v2-input,
    .v2-btn {
      min-height: 44px;
    }
  }
</style>
