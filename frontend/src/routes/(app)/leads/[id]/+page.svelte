<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  /**
   * A lead: a person you are trying to reach and, if it goes well, convert.
   *
   * The page is built around that verb. The header carries the ways to reach
   * them (email, call) beside Edit; a single honest headline says what is in
   * the way of the work when something is; the activity log can be *written to*,
   * because the daily act on a lead is recording that you contacted them.
   *
   * WHAT IS NOT FAKED
   * Conversion is not a dedicated endpoint. It is a PATCH of `status` on the
   * ordinary lead detail URL (see `convertLead`), which runs
   * `convert_lead_to_account` server-side: it creates an Account, a Contact
   * when the lead has an email, and usually an Opportunity. It is a one-way
   * door, the API refuses a repeat conversion. The headline is derived only
   * from fields the model actually has; where the data cannot support a
   * sentence, there is no banner. The duplicate warning is a real query (see
   * `findDuplicates`) and renders only when there is a match.
   */
  import RecordHistory from '#lib/v2/components/RecordHistory.svelte';
  import NextSteps from '#lib/v2/components/NextSteps.svelte';
  import StatCard from '#lib/v2/components/StatCard.svelte';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import RecordButtons from '#lib/v2/components/RecordButtons.svelte';
  import NextAction from '#lib/v2/components/NextAction.svelte';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import DuplicatesPanel from '#lib/v2/components/DuplicatesPanel.svelte';
  import ConfirmAction from '#lib/v2/components/ConfirmAction.svelte';
  import EmailMenu from '#lib/v2/components/EmailMenu.svelte';
  import { mailtoHref } from '#lib/v2/email-templates.js';
  import LogActivity from '#lib/v2/components/LogActivity.svelte';
  import InteractionIcon from '#lib/v2/components/InteractionIcon.svelte';
  import { money, relativeDays, relativeTime, daysSince, shortDate } from '#lib/v2/format.js';
  import { responseTimeText, secondsSince, spanText, whatsappHref } from '#lib/v2/interactions.js';
  import { LEAD_STATUS_LABEL, industryLabel } from '#lib/v2/enums.js';
  import { sourceLabel } from '#lib/v2/lead-sources.js';
  import { campaignRows } from '#lib/v2/campaigns.js';
  import { pointsText } from '#lib/v2/scoring-rules.js';
  import { CONSENT_LABELS, consentProof } from '#lib/v2/marketing-consent.js';
  import { t } from '#lib/terminology.js';
  import { enhance } from '#lib/enhance.js';
  import {
    ChevronRight,
    MessageCircle,
    Phone,
    Pencil,
    Paperclip,
    MessageSquare,
    Sparkles,
    X
  } from '@lucide/svelte';
  import RelatedRecords from '#lib/v2/components/RelatedRecords.svelte';
  import CustomFieldsCard from '#lib/v2/components/CustomFieldsCard.svelte';
  import PersonalDataExport from '#lib/v2/components/PersonalDataExport.svelte';
  import { relatedView } from '#lib/v2/custom-objects.js';
  import { isOn } from '#lib/v2/modules.js';
  import type { PageData, PageProps } from './$types';

  type ActivityEvent = PageData['activity'][number];

  let { data, form }: PageProps = $props();
  let dealsOn = $derived(isOn(data.modules, 'deals'));
  let related = $derived(relatedView(data.related));

  let { lead, activity, duplicates, customFields } = $derived(data);
  /* A contact is made from one or the other, and the API asks for the same. */
  let reachable = $derived(Boolean(lead.email || lead.phone));
  let isConverted = $derived(lead.status === 'converted');
  let firstName = $derived(lead.first_name || 'this lead');
  let fullName = $derived(`${lead.first_name ?? ''} ${lead.last_name ?? ''}`.trim() || 'Lead');

  let note = $state('');
  let saving = $state(false);

  // Notes stay comments; calls and messages are interactions, logged through
  // their own form when the API has them.
  let logLive = $derived(data.interactions.live);
  let composer = $state<'note' | 'log'>('note');
  let logKind = $state('call');
  let composerEl: HTMLElement | undefined = $state();
  let whatsapp = $derived(whatsappHref(lead.phone_e164));
  let waited = $derived(lead.is_unanswered ? spanText(secondsSince(lead.waiting_since)) : '');

  /** Opens the form set to `kind`; the link itself still dials or opens WhatsApp. */
  function startLog(kind: string) {
    if (!logLive) return;
    logKind = kind;
    composer = 'log';
    composerEl?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  // The picked file's name, mirrored out of the input so the composer can show
  // and clear it. `fileInput` is the element itself. A file input's value can
  // only be cleared through the DOM, not by rebinding.
  let fileName = $state('');
  let fileInput: HTMLInputElement | undefined = $state();

  function pickFile(e: Event) {
    fileName = (e.currentTarget as HTMLInputElement).files?.[0]?.name ?? '';
  }
  function clearFile() {
    if (fileInput) fileInput.value = '';
    fileName = '';
  }

  // ── activity feed ──────────────────────────────────────────────────────────
  // Notes, logged calls and messages, files, and the creation. The filter
  // appears once there are two of the first three to choose between.
  let filter = $state<'all' | 'note' | 'interaction' | 'file'>('all');
  let kinds = $derived(
    ['note', 'interaction', 'file'].filter((k) => activity.some((e) => e.type === k))
  );
  let shown = $derived(filter === 'all' ? activity : activity.filter((e) => e.type === filter));
  let newestId = $derived(shown[0]?.id ?? null);

  /**
   * The line under an event: "Attached" for a file, the author where known, then
   * how long ago, joined so no separator dangles when a part is missing.
   */
  function metaFor(e: { type: string; by: string | null; at: string | null }) {
    const parts = [];
    if (e.type === 'file') parts.push('Attached');
    if (e.by) parts.push(e.by);
    parts.push(relativeTime(e.at));
    return parts.join(' · ');
  }

  function dayGroup(iso: string | null) {
    const n = daysSince(iso);
    if (n === 0) return 'Today';
    if (n === 1) return 'Yesterday';
    return shortDate(iso);
  }

  // Interleave day headers so each date is announced once, in order.
  let feed = $derived.by(() => {
    const out: Array<
      | { kind: 'day'; id: string; label: string }
      | { kind: 'event'; id: string; event: ActivityEvent }
    > = [];
    let last = null;
    for (const e of shown) {
      const g = dayGroup(e.at);
      if (g !== last) {
        out.push({ kind: 'day', id: `day-${g}-${e.id}`, label: g });
        last = g;
      }
      out.push({ kind: 'event', id: e.id, event: e });
    }
    return out;
  });

  /**
   * One line, and only where the data can carry it and the lead is still open.
   * Ordered by what stops the work: a lead nobody can reach, then one nobody
   * owns, then one that has gone cold without a first conversation. A converted
   * lead has none of these problems, so it gets no banner. A page that always
   * shouts is a page people stop reading.
   */
  let headline: {
    tone: 'accent' | 'rust';
    label: string;
    text: string;
    action: string | null;
  } | null = $derived.by(() => {
    if (isConverted) return null;
    if (!lead.email && !lead.phone) {
      return {
        tone: 'rust',
        label: 'Cannot reach',
        text: `No email and no phone on this lead, so there is no way to contact ${firstName}. Add one before you can work it.`,
        action: 'Add contact details'
      };
    }
    if (!lead.assigned_to) {
      return {
        tone: 'accent',
        label: 'Needs an owner',
        text: lead.opportunity_amount
          ? `Worth ${money(lead.opportunity_amount, lead.currency)} and nobody owns it. Assign an owner before it goes cold.`
          : 'Nobody owns this lead. Assign an owner so it does not sit unworked.',
        action: 'Assign owner'
      };
    }
    if (waited) {
      return {
        tone: 'accent',
        label: 'Waiting for a reply',
        text: `Waiting ${waited} for a first reply. Call or message ${firstName}, then log it here.`,
        action: null
      };
    }
    if (!lead.last_contacted && (daysSince(lead.created_at) ?? 0) > 7) {
      return {
        tone: 'accent',
        label: 'Never contacted',
        text: `Created ${relativeDays(lead.created_at)} and still never contacted. Reach out, or recycle it.`,
        action: null
      };
    }
    return null;
  });

  /**
   * A website is user-entered and often has no scheme. Prepend https when it is
   * missing; refuse to linkify anything carrying another scheme (a `javascript:`
   * value becomes plain text, never an href).
   */
  function webHref(url: string): string | null {
    const u = String(url).trim();
    if (/^https?:\/\//i.test(u)) return u;
    if (/^[a-z][a-z0-9+.-]*:/i.test(u)) return null;
    return `https://${u}`;
  }
</script>

<PageHeader title="{lead.first_name} {lead.last_name}" record>
  {#snippet leading()}
    <Avatar name={fullName} size={42} />
  {/snippet}
  {#snippet crumb()}
    <a href={resolve('leads')}>{t(data.org?.terminology, 'lead.plural', 'Leads')}</a>
    <ChevronRight size={12} />
    <span>{lead.company_name || 'No company'}</span>
  {/snippet}
  {#snippet sub()}
    {lead.job_title || 'No title recorded'}
  {/snippet}
  {#snippet actions()}
    {#if lead.email}
      <EmailMenu
        email={lead.email}
        templates={data.emailTemplates.templates}
        logAddress={data.emailTemplates.logAddress}
        onopen={() => startLog('email')}
      />
    {/if}
    {#if lead.phone}
      <a class="v2-btn" href="tel:{lead.phone}" onclick={() => startLog('call')}>
        <Phone /><span class="v2-word-wide">Call</span>
      </a>
    {/if}
    {#if whatsapp}
      <a
        class="v2-btn"
        href={whatsapp}
        target="_blank"
        rel="external noreferrer noopener"
        onclick={() => startLog('whatsapp')}
      >
        <MessageCircle /><span class="v2-word-wide">WhatsApp</span>
      </a>
    {/if}
    <a class="v2-btn" href={resolve(`leads/${lead.id}/edit`)}><Pencil />Edit</a>
    {#if data.canDelete}
      <!-- Offered only when the API's delete rule admits this caller; the
           DELETE asks the same rule again. -->
      <ConfirmAction
        action="?/delete"
        label="Delete"
        confirmLabel="Delete"
        explain="Moves {fullName} to the recycle bin for 30 days."
      />
    {/if}
  {/snippet}
</PageHeader>
<RecordButtons object="lead" record={lead} />

<div class="v2-with-rail">
  <div class="v2-main">
    <div class="v2-scroll">
      <div class="v2-pad" style="padding-top:12px;padding-bottom:32px">
        <div class="v2-stats" style="margin-bottom:12px">
          <StatCard
            label="Est. value"
            value={lead.opportunity_amount
              ? money(lead.opportunity_amount, lead.currency)
              : 'Not set'}
          />
          <StatCard
            label="Status"
            value={LEAD_STATUS_LABEL[lead.status]}
            detail={data.stage?.name ?? null}
          />
          {#if lead.score !== null}
            <StatCard label="Score" value={String(lead.score)} />
          {/if}
          <StatCard
            label={waited ? 'Waiting for a reply' : 'Last contacted'}
            value={waited || (lead.last_contacted ? relativeDays(lead.last_contacted) : 'Never')}
            tone={waited || !lead.last_contacted ? 'rust' : 'ink'}
          />
        </div>
        {#if headline}
          <div style="margin-bottom:18px">
            <NextAction
              label={headline.label}
              text={headline.text}
              action={headline.action}
              href={headline.action ? `/leads/${lead.id}/edit` : null}
              tone={headline.tone}
            />
          </div>
        {/if}

        {#if form?.deleteError}
          <p class="v2-error" role="alert" style="margin:0 0 14px">{form.deleteError}</p>
        {/if}
        <DuplicatesPanel
          module="leads"
          id={lead.id}
          canDelete={duplicates.can_delete}
          duplicates={duplicates.duplicates}
        />

        <div class="v2-card" style="padding:9px 14px">
          {#if isConverted}
            <div class="v2-label" style="margin-bottom:8px">Already converted</div>
            <p class="v2-sub" style="margin:0;font-size:var(--v2-text-sm);line-height:1.55">
              {#if dealsOn}
                The account, contact and deal this lead became carry the work now. Converting again
                would build a second deal against the same account, and the API refuses it.
              {:else}
                The account and contact this lead became carry the work now.
              {/if}
            </p>
          {:else}
            <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap">
              <div style="flex:1;min-width:210px">
                <div class="v2-label" style="margin-bottom:1px">Convert</div>
                <p class="v2-sub" style="margin:0;font-size:var(--v2-text-sm);line-height:1.55">
                  {#if dealsOn}
                    Creates an <b style="color:var(--v2-ink)">account</b>, a
                    <b style="color:var(--v2-ink)">contact</b> and one
                    <b style="color:var(--v2-ink)">deal</b>{lead.opportunity_amount
                      ? ` worth ${money(lead.opportunity_amount, lead.currency)}`
                      : ''}. The lead stays linked. This cannot be undone.
                  {:else}
                    Creates an <b style="color:var(--v2-ink)">account</b> and a
                    <b style="color:var(--v2-ink)">contact</b>. The lead stays linked, and there is
                    no endpoint that undoes it.
                  {/if}
                </p>
              </div>
              <form method="POST" action="?/convert" use:enhance>
                <!-- `disabled={!reachable}` is a UX hint that mirrors the
                     server-side guard the backend enforces on this same PATCH.
                     It is not the enforcement: a request that skips this button
                     entirely still meets the same rule server-side. The reason
                     is also rendered as visible text below, not only in
                     `title`: a disabled control is out of the tab order and
                     its title is not announced by assistive tech. -->
                <button
                  class="v2-btn"
                  type="submit"
                  disabled={!reachable}
                  title={reachable
                    ? dealsOn
                      ? 'Creates an account, a contact and an opportunity from this lead'
                      : 'Creates an account and a contact from this lead'
                    : 'Add an email address or a phone number first. The contact is created from it.'}
                >
                  Convert lead
                </button>
                {#if !reachable}
                  <p class="v2-sub" style="margin:4px 0 0;font-size:var(--v2-text-xs)">
                    Add an email address or a phone number first. The contact is created from it.
                  </p>
                {/if}
              </form>
            </div>
          {/if}
        </div>

        {#if form?.converted}
          <div class="v2-card" role="status" style="margin-top:10px;padding:10px 14px">
            <div class="v2-label" style="margin-bottom:6px">Converted</div>
            <p class="v2-sub" style="margin:0 0 8px;font-size:var(--v2-text-sm);line-height:1.55">
              {dealsOn
                ? 'The account, contact and deal are ready.'
                : 'The account and contact are ready.'}
            </p>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <a class="v2-btn" href={resolve(`accounts/${form.account_id}`)}>View account</a>
              {#if form.contact_id}
                <a class="v2-btn" href={resolve(`contacts/${form.contact_id}`)}>View contact</a>
              {/if}
              {#if form.opportunity_id}
                <a class="v2-btn" href={resolve(`pipeline/${form.opportunity_id}`)}>View deal</a>
              {/if}
            </div>
          </div>
        {:else if form?.error}
          <p class="note-err" style="margin-top:10px">{form.error}</p>
        {/if}

        {#if isOn(data.modules, 'tasks')}
          <div style="margin-top:14px">
            <NextSteps
              tasks={data.tasks}
              timeZone={data.org.timezone}
              error={form?.steps?.error ?? null}
            />
          </div>
        {/if}

        {#if lead.description}
          <div class="v2-label" style="margin:16px 0 6px">About</div>
          <div class="v2-card about">{lead.description}</div>
        {/if}

        <RelatedRecords {related} error={form?.related?.error} />

        <div class="act-head">
          <div class="v2-label">Activity</div>
          {#if kinds.length > 1}
            <div class="seg" role="group" aria-label="Filter activity">
              <button aria-pressed={filter === 'all'} onclick={() => (filter = 'all')}>All</button>
              {#if kinds.includes('interaction')}
                <button
                  aria-pressed={filter === 'interaction'}
                  onclick={() => (filter = 'interaction')}
                >
                  Conversations
                </button>
              {/if}
              {#if kinds.includes('note')}
                <button aria-pressed={filter === 'note'} onclick={() => (filter = 'note')}>
                  Notes
                </button>
              {/if}
              {#if kinds.includes('file')}
                <button aria-pressed={filter === 'file'} onclick={() => (filter = 'file')}>
                  Files
                </button>
              {/if}
            </div>
          {/if}
        </div>

        <div class="composer" bind:this={composerEl}>
          {#if logLive}
            <div class="seg composer-switch" role="group" aria-label="Add to the timeline">
              <button aria-pressed={composer === 'note'} onclick={() => (composer = 'note')}>
                Note
              </button>
              <button aria-pressed={composer === 'log'} onclick={() => (composer = 'log')}>
                Log activity
              </button>
            </div>
          {/if}
          {#if composer === 'log' && logLive}
            <LogActivity
              bind:kind={logKind}
              result={form?.activity}
              timeZone={data.org?.timezone}
              oncancel={() => (composer = 'note')}
              onlogged={() => (composer = 'note')}
            />
          {:else}
            <!-- The note composer. `reset: false` plus clearing state by hand on
                 success keeps the box and the binding in step; a failed save
                 keeps the words and the picked file. A file only sends with a
                 note, and the button stays disabled until there is one. -->
            <form
              method="POST"
              action="?/note"
              enctype="multipart/form-data"
              class="note-form"
              use:enhance={() => {
                saving = true;
                return async ({ result, update }) => {
                  saving = false;
                  if (result.type === 'success') {
                    note = '';
                    clearFile();
                  }
                  await update({ reset: false });
                };
              }}
            >
              <textarea
                name="comment"
                rows="2"
                bind:value={note}
                class="note-input"
                placeholder={logLive ? 'Write a note…' : 'Log a call, a reply, what they said…'}
                aria-label="Note"></textarea>
              <div class="note-actions">
                <button
                  class="v2-btn v2-btn-primary"
                  type="submit"
                  disabled={saving || !note.trim()}
                >
                  {saving ? 'Saving…' : 'Add note'}
                </button>
                <label class="v2-btn" class:has-file={fileName}>
                  <Paperclip size={14} />
                  <span class="attach-label">{fileName || 'Attach file'}</span>
                  <input
                    bind:this={fileInput}
                    type="file"
                    name="attachment"
                    onchange={pickFile}
                    hidden
                  />
                </label>
                {#if fileName}
                  <button
                    type="button"
                    class="v2-btn-quiet clear-file"
                    onclick={clearFile}
                    title="Remove file"
                  >
                    <X size={13} />
                  </button>
                {/if}
                {#if form?.message}
                  <span class="note-err">{form.message}</span>
                {/if}
              </div>
            </form>
          {/if}
        </div>

        {#if data.interactions.failed}
          <p class="note-err" style="margin:0 0 12px">
            Calls and messages could not be loaded, so they are missing below.
          </p>
        {/if}
        {#if form?.activity?.deleteError}
          <p class="note-err" role="alert" style="margin:0 0 12px">{form.activity.deleteError}</p>
        {/if}

        <div class="tl">
          {#each feed as row (row.id)}
            {#if row.kind === 'day'}
              <div class="tl-day">{row.label}</div>
            {:else}
              {@const e = row.event}
              <div class="tl-row" class:latest={e.id === newestId}>
                <span class="tl-ico" data-kind={e.type}>
                  {#if e.type === 'file'}<Paperclip size={13} />
                  {:else if e.type === 'status'}<Sparkles size={13} />
                  {:else if e.type === 'interaction'}<InteractionIcon
                      kind={e.kind}
                      direction={e.direction}
                    />
                  {:else}<MessageSquare size={13} />{/if}
                </span>
                <div class="tl-body">
                  {#if e.type === 'interaction'}
                    <div class="tl-text">{e.body}</div>
                    {#if e.detail}<div class="tl-detail">{e.detail}</div>{/if}
                  {:else if e.type === 'file' && e.href}
                    <a
                      class="tl-file"
                      href={resolve(asInternalPath(e.href))}
                      target="_blank"
                      rel="noreferrer noopener"
                    >
                      {e.body}
                    </a>
                  {:else}
                    <div class="tl-text" class:note={e.type === 'note'}>{e.body}</div>
                  {/if}
                  <div class="tl-meta">{metaFor(e)}</div>
                </div>
                {#if e.type === 'interaction' && e.canDelete}
                  <div class="tl-act">
                    <ConfirmAction
                      action="?/deleteActivity"
                      hidden={{ interaction: e.interaction }}
                      label="Delete"
                      confirmLabel="Delete for good"
                      explain="Removes it from every timeline it is on."
                    />
                  </div>
                {/if}
              </div>
            {/if}
          {/each}
          {#if data.interactions.more}
            <p class="v2-sub" style="font-size:var(--v2-text-sm)">
              Showing the latest calls and messages; {data.interactions.more} older ones are not shown.
            </p>
          {/if}
        </div>
        <RecordHistory object="lead" record={lead} />
      </div>
    </div>
  </div>

  <aside class="v2-rail">
    <!-- An em dash where a field is empty. A blank list reads as a page that
         failed to load; "—" reads as a fact nobody has filled in. -->
    <div class="v2-label v2-rail-head">Reach</div>
    <dl class="v2-kv">
      <dt>Email</dt>
      <dd style="font-size:var(--v2-text-sm)">
        {#if lead.email}<a
            href={mailtoHref(
              { to: lead.email, subject: '', body: '' },
              data.emailTemplates.logAddress
            )}
            style="color:inherit"
          >
            {lead.email}
          </a>{:else}Not recorded{/if}
      </dd>
      <dt>Phone</dt>
      <dd class="v2-num" style="font-size:var(--v2-text-sm)">
        {#if lead.phone}<a href="tel:{lead.phone}" style="color:inherit">{lead.phone}</a>{:else}Not
          recorded{/if}
      </dd>
      <dt>Website</dt>
      <dd style="font-size:var(--v2-text-sm)">
        {#if lead.website && webHref(lead.website)}<a
            href={webHref(lead.website)}
            target="_blank"
            rel="external noreferrer noopener"
            style="color:inherit"
          >
            {lead.website}
          </a>{:else}{lead.website || '—'}{/if}
      </dd>
    </dl>

    <div class="v2-label v2-rail-head">Lead</div>
    <dl class="v2-kv">
      {#if lead.score !== null}
        <dt>Score</dt>
        <dd>
          <span class="v2-num">{lead.score}</span>
          {#each data.scoreRules as rule, i (i)}
            <div class="v2-sub" style="overflow-wrap:anywhere">
              {rule.name} <span class="v2-num">{pointsText(rule.points)}</span>
            </div>
          {/each}
        </dd>
      {/if}
      <dt>Stage</dt>
      <dd>
        {#if data.stage}
          <a
            href={resolve(
              asInternalPath(`/leads/board?pipeline=${encodeURIComponent(data.stage.pipeline.id)}`)
            )}
            style="color:inherit"
          >
            {data.stage.name}
          </a>
          <span class="v2-sub">in {data.stage.pipeline.name}</span>
        {:else}—{/if}
      </dd>
      <dt>Owner</dt>
      <dd>{lead.assigned_to || 'Nobody'}</dd>
      <dt>Source</dt>
      <dd>{sourceLabel(data.sources, lead.source) || 'Not recorded'}</dd>
      {#if lead.source_detail}
        <dt>Sub-source</dt>
        <dd>{lead.source_detail}</dd>
      {/if}
      {#if lead.source_ref}
        <dt>Reference</dt>
        <dd class="v2-num" style="font-size:var(--v2-text-sm);overflow-wrap:anywhere">
          {lead.source_ref}
        </dd>
      {/if}
      {#each campaignRows(lead.campaign_tags) as tag (tag.key)}
        <dt>{tag.label}</dt>
        <dd style="overflow-wrap:anywhere">{tag.value}</dd>
      {/each}
      <dt>Marketing</dt>
      <dd>
        {CONSENT_LABELS[lead.marketing_consent] ?? lead.marketing_consent}
        {#if consentProof(lead)}
          <div class="v2-sub" style="overflow-wrap:anywhere">{consentProof(lead)}</div>
        {/if}
      </dd>
      <dt>Industry</dt>
      <dd>{industryLabel(lead.industry) || '—'}</dd>
    </dl>

    <CustomFieldsCard fields={customFields} rail />

    <div class="v2-label v2-rail-head">Timeline</div>
    <dl class="v2-kv">
      {#if lead.first_response_at}
        <dt>First reply</dt>
        <dd>
          {responseTimeText(lead)}{lead.first_response_by ? ` by ${lead.first_response_by}` : ''}
        </dd>
      {/if}
      {#if lead.last_enquiry_at}
        <dt>Last enquiry</dt>
        <dd>{relativeDays(lead.last_enquiry_at)}</dd>
      {/if}
      <dt>Created</dt>
      <dd>{relativeDays(lead.created_at)}</dd>
    </dl>
    {#if data.isAdmin}<PersonalDataExport object="lead" id={lead.id} />{/if}
  </aside>
</div>

<style>
  .about {
    padding: 9px 14px;
    font-size: var(--v2-text-md);
    line-height: 1.6;
    white-space: pre-wrap;
  }
  .note-form {
    margin-bottom: 22px;
  }
  .note-input {
    width: 100%;
    padding: 9px 11px;
    font: inherit;
    font-size: var(--v2-text-md);
    color: var(--v2-ink);
    background: var(--v2-card);
    border: 1px solid var(--v2-control);
    border-radius: 6px;
    resize: vertical;
    line-height: 1.5;
  }
  .note-input:focus {
    outline: 2px solid var(--v2-accent);
    outline-offset: -1px;
  }
  .note-actions {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-top: 8px;
    flex-wrap: wrap;
  }
  /* Beside the box while there is width for it, so writing costs one row. */
  @media (min-width: 1000px) {
    .note-form {
      display: flex;
      align-items: flex-end;
      gap: 8px;
    }
    .note-form .note-input {
      flex: 1;
    }
    .note-form .note-actions {
      margin-top: 0;
    }
  }
  /* The attach control is a label wrapping a hidden input, so the whole chip is
     the click target. */
  .note-actions label {
    cursor: pointer;
  }
  .note-actions .attach-label {
    max-width: 190px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .note-actions .has-file {
    border-color: var(--v2-slate);
    color: var(--v2-ink);
  }
  .clear-file {
    padding: 5px 7px;
  }
  .note-err {
    color: var(--v2-rust);
    font-size: var(--v2-text-sm);
  }

  /* ── activity ─────────────────────────────────────────────────────────── */
  .act-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin: 16px 0 8px;
  }
  .seg {
    display: flex;
    border: 1px solid var(--v2-line);
    border-radius: 6px;
    overflow: hidden;
    flex: none;
  }
  .seg button {
    padding: 4px 11px;
    font: inherit;
    font-size: var(--v2-text-sm);
    color: var(--v2-slate);
    background: var(--v2-card);
    border: 0;
    cursor: pointer;
  }
  .seg button + button {
    border-left: 1px solid var(--v2-line);
  }
  .seg button[aria-pressed='true'] {
    color: var(--v2-ink);
    background: var(--v2-hover);
    font-weight: 600;
  }
  .act-head {
    flex-wrap: wrap;
  }
  .composer {
    margin-bottom: 14px;
  }
  .composer .note-form {
    margin-bottom: 0;
  }
  .composer-switch {
    display: inline-flex;
    margin-bottom: 8px;
  }
  .tl-detail {
    font-size: var(--v2-text-sm);
    line-height: 1.5;
    color: var(--v2-ink);
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    margin-top: 2px;
  }
  .tl-act {
    margin-left: auto;
  }
  @media (max-width: 768px) {
    .seg button {
      min-height: 40px;
      padding: 6px 12px;
    }
  }

  .tl-day {
    font-size: var(--v2-text-xs);
    font-weight: 650;
    letter-spacing: 0.02em;
    color: var(--v2-slate);
    margin: 14px 0 9px;
  }
  .tl-day:first-child {
    margin-top: 0;
  }
  .tl-row {
    display: flex;
    gap: 11px;
    align-items: flex-start;
    padding-bottom: 10px;
  }
  /* A small icon chip instead of a bare dot: the kind of event is legible at a
     glance, which is the whole point of a mixed feed. */
  .tl-ico {
    flex: none;
    width: 26px;
    height: 26px;
    border-radius: 50%;
    display: grid;
    place-items: center;
    background: var(--v2-line-soft);
    border: 1px solid var(--v2-line);
    color: var(--v2-slate);
    margin-top: 1px;
  }
  .tl-row.latest .tl-ico {
    background: var(--v2-ink);
    border-color: var(--v2-ink);
    color: var(--v2-paper);
  }
  .tl-body {
    min-width: 0;
    padding-top: 3px;
  }
  .tl-text {
    font-size: var(--v2-text-md);
    line-height: 1.5;
    color: var(--v2-ink);
  }
  .tl-file {
    display: inline-flex;
    font-size: var(--v2-text-md);
    font-weight: 550;
    color: var(--v2-ink);
    text-decoration: none;
    overflow-wrap: anywhere;
  }
  .tl-file:hover {
    text-decoration: underline;
  }
  .tl-meta {
    font-size: var(--v2-text-xs);
    color: var(--v2-slate);
    margin-top: 2px;
    overflow-wrap: anywhere;
  }
</style>
