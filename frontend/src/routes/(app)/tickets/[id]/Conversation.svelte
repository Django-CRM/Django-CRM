<script lang="ts">
  /** What the customer and the team have said, oldest first. */
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import MentionBody from '#lib/v2/components/MentionBody.svelte';
  import { shortAge } from '#lib/v2/format.js';
  import { Lock } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data }: Pick<PageProps, 'data'> = $props();

  let conversation = $derived(data.conversation);
</script>

{#if conversation.length === 0}
  <p class="v2-sub" style="margin:0 0 18px;font-size:var(--v2-text-sm)">
    Nothing has been said on this ticket yet. A reply below is the first response. It is what stops
    the first-reply clock.
  </p>
{/if}

{#each conversation as m (m.id)}
  {#if m.direction === 'note'}
    <!-- An internal note is not part of the conversation with the
                 customer, so it does not sit on either side of it. -->
    <div
      class="v2-card"
      style="padding:11px 13px;margin-bottom:14px;border-style:dashed;background:transparent"
    >
      <div
        class="v2-sub"
        style="font-size:var(--v2-text-xs);margin-bottom:5px;display:flex;align-items:center;gap:5px"
      >
        <Lock size={11} />
        <b style="color:var(--v2-ink);font-weight:600">{m.author}</b>
        · internal note · {shortAge(m.at)} ago
      </div>
      <div style="font-size:var(--v2-text-md);line-height:1.55;white-space:pre-wrap">
        <MentionBody body={m.body} people={data.mentionPeople} />
      </div>
    </div>
  {:else}
    <div
      style="display:flex;gap:12px;margin-bottom:14px;{m.direction === 'out'
        ? 'flex-direction:row-reverse'
        : ''}"
    >
      <Avatar name={m.author} size={30} />
      <div
        class="v2-card"
        style="padding:12px 14px;max-width:72%;{m.direction === 'out'
          ? 'background:var(--v2-line-soft)'
          : ''}"
      >
        <div class="v2-sub" style="font-size:var(--v2-text-xs);margin-bottom:5px">
          <b style="color:var(--v2-ink);font-weight:600">{m.author}</b>
          {#if m.kind === 'email'}· email{/if}
          · {shortAge(m.at)} ago
        </div>
        {#if m.subject}
          <div style="font-size:var(--v2-text-sm);font-weight:600;margin-bottom:4px">
            {m.subject}
          </div>
        {/if}
        <!-- The backend reads mentions in comments and notes, never in emails. -->
        <div style="font-size:var(--v2-text-md);line-height:1.55;white-space:pre-wrap">
          {#if m.kind === 'email'}{m.body}{:else}<MentionBody
              body={m.body}
              people={data.mentionPeople}
            />{/if}
        </div>
      </div>
    </div>
  {/if}
{/each}
