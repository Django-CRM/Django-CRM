<script lang="ts">
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import AdminsOnly from '#lib/v2/components/automation/AdminsOnly.svelte';
  import ScoringCrumb from '#lib/v2/components/automation/ScoringCrumb.svelte';
  import ScoringEditor from '#lib/v2/components/automation/ScoringEditor.svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();
</script>

{#if data.rule && data.catalogue}
  <!-- Keyed: moving between two rules reuses this page, and the draft is built once. -->
  {#key data.rule.id}
    <ScoringEditor catalogue={data.catalogue} fields={data.fields} rule={data.rule} {form} />
  {/key}
{:else}
  <PageHeader title="Scoring rule">
    {#snippet crumb()}<ScoringCrumb />{/snippet}
  </PageHeader>
  <div class="v2-scroll">
    <div class="v2-pad" style="padding-top:16px"><AdminsOnly what="lead scoring" /></div>
  </div>
{/if}
