<script lang="ts">
  /**
   * Pick a free time: a day, then a time on it, in the visitor's own zone.
   * The zone is the browser's, so nothing is listed until the page is running.
   */
  import { onMount } from 'svelte';
  import { daysOf, dayLabel, timeLabel } from '#lib/v2/bookings.js';

  let {
    starts,
    zone = $bindable(''),
    picked = $bindable(''),
    fallbackZone
  }: { starts: string[]; zone?: string; picked?: string; fallbackZone: string } = $props();

  let zones = $state<string[]>([]);
  let chosenDay = $state('');

  onMount(() => {
    const own = Intl.DateTimeFormat().resolvedOptions().timeZone || fallbackZone;
    zones = [...new Set([own, fallbackZone, ...Intl.supportedValuesOf('timeZone'), 'UTC'])].sort();
    zone = own;
  });

  let days = $derived(zone ? daysOf(starts, zone) : []);
  let day = $derived(days.find((d) => d.key === chosenDay) ?? days[0]);
</script>

{#if !zone}
  <p class="v2-sub">Loading the free times…</p>
{:else if !days.length}
  <p class="v2-sub">There are no free times right now. Try again in a few days.</p>
{:else}
  <div class="v2-label" id="bk-day">Day</div>
  <div class="days" role="group" aria-labelledby="bk-day">
    {#each days as d (d.key)}
      <button
        type="button"
        class="pick"
        class:on={d.key === day?.key}
        aria-pressed={d.key === day?.key}
        onclick={() => {
          chosenDay = d.key;
          picked = '';
        }}
      >
        {dayLabel(d.starts[0], zone)}
      </button>
    {/each}
  </div>

  <div class="v2-label" id="bk-time">Time</div>
  <div class="times" role="group" aria-labelledby="bk-time">
    {#each day?.starts ?? [] as at (at)}
      <button
        type="button"
        class="pick v2-num"
        class:on={at === picked}
        aria-pressed={at === picked}
        onclick={() => (picked = at)}
      >
        {timeLabel(at, zone)}
      </button>
    {/each}
  </div>

  <div class="v2-field zone">
    <label for="bk-zone">Times are shown for</label>
    <select id="bk-zone" class="v2-input" bind:value={zone}>
      {#each zones as name (name)}
        <option value={name}>{name.replace(/_/g, ' ')}</option>
      {/each}
    </select>
  </div>
{/if}

<style>
  .days {
    display: flex;
    gap: 8px;
    overflow-x: auto;
    padding: 8px 0 14px;
  }
  .times {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(96px, 1fr));
    gap: 8px;
    padding: 8px 0 18px;
    max-height: 320px;
    overflow-y: auto;
  }
  .pick {
    flex: none;
    min-height: 44px;
    padding: 0 14px;
    border: 1px solid var(--v2-line);
    border-radius: var(--v2-radius);
    background: var(--v2-card);
    color: var(--v2-ink);
    font: inherit;
    cursor: pointer;
  }
  .pick:hover {
    background: var(--v2-hover);
  }
  .pick.on {
    background: var(--v2-ink);
    border-color: var(--v2-ink);
    color: var(--v2-paper);
  }
  .zone {
    max-width: 320px;
  }
</style>
