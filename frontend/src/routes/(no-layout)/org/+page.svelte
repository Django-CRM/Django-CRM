<script lang="ts">
  import { resolve } from '$app/paths';
  import '../../../app.css';
  import '#lib/v2/styles/v2.css';
  import imgLogo from '#lib/assets/images/logo.png';
  import { AlertCircle, LogOut, Plus, ChevronRight } from '@lucide/svelte';
  import { enhance } from '#lib/enhance.js';
  import type { PageProps } from './$types';

  let { data }: PageProps = $props();
  let orgs = $derived(data.orgs);

  let loading = $state(false);
  let selectedOrgId = $state<string | null>(null);
</script>

<svelte:head>
  <title>Choose organization · BottleCRM</title>
</svelte:head>

<div class="v2-root v2-auth">
  <div class="v2-auth-box">
    <a href={resolve('')} class="v2-auth-brand">
      <img src={imgLogo} alt="" />
      <b>BottleCRM</b>
    </a>

    <div class="v2-auth-card">
      <div class="v2-auth-head">
        <h1>Choose an organization</h1>
        {#if orgs.length}<p>Pick the workspace you'd like to open.</p>{/if}
      </div>

      {#if orgs.length > 0}
        {#each orgs as org (org.id)}
          <form
            method="POST"
            action="?/selectOrg"
            use:enhance={() => {
              loading = true;
              selectedOrgId = org.id;
              return async ({ update }) => {
                await update();
                loading = false;
                selectedOrgId = null;
              };
            }}
          >
            <input type="hidden" name="org_id" value={org.id} />
            <input type="hidden" name="org_name" value={org.name} />
            <button type="submit" class="v2-auth-org" disabled={loading}>
              <span
                class="v2-mark"
                style="width:30px;height:30px;border-radius: 6px;font-size:var(--v2-text-md)"
              >
                {org.name?.slice(0, 1)?.toUpperCase() || '?'}
              </span>
              <span class="v2-auth-org-body">
                <b>{org.name}</b>
                <span class="v2-sub" style="display:block;text-transform:capitalize">
                  {org.role?.toLowerCase() || 'member'}
                </span>
              </span>
              {#if loading && selectedOrgId === org.id}
                <span class="v2-spin"></span>
              {:else}
                <ChevronRight />
              {/if}
            </button>
          </form>
        {/each}

        <a href={resolve('org/new')} class="v2-auth-add">
          <Plus />
          Create new organization
        </a>
      {:else if data.failed}
        <div class="v2-auth-note v2-auth-note-bad" role="alert">
          <AlertCircle />
          <div>
            <b>We couldn't load your organizations</b>
            <div style="font-weight:400;margin-top:2px">
              Nothing is lost. Please try again in a moment.
            </div>
          </div>
        </div>
        <a
          href={resolve('org')}
          data-sveltekit-reload
          class="v2-btn v2-btn-primary v2-btn-block"
          style="margin-top:14px;min-height:44px"
        >
          Try again
        </a>
      {/if}
    </div>

    <div class="v2-auth-foot">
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
    </div>
  </div>
</div>
