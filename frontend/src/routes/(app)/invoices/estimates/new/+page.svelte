<script lang="ts">
  import { resolve } from '$app/paths';
  import type { FormBody } from '#lib/api-helpers.js';
  import type { components } from '#lib/api-schema.js';
  /**
   * New estimate.
   *
   * The invoice builder's shape with an estimate's fields: a validity date
   * instead of payment terms, an optional deal link, no shipping (the model
   * has none), and terms alongside the notes. The line-item card and the
   * totals ladder are the invoice builder's own (`LineItemsEditor`,
   * `#lib/v2/line-items.js`), so the two previews cannot drift apart.
   *
   * THE SERVER IS THE AUTHORITY ON THE MONEY. Everything computed here is a
   * preview of what `Estimate.recalculate_totals()` decides on save. The
   * number, public token, status (always Draft), org and creator are the
   * server's to derive and are not asked for.
   *
   * Opened from a deal (`?opportunity=<id>`) the form starts from that deal:
   * its account, currency, name, first contact the caller may open, and its
   * lines. Everything stays editable, and the API checks the account, contact
   * and deal against what this caller may open when it saves.
   */
  import { enhance } from '#lib/enhance.js';
  import { untrack } from 'svelte';
  import QuickAdd from '#lib/v2/components/QuickAdd.svelte';
  import RecordFieldInputs from '#lib/v2/components/RecordFieldInputs.svelte';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import SectionTabs from '#lib/v2/components/SectionTabs.svelte';
  import PortalLineItems from '#lib/v2/components/PortalLineItems.svelte';
  import LineItemsEditor from '#lib/v2/components/LineItemsEditor.svelte';
  import { CURRENCY_CODES } from '#lib/constants/filters.js';
  import {
    blankLine,
    documentDiscountError,
    documentTotals,
    lineDiscountError,
    lineTotals,
    linePayload,
    num,
    taxRateError
  } from '#lib/v2/line-items.js';
  import { addDays, todayIn } from '#lib/v2/dates.js';
  import { numberPattern } from '#lib/v2/document-numbers.js';
  import { isOn } from '#lib/v2/modules.js';
  import { isOrgAdmin } from '#lib/admin.js';
  import { money } from '#lib/v2/format.js';
  import { BILLING_TYPE_LABEL } from '#lib/v2/projects.js';
  import {
    DEPOSIT_ROUNDS_TO_ZERO,
    INTRODUCTION_MAX,
    PROJECT_BILLING_TYPES,
    depositAmount,
    depositOffer,
    depositPercentError,
    proposalFields
  } from '#lib/v2/estimates.js';
  import type { Figure } from '#lib/v2/line-items.js';
  import type { PageProps } from './$types';

  type Schemas = components['schemas'];

  let { data, form }: PageProps = $props();

  const CURRENCIES = CURRENCY_CODES.filter((c) => c.value);
  // The org's day: a UTC date is yesterday for a morning east of UTC.
  const today = untrack(() => todayIn(data.org.timezone));
  const in30 = addDays(today, 30);

  /*
   * The starting values, read once. A prefill naming a record the pickers do
   * not offer (not visible to this caller, or inactive) starts empty instead,
   * so the form never submits an id the person cannot see on screen.
   */
  const start = untrack(() => {
    const p = data.prefill;
    const account = p && data.accounts.some((a) => a.id === p.account_id) ? p.account_id : '';
    const contact =
      (p?.contact_ids ?? []).find((id: string) =>
        data.contacts.some((c) => c.id === id && (!c.account_id || c.account_id === account))
      ) ?? '';
    const deal =
      p &&
      data.deals.some(
        (d) => d.id === p.opportunity_id && (!d.account_id || d.account_id === account)
      )
        ? p.opportunity_id
        : '';
    return {
      account,
      contact,
      deal,
      currency:
        p?.currency && CURRENCIES.some((c) => c.value === p.currency)
          ? p.currency
          : data.org?.currency || 'USD',
      title: p?.title ?? '',
      items: p?.items?.length ? p.items : [blankLine()]
    };
  });

  let accountId = $state(start.account);
  let contactId = $state(start.contact);
  let dealId = $state(start.deal);
  let currency = $state(start.currency);
  let title = $state(start.title);
  let issueDate = $state(today);
  let expiryDate = $state(in30);
  let discountType = $state('');
  let discountValue = $state(0);
  let taxRate = $state(0);
  let notes = $state('');
  let terms = $state('');
  let items = $state(start.items);
  let introduction = $state('');
  let depositPercent: Figure = $state(null);
  let startProject = $state(false);
  let billingType = $state('fixed_fee');
  let projectsOn = $derived(isOn(data.modules, 'projects'));
  /* Starting a project on acceptance is an admin's call; the API refuses anyone else. */
  let isAdmin = $derived(isOrgAdmin(data));

  /* Made from this form, offered beside the loaded ones. */
  let addedAccounts = $state<(typeof data.accounts)[number][]>([]);
  let addedContacts = $state<(typeof data.contacts)[number][]>([]);
  let accounts = $derived([...addedAccounts, ...data.accounts]);

  /* The invoice builder's rule: a contact bound to another account is a 400. */
  let contactOptions = $derived(
    [...addedContacts, ...data.contacts].filter((c) => !c.account_id || c.account_id === accountId)
  );
  /* Deals on this account, plus deals with no account. */
  let dealOptions = $derived(data.deals.filter((d) => !d.account_id || d.account_id === accountId));

  let usableLines = $derived(lineTotals(items).usable);
  let totals = $derived(
    documentTotals({ lines: usableLines, discountType, discountValue, taxRate })
  );

  let datesBackwards = $derived(
    Boolean(expiryDate) && Boolean(issueDate) && expiryDate < issueDate
  );

  /* The API's discount bounds, checked before it is asked (it refuses them too). */
  let discountError = $derived(documentDiscountError(discountType, discountValue, totals.subtotal));
  let taxError = $derived(taxRateError(taxRate));
  /* Only a line started from the deal carries a discount of its own. */
  let linesOk = $derived(!usableLines.some(lineDiscountError));
  let depositError = $derived(depositPercentError(depositPercent));
  let deposit = $derived(
    depositAmount({
      subtotal: totals.subtotal,
      discountAmount: totals.discountAmount,
      taxRate,
      percent: depositPercent
    })
  );
  /* A deposit that rounds to 0.00 drafts no invoice, so the client is promised none. */
  let depositLine = $derived(
    deposit && deposit.total > 0
      ? depositOffer({ percent: depositPercent, amount: deposit.total, currency })
      : null
  );

  let ready = $derived(
    Boolean(accountId) &&
      Boolean(contactId) &&
      Boolean(title.trim()) &&
      usableLines.length > 0 &&
      !datesBackwards &&
      !discountError &&
      !taxError &&
      !depositError &&
      linesOk
  );

  /* True from submit until the response lands. The button lives outside the
     form and stays live otherwise, so a second press during a slow save
     posts the estimate twice and creates two of them. */
  let saving = $state(false);

  /** The builder as the API body; only what `EstimateCreateSerializer` accepts. */
  let payload = $derived.by(() => {
    const body: FormBody<Schemas['EstimateBodyRequest']> = {
      title: title.trim(),
      account_id: accountId,
      contact_id: contactId,
      currency,
      issue_date: issueDate,
      line_items: linePayload(usableLines),
      ...proposalFields({
        introduction,
        depositPercent,
        startProject,
        billingType,
        projectsOn,
        isAdmin
      })
    };
    if (dealId) body.opportunity_id = dealId;
    if (expiryDate) body.expiry_date = expiryDate;
    if (discountType) {
      body.discount_type = discountType;
      body.discount_value = num(discountValue);
    }
    if (num(taxRate)) body.tax_rate = num(taxRate);
    if (notes.trim()) body.notes = notes.trim();
    if (terms.trim()) body.terms = terms.trim();
    return body;
  });

  function accountChanged() {
    if (!contactOptions.some((c) => c.id === contactId)) contactId = '';
    if (!dealOptions.some((d) => d.id === dealId)) dealId = '';
  }
</script>

<PageHeader title="New estimate">
  {#snippet sub()}
    Nothing is sent until you send it. Saving leaves it as a draft
  {/snippet}
  {#snippet actions()}
    <a class="v2-btn" href={resolve('invoices/estimates')}>Cancel</a>
    <button
      type="submit"
      form="estimate-form"
      class="v2-btn v2-btn-primary"
      disabled={!ready || saving}
    >
      {saving ? 'Saving…' : 'Save as draft'}
    </button>
  {/snippet}
</PageHeader>

<SectionTabs set="invoices" />

{#if form?.error}
  <div class="v2-pad" style="padding-top:12px">
    <p class="new-error" role="alert">{form.error}</p>
  </div>
{/if}

<form
  id="estimate-form"
  method="POST"
  action="?/create"
  use:enhance={({ cancel }) => {
    if (saving) return cancel();
    saving = true;
    return async ({ update }) => {
      await update();
      saving = false;
    };
  }}
>
  <input type="hidden" name="payload" value={JSON.stringify(payload)} />
</form>

<div class="v2-scroll">
  <div class="v2-pad" style="padding-top:18px;padding-bottom:32px">
    <div class="v2-split">
      <div>
        <div class="v2-card" style="padding:16px 18px">
          <div class="v2-label" style="margin-bottom:12px">Who and when</div>

          <div class="grid2">
            <div>
              <label class="f">
                <span>Account</span>
                <select bind:value={accountId} onchange={accountChanged}>
                  <option value="">Choose an account</option>
                  {#each accounts as a (a.id)}
                    <option value={a.id}>{a.name}</option>
                  {/each}
                </select>
              </label>
              <QuickAdd
                kind="account"
                onadded={(row) => {
                  addedAccounts.push(row);
                  accountId = row.id;
                  accountChanged();
                }}
              />
            </div>

            <div>
              <label class="f">
                <span>Contact</span>
                <select bind:value={contactId} disabled={!accountId}>
                  <option value="">
                    {accountId ? 'Choose a contact' : 'Pick an account first'}
                  </option>
                  {#each contactOptions as c (c.id)}
                    <option value={c.id}>
                      {c.name}{c.account_name ? ` · ${c.account_name}` : ''}
                    </option>
                  {/each}
                </select>
              </label>
              {#if accountId}
                <QuickAdd
                  kind="contact"
                  account={accountId}
                  onadded={(row) => {
                    addedContacts.push({ ...row, account_id: accountId, account_name: '' });
                    contactId = row.id;
                  }}
                />
              {/if}
            </div>

            <label class="f">
              <span>Title</span>
              <input bind:value={title} placeholder="What this estimate covers" required />
            </label>

            {#if isOn(data.modules, 'deals')}
              <label class="f">
                <span>Deal <span class="opt">(optional)</span></span>
                <select bind:value={dealId} disabled={!accountId}>
                  <option value="">No deal</option>
                  {#each dealOptions as d (d.id)}
                    <option value={d.id}>{d.name}</option>
                  {/each}
                </select>
              </label>
            {/if}

            <label class="f">
              <span>Issue date</span>
              <input type="date" bind:value={issueDate} />
            </label>

            <label class="f">
              <span>Valid until</span>
              <input type="date" bind:value={expiryDate} min={issueDate} />
            </label>

            <label class="f">
              <span>Currency</span>
              <select bind:value={currency}>
                {#each CURRENCIES as c (c.value)}
                  <option value={c.value}>{c.label}</option>
                {/each}
              </select>
            </label>
          </div>

          {#if datesBackwards}
            <p class="warn" role="alert">The estimate cannot expire before it is issued.</p>
          {/if}
        </div>

        <div class="v2-card" style="padding:16px 18px;margin-top:14px">
          <label class="f">
            <span>Introduction <span class="opt">(optional)</span></span>
            <textarea
              rows="5"
              maxlength={INTRODUCTION_MAX}
              bind:value={introduction}
              placeholder="What you will do and why. Shown above the lines"></textarea>
          </label>
        </div>

        <LineItemsEditor bind:items products={data.products} {currency} />

        <div class="v2-card" style="padding:16px 18px;margin-top:14px">
          <div class="v2-label" style="margin-bottom:12px">Adjustments</div>
          <div class="grid2">
            <label class="f">
              <span>Discount</span>
              <select bind:value={discountType}>
                <option value="">None</option>
                <option value="PERCENTAGE">Percentage</option>
                <option value="FIXED">Fixed amount</option>
              </select>
            </label>
            {#if discountType}
              <label class="f">
                <span>{discountType === 'PERCENTAGE' ? 'Percent off' : 'Amount off'}</span>
                <input
                  type="number"
                  min="0"
                  max={discountType === 'PERCENTAGE' ? 100 : undefined}
                  step="0.01"
                  bind:value={discountValue}
                  aria-invalid={Boolean(discountError)}
                />
                {#if discountError}
                  <small class="field-err" role="alert">{discountError}</small>
                {/if}
              </label>
            {/if}
            <label class="f">
              <span>Tax rate %</span>
              <input
                type="number"
                min="0"
                max="100"
                step="0.01"
                bind:value={taxRate}
                aria-invalid={Boolean(taxError)}
              />
              {#if taxError}
                <small class="field-err" role="alert">{taxError}</small>
              {/if}
            </label>
          </div>
          <p class="hint">Tax applies to the subtotal after the discount.</p>
        </div>

        <div class="v2-card" style="padding:16px 18px;margin-top:14px">
          <div class="v2-label" style="margin-bottom:12px">When the client accepts</div>
          <div class="beside">
            <label class="f">
              <span>Deposit on acceptance %</span>
              <input
                type="number"
                min="0"
                max="100"
                step="0.01"
                placeholder="No deposit"
                bind:value={depositPercent}
                aria-invalid={Boolean(depositError)}
                aria-describedby={depositError ? 'deposit-error' : undefined}
              />
            </label>
            {#if deposit && deposit.total > 0}
              <span class="v2-num deposit-amount">
                {money(deposit.total, currency)}{num(taxRate) ? ' with tax' : ''}
              </span>
            {/if}
          </div>
          {#if depositError}
            <small id="deposit-error" class="field-err" role="alert">{depositError}</small>
          {:else if deposit && deposit.total === 0}
            <p class="hint">{DEPOSIT_ROUNDS_TO_ZERO}</p>
          {/if}
          <p class="hint">The deposit invoice is drafted for you to send, never sent on its own.</p>

          {#if projectsOn && isAdmin}
            <label class="check">
              <input type="checkbox" bind:checked={startProject} />
              <span>Start a project when accepted</span>
            </label>
            {#if startProject}
              <label class="f" style="margin-top:12px">
                <span>Project billing</span>
                <select bind:value={billingType}>
                  {#each PROJECT_BILLING_TYPES as t (t)}
                    <option value={t}>{BILLING_TYPE_LABEL[t]}</option>
                  {/each}
                </select>
              </label>
              <p class="hint">
                {#if billingType === 'non_billable'}
                  The project gets this estimate's account, deal and people.
                {:else}
                  The project gets this estimate's account, deal and people, and its total before
                  tax as the budget.
                {/if}
              </p>
            {/if}
          {/if}
        </div>

        <div class="v2-card" style="padding:16px 18px;margin-top:14px">
          <label class="f">
            <span>Notes to the customer</span>
            <textarea rows="3" bind:value={notes} placeholder="Appears on the estimate"></textarea>
          </label>
          <label class="f" style="margin-top:12px">
            <span>Terms</span>
            <textarea rows="3" bind:value={terms} placeholder="Scope, what is excluded"></textarea>
          </label>
        </div>
        {#if data.customFields?.length}
          <div class="v2-card" style="padding:16px 18px;margin-top:14px">
            <div class="v2-label" style="margin-bottom:12px">Details</div>
            <RecordFieldInputs
              fields={data.customFields}
              errors={form?.fieldErrors}
              form="estimate-form"
            />
          </div>
        {/if}
      </div>

      <div>
        <div class="v2-card preview">
          <div class="v2-card-head">
            <span class="v2-label">What the customer will see</span>
          </div>
          <div style="padding:14px 16px 16px">
            {#if introduction.trim()}
              <p class="intro">{introduction.trim()}</p>
            {/if}
            {#if usableLines.length}
              <PortalLineItems
                items={usableLines}
                {currency}
                subtotal={totals.subtotal}
                discountAmount={totals.discountAmount}
                {discountType}
                {discountValue}
                {taxRate}
                taxAmount={totals.taxAmount}
                total={totals.total}
              />
              {#if depositLine}
                <p class="hint">{depositLine}</p>
              {/if}
            {:else}
              <p class="empty">
                Add a line with a description and an amount, and the customer's copy appears here.
              </p>
            {/if}
          </div>
        </div>

        <div class="v2-card" style="padding:15px 16px;margin-top:14px">
          <div class="v2-label" style="margin-bottom:9px">Assigned on save</div>
          <dl class="derived">
            {#if data.numbering}
              <dt>Estimate number</dt>
              <dd class="v2-num">{numberPattern(data.numbering, 'estimate', today)}</dd>
            {/if}
            <dt>Customer link</dt>
            <dd>Generated, and only sent when you send the estimate</dd>
          </dl>
        </div>
      </div>
    </div>
  </div>
</div>

<style>
  .grid2 {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px 14px;
  }
  .f {
    display: block;
    min-width: 0;
  }
  .f > span {
    display: block;
    font-size: var(--v2-text-sm);
    font-weight: 600;
    color: var(--v2-slate);
    margin-bottom: 4px;
  }
  .opt {
    display: inline;
    font-weight: 400;
    text-transform: none;
    letter-spacing: 0;
  }
  input,
  select,
  textarea {
    width: 100%;
    min-height: var(--v2-tap);
    padding: 7px 9px;
    font: inherit;
    font-size: var(--v2-text-md);
    color: var(--v2-ink);
    background: var(--v2-card);
    border: 1px solid var(--v2-control);
    border-radius: 6px;
  }
  textarea {
    resize: vertical;
    line-height: 1.5;
  }
  input:focus,
  select:focus,
  textarea:focus {
    outline: 2px solid var(--v2-accent);
    outline-offset: -1px;
  }
  input[type='number'] {
    font-family: var(--v2-mono);
    font-size: var(--v2-text-sm);
  }
  .field-err {
    display: block;
    margin-top: 4px;
    font-size: var(--v2-text-sm);
    color: var(--v2-clay);
  }
  .hint {
    margin: 10px 0 0;
    font-size: var(--v2-text-xs);
    color: var(--v2-slate);
    line-height: 1.5;
  }
  .beside {
    display: flex;
    align-items: flex-end;
    gap: 12px;
  }
  .beside .f {
    flex: 0 1 220px;
  }
  .deposit-amount {
    line-height: 44px;
    font-size: var(--v2-text-md);
    font-weight: 600;
    white-space: nowrap;
  }
  .check {
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: var(--v2-tap);
    margin-top: 6px;
    font-size: var(--v2-text-md);
    cursor: pointer;
  }
  .check input {
    width: auto;
    min-height: 0;
  }
  .intro {
    margin: 0 0 14px;
    font-size: var(--v2-text-md);
    line-height: 1.55;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  .warn {
    margin: 12px 0 0;
    font-size: var(--v2-text-sm);
    color: var(--v2-clay);
    line-height: 1.5;
  }
  #estimate-form {
    display: contents;
  }
  .new-error {
    margin: 0;
    padding: 9px 12px;
    font-size: var(--v2-text-sm);
    color: var(--v2-clay);
    background: color-mix(in srgb, var(--v2-clay) 8%, transparent);
    border: 1px solid color-mix(in srgb, var(--v2-clay) 25%, transparent);
    border-radius: 6px;
  }
  .preview {
    position: sticky;
    top: 0;
  }
  .empty {
    margin: 0;
    font-size: var(--v2-text-sm);
    color: var(--v2-slate);
    line-height: 1.5;
  }
  .derived {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 5px 14px;
    margin: 0;
    font-size: var(--v2-text-sm);
  }
  .derived dt {
    color: var(--v2-slate);
  }
  .derived dd {
    margin: 0;
  }

  @media (max-width: 768px) {
    .grid2 {
      grid-template-columns: 1fr;
    }
    .derived {
      grid-template-columns: minmax(0, 1fr);
    }
    .derived dd {
      margin-bottom: 6px;
    }
  }
</style>
