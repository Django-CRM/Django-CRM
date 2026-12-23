<script lang="ts">
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import AdminsOnly from '#lib/v2/components/automation/AdminsOnly.svelte';
  import ValidationCrumb from '#lib/v2/components/automation/ValidationCrumb.svelte';
  import ValidationEditor from '#lib/v2/components/automation/ValidationEditor.svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();
</script>

{#if data.catalogue}
  <ValidationEditor catalogue={data.catalogue} {form} />
{:else}
  <PageHeader title="New validation rule">
    {#snippet crumb()}<ValidationCrumb />{/snippet}
  </PageHeader>
  <div class="v2-scroll">
    <div class="v2-pad" style="padding-top:16px"><AdminsOnly what="validation rules" /></div>
  </div>
{/if}
