<script lang="ts">
  /**
   * Says this person has the ticket open and shows who else does, so two
   * people do not answer one customer. A tab in the background goes on saying
   * so only while it holds an unsent reply.
   */
  import { untrack } from 'svelte';
  import { resolve } from '$app/paths';
  import { Users } from '@lucide/svelte';
  import { viewersText, type Viewer } from './viewers.js';

  let {
    id,
    replying,
    viewers = $bindable([])
  }: { id: string; replying: boolean; viewers?: Viewer[] } = $props();

  const EVERY_MS = 20_000;

  let url = $derived(resolve(`api/tickets/${id}/viewers`));
  let asking: AbortController | undefined;

  async function say(to: string) {
    asking?.abort();
    const mine = (asking = new AbortController());
    try {
      const response = await fetch(to, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ replying }),
        signal: mine.signal
      });
      const body = response.ok ? await response.json() : null;
      if (!mine.signal.aborted) viewers = body?.viewers ?? [];
    } catch {
      if (!mine.signal.aborted) viewers = [];
    }
  }

  $effect(() => {
    const here = url;
    const sayIfSeen = () => {
      if (!document.hidden || replying) void say(here);
    };
    const leave = () => {
      asking?.abort();
      void fetch(here, { method: 'DELETE', keepalive: true }).catch(() => null);
    };
    const timer = setInterval(sayIfSeen, EVERY_MS);
    document.addEventListener('visibilitychange', sayIfSeen);
    window.addEventListener('pageshow', sayIfSeen);
    window.addEventListener('pagehide', leave);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', sayIfSeen);
      window.removeEventListener('pageshow', sayIfSeen);
      window.removeEventListener('pagehide', leave);
      leave();
      viewers = [];
    };
  });

  // At once on opening, and again the moment a reply is started or dropped.
  $effect(() => {
    void replying;
    const here = url;
    untrack(() => void say(here));
  });

  let text = $derived(viewersText(viewers));
</script>

<div role="status">
  {#if text}
    <p class="viewers"><Users size={15} aria-hidden="true" />{text}</p>
  {/if}
</div>

<style>
  .viewers {
    display: flex;
    align-items: center;
    gap: 8px;
    margin: 0 0 16px;
    padding: 10px 13px;
    font-size: var(--v2-text-md);
    color: var(--v2-ink);
    background: color-mix(in srgb, var(--v2-clay) 12%, transparent);
    border: 1px solid color-mix(in srgb, var(--v2-clay) 35%, transparent);
    border-radius: 8px;
    overflow-wrap: anywhere;
  }
  .viewers :global(svg) {
    flex: none;
  }
</style>
