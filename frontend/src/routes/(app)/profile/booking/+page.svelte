<script lang="ts">
  /**
   * Your booking link: the meetings people booked, and when you can be booked.
   * On a plan without it the meetings already booked stay, and the form does not.
   */
  import { resolve } from '$app/paths';
  import { enhance } from '#lib/enhance.js';
  import { untrack } from 'svelte';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import Pill from '#lib/v2/components/Pill.svelte';
  import NextAction from '#lib/v2/components/NextAction.svelte';
  import ConfirmAction from '#lib/v2/components/ConfirmAction.svelte';
  import { BILLING_HREF } from '#lib/v2/billing.js';
  import { DAYS_AHEAD, DURATIONS, GAPS, NOTICE, WEEK, whenLabel } from '#lib/v2/bookings.js';
  import { relativeTime } from '#lib/v2/format.js';
  import { Check, Copy, ExternalLink } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let page = $derived(data.page);
  let copied = $state(false);
  let busy = $state(false);

  const seed = (source: typeof data.page) => ({
    zone: source.timezone,
    duration: source.duration_minutes,
    gap: source.gap_minutes,
    notice: source.notice_hours,
    ahead: source.days_ahead,
    days: source.hours.map((day) => ({
      on: Boolean(day.open),
      open: day.open ?? '09:00',
      close: day.close ?? '17:00'
    }))
  });
  let fields = $state(untrack(() => seed(data.page)));

  /** A value set by another client still needs its own option. */
  const withStored = (list: [number, string][], value: number, unit: string): [number, string][] =>
    list.some(([n]) => n === value) ? list : [...list, [value, `${value} ${unit}`]];

  async function copy() {
    try {
      await navigator.clipboard.writeText(page.url);
      copied = true;
      setTimeout(() => (copied = false), 1600);
    } catch {
      // Clipboard blocked. The link is on screen to select by hand.
    }
  }
</script>

{#snippet meetings(rows: typeof data.upcoming, when: 'upcoming' | 'past')}
  {#each rows as b (b.id)}
    <div class="v2-setting meeting">
      <div class="v2-setting-body">
        <b class:struck={b.status === 'cancelled'}>{whenLabel(b.starts_at, page.timezone)}</b>
        <span>
          {#if b.lead && !b.contact}
            <a href={resolve(`leads/${b.lead}`)}>{b.guest_name}</a>
          {:else if b.contact}
            <a href={resolve(`contacts/${b.contact}`)}>{b.guest_name}</a>
          {:else}{b.guest_name}{/if}
        </span>
        <span class="v2-sub small">
          {b.guest_email}{#if b.guest_phone}, {b.guest_phone}{/if}
        </span>
        {#if b.note}<span class="v2-sub small note">{b.note}</span>{/if}
      </div>
      {#if b.status === 'cancelled'}
        <Pill>Cancelled</Pill>
      {:else if when === 'upcoming' && b.can_cancel}
        <ConfirmAction
          action="?/cancel"
          label="Cancel"
          confirmLabel="Cancel meeting"
          explain="They are told by email."
          hidden={{ id: b.id }}
        />
      {/if}
    </div>
  {/each}
{/snippet}

<PageHeader title="Booking link">
  {#snippet crumb()}<a href={resolve('profile')}>Profile</a> ›{/snippet}
  {#snippet sub()}People pick a free time with you, and land in your CRM.{/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad booking" style="padding-top:18px;padding-bottom:32px;max-width:720px">
    {#if !page.available}
      <div style="margin-bottom:18px">
        <NextAction
          label="Plus and Pro"
          text="Send one link, and people book a free time with you. It is on the Plus and Pro plans."
          action={data.billing ? 'See plans' : null}
          href={data.billing ? BILLING_HREF : null}
        />
      </div>
    {:else if page.exists}
      <div class="v2-card" style="padding:15px 16px;margin-bottom:18px">
        <div class="head">
          <b>Your link</b>
          {#if page.is_active}<Pill tone="moss" dot>On</Pill>{:else}<Pill>Off</Pill>{/if}
        </div>
        <div class="link">
          <code>{page.url}</code>
          <button class="v2-btn" type="button" onclick={copy}>
            {#if copied}<Check size={13} />Copied{:else}<Copy size={13} />Copy{/if}
          </button>
          <a class="v2-btn" href={page.url} target="_blank" rel="noopener external">
            <ExternalLink size={13} />Open
          </a>
        </div>
      </div>
    {/if}

    {#if form?.error}
      <div style="margin-bottom:16px">
        <NextAction label="That did not work" text={form.error} tone="rust" />
      </div>
    {:else if form?.saved}
      <p class="v2-sub" role="status" style="margin:0 0 14px">Saved.</p>
    {/if}

    {#if page.exists || data.upcoming.length}
      <div class="v2-label" style="margin-bottom:10px">Coming up</div>
      <div class="v2-card" style="overflow:hidden;margin-bottom:22px">
        {@render meetings(data.upcoming, 'upcoming')}
        {#if !data.upcoming.length}
          <p class="v2-sub" style="padding:14px 16px;margin:0">
            No meetings yet. Send your link to somebody.
          </p>
        {/if}
      </div>
    {/if}

    {#if page.available}
      <div class="v2-label" style="margin-bottom:10px">
        {page.exists ? 'Settings' : 'Set up your link'}
      </div>
      <form
        method="POST"
        action="?/save"
        class="v2-card form"
        use:enhance={() => {
          busy = true;
          return async ({ update }) => {
            await update({ reset: false });
            busy = false;
          };
        }}
      >
        <label class="tick">
          <input type="checkbox" name="is_active" checked={page.is_active} />
          People can book me
        </label>

        <div class="two">
          <div class="v2-field">
            <label for="b-duration">Meeting length</label>
            <select
              id="b-duration"
              class="v2-input"
              name="duration_minutes"
              bind:value={fields.duration}
            >
              {#each DURATIONS as n (n)}<option value={n}>{n} minutes</option>{/each}
            </select>
          </div>
          <div class="v2-field">
            <label for="b-zone">Time zone</label>
            <select id="b-zone" class="v2-input" name="timezone" bind:value={fields.zone}>
              {#each data.timezones as z (z.name)}<option value={z.name}>{z.label}</option>{/each}
            </select>
          </div>
        </div>

        <fieldset>
          <legend>Days and hours</legend>
          {#each WEEK as name, n (name)}
            <div class="day">
              <label class="tick">
                <input type="checkbox" name="day_{n}" bind:checked={fields.days[n].on} />
                {name}
              </label>
              {#if fields.days[n].on}
                <span class="hours">
                  <input
                    class="v2-input"
                    type="time"
                    name="open_{n}"
                    aria-label="{name} from"
                    bind:value={fields.days[n].open}
                    required
                  />
                  <span class="v2-sub">to</span>
                  <input
                    class="v2-input"
                    type="time"
                    name="close_{n}"
                    aria-label="{name} until"
                    bind:value={fields.days[n].close}
                    required
                  />
                </span>
              {:else}
                <span class="v2-sub">Off</span>
              {/if}
            </div>
          {/each}
        </fieldset>

        <div class="two">
          <div class="v2-field">
            <label for="b-notice">Shortest notice</label>
            <select id="b-notice" class="v2-input" name="notice_hours" bind:value={fields.notice}>
              {#each withStored(NOTICE, page.notice_hours, 'hours') as [n, label] (n)}
                <option value={n}>{label}</option>
              {/each}
            </select>
          </div>
          <div class="v2-field">
            <label for="b-ahead">How far ahead</label>
            <select id="b-ahead" class="v2-input" name="days_ahead" bind:value={fields.ahead}>
              {#each withStored(DAYS_AHEAD, page.days_ahead, 'days') as [n, label] (n)}
                <option value={n}>{label}</option>
              {/each}
            </select>
          </div>
          <div class="v2-field">
            <label for="b-gap">Break between meetings</label>
            <select id="b-gap" class="v2-input" name="gap_minutes" bind:value={fields.gap}>
              {#each GAPS as n (n)}<option value={n}>{n ? `${n} minutes` : 'None'}</option>{/each}
            </select>
          </div>
          <div class="v2-field">
            <label for="b-location">Where you meet</label>
            <input
              id="b-location"
              class="v2-input"
              name="location"
              maxlength="300"
              value={page.location}
              placeholder="Your video link, or: I will call you"
            />
            <p class="v2-hint">Only people who book see it.</p>
          </div>
        </div>

        <div class="v2-field">
          <label for="b-message">Message on the page (optional)</label>
          <textarea id="b-message" class="v2-input" name="message" rows="2" maxlength="500"
            >{page.message}</textarea
          >
        </div>

        <div class="v2-field">
          <label for="b-calendar">Hide the times you are busy (optional)</label>
          <p class="v2-hint" style="margin:0 0 8px">
            Paste your calendar's private address. We read only when you are busy, never what it is.
            New events can take a while to show, because the calendar updates this address in its
            own time.
          </p>
          {#if page.has_calendar}
            <p class="v2-sub" style="margin:0 0 8px">
              {#if page.calendar_error}
                <span style="color:var(--v2-rust)">{page.calendar_error}</span>
              {:else if page.calendar_read_at}
                Connected, last read {relativeTime(page.calendar_read_at)}.
              {:else}
                Connected.
              {/if}
            </p>
            <label class="tick">
              <input type="checkbox" name="remove_calendar" /> Disconnect this calendar
            </label>
          {/if}
          <input
            id="b-calendar"
            class="v2-input"
            name="calendar_url"
            maxlength="2000"
            autocomplete="off"
            placeholder={page.has_calendar ? 'Paste another address to replace it' : 'https://'}
          />
          <details>
            <summary>Where do I find it?</summary>
            <p>
              <b>Google Calendar</b>, on a computer: Settings, then your calendar's name under
              Settings for my calendars, then Secret address in iCal format.
            </p>
            <p>
              <b>Outlook</b> on the web: Settings, Calendar, Shared calendars, Publish a calendar. Choose
              Can view when I'm busy, publish, and copy the ICS link.
            </p>
          </details>
        </div>

        <button class="v2-btn v2-btn-primary" type="submit" disabled={busy}>
          {page.exists ? 'Save' : 'Make my link'}
        </button>
      </form>

      {#if page.exists}
        <div class="v2-card" style="overflow:hidden;margin:20px 0">
          <div class="v2-setting newlink">
            <div class="v2-setting-body">
              <b>Get a new link</b>
              <span class="v2-sub small">
                For when strangers have the old one. Meetings already booked stay.
              </span>
            </div>
            <ConfirmAction
              action="?/newLink"
              label="New link"
              confirmLabel="Replace it"
              explain="The old link stops working at once."
            />
          </div>
        </div>
      {/if}
    {/if}

    {#if data.past.length}
      <details class="past">
        <summary>Past meetings</summary>
        <div class="v2-card" style="overflow:hidden;margin-top:10px">
          {@render meetings(data.past, 'past')}
        </div>
      </details>
    {/if}
  </div>
</div>

<style>
  .head {
    display: flex;
    gap: 10px;
    align-items: center;
    margin-bottom: 10px;
  }
  .link {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
  }
  .link code {
    flex: 1 1 260px;
    min-width: 0;
    padding: 9px 11px;
    overflow-wrap: anywhere;
    background: var(--v2-bg-sunk);
    border: 1px solid var(--v2-line);
    border-radius: var(--v2-radius);
    font-size: var(--v2-text-sm);
  }
  .form {
    padding: 16px;
  }
  .two {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 0 16px;
  }
  .tick {
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 32px;
    font-weight: 400;
  }
  .two {
    margin-top: 10px;
  }
  fieldset {
    border: 0;
    padding: 0;
    margin: 4px 0 16px;
  }
  legend {
    font-size: var(--v2-text-sm);
    font-weight: 600;
    padding: 0;
    margin-bottom: 6px;
  }
  .day {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 12px;
    min-height: 44px;
  }
  .day .tick {
    width: 130px;
  }
  .hours {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .hours .v2-input {
    width: auto;
  }
  .meeting .v2-setting-body {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .small {
    font-size: var(--v2-text-xs);
  }
  .note {
    white-space: pre-line;
    overflow-wrap: anywhere;
  }
  .struck {
    text-decoration: line-through;
  }
  details summary {
    cursor: pointer;
    padding: 8px 0;
  }
  @media (max-width: 768px) {
    .booking :global(.v2-btn),
    .booking :global(.v2-input),
    .tick {
      min-height: 44px;
    }
    .two {
      grid-template-columns: 1fr;
    }
    .newlink,
    .meeting {
      flex-wrap: wrap;
    }
    .newlink .v2-setting-body,
    .meeting .v2-setting-body {
      flex-basis: 100%;
    }
  }
</style>
