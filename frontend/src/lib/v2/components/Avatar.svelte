<script lang="ts">
  import { initials } from '#lib/v2/format.js';

  /** `labelled` names the person to a screen reader: for an avatar with no name beside it. */
  let {
    name,
    size = 26,
    labelled = false
  }: { name: string; size?: number; labelled?: boolean } = $props();
</script>

<span
  class="v2-avatar"
  style="width:{size}px;height:{size}px;font-size:{Math.max(12, size * 0.4).toFixed(1)}px"
  title={name}
  role={labelled ? 'img' : undefined}
  aria-label={labelled ? name : undefined}
  aria-hidden={labelled ? undefined : 'true'}
>
  {initials(name)}
</span>
