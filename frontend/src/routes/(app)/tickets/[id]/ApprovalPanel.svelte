<script lang="ts">
  /** Approval to close. */
  import { enhance } from '#lib/enhance.js';
  import Pill from '#lib/v2/components/Pill.svelte';
  import { shortAge } from '#lib/v2/format.js';
  import { APPROVAL_STATE_LABEL, APPROVAL_STATE_TONE } from '#lib/v2/enums.js';
  import { approvalView } from './approval.js';
  import { ShieldCheck } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data, form }: Pick<PageProps, 'data' | 'form'> = $props();

  /*
   * Approval to close. Shown when a rule gates this ticket or a request was
   * ever filed on it; every action is gated on a fact the API sent (see
   * `approval.js`), and the API decides again on submit.
   */
  let approval = $derived(
    approvalView(data.approvals, data.approvalRule, {
      canReply: data.canReply,
      isOpen: data.ticket.is_open === true
    })
  );
</script>

{#if approval.show}
  {@const a = approval.latest}
  <!-- Approval to close. Above the time panel: when a rule gates the
               ticket, this is what stands between the agent and Close. -->
  <section class="v2-card approval-panel">
    <div class="approval-head">
      <ShieldCheck size={15} />
      <div class="v2-label">Approval</div>
      {#if a}
        <Pill tone={APPROVAL_STATE_TONE[a.state] ?? 'slate'}>
          {APPROVAL_STATE_LABEL[a.state] ?? a.state}
        </Pill>
      {/if}
    </div>

    {#if data.approvalRule}
      <p class="v2-sub approval-line">
        Closing this ticket needs approval under <b>{data.approvalRule.name}</b>.
      </p>
    {/if}

    {#if approval.failed}
      <p class="v2-sub approval-line">
        The approval requests could not be loaded. Nothing else on this ticket is affected.
      </p>
    {:else if a}
      <p class="v2-sub approval-line">
        Requested by {a.requested_by || 'someone'} · {shortAge(a.created_at)} ago
      </p>
      {#if a.state !== 'pending' && a.decided_at}
        <p class="v2-sub approval-line">
          {APPROVAL_STATE_LABEL[a.state] ?? a.state}{a.approver ? ` by ${a.approver}` : ''} ·
          {shortAge(a.decided_at)} ago
        </p>
      {/if}
      {#if a.rule.name && a.rule.id !== data.approvalRule?.id}
        <p class="v2-sub approval-line">Rule: {a.rule.name}</p>
      {/if}
      {#if a.note}<p class="approval-note">{a.note}</p>{/if}
      {#if a.state === 'rejected' && a.reason}
        <p class="approval-reason"><b>Reason:</b> {a.reason}</p>
      {/if}
      {#if a.is_own_request && a.state === 'pending'}
        <p class="v2-sub approval-line">You asked for this, so another approver must decide it.</p>
      {/if}
    {:else}
      <p class="v2-sub approval-line">No approval requested yet.</p>
    {/if}

    {#if approval.canDecide || approval.canWithdraw || approval.canRequest}
      <div class="approval-actions">
        {#if approval.canDecide}
          <form method="POST" action="?/approveApproval" use:enhance>
            <input type="hidden" name="approval_id" value={a.id} />
            <button class="v2-btn v2-btn-primary">Approve</button>
          </form>
          <details class="approval-more">
            <summary class="v2-btn">Reject</summary>
            <form method="POST" action="?/rejectApproval" use:enhance class="approval-form">
              <input type="hidden" name="approval_id" value={a.id} />
              <div class="v2-field">
                <label for="ap-reason">Reason</label>
                <textarea id="ap-reason" name="reason" class="v2-input" rows="2" required
                ></textarea>
              </div>
              <button class="v2-btn">Reject request</button>
            </form>
          </details>
        {/if}
        {#if approval.canWithdraw}
          <form method="POST" action="?/withdrawApproval" use:enhance>
            <input type="hidden" name="approval_id" value={a.id} />
            <button class="v2-btn">Withdraw request</button>
          </form>
        {/if}
        {#if approval.canRequest}
          <details class="approval-more">
            <summary class="v2-btn">{a ? 'Request again' : 'Request approval'}</summary>
            <form method="POST" action="?/requestApproval" use:enhance class="approval-form">
              <div class="v2-field">
                <label for="ap-note">Note for the approver (optional)</label>
                <textarea id="ap-note" name="note" class="v2-input" rows="2"></textarea>
              </div>
              <button class="v2-btn v2-btn-primary">Send request</button>
            </form>
          </details>
        {/if}
      </div>
    {/if}

    {#if form?.approvalError}
      <p class="v2-error approval-line">{form.approvalError}</p>
    {/if}
  </section>
{/if}

<style>
  .approval-panel {
    margin-bottom: 18px;
    padding: 13px 15px;
  }
  .approval-head {
    display: flex;
    align-items: center;
    gap: 7px;
    flex-wrap: wrap;
  }
  .approval-line {
    font-size: var(--v2-text-sm);
    margin: 8px 0 0;
    overflow-wrap: anywhere;
  }
  .approval-note,
  .approval-reason {
    font-size: var(--v2-text-md);
    margin: 8px 0 0;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  .approval-reason {
    color: var(--v2-rust);
  }
  .approval-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    align-items: flex-start;
    margin-top: 12px;
  }
  /* The summary is the button, as on "Log time". Open, the disclosure takes
     the whole row so its form is not squeezed beside the other buttons. */
  .approval-more > summary {
    list-style: none;
    cursor: pointer;
  }
  .approval-more > summary::-webkit-details-marker {
    display: none;
  }
  .approval-more[open] {
    flex: 1 0 100%;
  }
  .approval-form {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
    margin-top: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--v2-line);
  }
  .approval-form .v2-field {
    width: 100%;
    margin-bottom: 0;
  }
  @media (max-width: 768px) {
    .approval-panel .v2-btn {
      min-height: 44px;
    }
  }
</style>
