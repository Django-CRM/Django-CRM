<script lang="ts">
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import AdminsOnly from '#lib/v2/components/automation/AdminsOnly.svelte';
  import ScoringCrumb from '#lib/v2/components/automation/ScoringCrumb.svelte';
  import ScoringEditor from '#lib/v2/components/automation/ScoringEditor.svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();
</script>

{#if data.catalogue}
  <ScoringEditor catalogue={data.catalogue} fields={data.fields} {form} />
{:else}
  <PageHeader title="New scoring rule">
    {#snippet crumb()}<ScoringCrumb />{/snippet}
  </PageHeader>
  <div class="v2-scroll">
    <div class="v2-pad" style="padding-top:16px"><AdminsOnly what="lead scoring" /></div>
  </div>
{/if}
