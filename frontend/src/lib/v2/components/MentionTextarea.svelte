<script lang="ts">
  import { mentionAt, insertMention, matchPeople, type MentionPerson } from '#lib/v2/mentions.js';
  import type { HTMLTextareaAttributes } from 'svelte/elements';

  /**
   * A textarea that offers people from `people` while an `@` handle is being
   * typed. Arrow keys move, Enter or Tab inserts, Escape closes. Every other
   * attribute goes to the textarea, and `ref` is the textarea element.
   */
  // No fallback on `ref`: Svelte refuses `bind:ref={undefined}` against one.
  let {
    value = $bindable(''),
    people = [],
    ref = $bindable(),
    ...rest
  }: Omit<HTMLTextareaAttributes, 'value'> & {
    value: string;
    people?: MentionPerson[];
    ref?: HTMLTextAreaElement;
  } = $props();

  const listId = $props.id();
  let typing: { start: number; query: string } | null = $state(null);
  let active = $state(0);
  const matches = $derived.by(() => (typing ? matchPeople(people, typing.query) : []));
  const open = $derived(matches.length > 0);

  function detect() {
    typing = ref ? mentionAt(value, ref.selectionStart) : null;
    active = 0;
  }

  function pick(person: MentionPerson) {
    if (!typing || !ref) return;
    const next = insertMention(value, typing.start, ref.selectionStart, person.username);
    value = next.text;
    typing = null;
    requestAnimationFrame(() => {
      ref?.focus();
      ref?.setSelectionRange(next.caret, next.caret);
    });
  }

  function onkeydown(event: KeyboardEvent) {
    if (!open) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const step = event.key === 'ArrowDown' ? 1 : -1;
      active = (active + step + matches.length) % matches.length;
    } else if (event.key === 'Enter' || event.key === 'Tab') {
      event.preventDefault();
      pick(matches[active]);
    } else if (event.key === 'Escape') {
      event.preventDefault();
      typing = null;
    }
  }

  function onkeyup(event: KeyboardEvent) {
    if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) detect();
  }
</script>

<div class="mention">
  <textarea
    bind:this={ref}
    bind:value
    {...rest}
    aria-autocomplete="list"
    aria-controls={open ? listId : undefined}
    aria-activedescendant={open ? `${listId}-${active}` : undefined}
    oninput={detect}
    onclick={detect}
    onblur={() => (typing = null)}
    {onkeydown}
    {onkeyup}></textarea>
  {#if open}
    <ul id={listId} class="mention-list" role="listbox" aria-label="People to mention">
      {#each matches as person, i (person.username)}
        <li
          id={`${listId}-${i}`}
          role="option"
          tabindex="-1"
          aria-selected={i === active}
          class:active={i === active}
          onpointerdown={(event) => {
            // Before the textarea blurs, so the pick still knows where the handle is.
            event.preventDefault();
            pick(person);
          }}
        >
          <span class="mention-name">{person.name}</span>
          <span class="mention-handle">@{person.username}</span>
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .mention {
    position: relative;
  }
  .mention-list {
    position: absolute;
    top: 100%;
    left: 0;
    right: 0;
    /* Above the menus (20), below the scrims and drawers (60). */
    z-index: 40;
    margin: 4px 0 0;
    padding: 4px;
    list-style: none;
    max-height: 240px;
    overflow-y: auto;
    background: var(--v2-card);
    border: 1px solid var(--v2-line);
    border-radius: 6px;
  }
  .mention-list li {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    min-height: var(--v2-tap);
    padding: 0 10px;
    border-radius: 6px;
    cursor: pointer;
    font-size: var(--v2-text-md);
  }
  .mention-list li.active,
  .mention-list li:hover {
    background: var(--v2-line-soft);
  }
  .mention-name,
  .mention-handle {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .mention-name {
    color: var(--v2-ink);
    font-weight: 550;
  }
  .mention-handle {
    color: var(--v2-slate);
    font-size: var(--v2-text-sm);
  }
</style>
