<script lang="ts">
  import { resolve } from '$app/paths';
  /**
   * An article, and where it is in the workflow.
   *
   * Two changes from the mock, both because the real model says so:
   *
   * 1. The crumb printed `solution.id`. That is a UUID, 36 characters of
   *    nothing, in the position where a reader looks for what they are
   *    reading. The status goes there instead.
   * 2. "Related articles" is gone. The mock listed three under that heading
   *    with no stated relation, and nothing in the schema computes one. What
   *    the database does hold is the **tickets this article is filed
   *    against**, which is the same rail pointing the other way: the ticket
   *    page already links here.
   */
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import ConfirmAction from '#lib/v2/components/ConfirmAction.svelte';
  import NextAction from '#lib/v2/components/NextAction.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import { relativeDays, longDate, plural } from '#lib/v2/format.js';
  import {
    SOLUTION_STATUS_LABEL,
    SOLUTION_STATUS_TONE,
    PRIORITY_TONE,
    CASE_STATUS_TONE
  } from '#lib/v2/enums.js';
  import { enhance } from '#lib/enhance.js';
  import { ChevronRight, Eye, EyeOff } from '@lucide/svelte';
  import { isOn } from '#lib/v2/modules.js';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let { article, tickets, hidden_ticket_count, canRelease, canEdit, canDelete } = $derived(data);
  // With Tickets off the API empties the ticket figures, so none are shown.
  let ticketsOn = $derived(isOn(data.modules, 'tickets'));

  /**
   * What is standing between this article and being suggested on tickets,
   * said as the next single step rather than as a description of the state.
   *
   * The action is dropped for anyone who cannot take it. The API answers 403
   *, but the sentence stays, because "an admin has to approve this" is the
   * useful half and the half a writer needs to know.
   */
  let gate = $derived.by(() => {
    if (article.is_published) return null;
    if (article.status === 'approved') {
      return {
        // Without the button, "publishing is the last step" leaves a reader
        // hunting for a control that is not theirs. Naming who does it is the
        // whole value of the sentence for everybody else.
        text: `Approved, but ${ticketsOn ? 'not suggested on tickets' : 'not published'} yet. ${
          canRelease ? 'Publishing is the last step.' : 'An admin has to publish it.'
        }`,
        action: canRelease ? 'Publish' : null,
        form: 'setPublished',
        value: 'true'
      };
    }
    if (article.status === 'reviewed') {
      return {
        text: canRelease
          ? 'Someone has read this. Approving it is what lets it be published.'
          : 'Waiting on an admin to approve it. Until then it stays internal.',
        action: canRelease ? 'Approve' : null,
        form: 'setStatus',
        value: 'approved'
      };
    }
    return {
      text: 'This is a draft. Send it for review when the answer is right: somebody other than you has to approve it before it can be published.',
      action: canEdit ? 'Send for review' : null,
      form: 'setStatus',
      value: 'reviewed'
    };
  });
</script>

<PageHeader title={article.title} record>
  {#snippet crumb()}
    <a href={resolve('solutions')}>Knowledge base</a>
    <ChevronRight size={12} />
    <span>{SOLUTION_STATUS_LABEL[article.status]}</span>
  {/snippet}
  {#snippet sub()}
    {[
      article.author || 'Unknown author',
      `edited ${relativeDays(article.updated_at)}`,
      ...(ticketsOn
        ? [
            article.use_count
              ? `filed on ${article.use_count} ticket${article.use_count === 1 ? '' : 's'}`
              : 'not linked to a ticket yet'
          ]
        : [])
    ].join(' · ')}
  {/snippet}
  {#snippet actions()}
    {#if canEdit}
      <a class="v2-btn" href={resolve(`solutions/${article.id}/edit`)}>Edit</a>
    {/if}
    {#if article.is_published && canRelease}
      <form method="POST" action="?/setPublished" use:enhance>
        <input type="hidden" name="published" value="false" />
        <button class="v2-btn" type="submit">Unpublish</button>
      </form>
    {/if}
    {#if canDelete}
      <!-- Offered only when the API's delete rule admits this caller; the
           DELETE asks the same rule again. -->
      <ConfirmAction
        action="?/delete"
        label="Delete"
        confirmLabel="Delete for good"
        explain="Deletes {article.title} permanently. This cannot be undone."
      />
    {/if}
  {/snippet}
</PageHeader>

<div class="v2-with-rail">
  <div class="v2-main">
    <div class="v2-scroll">
      <div class="v2-pad" style="padding-top:16px;padding-bottom:32px">
        {#if form?.error}
          <p style="color:var(--v2-rust);font-size:var(--v2-text-sm);margin:0 0 14px">
            {form.error}
          </p>
        {/if}

        {#if gate}
          <div style="margin-bottom:20px">
            {#if gate.action}
              <!-- NextAction renders a plain `<button>` with no `type` when it
                   has no `href`, so inside a form it submits. That is the
                   whole mechanism: the component did not need a new prop, and
                   the one place it was a dead button is now the one place it
                   does something. -->
              <form method="POST" action="?/{gate.form}" use:enhance>
                <input
                  type="hidden"
                  name={gate.form === 'setPublished' ? 'published' : 'status'}
                  value={gate.value}
                />
                <NextAction label="Not visible yet" text={gate.text} action={gate.action} />
              </form>
            {:else}
              <NextAction label="Not visible yet" text={gate.text} />
            {/if}
          </div>
        {/if}

        <article
          class="v2-card"
          style="padding:18px 20px;max-width:70ch;font-size:14px;line-height:1.65;white-space:pre-wrap"
        >
          {article.description}
        </article>

        {#if ticketsOn}
          <!-- The tickets this article was filed against. Real rows, and the
               other direction of the link the ticket page already draws. -->
          <div class="v2-label" style="margin:26px 0 10px">
            {tickets.length || hidden_ticket_count ? 'Filed against' : 'Not used yet'}
          </div>
          {#if tickets.length}
            <div class="v2-card" style="overflow:hidden;max-width:70ch">
              {#each tickets as t (t.id)}
                <a
                  href={resolve(`tickets/${t.id}`)}
                  style="display:flex;gap:12px;align-items:center;padding:11px 15px;border-bottom:1px solid var(--v2-line-soft);color:inherit;text-decoration:none"
                >
                  <span style="flex:1;font-size:var(--v2-text-md);min-width:0">{t.name}</span>
                  <Pill tone={CASE_STATUS_TONE[t.status]}>{t.status}</Pill>
                  <Pill tone={PRIORITY_TONE[t.priority]}>{t.priority}</Pill>
                </a>
              {/each}
            </div>
          {:else if !hidden_ticket_count}
            <p class="v2-sub" style="font-size:var(--v2-text-sm);max-width:70ch">
              Nobody has attached this to a ticket. Either the question has stopped being asked, or
              the article is hard to find while somebody is typing a reply.
            </p>
          {/if}

          {#if hidden_ticket_count}
            <!-- The API filters this rail to tickets the reader may open, while
                 the count stays the article's real usage. Saying so is better
                 than a number that quietly means something different per
                 reader. -->
            <p class="v2-sub" style="font-size:var(--v2-text-sm);margin-top:10px;max-width:70ch">
              {hidden_ticket_count}
              {hidden_ticket_count === 1 ? 'other ticket uses' : 'other tickets use'} this article and
              {hidden_ticket_count === 1 ? 'is' : 'are'} not yours to open.
            </p>
          {/if}
        {/if}
      </div>
    </div>
  </div>

  <aside class="v2-rail">
    <div class="v2-label v2-rail-head">Article</div>
    <dl class="v2-kv">
      <dt>Status</dt>
      <dd>
        <Pill tone={SOLUTION_STATUS_TONE[article.status]}>
          {SOLUTION_STATUS_LABEL[article.status]}
        </Pill>
      </dd>
      <dt>Visibility</dt>
      <dd>
        {#if article.is_published}
          <span style="display:inline-flex;gap:5px;align-items:center">
            <Eye size={13} />Published
          </span>
        {:else}
          <span
            style="display:inline-flex;gap:5px;align-items:center"
            style:color={article.awaiting_release ? 'var(--v2-clay)' : 'inherit'}
          >
            <EyeOff size={13} />Internal only
          </span>
        {/if}
      </dd>
      <dt>Author</dt>
      <dd>{article.author || '—'}</dd>
      {#if ticketsOn}
        <dt>Used on</dt>
        <dd class="v2-num">{article.use_count} {plural(article.use_count, 'ticket', 'tickets')}</dd>
      {/if}
      <dt>Written</dt>
      <dd>{longDate(article.created_at)}</dd>
      <dt>Edited</dt>
      <dd>{longDate(article.updated_at)}</dd>
    </dl>

    {#if ticketsOn}
      <div class="v2-label v2-rail-head">How this gets used</div>
      <div class="v2-card" style="padding:11px 12px;font-size:var(--v2-text-sm);line-height:1.55">
        Published articles are offered on the ticket screen while somebody is typing a reply. An
        article nobody has linked to a ticket is usually one that answers a question nobody asked.
      </div>
    {/if}
  </aside>
</div>
