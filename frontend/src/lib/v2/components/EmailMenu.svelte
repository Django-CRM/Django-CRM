<script lang="ts">
  /**
   * The Email button on a person's page. Everything in it is a link to the
   * reader's own mail app; nothing is sent from here. With `templates` null
   * (they could not be read) it is a plain link to a blank email.
   */
  import { resolve } from '$app/paths';
  import { Mail } from '@lucide/svelte';
  import ActionMenu from './ActionMenu.svelte';
  import { mailtoHref } from '#lib/v2/email-templates.js';
  import type { components } from '#lib/api-schema.js';

  let {
    email,
    templates,
    onopen
  }: {
    email: string;
    templates: components['schemas']['EmailTemplate'][] | null;
    /** Runs when an email is opened, for the page to offer logging it. */
    onopen?: () => void;
  } = $props();

  let blank = $derived(mailtoHref({ to: email, subject: '', body: '' }));
</script>

{#if templates}
  <ActionMenu label="Email" icon={Mail}>
    <li><a href={blank} onclick={onopen}>Blank email</a></li>
    {#each templates as t (t.id)}
      {#if t.filled}
        <li>
          <a href={mailtoHref(t.filled)} onclick={onopen}>
            <span class="name">
              {t.name}
              {#if t.filled.missing.length}
                <small>Nothing to fill in for {t.filled.missing.join(', ')}</small>
              {/if}
            </span>
          </a>
        </li>
      {/if}
    {/each}
    <li>
      <a href={resolve('settings/email-templates')}>
        {templates.length ? 'Edit templates' : 'Write a template'}
      </a>
    </li>
  </ActionMenu>
{:else}
  <a class="v2-btn" href={blank} onclick={onopen}>
    <Mail /><span class="v2-word-wide">Email</span>
  </a>
{/if}

<style>
  .name {
    display: grid;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  small {
    color: var(--v2-slate);
    font-size: var(--v2-text-xs);
  }
</style>
