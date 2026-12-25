<script lang="ts">
  import { onDestroy, untrack } from 'svelte';
  import { goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import ImportFlow from '#lib/components/import/ImportFlow.svelte';
  import { enhance } from '#lib/enhance.js';
  import { IMPORT_ENTITIES } from '#lib/import/entities.js';
  import { asInternalPath } from '#lib/utils/paths.js';
  import PageHeader from '#lib/v2/components/PageHeader.svelte';
  import { todayIn } from '#lib/v2/dates.js';
  import { followUpChoices, isPersonKind, type PersonKind } from '#lib/v2/first-person.js';
  import { longDate } from '#lib/v2/format.js';
  import { isOn } from '#lib/v2/modules.js';
  import { beginSubmit } from '#lib/v2/submission.js';
  import type { PageProps, SubmitFunction } from './$types';

  let { data, form: result }: PageProps = $props();

  const blank = { first_name: '', last_name: '', email: '', phone: '' };
  let typed = $state(
    untrack(() => ({ ...blank, ...(result && 'values' in result ? result.values : {}) }))
  );
  let chosen: PersonKind = $state(
    untrack(() =>
      result && 'kind' in result && isPersonKind(result.kind) ? result.kind : 'contacts'
    )
  );
  // Set by "Add another", which goes back to the form without a page load.
  let another = $state(false);

  let leadsOn = $derived(isOn(data.modules, 'leads'));
  let tasksOn = $derived(isOn(data.modules, 'tasks'));
  let person = $derived(!another && result && 'person' in result ? result.person : undefined);
  let due = $derived(result && 'due' in result ? result.due : undefined);
  let failure = $derived(!another && result && 'error' in result ? result.error : undefined);
  let choices = $derived(followUpChoices(todayIn(data.org.timezone)));

  const submission = $state({ busy: false });
  const submit: SubmitFunction = ({ cancel }) => {
    const finish = beginSubmit(submission, cancel);
    return async (outcome) => {
      await finish?.(outcome);
      another = false;
    };
  };

  function addAnother() {
    typed = { ...blank };
    another = true;
  }

  // `ImportFlow` calls `onDone` even after this page is gone, so someone who
  // left mid-import is not pulled back to the list.
  let destroyed = false;
  onDestroy(() => (destroyed = true));

  const CHOICES = [
    {
      entity: 'contacts' as const,
      title: 'Customers and people you work with',
      line: 'Saved as contacts.'
    },
    {
      entity: 'leads' as const,
      title: 'People you’re trying to sell to',
      line: 'Saved as leads to follow up.'
    }
  ];
</script>

<svelte:head>
  <title>Add your first person · BottleCRM</title>
</svelte:head>

<PageHeader title="Add your first person" center width="720px">
  {#snippet sub()}Start with someone you spoke to this week, or bring in a spreadsheet.{/snippet}
  {#snippet actions()}
    <a class="v2-btn v2-btn-quiet" href={resolve('')} style="min-height:44px">Skip for now</a>
  {/snippet}
</PageHeader>

<div class="v2-scroll">
  <div class="v2-pad" style="max-width:720px;margin:0 auto;padding-top:14px;padding-bottom:26px">
    {#if person}
      <div class="v2-card step" role="status">
        {#if due || !tasksOn}
          <h2>{due ? 'Follow-up set' : `${person.name} is saved`}</h2>
          <p class="v2-sub">
            {#if due}
              “Follow up with {person.name}” will be on your Today page on {longDate(due)}.
            {:else}
              Add a few more people, or have a look around.
            {/if}
          </p>
          <div class="row">
            <a class="v2-btn v2-btn-primary" href={resolve('')}>Go to Today</a>
            <button class="v2-btn" type="button" onclick={addAnother}>Add another person</button>
          </div>
        {:else}
          <h2>{person.name} is saved. When will you follow up?</h2>
          <p class="v2-sub">We’ll put it on your Today page for that day.</p>
          {#if failure}<p class="v2-error" role="alert">{failure}</p>{/if}
          <form method="POST" action="?/followUp" use:enhance={submit}>
            <input type="hidden" name="kind" value={person.kind} />
            <input type="hidden" name="id" value={person.id} />
            <input type="hidden" name="name" value={person.name} />
            <div class="row">
              {#each choices as choice (choice.date)}
                <button
                  class="v2-btn"
                  name="due_date"
                  value={choice.date}
                  disabled={submission.busy}
                >
                  {choice.label}
                </button>
              {/each}
            </div>
          </form>
          <button class="v2-btn v2-btn-quiet later" type="button" onclick={addAnother}>
            No follow-up, add another person
          </button>
        {/if}
      </div>
    {:else}
      <div class="welcome-choices" role="radiogroup" aria-label="Who are you adding?">
        {#each leadsOn ? CHOICES : CHOICES.filter((c) => c.entity !== 'leads') as c (c.entity)}
          <!-- Radios of the form below, so the choice counts before scripts load. -->
          <label class="v2-card welcome-choice">
            <input
              type="radio"
              name="kind"
              form="add-person"
              value={c.entity}
              bind:group={chosen}
            />
            <span class="welcome-text">
              <span style="font-weight:640;letter-spacing:-0.012em">{c.title}</span>
              <span class="v2-sub">{c.line}</span>
            </span>
          </label>
        {/each}
      </div>

      <form id="add-person" class="v2-card step" method="POST" action="?/add" use:enhance={submit}>
        {#if failure}<p class="v2-error" role="alert">{failure}</p>{/if}
        <div class="pair">
          <div class="v2-field">
            <label for="w-first">First name</label>
            <input
              id="w-first"
              name="first_name"
              class="v2-input"
              autocomplete="off"
              bind:value={typed.first_name}
            />
          </div>
          <div class="v2-field">
            <label for="w-last">Last name</label>
            <input
              id="w-last"
              name="last_name"
              class="v2-input"
              autocomplete="off"
              bind:value={typed.last_name}
            />
          </div>
          <div class="v2-field">
            <label for="w-phone">Phone (optional)</label>
            <input
              id="w-phone"
              name="phone"
              type="tel"
              class="v2-input"
              autocomplete="off"
              bind:value={typed.phone}
            />
          </div>
          <div class="v2-field">
            <label for="w-email">Email (optional)</label>
            <input
              id="w-email"
              name="email"
              type="email"
              class="v2-input"
              autocomplete="off"
              bind:value={typed.email}
            />
          </div>
        </div>
        <div class="row">
          <button class="v2-btn v2-btn-primary" type="submit" disabled={submission.busy}>
            Add person
          </button>
          <a class="v2-btn v2-btn-quiet" href={resolve(asInternalPath(`/${chosen}/new`))}>
            Use the full form
          </a>
        </div>
      </form>

      <h2 class="or">Or bring everyone in from a spreadsheet</h2>
      <ImportFlow
        entity={chosen}
        onUseLeads={leadsOn ? () => (chosen = 'leads') : undefined}
        onDone={() => {
          if (!destroyed) goto(resolve(asInternalPath(IMPORT_ENTITIES[chosen].listHref)));
        }}
      />
    {/if}
  </div>
</div>

<style>
  .welcome-choices {
    display: grid;
    grid-template-columns: 1fr;
    gap: 10px;
    margin-bottom: 14px;
  }
  .welcome-choice {
    display: flex;
    align-items: center;
    gap: 12px;
    min-height: 64px;
    padding: 14px 16px;
    cursor: pointer;
  }
  .welcome-choice input {
    flex: none;
    margin: 0;
    accent-color: var(--v2-ink);
  }
  .welcome-text {
    display: flex;
    flex-direction: column;
    gap: 3px;
  }
  .welcome-choice:has(input:checked) {
    border-color: var(--v2-ink);
    box-shadow: inset 0 0 0 1px var(--v2-ink);
  }
  .step {
    padding: 16px;
  }
  .step h2,
  .or {
    font-size: 15px;
    font-weight: 640;
    letter-spacing: -0.012em;
    margin: 0;
  }
  .step .v2-sub {
    margin: 3px 0 14px;
  }
  .or {
    margin: 26px 0 10px;
  }
  .pair {
    display: grid;
    grid-template-columns: 1fr;
    column-gap: 14px;
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    gap: 9px;
  }
  .row .v2-btn,
  .later {
    min-height: 44px;
  }
  .later {
    margin-top: 9px;
  }
  @media (min-width: 768px) {
    .welcome-choices,
    .pair {
      grid-template-columns: 1fr 1fr;
    }
  }
</style>
