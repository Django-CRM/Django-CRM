<script lang="ts">
  import { resolve } from '$app/paths';
  import RecordHistory from '#lib/v2/components/RecordHistory.svelte';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import NextAction from '#lib/v2/components/NextAction.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import CustomFieldsCard from '#lib/v2/components/CustomFieldsCard.svelte';
  import ReminderFields from '#lib/v2/components/ReminderFields.svelte';
  import { reminderError, reminderSummary, type Reminders } from '#lib/v2/reminders.js';
  import RecordFieldInputs from '#lib/v2/components/RecordFieldInputs.svelte';
  import { money, longDate, relativeDays, daysSince, plural } from '#lib/v2/format.js';
  import { INVOICE_STATUS_TONE, invoiceStatusLabel } from '#lib/v2/enums.js';
  import { enhance } from '#lib/enhance.js';
  import { ChevronRight } from '@lucide/svelte';
  import type { PageProps, SubmitFunction } from './$types';

  let { data, form }: PageProps = $props();

  let { invoice, lineItems } = $derived(data);

  let daysLate = $derived(invoice.due_date ? daysSince(invoice.due_date) : null);
  let busy = $state(false);
  // A link opens the fields form, so it works without JavaScript; a refused save keeps it open.
  let editingFields = $derived(data.editFields || Boolean(form?.fieldsError));

  let saved: Reminders = $derived({
    enabled: invoice.reminder_enabled,
    before: invoice.reminder_days_before,
    after: invoice.reminder_days_after,
    repeat: invoice.reminder_frequency
  });
  /** The copy being edited; null when the form is closed. */
  let editing: Reminders | null = $state(null);

  const saveReminders: SubmitFunction = () => {
    busy = true;
    return async ({ result, update }) => {
      await update({ reset: false });
      busy = false;
      if (result.type === 'success') editing = null;
    };
  };

  /** The real INVOICE_STATUS progression, up to whatever this invoice is. */
  const PATH = ['Draft', 'Sent', 'Viewed', 'Paid'];
  let reached = $derived(
    invoice.status === 'Overdue'
      ? ['Draft', 'Sent', 'Viewed']
      : PATH.slice(0, PATH.indexOf(invoice.status) + 1)
  );

  /** A form submit that flips `busy` so the buttons show they are working. */
  const working: SubmitFunction = () => {
    busy = true;
    return async ({ update }) => {
      await update();
      busy = false;
    };
  };
</script>

<PageHeader title={invoice.invoice_number} record>
  {#snippet crumb()}
    <a href={resolve('invoices')}>Invoices</a>
    <ChevronRight size={12} />
    <a href={resolve(`accounts/${invoice.account.id}`)}>{invoice.account.name}</a>
  {/snippet}
  {#snippet actions()}
    <a class="v2-btn" href={resolve(`invoices/${invoice.id}/pdf`)} target="_blank" rel="noopener">
      Download PDF
    </a>
    <form method="POST" action="?/duplicate" use:enhance={working} style="display:inline">
      <button class="v2-btn" disabled={busy}>Duplicate</button>
    </form>
    {#if !invoice.is_settled}
      <!-- In the header, not the rail: the rail drops below the page under
           1180px, too far down for the one action an unpaid invoice needs.

           One condition is the whole rule. `is_settled` is Paid or Cancelled
           (SETTLED in $lib/server/v2/invoices.js), which is exactly what
           InvoiceCancelView refuses, so a second `status !== 'Cancelled'`
           test here could never change the answer. It used to be there. -->
      <form method="POST" action="?/cancel" use:enhance={working} style="display:inline">
        <button class="v2-btn" disabled={busy} style="color:var(--v2-rust)">Cancel</button>
      </form>
    {/if}
  {/snippet}
</PageHeader>

<div class="v2-with-rail">
  <div class="v2-main">
    <div class="v2-scroll">
      <div class="v2-pad" style="padding-top:16px;padding-bottom:32px">
        {#if form?.error}
          <div style="margin-bottom:16px">
            <NextAction label="That did not work" text={form.error} tone="rust" />
          </div>
        {:else if form?.sent}
          <!-- The re-send has no other visible effect: it updates sent_at and
               re-mails the client, but the reminder counters are the automated
               schedule's, not this button's. Say so, or the click looks inert. -->
          <p
            class="v2-sub"
            style="color:var(--v2-moss);font-size:var(--v2-text-sm);margin:0 0 16px;font-weight:550"
          >
            Sent to the client.
          </p>
        {/if}

        {#if invoice.is_overdue}
          <div style="margin-bottom:20px">
            <NextAction
              label="{daysLate} {plural(daysLate, 'day', 'days')} past due"
              text={invoice.reminder_count
                ? `${invoice.reminder_count} reminder${invoice.reminder_count === 1 ? '' : 's'} sent${
                    invoice.last_reminder_sent
                      ? `, last ${relativeDays(invoice.last_reminder_sent)}`
                      : ''
                  }.`
                : 'No reminder sent yet.'}
              tone="rust"
            />
            <form method="POST" action="?/send" use:enhance={working} style="margin-top:8px">
              <button class="v2-btn v2-btn-sm" disabled={busy}>Send a reminder</button>
            </form>
          </div>
        {:else if invoice.status === 'Draft'}
          <div style="margin-bottom:20px">
            <NextAction text="This invoice has never been sent." />
            <form method="POST" action="?/send" use:enhance={working} style="margin-top:8px">
              <button class="v2-btn v2-btn-sm" disabled={busy}>Send it</button>
            </form>
          </div>
        {/if}

        <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:20px">
          {#each PATH as step, i (step)}
            {#if i > 0}<ChevronRight size={12} style="color:var(--v2-slate)" />{/if}
            <span
              class="v2-pill"
              style={reached.includes(step)
                ? `color:var(--v2-ink);background:color-mix(in srgb, var(--v2-ink) 9%, transparent)`
                : 'color:var(--v2-slate);background:var(--v2-line-soft)'}
            >
              {step}
            </span>
          {/each}
          {#if invoice.is_overdue}
            <ChevronRight size={12} style="color:var(--v2-slate)" />
            <Pill tone="rust">Overdue</Pill>
          {:else if invoice.status === 'Cancelled'}
            <ChevronRight size={12} style="color:var(--v2-slate)" />
            <Pill tone="slate">Cancelled</Pill>
          {/if}
          <span class="v2-sub" style="margin-left:10px">
            Issued {longDate(invoice.issued_date)} · due {longDate(invoice.due_date)}
          </span>
        </div>

        <div class="v2-card" style="overflow:hidden;margin-bottom:18px">
          <table class="v2-table">
            <thead>
              <tr>
                <th>Item</th>
                <th class="v2-r">Qty</th>
                <th class="v2-r">Rate</th>
                <th class="v2-r">Tax</th>
                <th class="v2-r">Amount</th>
              </tr>
            </thead>
            <tbody>
              {#each lineItems as li (li.id)}
                <tr>
                  <td>
                    <div>{li.name}</div>
                    {#if li.detail}<div class="v2-table-secondary">{li.detail}</div>{/if}
                  </td>
                  <td class="v2-r v2-num">{li.quantity}</td>
                  <td class="v2-r v2-num">{money(li.rate, invoice.currency)}</td>
                  <td class="v2-r v2-num">{li.tax_rate}%</td>
                  <td class="v2-r v2-num">{money(li.amount, invoice.currency)}</td>
                </tr>
              {:else}
                <tr>
                  <td
                    colspan="5"
                    class="v2-sub"
                    style="padding:14px 15px;font-size:var(--v2-text-sm)"
                  >
                    No line items on this invoice.
                  </td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>

        <div style="display:flex;justify-content:flex-end">
          <dl class="v2-kv" style="grid-template-columns:160px 120px;width:280px">
            <dt>Subtotal</dt>
            <dd class="v2-num" style="text-align:right">
              {money(invoice.subtotal, invoice.currency)}
            </dd>
            {#if invoice.discount_amount > 0}
              <dt>Discount</dt>
              <dd class="v2-num" style="text-align:right">
                −{money(invoice.discount_amount, invoice.currency)}
              </dd>
            {/if}
            <dt>Tax</dt>
            <dd class="v2-num" style="text-align:right">
              {money(invoice.tax_amount, invoice.currency)}
            </dd>
            {#if invoice.shipping_amount > 0}
              <dt>Shipping</dt>
              <dd class="v2-num" style="text-align:right">
                {money(invoice.shipping_amount, invoice.currency)}
              </dd>
            {/if}
            <dt>Paid</dt>
            <dd class="v2-num" style="text-align:right">
              {money(invoice.amount_paid, invoice.currency)}
            </dd>
            <dt style="color:var(--v2-ink);font-weight:600">Outstanding</dt>
            <dd
              class="v2-num"
              style="text-align:right;font-weight:700;font-size:16px;color:{invoice.amount_due > 0
                ? 'var(--v2-rust)'
                : 'var(--v2-moss)'}"
            >
              {money(invoice.amount_due, invoice.currency)}
            </dd>
          </dl>
        </div>

        {#if !invoice.is_settled}
          <div style="display:flex;justify-content:flex-end;margin-top:18px">
            <form
              method="POST"
              action="?/markPaid"
              use:enhance={working}
              style="display:flex;gap:8px;align-items:flex-end"
            >
              <div>
                <label class="v2-label" for="amount" style="display:block;margin-bottom:4px">
                  Record a payment
                </label>
                <input
                  id="amount"
                  name="amount"
                  class="v2-input"
                  style="width:150px"
                  placeholder={money(invoice.amount_due, invoice.currency)}
                  inputmode="decimal"
                />
              </div>
              <button class="v2-btn v2-btn-primary" disabled={busy}>Record</button>
            </form>
          </div>
          <p class="v2-sub" style="text-align:right;font-size:var(--v2-text-xs);margin-top:6px">
            Leave the amount blank to settle the full {money(invoice.amount_due, invoice.currency)} balance.
          </p>
        {/if}

        {#if data.customFields?.length}
          {#if editingFields}
            <form method="POST" action="?/fields" use:enhance={working} class="inv-fields">
              <div class="v2-label" style="margin-bottom:10px">Details</div>
              {#if form?.fieldsError}
                <p class="v2-error" role="alert" style="margin:0 0 12px">{form.fieldsError}</p>
              {/if}
              <RecordFieldInputs
                fields={data.customFieldInputs}
                typed={form?.values?.custom_fields}
                errors={form?.fieldErrors}
              />
              <div class="inv-fields-actions">
                <button class="v2-btn v2-btn-primary" disabled={busy}>Save fields</button>
                <a class="v2-btn" href={resolve(`invoices/${invoice.id}`)}>Cancel</a>
              </div>
            </form>
          {:else}
            <CustomFieldsCard fields={data.customFields} />
            {#if data.customFieldInputs.length}
              <a
                class="v2-btn v2-btn-sm inv-tap"
                style="margin-top:10px"
                href="{resolve(`invoices/${invoice.id}`)}?fields=edit"
              >
                Edit fields
              </a>
            {/if}
          {/if}
        {/if}
        <RecordHistory object="invoice" record={invoice} />
      </div>
    </div>
  </div>

  <aside class="v2-rail">
    <div class="v2-label v2-rail-head">Invoice</div>
    <dl class="v2-kv">
      <dt>Status</dt>
      <dd>
        <Pill tone={INVOICE_STATUS_TONE[invoice.status]}>{invoiceStatusLabel(invoice.status)}</Pill>
      </dd>
      <dt>Number</dt>
      <dd class="v2-num">{invoice.invoice_number}</dd>
      <dt>Issued</dt>
      <dd>{longDate(invoice.issued_date)}</dd>
      <dt>Due</dt>
      <dd>{longDate(invoice.due_date)}</dd>
      <dt>Terms</dt>
      <dd>{invoiceStatusLabel(invoice.payment_terms)}</dd>
      <dt>Currency</dt>
      <dd>{invoice.currency}</dd>
    </dl>

    <div class="v2-label v2-rail-head">Bill to</div>
    <a
      href={resolve(`accounts/${invoice.account.id}`)}
      class="v2-sub"
      style="font-size:var(--v2-text-sm);line-height:1.65;text-decoration:none;display:block"
    >
      {invoice.account.name}
    </a>

    <div class="v2-label v2-rail-head">Reminders</div>
    {#if editing}
      <form method="POST" action="?/reminders" use:enhance={saveReminders}>
        <!-- The fields below carry no names: what is sent is this copy. -->
        <input type="hidden" name="enabled" value={editing.enabled} />
        <input type="hidden" name="before" value={editing.before ?? ''} />
        <input type="hidden" name="after" value={editing.after ?? ''} />
        <input type="hidden" name="repeat" value={editing.repeat} />
        <ReminderFields bind:value={editing} />
        {#if form?.remindersError}
          <p class="rem-error" role="alert">{form.remindersError}</p>
        {/if}
        <div class="inv-fields-actions">
          <button class="v2-btn v2-btn-primary" disabled={busy || Boolean(reminderError(editing))}>
            Save
          </button>
          <button type="button" class="v2-btn" onclick={() => (editing = null)}>Cancel</button>
        </div>
      </form>
    {:else}
      <p class="v2-sub rem-text">
        {invoice.is_settled ? 'No more reminders are sent.' : reminderSummary(saved)}
      </p>
      {#if !invoice.is_settled}
        <button
          type="button"
          class="v2-btn v2-btn-sm inv-tap"
          onclick={() => (editing = { ...saved })}
        >
          Change reminders
        </button>
      {/if}
    {/if}
    <dl class="v2-kv" style="margin-top:12px">
      <dt>Sent</dt>
      <dd class="v2-num">{invoice.reminder_count}</dd>
      {#if invoice.last_reminder_sent}
        <dt>Last</dt>
        <dd>{relativeDays(invoice.last_reminder_sent)}</dd>
      {/if}
    </dl>
  </aside>
</div>

<style>
  .inv-fields {
    margin-top: 22px;
  }
  .rem-text {
    margin: 0 0 8px;
    font-size: var(--v2-text-sm);
    line-height: 1.5;
  }
  .rem-error {
    margin: 8px 0 0;
    font-size: var(--v2-text-sm);
    color: var(--v2-clay);
  }
  .inv-fields-actions {
    display: flex;
    gap: 8px;
    align-items: center;
    margin-top: 14px;
  }
  @media (max-width: 768px) {
    .inv-tap,
    .inv-fields-actions .v2-btn {
      min-height: 44px;
    }
  }
</style>
