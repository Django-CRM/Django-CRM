<script lang="ts">
  /**
   * Your email log address: copy it (Bcc) on an email to a customer and the
   * email is logged on that lead or contact. The Email button on their page
   * adds it by itself.
   */
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import NextAction from '#lib/v2/components/NextAction.svelte';
  import ConfirmAction from '#lib/v2/components/ConfirmAction.svelte';
  import { relativeDays } from '#lib/v2/format.js';
  import { resolve } from '$app/paths';
  import { enhance } from '#lib/enhance.js';
  import { Check, Copy, MailCheck } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let log = $derived(data.log);
  let busy = $state(false);
  let copied = $state(false);

  async function copy(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      copied = true;
      setTimeout(() => (copied = false), 1600);
    } catch {
      // Clipboard blocked. The address is on screen to select by hand.
    }
  }

  const PROBLEMS = {
    not_owner: 'It was not logged: it was not sent from the address you sign in with.',
    no_match: 'It was not logged: nobody it was sent to is a lead or contact you can open.',
    other: 'It was not logged: it was an automatic reply, or looked like spam.'
  };
  let last = $derived.by(() => {
    if (!log.last_received_at) return 'Nothing has arrived yet.';
    const problem = log.last_problem ? PROBLEMS[log.last_problem] : 'It was logged.';
    return `The last email arrived ${relativeDays(log.last_received_at)}. ${problem}`;
  });
</script>

<PageHeader title="Email log">
  {#snippet crumb()}<a href={resolve('profile')}>Profile</a> ›{/snippet}
  {#snippet sub()}{log.address ? 'On' : 'Off'}{/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad log" style="padding-top:18px;padding-bottom:32px;max-width:720px">
    {#if form?.error}
      <div style="margin-bottom:16px">
        <NextAction label="That did not work" text={form.error} tone="rust" />
      </div>
    {/if}

    <div class="v2-card" style="overflow:hidden;margin-bottom:20px">
      <div class="v2-setting">
        <MailCheck size={16} style="color:var(--v2-slate);flex:none" />
        <div class="v2-setting-body">
          <b>Emails you send, on the customer's page</b>
          <span class="v2-sub" style="font-size:var(--v2-text-xs)">
            Copy your private address on an email to a lead or contact, and it is logged for them.
          </span>
        </div>
        {#if log.address}<Pill tone="moss" dot>On</Pill>{:else}<Pill>Off</Pill>{/if}
      </div>
      {#if log.address}
        {@const address = log.address}
        <div class="v2-setting wrap">
          <code class="v2-num address">{address}</code>
          <button class="v2-btn" type="button" onclick={() => copy(address)}>
            {#if copied}<Check size={13} />Copied{:else}<Copy size={13} />Copy{/if}
          </button>
        </div>
        <div class="v2-setting">
          <div class="v2-setting-body">
            <b>Last email</b>
            <span class="v2-sub" style="font-size:var(--v2-text-xs)">{last}</span>
          </div>
        </div>
        <div class="v2-setting wrap">
          <div class="v2-setting-body">
            <b>Replace or turn off</b>
            <span class="v2-sub" style="font-size:var(--v2-text-xs)">
              Either one stops this address at once. What it has logged stays.
            </span>
          </div>
          <ConfirmAction
            action="?/create"
            label="Replace"
            confirmLabel="Replace"
            explain="This address stops working. Use the new one from now on."
          />
          <ConfirmAction
            action="?/remove"
            label="Turn off"
            confirmLabel="Turn off"
            explain="This address stops working."
          />
        </div>
      {:else if log.available}
        <form
          method="POST"
          action="?/create"
          class="v2-setting wrap"
          use:enhance={() => {
            busy = true;
            return async ({ update }) => {
              await update();
              busy = false;
            };
          }}
        >
          <div class="v2-setting-body">
            <b>Turn on</b>
            <span class="v2-sub" style="font-size:var(--v2-text-xs)">
              Makes an address that is yours alone.
            </span>
          </div>
          <button class="v2-btn v2-btn-primary" type="submit" disabled={busy}>
            Get my address
          </button>
        </form>
      {:else}
        <div class="v2-setting">
          <div class="v2-setting-body">
            <span class="v2-sub">
              This server is not set up to receive email. Whoever runs it can turn that on.
            </span>
          </div>
        </div>
      {/if}
    </div>

    <div class="v2-label" style="margin-bottom:10px">How to use it</div>
    <div class="v2-card" style="overflow:hidden">
      <div class="v2-setting">
        <div class="v2-setting-body">
          <b>From BottleCRM</b>
          <span class="v2-sub" style="font-size:var(--v2-text-xs)">
            Press Email on a lead or contact. The address is already filled in as Bcc.
          </span>
        </div>
      </div>
      <div class="v2-setting">
        <div class="v2-setting-body">
          <b>From your own mail</b>
          <span class="v2-sub" style="font-size:var(--v2-text-xs)">
            Put the address in Bcc, so the customer does not see it. Send from
            {data.email || 'the address you sign in with'}: mail from any other address is ignored.
          </span>
        </div>
      </div>
      <div class="v2-setting">
        <div class="v2-setting-body">
          <b>An email you received</b>
          <span class="v2-sub" style="font-size:var(--v2-text-xs)">
            Forward it to the address, and it is logged as an email from that customer.
          </span>
        </div>
      </div>
      <div class="v2-setting">
        <div class="v2-setting-body">
          <b>Who sees them</b>
          <span class="v2-sub" style="font-size:var(--v2-text-xs)">
            Everyone who can open that lead or contact. You can delete one from the page it is on.
          </span>
        </div>
      </div>
    </div>
  </div>
</div>

<style>
  .wrap {
    flex-wrap: wrap;
  }
  .address {
    flex: 1;
    min-width: 0;
    padding: 9px 11px;
    border: 1px solid var(--v2-line);
    border-radius: var(--v2-radius);
    background: var(--v2-bg-sunk);
    font-size: var(--v2-text-sm);
    word-break: break-all;
  }
  @media (max-width: 768px) {
    .log :global(.v2-btn) {
      min-height: 44px;
    }
    .wrap .v2-setting-body {
      flex-basis: 100%;
    }
  }
</style>
