<script lang="ts">
  import { resolve } from '$app/paths';
  import '../../../../app.css';
  import '#lib/v2/styles/v2.css';
  import imgLogo from '#lib/assets/images/logo.png';
  import { longDate } from '#lib/v2/format.js';
  import type { PageProps } from './$types';

  let { data, form }: PageProps = $props();

  let submitting = $state(false);
</script>

<svelte:head>
  <title>Account deactivated · BottleCRM</title>
</svelte:head>

<div class="v2-root v2-auth">
  <div class="v2-auth-box">
    <a href={resolve('')} class="v2-auth-brand">
      <img src={imgLogo} alt="" />
      <b>BottleCRM</b>
    </a>

    <div class="v2-auth-card">
      <div class="v2-auth-head" style="margin-bottom:16px">
        {#if data.delete_at}
          <h1>Your account is deactivated</h1>
          <p>
            It will be deleted for good on <b>{longDate(data.delete_at)}</b>.
            {#if data.can_restore}
              Restore it to carry on where you left off.
            {:else}
              Changed your mind? Sign in before then and you can restore it.
            {/if}
          </p>
        {:else}
          <h1>Your account is being deleted</h1>
          <p>
            The 30 days are over, so it can no longer be restored. You can sign up again shortly.
          </p>
        {/if}
      </div>

      {#if form?.error}
        <div class="v2-auth-note v2-auth-note-bad" role="alert" style="margin-bottom:12px">
          <span>{form.error}</span>
        </div>
      {/if}

      {#if data.can_restore}
        <form method="POST" onsubmit={() => (submitting = true)}>
          <button type="submit" class="v2-btn v2-btn-primary v2-btn-block" disabled={submitting}>
            {submitting ? 'Restoring…' : 'Restore my account'}
          </button>
        </form>
        <a href={resolve('login')} class="v2-btn v2-btn-block" style="margin-top:9px">
          Leave it deactivated
        </a>
      {:else}
        <a href={resolve('login')} class="v2-btn v2-btn-block">Back to sign in</a>
      {/if}
    </div>
  </div>
</div>
