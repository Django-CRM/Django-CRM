<script lang="ts">
  import { resolve } from '$app/paths';
  import { enhance } from '#lib/enhance.js';
  import RecordHistory from '#lib/v2/components/RecordHistory.svelte';
  import ActionMenu from '#lib/v2/components/ActionMenu.svelte';
  import StatCard from '#lib/v2/components/StatCard.svelte';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import RecordButtons from '#lib/v2/components/RecordButtons.svelte';
  import NextAction from '#lib/v2/components/NextAction.svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import { shortAge, relativeTime } from '#lib/v2/format.js';
  import { PRIORITY_TONE } from '#lib/v2/enums.js';
  import { ChevronRight, Eye, EyeOff, GitBranch, GitMerge, Pencil, Ticket } from '@lucide/svelte';
  import RelatedRecords from '#lib/v2/components/RelatedRecords.svelte';
  import { relatedView } from '#lib/v2/custom-objects.js';
  import { isOn } from '#lib/v2/modules.js';
  import type { PageProps } from './$types';
  import ApprovalPanel from './ApprovalPanel.svelte';
  import ArticlesPanel from './ArticlesPanel.svelte';
  import ClosePanel from './ClosePanel.svelte';
  import Composer from './Composer.svelte';
  import Conversation from './Conversation.svelte';
  import LinkedTickets from './LinkedTickets.svelte';
  import MergePanel from './MergePanel.svelte';
  import MergedFrom from './MergedFrom.svelte';
  import TicketRail from './TicketRail.svelte';
  import TicketViewers from './TicketViewers.svelte';
  import TimePanel from './TimePanel.svelte';
  import { replyingText, type Viewer } from './viewers.js';

  let { data, form }: PageProps = $props();
  let related = $derived(relatedView(data.related));

  let { ticket, canReply } = $derived(data);

  /*
   * Closing a parent takes a confirm step, because it can close other people's
   * tickets. `data.close` is present only when the ticket has children, so an
   * ordinary ticket keeps the one-click Close it always had.
   *
   * The checkbox starts where the org set it
   * (`auto_close_children_on_parent_close`), which is the only place that
   * setting reaches a web user, and the person closing can always move it. It
   * is disabled when nothing linked is open, since there is nothing for a
   * cascade to do.
   */
  let closePanel = $state(false);

  /** Who else has this ticket open, and whether an unsent reply is in the box. */
  let viewers: Viewer[] = $state([]);
  let replying = $state(false);

  /*
   * Parent and child tickets, the same arrangement: the parent picker is a GET
   * form (`?link=1&lq=`), picking a row opens the confirm step, and detaching
   * asks in the page first. Link and detach are offered only where the API
   * says this person may change the ticket (`canReply`, the write rule
   * `link/` takes). The panel shows for a ticket in a tree, a problem ticket,
   * or while the picker is open.
   */
  let inTree = $derived(Boolean(ticket.parent || ticket.child_count > 0 || ticket.is_problem));

  /**
   * The one thing that needs a person right now, said as the state it is.
   * Accent when the ball is in our court, rust when a target has already been
   * missed. Only "needs you" states earn a banner: a ticket waiting on the
   * customer is not blocked on us, so it stays a quiet line below, and a healthy
   * open ticket gets nothing at all.
   *
   * The mock had a `next_action` sentence telling the agent what to do; nothing
   * on `Case` supports inventing that, so this states the situation and stops.
   */
  let alert: { tone: 'accent' | 'rust'; label: string; text: string } | null = $derived.by(() => {
    if (!ticket.is_open) return null;
    if (!ticket.first_response_at) {
      return ticket.first_response_breached
        ? {
            tone: 'rust',
            label: 'First reply overdue',
            text: 'Past its first-reply target and still unanswered. A reply below is the first response. It stops the clock.'
          }
        : {
            tone: 'accent',
            label: 'Needs a first reply',
            text: 'Nobody has replied yet. A reply below is the first response. It is what stops the first-reply clock.'
          };
    }
    // Waiting on the customer is not something we can act on, so it is not a
    // banner. It falls through to the quiet line below.
    if (ticket.status === 'Pending') return null;
    if (!ticket.assignee) {
      return {
        tone: 'accent',
        label: 'No owner',
        text: 'Answered, but nobody owns it. Assign someone so it does not stall between people.'
      };
    }
    return null;
  });

  let waiting = $derived(
    ticket.is_open && ticket.status === 'Pending' && Boolean(ticket.first_response_at)
  );

  /**
   * The three SLA states, in the palette's own terms: rust for missed, clay
   * for the warning band ("aging_status yellow" is exactly what clay is for),
   * and ordinary text for on track. Breached wins, because the two are
   * exclusive server-side and a tie would mean a bug worth seeing as red.
   */
  function slaTone(breached: boolean, atRisk: boolean) {
    if (breached) return 'rust';
    return atRisk ? 'clay' : 'ink';
  }
</script>

<PageHeader title={ticket.name} record>
  {#snippet leading()}
    <!-- Whose ticket this is, at a glance. The account's mark where there is
         one; a ticket glyph where nobody is attached. -->
    {#if ticket.account}
      <Avatar name={ticket.account.name} size={42} />
    {:else}
      <span class="ticket-glyph" aria-hidden="true"><Ticket size={20} /></span>
    {/if}
  {/snippet}
  {#snippet crumb()}
    <a href={resolve('tickets')}>Tickets</a>
    {#if ticket.account}
      <ChevronRight size={12} />
      <a href={resolve(`accounts/${ticket.account.id}`)}>{ticket.account.name}</a>
    {/if}
  {/snippet}
  {#snippet sub()}
    {ticket.case_type ? `${ticket.case_type} · ` : ''}Opened {shortAge(ticket.opened_at)} ago
    {#if ticket.escalation_count > 0}
      · <span style="color:var(--v2-rust)">escalated {ticket.escalation_count}×</span>
    {/if}
  {/snippet}
  {#snippet actions()}
    {#if canReply}
      <a class="v2-btn" href={resolve(`tickets/${ticket.id}/edit`)}><Pencil size={12} />Edit</a>
    {/if}
    {#if data.watchers || canReply || data.canMerge}
      <ActionMenu label="More">
        <!-- Anyone who may open the ticket may watch it. The state is the API's
             `is_current_user_watching`; hidden when that could not be loaded. -->
        {#if data.watchers}
          <li>
            <form
              method="POST"
              action={data.watchers.watching ? '?/unwatch' : '?/watch'}
              use:enhance
            >
              <button aria-pressed={data.watchers.watching}>
                {#if data.watchers.watching}<EyeOff />Unwatch{:else}<Eye />Watch{/if}
              </button>
            </form>
          </li>
        {/if}
        {#if data.canMerge && !data.merge.open}
          <li>
            <a href={resolve(`tickets/${ticket.id}?merge=1`)}><GitMerge />Merge into…</a>
          </li>
        {/if}
        {#if canReply && !inTree && !data.link.open}
          <li>
            <a href={resolve(`tickets/${ticket.id}?link=1`)}><GitBranch />Link parent…</a>
          </li>
        {/if}
      </ActionMenu>
    {/if}
    <!-- Status changes and the close-with-children cascade take the ticket's
         write rule on the server (`comment_permission`); a reader who may not
         reply is not offered them. The API refuses them anyway. -->
    {#if canReply && ticket.is_open}
      <form method="POST" action="?/setStatus" use:enhance style="display:contents">
        {#if ticket.status !== 'Pending'}
          <button class="v2-btn" name="status" value="Pending">Set to pending</button>
        {/if}
        {#if !data.close}
          <button class="v2-btn v2-btn-primary" name="status" value="Closed">Close</button>
        {/if}
      </form>
      <!-- A parent ticket closes through a confirm step, since the same click
           can close tickets belonging to other people. Outside the form above
           so this button never submits it. -->
      {#if data.close && !closePanel}
        <button class="v2-btn v2-btn-primary" type="button" onclick={() => (closePanel = true)}>
          Close
        </button>
      {/if}
    {:else if canReply}
      <form method="POST" action="?/setStatus" use:enhance style="display:contents">
        <button class="v2-btn" name="status" value="New">Reopen</button>
      </form>
    {/if}
  {/snippet}
</PageHeader>
<RecordButtons object="ticket" record={ticket} />

<div class="v2-with-rail">
  <div class="v2-main">
    <div class="v2-pad" style="padding-top:12px;flex:none">
      <div class="v2-stats" style="margin:0">
        <StatCard
          label="Status"
          value={ticket.status}
          detail={ticket.paused_at ? 'Clock paused' : null}
        />
        <StatCard
          label="Priority"
          value={ticket.priority}
          tone={PRIORITY_TONE[ticket.priority] === 'rust' ? 'rust' : 'ink'}
        />
        <StatCard
          label="First reply"
          value={ticket.first_response_at
            ? relativeTime(ticket.first_response_at)
            : ticket.first_response_deadline
              ? `due ${relativeTime(ticket.first_response_deadline)}`
              : 'No target'}
          tone={ticket.first_response_at
            ? 'ink'
            : slaTone(ticket.first_response_breached, ticket.first_response_at_risk)}
        />
        <StatCard
          label={ticket.resolved_at ? 'Resolved' : 'Resolve by'}
          value={ticket.resolved_at
            ? relativeTime(ticket.resolved_at)
            : ticket.resolution_deadline
              ? relativeTime(ticket.resolution_deadline)
              : 'No target'}
          tone={ticket.resolved_at
            ? 'ink'
            : slaTone(ticket.resolution_breached, ticket.resolution_at_risk)}
        />
      </div>
    </div>

    <div class="v2-scroll">
      <div class="v2-pad" style="padding-top:14px;padding-bottom:24px">
        {#if form?.error}
          <p
            class="v2-card"
            style="padding:10px 13px;margin-bottom:16px;color:var(--v2-rust);font-size:var(--v2-text-md)"
          >
            {form.error}
          </p>
        {/if}

        {#if form?.closed}
          <p
            class="v2-card"
            style="padding:10px 13px;margin-bottom:16px;font-size:var(--v2-text-md)"
          >
            {form.closed}
          </p>
        {/if}

        <TicketViewers id={ticket.id} {replying} bind:viewers />

        {#if form?.unmerged}
          <p
            class="v2-card"
            style="padding:10px 13px;margin-bottom:16px;font-size:var(--v2-text-md)"
          >
            {form.unmerged}
          </p>
        {/if}

        {#if form?.detached}
          <p
            class="v2-card"
            style="padding:10px 13px;margin-bottom:16px;font-size:var(--v2-text-md)"
          >
            {form.detached}
          </p>
        {/if}

        {#if data.merge.open}
          <MergePanel {data} />
        {/if}

        {#if closePanel && data.close}
          <ClosePanel {ticket} close={data.close} bind:open={closePanel} />
        {/if}

        {#if alert}
          <div style="margin-bottom:18px">
            <NextAction label={alert.label} text={alert.text} tone={alert.tone} />
          </div>
        {:else if waiting}
          <p class="v2-sub" style="margin:0 0 18px;font-size:var(--v2-text-sm)">
            Waiting on the customer: the first-reply clock is paused while it sits in Pending.
          </p>
        {/if}

        {#if ticket.description}
          <div class="v2-card" style="padding:9px 13px 11px;margin-bottom:12px">
            <div class="v2-label" style="margin-bottom:3px">What was reported</div>
            <div style="font-size:var(--v2-text-md);line-height:1.55;white-space:pre-wrap">
              {ticket.description}
            </div>
          </div>
        {/if}

        {#if data.mergedFrom.length}
          <MergedFrom {data} />
        {/if}

        {#if inTree || data.link.open}
          <LinkedTickets {data} />
        {/if}

        <ApprovalPanel {data} {form} />

        <Conversation {data} />

        {#if canReply}
          <Composer {data} {form} bind:replying />
          {#if replying && replyingText(viewers)}
            <p class="v2-error" style="margin:8px 2px 0">
              {replyingText(viewers)} too. Check with them before you send.
            </p>
          {/if}
        {:else}
          <p class="v2-sub" style="margin-top:18px;font-size:var(--v2-text-sm)">
            You can read this ticket but not reply to it. Ask an admin, or whoever it is assigned
            to.
          </p>
        {/if}

        <div class="after">
          {#if isOn(data.modules, 'timesheet')}
            <TimePanel {data} {form} />
          {/if}

          {#if isOn(data.modules, 'knowledge_base') && (data.articles.length || canReply)}
            <ArticlesPanel {data} {form} />
          {/if}

          <RelatedRecords {related} error={form?.related?.error} />
        </div>
        <RecordHistory object="ticket" record={ticket} />
      </div>
    </div>
  </div>

  <TicketRail {data} />
</div>

<style>
  .after {
    margin-top: 22px;
  }
  /* Identity mark for a ticket that has no account to show a face for. */
  .ticket-glyph {
    display: grid;
    place-items: center;
    width: 42px;
    height: 42px;
    border-radius: 50%;
    background: var(--v2-line-soft);
    border: 1px solid var(--v2-line);
    color: var(--v2-slate);
  }
</style>
