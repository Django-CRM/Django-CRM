<script lang="ts">
  /** A booked meeting, for the person who booked it: change the time or cancel. */
  import { enhance } from '#lib/enhance.js';
  import PortalShell from '#lib/v2/components/PortalShell.svelte';
  import TimePicker from '#lib/v2/components/TimePicker.svelte';
  import NextAction from '#lib/v2/components/NextAction.svelte';
  import { whenLabel } from '#lib/v2/bookings.js';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let meeting = $derived(data.meeting);
  let cancelled = $derived(meeting.status === 'cancelled');
  let changing = $state(false);
  let asking = $state(false);
  let sending = $state(false);
  let picked = $state('');
  let zone = $state('');
  let shown = $derived(zone || meeting.guest_timezone);
  let free = $derived(
    meeting.starts.filter((at) => Date.parse(at) !== Date.parse(meeting.starts_at))
  );

  const send = () => {
    sending = true;
    return async ({
      result,
      update
    }: {
      result: { type: string };
      update: () => Promise<void>;
    }) => {
      await update();
      sending = false;
      picked = '';
      if (result.type === 'success') changing = asking = false;
    };
  };
</script>

<svelte:head>
  <title>Your meeting with {meeting.host_name}</title>
</svelte:head>

<PortalShell>
  <section class="v2-card card">
    <div class="v2-sub">{meeting.org_name}</div>
    <h1>
      {#if cancelled}Your meeting is cancelled{:else if form?.done === 'moved'}Your meeting has a
        new time{:else}Your meeting with {meeting.host_name}{/if}
    </h1>
    <p class="when" class:cancelled>
      {whenLabel(meeting.starts_at, shown)}
      <span class="v2-sub">({shown.replace(/_/g, ' ')})</span>
    </p>
    {#if meeting.location && !cancelled}<p class="where">{meeting.location}</p>{/if}

    {#if form?.error}
      <div style="margin-bottom:14px">
        <NextAction label="Nothing was changed" text={form.error} tone="rust" />
      </div>
    {/if}

    {#if cancelled}
      <p class="v2-sub">Both of you were told by email.</p>
    {:else if !meeting.can_cancel}
      <p class="v2-sub">This meeting has started or is over.</p>
    {:else if changing}
      <TimePicker starts={free} bind:zone bind:picked fallbackZone={meeting.guest_timezone} />
      <form method="POST" action="?/move" use:enhance={send} class="row">
        <input type="hidden" name="start" value={picked} />
        <button class="v2-btn v2-btn-primary" type="submit" disabled={!picked || sending}>
          {picked ? `Move to ${whenLabel(picked, zone)}` : 'Pick a new time'}
        </button>
        <button class="v2-btn" type="button" onclick={() => (changing = false)}>
          Keep the time
        </button>
      </form>
    {:else if asking}
      <form method="POST" action="?/cancel" use:enhance={send} class="row">
        <button class="v2-btn v2-btn-primary" type="submit" disabled={sending}>
          Yes, cancel the meeting
        </button>
        <button class="v2-btn" type="button" onclick={() => (asking = false)}>Keep it</button>
      </form>
    {:else}
      <div class="row">
        {#if free.length}
          <button class="v2-btn" type="button" onclick={() => (changing = true)}>
            Change the time
          </button>
        {/if}
        <button class="v2-btn" type="button" onclick={() => (asking = true)}>
          Cancel the meeting
        </button>
      </div>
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
    margin: 4px 0 10px;
  }
  .when {
    font-weight: 600;
    margin: 0 0 8px;
  }
  .when.cancelled {
    text-decoration: line-through;
  }
  .where {
    margin: 0 0 8px;
    overflow-wrap: anywhere;
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin-top: 16px;
  }
  .row .v2-btn {
    min-height: 44px;
  }
  @media (max-width: 480px) {
    .card {
      padding: 18px 16px;
    }
    .row .v2-btn {
      width: 100%;
      justify-content: center;
    }
  }
</style>
