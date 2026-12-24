<script lang="ts">
  /**
   * Lead scoring: the rules that give each lead its points. Admins only; the
   * API answers a member with a 403, which the load turns into null.
   */
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import SettingsCrumb from '#lib/v2/components/SettingsCrumb.svelte';
  import AdminsOnly from '#lib/v2/components/automation/AdminsOnly.svelte';
  import EmptyState from '#lib/v2/components/EmptyState.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import { pointsText } from '#lib/v2/scoring-rules.js';
  import { ruleState } from '#lib/v2/validation-rules.js';
  import { Plus } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data }: PageProps = $props();
</script>

<PageHeader title="Lead scoring">
  {#snippet crumb()}<SettingsCrumb />{/snippet}
  {#snippet sub()}Give leads points, so the best ones come first{/snippet}
  {#snippet actions()}
    {#if data.rules}
      <a
        class="v2-btn v2-btn-primary"
        href={resolve(asInternalPath('/settings/scoring-rules/new'))}
      >
        <Plus />New rule
      </a>
    {/if}
  {/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad" style="padding-top:12px;padding-bottom:32px">
    {#if !data.rules}
      <AdminsOnly what="lead scoring" />
    {:else if !data.rules.length}
      <EmptyState
        title="No rules yet"
        body="A rule adds points to every lead it fits, such as 20 for a referral, or takes some away. The points add up to the lead's score, which you can sort the lead list by."
      />
    {:else}
      <div class="v2-table-wrap" style="margin-left:0;margin-right:0;overflow-x:auto">
        <table class="v2-table vr-table">
          <thead>
            <tr><th>Rule</th><th class="v2-r">Points</th><th>State</th></tr>
          </thead>
          <tbody>
            {#each data.rules as r (r.id)}
              {@const state = ruleState(r)}
              <tr>
                <td data-m="title">
                  <a
                    class="v2-row-link vr-tap"
                    href={resolve(asInternalPath(`/settings/scoring-rules/${r.id}`))}
                  >
                    <div class="v2-table-primary">{r.name}</div>
                  </a>
                </td>
                <td class="v2-r v2-num" data-m="meta">{pointsText(r.points)}</td>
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
