<script lang="ts">
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import AdminsOnly from '#lib/v2/components/automation/AdminsOnly.svelte';
  import ValidationCrumb from '#lib/v2/components/automation/ValidationCrumb.svelte';
  import ValidationEditor from '#lib/v2/components/automation/ValidationEditor.svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();
</script>

{#if data.rule && data.catalogue}
  <!-- Keyed: moving between two rules reuses this page, and the draft is built once. -->
  {#key data.rule.id}
    <ValidationEditor catalogue={data.catalogue} rule={data.rule} {form} />
  {/key}
{:else}
  <PageHeader title="Validation rule">
    {#snippet crumb()}<ValidationCrumb />{/snippet}
  </PageHeader>
  <div class="v2-scroll">
    <div class="v2-pad" style="padding-top:16px"><AdminsOnly what="validation rules" /></div>
  </div>
{/if}
