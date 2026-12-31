<script lang="ts">
  import { enhance } from '#lib/enhance.js';
  import { shortDate } from '#lib/v2/format.js';
  import { Check, ListChecks } from '@lucide/svelte';

  /** What has to be done in the stage a deal is in, each a press to tick or untick. */
  let {
    steps,
    stage,
    error = null
  }: {
    steps: {
      id: string;
      label: string;
      done: boolean;
      done_by: string;
      done_at: string | null;
    }[];
    stage: string;
    error?: string | null;
  } = $props();

  let busy = $state(false);
  let left = $derived(steps.filter((s) => !s.done).length);
</script>

<section class="v2-card steps" aria-labelledby="stage-steps-title">
  <div class="v2-group-head">
    <ListChecks size={14} aria-hidden="true" />
    <h2 id="stage-steps-title">Steps in {stage}</h2>
    <span class="v2-num">{steps.length - left} of {steps.length}</span>
  </div>
  <form
    method="POST"
    action="?/step"
    use:enhance={() => {
      busy = true;
      return async ({ update }) => {
        await update({ reset: false });
        busy = false;
      };
    }}
  >
    <ul class="v2-lines">
      {#each steps as step (step.id)}
        <li class="v2-line">
          <button
            class="step"
            class:done={step.done}
            role="checkbox"
            aria-checked={step.done}
            name="tick"
            value="{step.done ? 'undo' : 'done'}:{step.id}"
            disabled={busy}
          >
            <span class="box">
              {#if step.done}<Check size={12} aria-hidden="true" />{/if}
            </span>
            <span class="label">{step.label}</span>
            {#if step.done_at}
              <span class="who">
                {[step.done_by, shortDate(step.done_at)].filter(Boolean).join(', ')}
              </span>
            {/if}
          </button>
        </li>
      {/each}
    </ul>
  </form>
  {#if left}
    <p class="v2-sub note">Finish these before the deal moves on.</p>
  {/if}
  {#if error}<p class="v2-error note" role="alert">{error}</p>{/if}
</section>

<style>
  .steps {
    margin-bottom: 14px;
  }
  .v2-group-head {
    align-items: center;
    min-height: 34px;
  }
  .step {
    display: flex;
    flex: 1;
    align-items: center;
    gap: 9px;
    min-width: 0;
    min-height: 28px;
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
  .box {
    display: grid;
    flex: none;
    place-items: center;
    width: 16px;
    height: 16px;
    border: 1.5px solid var(--v2-control);
    border-radius: 4px;
  }
  .done .box {
    border-color: var(--v2-moss);
    background: var(--v2-moss);
    color: var(--v2-card);
  }
  .label {
    flex: 1;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .done .label,
  .who {
    color: var(--v2-slate);
  }
  .who {
    font-size: var(--v2-text-xs);
  }
  .note {
    margin: 0;
    padding: 6px 10px 10px;
    font-size: var(--v2-text-sm);
  }
  @media (max-width: 768px) {
    .step {
      min-height: 44px;
    }
  }
</style>
