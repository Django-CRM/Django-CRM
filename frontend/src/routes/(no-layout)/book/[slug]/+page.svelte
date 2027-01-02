<script lang="ts">
  /** Book a meeting: pick a free time, then say who you are. */
  import { enhance } from '#lib/enhance.js';
  import PortalShell from '#lib/v2/components/PortalShell.svelte';
  import TimePicker from '#lib/v2/components/TimePicker.svelte';
  import NextAction from '#lib/v2/components/NextAction.svelte';
  import { whenLabel } from '#lib/v2/bookings.js';
  import { CircleCheck, Clock } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let page = $derived(data.page);
  let zone = $state('');
  let picked = $state('');
  let sending = $state(false);
</script>

<svelte:head>
  <title>Meet with {page.host_name}</title>
</svelte:head>

<PortalShell>
  <section class="v2-card card">
    {#if form?.booked}
      <CircleCheck size={28} style="color:var(--v2-moss)" />
      <h1>You are booked</h1>
      <p>
        {whenLabel(form.booked.startsAt, zone || page.timezone)}
        <span class="v2-sub">({(zone || page.timezone).replace(/_/g, ' ')})</span>
      </p>
      <p class="v2-sub">
        We emailed the details to {form.booked.email}. Use the link in that email to change the time
        or cancel.
      </p>
    {:else}
      <div class="v2-sub">{page.org_name}</div>
      <h1>Meet with {page.host_name}</h1>
      <p class="v2-sub length"><Clock size={14} /> {page.duration_minutes} minutes</p>
      {#if page.message}<p class="message">{page.message}</p>{/if}

      <TimePicker starts={page.starts} bind:zone bind:picked fallbackZone={page.timezone} />

      {#if form?.error}
        <div style="margin-bottom:14px">
          <NextAction label="Not booked" text={form.error} tone="rust" />
        </div>
      {/if}

      {#if picked}
        <form
          method="POST"
          use:enhance={() => {
            sending = true;
            return async ({ result, update }) => {
              // Keep what they typed. A refused time may be gone, so the list is read again.
              await update({ reset: false, invalidateAll: result.type === 'failure' });
              sending = false;
              if (!page.starts.includes(picked)) picked = '';
            };
          }}
        >
          <p class="chosen">{whenLabel(picked, zone)}</p>
          <input type="hidden" name="start" value={picked} />
          <input type="hidden" name="timezone" value={zone} />
          <div class="v2-field">
            <label for="bk-name">Your name</label>
            <input
              id="bk-name"
              class="v2-input"
              name="name"
              maxlength="80"
              autocomplete="name"
              required
            />
          </div>
          <div class="v2-field">
            <label for="bk-email">Email</label>
            <input
              id="bk-email"
              class="v2-input"
              type="email"
              name="email"
              maxlength="254"
              autocomplete="email"
              required
            />
          </div>
          <div class="v2-field">
            <label for="bk-phone">Phone (optional)</label>
            <input
              id="bk-phone"
              class="v2-input"
              type="tel"
              name="phone"
              maxlength="40"
              autocomplete="tel"
            />
          </div>
          <div class="v2-field">
            <label for="bk-note">What is it about? (optional)</label>
            <textarea id="bk-note" class="v2-input" name="note" rows="3" maxlength="1000"
            ></textarea>
          </div>
          <!-- Only a bot fills this in. -->
          <div class="trap" aria-hidden="true">
            <label for="bk-website">Website</label>
            <input id="bk-website" name="website" tabindex="-1" autocomplete="off" />
          </div>
          <button class="v2-btn v2-btn-primary send" type="submit" disabled={sending}>
            {sending ? 'Booking…' : 'Book this time'}
          </button>
        </form>
      {/if}
    {/if}
  </section>
</PortalShell>

<style>
  .card {
    padding: 24px;
  }
  h1 {
    font-size: 22px;
    font-weight: 650;
    margin: 4px 0 8px;
  }
  .length {
    display: flex;
    align-items: center;
    gap: 6px;
    margin: 0 0 14px;
  }
  .message {
    white-space: pre-line;
    overflow-wrap: anywhere;
    margin: 0 0 18px;
  }
  .chosen {
    font-weight: 600;
    margin: 4px 0 14px;
    padding-top: 16px;
    border-top: 1px solid var(--v2-line);
  }
  .card :global(.v2-input) {
    min-height: 44px;
  }
  .send {
    width: 100%;
    min-height: 48px;
    justify-content: center;
  }
  .trap {
    position: absolute;
    left: -9999px;
  }
  @media (max-width: 480px) {
    .card {
      padding: 18px 16px;
    }
  }
</style>
