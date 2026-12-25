<script lang="ts">
  import { resolve } from '$app/paths';
  import '../../../../app.css';
  import '#lib/v2/styles/v2.css';
  import imgLogo from '#lib/assets/images/logo.png';
  import { enhance } from '#lib/enhance.js';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let plan = $derived(data.plan);
  let confirm = $state('');
  let busy = $state(false);

  const others = (n: number) => (n === 1 ? '1 other member' : `${n} other members`);
</script>

<svelte:head>
  <title>Delete account · BottleCRM</title>
</svelte:head>

<div class="v2-root v2-auth">
  <div class="v2-auth-box">
    <a href={resolve('')} class="v2-auth-brand">
      <img src={imgLogo} alt="" />
      <b>BottleCRM</b>
    </a>

    <div class="v2-auth-card">
      <div class="v2-auth-head" style="margin-bottom:16px">
        <h1>Delete your account</h1>
        {#if plan}
          <p>
            It is deactivated now and deleted for good after {plan.grace_days} days. Sign in before then
            to restore it.
          </p>
        {/if}
      </div>

      {#if !plan}
        <div class="v2-auth-note v2-auth-note-bad"><span>{data.refused}</span></div>
      {:else}
        <form
          method="POST"
          use:enhance={() => {
            busy = true;
            return async ({ update }) => {
              await update({ reset: false });
              busy = false;
            };
          }}
        >
          {#if plan.organizations.length}
            <div class="v2-label" style="margin-bottom:8px">Your organisations</div>
            {#each plan.organizations as org (org.id)}
              <div class="org">
                <b>{org.name}</b>
                {#if org.outcome === 'leave'}
                  <p>You leave. Nothing changes for everybody else in it.</p>
                {:else if org.outcome === 'delete'}
                  <input type="hidden" name="delete_org_ids" value={org.id} />
                  <p>
                    <strong>Deleted with your account</strong>, with all its records and files,
                    because nobody else is in it. Any paid plan stops.
                  </p>
                {:else}
                  <p>
                    You are its only admin, and it has {others(org.other_members)}. Make someone
                    else an admin first
                    {#if org.id === data.current_org_id}
                      on the <a href={resolve('team')}>team page</a>,
                    {:else}
                      on its team page,
                    {/if}
                    or delete it for everybody.
                  </p>
                  <label class="choice">
                    <input type="checkbox" name="delete_org_ids" value={org.id} />
                    <span>
                      Delete {org.name} and everything in it. Its members get an email and can use it
                      until then. Any paid plan stops.
                    </span>
                  </label>
                {/if}
              </div>
            {/each}
          {/if}

          <p class="v2-sub" style="margin:14px 0">
            Your name, email, phone and photo are removed. In organisations that stay, your past
            work is kept under the name “Deleted user”.
          </p>

          <div class="v2-field">
            <label for="f-confirm">Type DELETE to confirm</label>
            <input
              id="f-confirm"
              name="confirm"
              class="v2-input"
              autocomplete="off"
              autocapitalize="characters"
              bind:value={confirm}
              required
            />
          </div>

          {#if form?.error}
            <div class="v2-auth-note v2-auth-note-bad" role="alert" style="margin-top:12px">
              <span>{form.error}</span>
            </div>
          {/if}

          <button
            type="submit"
            class="v2-btn v2-btn-primary v2-btn-block"
            style="margin-top:14px"
            disabled={busy || confirm.trim() !== 'DELETE'}
          >
            {busy ? 'Deleting…' : 'Delete my account'}
          </button>
        </form>
      {/if}
      <a
        href={resolve(data.current_org_id ? 'profile' : 'org')}
        class="v2-btn v2-btn-block"
        style="margin-top:9px"
      >
        {plan ? 'Keep my account' : 'Back'}
      </a>
    </div>
  </div>
</div>

<style>
  .org {
    border: 1px solid var(--v2-line);
    border-radius: var(--v2-radius);
    padding: 11px 13px;
    margin-bottom: 8px;
    font-size: 13px;
    overflow-wrap: anywhere;
  }
  .org p {
    margin: 3px 0 0;
    color: var(--v2-slate);
  }
  .choice {
    display: flex;
    gap: 10px;
    align-items: flex-start;
    padding: 12px 0 4px;
    min-height: 44px;
    cursor: pointer;
  }
  .choice input {
    flex: none;
    width: 18px;
    height: 18px;
    margin-top: 1px;
  }
</style>
