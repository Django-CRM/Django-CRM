<script lang="ts">
  /**
   * An estimate, and the one irreversible thing a customer can do in this
   * product: accept it.
   *
   * ── ACCEPT IS A DECISION, NOT A CLICK ────────────────────────────────────
   * `PublicEstimateAcceptView` flips status to `Accepted`, stamps
   * `accepted_at`, and there is no undo endpoint. So the page makes it two
   * steps, press, then confirm against the total. Decline is one step,
   * because decline is recoverable by picking up the phone and accept is not.
   *
   * ── THE TWO THINGS THE SERVER NOW CHECKS ─────────────────────────────────
   * Both of these were once frontend-only pretences; they are enforced in the
   * view now, and this page reflects that.
   *
   * 1. EXPIRY. Accepting past `expiry_date` is rejected server-side, so an
   *    expired quote cannot be accepted at its old price even by POSTing the
   *    token directly. The button is hidden past expiry as a courtesy, not as
   *    the control.
   * 2. WHO ACCEPTED. The acceptor's name and email are required and recorded
   *    (with the request IP and user-agent), acceptance authorises an
   *    invoice, and the record of who gave it is now more than "whoever held
   *    the link". They sign as well, by drawing or by typed name. Unless the
   *    organization turned it off, the email is the estimate's own, confirmed
   *    with a code sent there.
   * 3. WHAT WAS ACCEPTED. `version` names the text on this page, so an estimate
   *    edited after it was opened is shown again instead of accepted.
   */
  import { invalidateAll } from '$app/navigation';
  import { enhance } from '#lib/enhance.js';
  import PortalShell from '#lib/v2/components/PortalShell.svelte';
  import PortalLineItems from '#lib/v2/components/PortalLineItems.svelte';
  import { money, longDate } from '#lib/v2/format.js';
  import { DEPOSIT_FOLLOWS, depositOffer } from '#lib/v2/estimates.js';
  import SignatureField from '#lib/v2/components/SignatureField.svelte';
  import { SIGNATURE_HEIGHT, SIGNATURE_WIDTH, strokesPath } from '#lib/v2/signature.js';
  import { Download, CheckCircle2, XCircle, AlertTriangle } from '@lucide/svelte';
  import type { PageProps, SubmitFunction } from './$types';

  let { data, form }: PageProps = $props();

  let est = $derived(data.estimate);
  let token = $derived(data.token);
  let offer = $derived(depositOffer(est.deposit));

  /** null when there is no expiry date; negative once it has passed. */
  let daysToExpiry = $derived.by(() => {
    if (!est.expiry_date) return null;
    const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    return Math.round((startOfDay(new Date(est.expiry_date)) - startOfDay(new Date())) / 86400000);
  });

  let expired = $derived(daysToExpiry !== null && daysToExpiry < 0);

  /** The server's own gate, mirrored so the two cannot drift apart silently. */
  let serverWouldAllow = $derived(['Sent', 'Viewed'].includes(est.status));

  /** Already decided. The page becomes a receipt. */
  let decided = $derived(est.status === 'Accepted' || est.status === 'Declined');

  let confirming = $state(false);
  let submitting = $state(false);
  let acceptedByName = $state('');
  let acceptedByEmail = $state('');
  let signed = $state(false);
  let codeSent = $state(false);
  /** The last answer's error, until they start again. */
  let showProblem = $state(false);
  let code = $state('');
  let complete = $derived(
    signed && (!est.confirm_email || /^\d{6}$/.test(code.replace(/\s/g, '')))
  );

  let addr = $derived(est.client_address || {});
  let addressLines = $derived(
    [addr.line, addr.city, addr.state, addr.postcode, addr.country].filter(Boolean)
  );

  /**
   * Shared enhance handler: reload on completion, close the confirm step only
   * when the server accepted the submission.
   */
  const respond: SubmitFunction = () => {
    submitting = true;
    return async ({ result, update }) => {
      await update();
      submitting = false;
      showProblem = true;
      if (result.type === 'success') confirming = false;
      // Edited since they opened it: show it again before they can accept.
      if (result.type === 'failure' && result.status === 409) {
        confirming = false;
        await invalidateAll();
      }
    };
  };

  function openConfirm() {
    confirming = true;
    showProblem = false;
  }

  /** Nothing is reloaded: the text they are about to sign stays the one they read. */
  const sendCode: SubmitFunction = () => {
    submitting = true;
    return async ({ result, update }) => {
      await update({ reset: false, invalidateAll: false });
      submitting = false;
      showProblem = true;
      if (result.type === 'success') {
        codeSent = true;
        code = '';
      }
    };
  };
</script>

<svelte:head>
  <title>{est.estimate_number} from {est.org.name}</title>
</svelte:head>

<PortalShell>
  <article class="doc">
    <header class="doc-head">
      <div>
        <div class="from">{est.org.name}</div>
        <h1>{est.title}</h1>
        <div class="ref">
          Estimate <span class="v2-num">{est.estimate_number}</span> · issued
          {longDate(est.issue_date)}
        </div>
      </div>
      <!-- A backend download endpoint, not a SvelteKit route: rel="external"
           forces a real navigation (and the file download) rather than a
           client-side one. -->
      <a
        class="v2-btn v2-btn-sm"
        href="/api/public/estimate/{token}/pdf/"
        rel="external"
        aria-label="Download this estimate as a PDF"
      >
        <Download size={13} />PDF
      </a>
    </header>

    <section class="amount">
      <div>
        <div class="amount-label">Total if accepted</div>
        <div class="amount-value v2-num">{money(est.total_amount, est.currency)}</div>
        <div class="amount-sub">
          {#if expired}
            Expired {longDate(est.expiry_date)}
          {:else if daysToExpiry === 0}
            Valid until end of today
          {:else if daysToExpiry !== null}
            Valid until {longDate(est.expiry_date)} · {daysToExpiry}
            {daysToExpiry === 1 ? 'day' : 'days'} left
          {:else}
            No expiry date set
          {/if}
        </div>
      </div>
    </section>

    {#snippet problem()}
      {#if form?.error && showProblem}
        <section class="formerr" role="alert">
          <AlertTriangle size={16} />
          <p>{form.error}</p>
        </section>
      {/if}
    {/snippet}
    {#if !confirming}{@render problem()}{/if}

    <!-- The decision. -->
    {#if decided}
      <section class="decided" class:no={est.status === 'Declined'}>
        {#if est.status === 'Accepted'}<CheckCircle2 size={18} />{:else}<XCircle size={18} />{/if}
        <div>
          <b>{est.status}</b>
          {#if est.status === 'Accepted'}
            <p>
              {est.org.name} has been notified and will raise an invoice for
              {money(est.total_amount, est.currency)}.
              {#if est.deposit}{DEPOSIT_FOLLOWS}{/if}
            </p>
            {#if est.acceptance}
              {@const a = est.acceptance}
              {#if a.signature_kind === 'drawn'}
                <svg
                  class="signature"
                  role="img"
                  aria-label="Signature of {a.name}"
                  viewBox="0 0 {SIGNATURE_WIDTH} {SIGNATURE_HEIGHT}"
                >
                  <path d={strokesPath(a.signature_strokes)} />
                </svg>
              {:else if a.signature_kind === 'typed'}
                <div class="signature-typed">{a.name}</div>
              {/if}
              <p>
                {a.signature_kind ? 'Signed' : 'Accepted'} by {a.name} on {longDate(a.accepted_at)}.
                {#if a.signature_kind}The PDF above is your signed copy.{/if}
                {#if form?.action === 'accepted'}We are emailing you a copy too.{/if}
              </p>
            {/if}
          {:else}
            <p>
              {est.org.name} has been notified. If you declined by mistake, reply to the email this link
              came from. This page cannot undo it.
            </p>
          {/if}
        </div>
      </section>
    {:else if expired}
      <!-- Expired: no accept button. The server enforces this too, so it is a
           closed door, not a hidden one. -->
      <section class="expired">
        <AlertTriangle size={17} />
        <div>
          <b>This estimate has expired</b>
          <p>
            Prices were held until {longDate(est.expiry_date)}. Reply to the email this link came
            from and {est.org.name} can send a current quote.
          </p>
        </div>
      </section>
    {:else if serverWouldAllow}
      <section class="decide">
        {#if !confirming}
          <div class="decide-copy">
            <b>Ready to go ahead?</b>
            <p>Accepting authorises {est.org.name} to invoice you for the amounts above.</p>
            {#if offer}<p>{offer}</p>{/if}
          </div>
          <div class="decide-actions">
            <button class="v2-btn v2-btn-primary" onclick={openConfirm}>
              Accept this estimate
            </button>
            <form method="POST" action="?/decline" use:enhance={respond}>
              <button class="v2-btn" type="submit" disabled={submitting}>Decline</button>
            </form>
          </div>
        {:else}
          <!-- Step two. The total is repeated here on purpose: it is the number
               being agreed to, and it should be under the thumb that agrees. -->
          <!-- Its button is inside the form below. A form of its own, so Enter in
               the code field accepts instead of asking for another code. -->
          <form id="send-code" hidden method="POST" action="?/code" use:enhance={sendCode}></form>
          <form class="confirm" method="POST" action="?/accept" use:enhance={respond}>
            <input type="hidden" name="version" value={est.version} />
            <b>Confirm acceptance of {money(est.total_amount, est.currency)}</b>
            <p>
              This tells {est.org.name} to raise an invoice. It cannot be undone from this page.
            </p>
            {#if offer}<p>{offer}</p>{/if}
            <label class="field">
              <span>Your name</span>
              <input
                name="name"
                bind:value={acceptedByName}
                placeholder="Who is accepting"
                autocomplete="name"
                required
              />
            </label>
            {#if est.confirm_email}
              <div class="code">
                <p>
                  {codeSent
                    ? 'We emailed a 6-digit code to'
                    : 'To confirm it is you, we email a code to'}
                  <b>{est.confirm_email}</b>.
                </p>
                <button class="v2-btn" type="submit" form="send-code" disabled={submitting}>
                  {codeSent ? 'Send a new code' : 'Email me the code'}
                </button>
              </div>
              {#if codeSent}
                <label class="field">
                  <span>Code from the email</span>
                  <input
                    name="code"
                    class="v2-num"
                    bind:value={code}
                    inputmode="numeric"
                    autocomplete="one-time-code"
                    maxlength="7"
                    placeholder="6 digits"
                    required
                  />
                </label>
              {/if}
            {:else}
              <label class="field">
                <span>Your email</span>
                <input
                  name="email"
                  type="email"
                  bind:value={acceptedByEmail}
                  placeholder="name@company.com"
                  autocomplete="email"
                  required
                />
              </label>
            {/if}
            <SignatureField name={acceptedByName} bind:ready={signed} />
            <p class="field-note">
              By signing, you accept this estimate and its terms. {est.org.name} keeps your name, email,
              signature, IP address and browser as the record of who authorised the invoice. You get a
              copy by email.
            </p>
            {@render problem()}
            <div class="decide-actions">
              <button
                class="v2-btn v2-btn-primary"
                type="submit"
                disabled={submitting || !complete}
              >
                {submitting ? 'Accepting…' : 'Sign and accept'}
              </button>
              <button class="v2-btn" type="button" onclick={() => (confirming = false)}>
                Go back
              </button>
            </div>
          </form>
        {/if}
      </section>
    {/if}

    <section class="block">
      <div class="v2-label">Prepared for</div>
      <div class="addr">
        <div class="addr-name">{est.client_name}</div>
        {#each addressLines as line, i (i)}
          <div>{line}</div>
        {/each}
      </div>
    </section>

    {#if est.introduction}
      <!-- The author's own words: text with its line breaks, never markup. -->
      <section class="block">
        <p class="note">{est.introduction}</p>
      </section>
    {/if}

    <section class="block">
      <div class="v2-label">What is included</div>
      <PortalLineItems
        items={est.line_items}
        currency={est.currency}
        subtotal={est.subtotal}
        discountAmount={est.discount_amount}
        discountType={est.discount_type}
        discountValue={est.discount_value}
        taxRate={est.tax_rate}
        taxAmount={est.tax_amount}
        total={est.total_amount}
      />
    </section>

    {#if est.notes}
      <section class="block">
        <div class="v2-label">Notes</div>
        <p class="note">{est.notes}</p>
      </section>
    {/if}

    {#if est.terms}
      <section class="block">
        <div class="v2-label">Terms</div>
        <p class="note">{est.terms}</p>
      </section>
    {/if}

    <footer class="doc-foot">
      <p>Questions? Reply to the email this estimate arrived with.</p>
      {#if est.template?.footer_text}
        <p class="foot-org">{est.template.footer_text}</p>
      {/if}
    </footer>
  </article>
</PortalShell>

<style>
  .doc {
    background: var(--v2-card);
    border: 1px solid var(--v2-line);
    border-radius: var(--v2-radius);
    padding: 30px 32px 26px;
  }
  .doc-head {
    display: flex;
    align-items: flex-start;
    gap: 16px;
    padding-bottom: 22px;
    border-bottom: 1px solid var(--v2-line);
  }
  .doc-head > div:first-child {
    min-width: 0;
  }
  .doc-head .v2-btn {
    flex: none;
    margin-left: auto;
  }
  .from {
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.02em;
    color: var(--v2-slate);
  }
  h1 {
    margin: 4px 0 0;
    font-size: 21.9px;
    font-weight: 640;
    line-height: 1.2;
    letter-spacing: -0.01em;
  }
  .ref {
    margin-top: 5px;
    font-size: 12.5px;
    color: var(--v2-slate);
  }

  .amount {
    margin: 22px 0;
    padding: 18px 20px;
    border: 1px solid var(--v2-line);
    border-radius: 6px;
    background: var(--v2-line-soft);
  }
  .amount-label {
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: var(--v2-slate);
  }
  .amount-value {
    margin-top: 3px;
    font-size: 32px;
    font-weight: 650;
    letter-spacing: -0.02em;
    line-height: 1.1;
  }
  .amount-sub {
    margin-top: 5px;
    font-size: 12.5px;
    color: var(--v2-slate);
  }

  .formerr {
    display: flex;
    gap: 10px;
    align-items: flex-start;
    margin: 0 0 22px;
    padding: 13px 16px;
    border: 1px solid var(--v2-accent-line);
    border-radius: 6px;
    background: var(--v2-accent-soft);
    color: var(--v2-rust);
  }
  .formerr :global(svg) {
    flex: none;
    margin-top: 1px;
  }
  .formerr p {
    margin: 0;
    font-size: 12.5px;
    line-height: 1.5;
  }

  .decide {
    display: flex;
    align-items: center;
    gap: 18px;
    flex-wrap: wrap;
    margin: 22px 0;
    padding: 17px 20px;
    border: 1px solid var(--v2-accent-line);
    border-radius: 6px;
    background: var(--v2-accent-soft);
  }
  .decide-copy b,
  .confirm b {
    font-size: 13.5px;
    font-weight: 640;
  }
  .decide-copy p,
  .confirm p {
    margin: 4px 0 0;
    font-size: 12.5px;
    color: var(--v2-slate);
    line-height: 1.5;
  }
  .decide-actions {
    display: flex;
    gap: 8px;
    margin-left: auto;
    flex: none;
    align-items: center;
  }
  .confirm {
    width: 100%;
  }
  .confirm .decide-actions {
    margin: 14px 0 0;
  }
  .field {
    display: block;
    margin-top: 12px;
    max-width: 320px;
  }
  .field span {
    display: block;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--v2-slate);
    margin-bottom: 4px;
  }
  .field input {
    width: 100%;
    padding: 7px 10px;
    font: inherit;
    font-size: 13px;
    color: var(--v2-ink);
    background: var(--v2-card);
    border: 1px solid var(--v2-line);
    border-radius: 6px;
  }
  .field input:focus {
    outline: 2px solid var(--v2-accent);
    outline-offset: -1px;
  }
  .code {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 14px;
    margin-top: 12px;
  }
  .code p {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .code b {
    font-size: inherit;
    color: var(--v2-ink);
  }
  .code .v2-btn {
    min-height: 44px;
  }
  .confirm .formerr {
    margin: 14px 0 0;
  }
  .confirm .formerr p {
    margin: 0;
    color: inherit;
  }
  .field-note {
    margin: 7px 0 0 !important;
    font-size: 11.5px;
  }

  .decided,
  .expired {
    display: flex;
    gap: 11px;
    align-items: flex-start;
    margin: 22px 0;
    padding: 16px 18px;
    border: 1px solid var(--v2-line);
    border-radius: 6px;
    color: var(--v2-moss);
  }
  .decided.no,
  .expired {
    color: var(--v2-clay);
  }
  .decided :global(svg),
  .expired :global(svg) {
    flex: none;
    margin-top: 1px;
  }
  .decided b,
  .expired b {
    font-size: 13.5px;
    color: var(--v2-ink);
  }
  .decided p,
  .expired p {
    margin: 4px 0 0;
    font-size: 12.5px;
    color: var(--v2-slate);
    line-height: 1.5;
  }

  .signature {
    display: block;
    width: 220px;
    max-width: 100%;
    margin-top: 10px;
    border-bottom: 1px solid var(--v2-line);
  }
  .signature path {
    fill: none;
    stroke: var(--v2-ink);
    stroke-width: 4;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .signature-typed {
    margin-top: 10px;
    padding-bottom: 4px;
    border-bottom: 1px solid var(--v2-line);
    font-family: 'Segoe Script', 'Brush Script MT', cursive;
    font-size: 26px;
    color: var(--v2-ink);
    overflow-wrap: anywhere;
  }

  .block {
    margin-top: 26px;
  }
  .addr {
    margin-top: 7px;
    font-size: 13px;
    line-height: 1.55;
    color: var(--v2-slate);
  }
  .addr-name {
    color: var(--v2-ink);
    font-weight: 500;
  }
  .note {
    margin: 7px 0 0;
    font-size: 13px;
    line-height: 1.55;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }

  .doc-foot {
    margin-top: 30px;
    padding-top: 18px;
    border-top: 1px solid var(--v2-line);
    font-size: 12px;
    color: var(--v2-slate);
    line-height: 1.55;
  }
  .doc-foot p {
    margin: 0;
  }
  .foot-org {
    margin-top: 7px !important;
    font-size: 11px;
  }

  @media (max-width: 560px) {
    .doc {
      padding: 22px 18px 20px;
    }
    .amount-value {
      font-size: 27px;
    }
    .decide-actions {
      margin-left: 0;
      width: 100%;
    }
    .decide-actions .v2-btn {
      flex: 1;
      justify-content: center;
    }
  }
</style>
