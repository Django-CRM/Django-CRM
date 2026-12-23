<script lang="ts">
  /**
   * Validation rules: the saves this organization refuses. Admins only; the
   * API answers a member with a 403, which the load turns into null.
   */
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import SettingsCrumb from '#lib/v2/components/SettingsCrumb.svelte';
  import AdminsOnly from '#lib/v2/components/automation/AdminsOnly.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import { OBJECT_LABELS } from '#lib/v2/automation.js';
  import { ruleState } from '#lib/v2/validation-rules.js';
  import { Plus } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data }: PageProps = $props();
</script>

<PageHeader title="Validation rules">
  {#snippet crumb()}<SettingsCrumb />{/snippet}
  {#snippet sub()}Stop a save and say what is missing or wrong{/snippet}
  {#snippet actions()}
    {#if data.rules}
      <a
        class="v2-btn v2-btn-primary"
        href={resolve(asInternalPath('/settings/validation-rules/new'))}
      >
        <Plus />New rule
      </a>
    {/if}
  {/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad" style="padding-top:12px;padding-bottom:32px">
    {#if !data.rules}
      <AdminsOnly what="validation rules" />
    {:else if !data.rules.length}
      <EmptyState
        title="No rules yet"
        body="A rule stops a record from being saved until it is right: a close date before a deal reaches Negotiation, or a phone number or email on every lead."
      />
    {:else}
      <div class="v2-table-wrap" style="margin-left:0;margin-right:0;overflow-x:auto">
        <table class="v2-table vr-table">
          <thead>
            <tr><th>Rule</th><th>Message</th><th>State</th></tr>
          </thead>
          <tbody>
            {#each data.rules as r (r.id)}
              {@const state = ruleState(r)}
              <tr>
                <td data-m="title">
                  <a
                    class="v2-row-link vr-tap"
                    href={resolve(asInternalPath(`/settings/validation-rules/${r.id}`))}
                  >
                    <div class="v2-table-primary">{r.name}</div>
                    <div class="v2-table-secondary">
                      {OBJECT_LABELS[r.object_key] ?? r.object_key}
                    </div>
                  </a>
                </td>
                <td data-m="meta">{r.message}</td>
                <td data-m="tag"><Pill tone={state.tone}>{state.label}</Pill></td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {/if}
  </div>
</div>

<style>
  .vr-table :global(td) {
    white-space: normal;
  }
  .vr-tap {
    display: block;
    min-height: 32px;
  }
  @media (max-width: 768px) {
    .vr-tap {
      min-height: 44px;
    }
  }
</style>
