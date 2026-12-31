<script lang="ts">
  /** The facts beside the ticket: type, people, files and history. */
  import { resolve } from '$app/paths';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import CustomFieldsCard from '#lib/v2/components/CustomFieldsCard.svelte';
  import { longDate, shortAge } from '#lib/v2/format.js';
  import { Paperclip } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data }: Pick<PageProps, 'data'> = $props();

  let { ticket, contacts, attachments, alsoOpen, activity } = $derived(data);
</script>

<aside class="v2-rail">
  <div class="v2-label v2-rail-head">Ticket</div>
  <dl class="v2-kv">
    <dt>Type</dt>
    <dd>{ticket.case_type ?? 'Not set'}</dd>
    <dt>Assignee</dt>
    <dd>
      {ticket.assignee ?? 'Unassigned'}
      {#if ticket.assignee_count > 1}
        <span class="v2-sub">+{ticket.assignee_count - 1}</span>
      {/if}
    </dd>
    <dt>Opened</dt>
    <dd>{longDate(ticket.opened_at)}</dd>
  </dl>

  <CustomFieldsCard fields={data.customFields} rail />

  {#if ticket.account}
    <div class="v2-label v2-rail-head">Account</div>
    <a
      class="v2-rail-row"
      href={resolve(`accounts/${ticket.account.id}`)}
      style="color:inherit;text-decoration:none"
    >
      <Avatar name={ticket.account.name} size={29} />
      <div>
        <div style="font-size:var(--v2-text-sm);font-weight:550">{ticket.account.name}</div>
        <div class="v2-sub" style="font-size:var(--v2-text-xs)">
          {#if contacts.length === 1}
            Reported by {contacts[0].name}
          {:else if contacts.length > 1}
            {contacts.length} people on this ticket
          {:else}
            Nobody named on this ticket
          {/if}
        </div>
      </div>
    </a>
  {/if}

  {#if contacts.length}
    <div class="v2-label v2-rail-head">People</div>
    {#each contacts as c (c.id)}
      <a
        class="v2-rail-row"
        href={resolve(`contacts/${c.id}`)}
        style="color:inherit;text-decoration:none"
      >
        <Avatar name={c.name} size={26} />
        <div style="font-size:var(--v2-text-sm);font-weight:550">{c.name}</div>
      </a>
    {/each}
  {/if}

  {#if attachments.length}
    <div class="v2-label v2-rail-head">Attachments</div>
    {#each attachments as f (f.id)}
      {#if f.url}
        <!-- A download now, not dead text: the path was always in the payload
               and the rail simply never linked it. -->
        <a
          class="v2-rail-row att"
          href={f.url}
          target="_blank"
          rel="external noreferrer noopener"
          style="color:inherit;text-decoration:none"
        >
          <Paperclip size={13} />
          <div style="font-size:var(--v2-text-sm);font-weight:550;overflow-wrap:anywhere">
            {f.name}
          </div>
        </a>
      {:else}
        <div class="v2-rail-row">
          <Paperclip size={13} />
          <div style="font-size:var(--v2-text-sm);font-weight:550;overflow-wrap:anywhere">
            {f.name}
          </div>
        </div>
      {/if}
    {/each}
  {/if}

  {#if alsoOpen.length}
    <div class="v2-label v2-rail-head">Also open here</div>
    {#each alsoOpen as t (t.id)}
      <a
        class="v2-rail-row"
        href={resolve(`tickets/${t.id}`)}
        style="color:inherit;text-decoration:none"
      >
        <div>
          <div style="font-size:var(--v2-text-sm);font-weight:550;line-height:1.35">{t.name}</div>
          <div class="v2-sub" style="font-size:var(--v2-text-xs)">
            {t.priority} · {shortAge(t.opened_at)} old
          </div>
        </div>
      </a>
    {/each}
  {/if}

  {#if activity.length}
    <div class="v2-label v2-rail-head">History</div>
    {#each activity.slice(0, 8) as a (a.id)}
      <div class="v2-rail-row">
        <div>
          <div style="font-size:var(--v2-text-sm);font-weight:550;line-height:1.35">
            {a.label}
          </div>
          <div class="v2-sub" style="font-size:var(--v2-text-xs)">
            {a.by ?? 'System'} · {shortAge(a.at)} ago
          </div>
        </div>
      </div>
    {/each}
  {/if}
</aside>

<style>
  /* The whole attachment row lifts slightly on hover to read as a download. */
  .att:hover {
    background: var(--v2-hover);
  }
</style>
