<script lang="ts">
  import NextAction from '#lib/v2/components/NextAction.svelte';

  let { what = 'automation rules' }: { what?: string } = $props();
</script>

<NextAction label="Admins only" text="Only an organization admin can see {what}." />
