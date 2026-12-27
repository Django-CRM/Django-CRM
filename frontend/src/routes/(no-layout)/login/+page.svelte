<script lang="ts">
  import { resolve } from '$app/paths';
  import '../../../app.css';
  import '#lib/v2/styles/v2.css';
  import type { SubmitFunction } from '$app/forms';
  import { enhance } from '#lib/enhance.js';

  import imgGoogle from '#lib/assets/images/google.svg';
  import imgLogo from '#lib/assets/images/logo.png';
  import { Mail, Check, Play, Columns3, LifeBuoy, Receipt } from '@lucide/svelte';

  let {
    data = {}
  }: { data?: { google_url?: string | null; demo?: boolean; demoFailed?: boolean } } = $props();

  let isLoading = $state(false);
  let email = $state('');
  let magicLinkSent = $state(false);
  let isSendingLink = $state(false);
  let magicLinkError = $state('');

  function handleGoogleLogin() {
    isLoading = true;
  }

  const handleMagicLink: SubmitFunction<Record<string, unknown>, { error?: string }> = () => {
    isSendingLink = true;
    magicLinkError = '';
    return async ({ result }) => {
      isSendingLink = false;
      if (result?.type === 'success') {
        magicLinkSent = true;
      } else if (result?.type === 'failure') {
        magicLinkError = result.data?.error || 'Something went wrong. Please try again.';
      } else if (!result) {
        magicLinkError = 'Something went wrong. Please try again.';
      }
    };
  };
</script>

<svelte:head>
  <title>Sign in · BottleCRM</title>
  <meta
    name="description"
    content="Sign in to BottleCRM to manage your contacts, deals, and grow your business."
  />
</svelte:head>

<div class="v2-root v2-auth v2-auth-split">
  <aside class="v2-auth-aside">
    <h2>Every lead, deal, ticket and invoice in one place.</h2>
    <ul>
      <li>
        <Columns3 />
        <div><b>Sell</b><span>Follow leads and deals from first reply to signed.</span></div>
      </li>
      <li>
        <LifeBuoy />
        <div><b>Serve</b><span>Answer tickets on time and share what you know.</span></div>
      </li>
      <li>
        <Receipt />
        <div><b>Bill</b><span>Send estimates and invoices, and see what is overdue.</span></div>
      </li>
    </ul>
  </aside>
  <main class="v2-auth-main">
    <div class="v2-auth-box">
      <a href={resolve('')} class="v2-auth-brand">
        <img src={imgLogo} alt="" />
        <b>BottleCRM</b>
      </a>

      <div class="v2-auth-card">
        <div class="v2-auth-head">
          <h1>Sign in</h1>
          <p>Welcome back. Choose how you'd like to continue.</p>
        </div>

        {#if data.demo}
          <!-- A real page load, not a client-side one: the route answers with
             cookies and a redirect, never with a page. -->
          <a
            href={resolve('login/demo')}
            data-sveltekit-reload
            data-sveltekit-preload-data="false"
            class="v2-btn v2-btn-primary v2-btn-block"
          >
            <Play />
            <span>Open the demo workspace</span>
          </a>
          <p class="v2-hint" style="text-align:center">
            Signs you in as the demo administrator. No password needed.
          </p>
          {#if data.demoFailed}
            <div class="v2-auth-note v2-auth-note-bad" style="margin-top:11px" role="alert">
              <span>The demo account could not be opened. Check that the API is running.</span>
            </div>
          {/if}
          <div class="v2-auth-divider">or</div>
        {/if}

        {#if data.google_url}
          <!-- Google's mark keeps a white tile so it stays legible on Accent. One
             Accent button per screen: the demo one takes it when it is shown. -->
          <a
            href={data.google_url}
            rel="external"
            onclick={handleGoogleLogin}
            class="v2-btn v2-btn-block"
            class:v2-btn-primary={!data.demo}
            style:pointer-events={isLoading ? 'none' : null}
            style:opacity={isLoading ? '0.85' : null}
          >
            {#if isLoading}
              <span class="v2-spin"></span>
              <span>Redirecting…</span>
            {:else}
              <img src={imgGoogle} alt="" class="v2-auth-gicon" />
              <span>Continue with Google</span>
            {/if}
          </a>

          <div class="v2-auth-divider">or</div>
        {/if}

        {#if magicLinkSent}
          <div class="v2-auth-note v2-auth-note-ok">
            <Check />
            <div>
              <b>Check your email.</b>
              <div style="font-weight:400;margin-top:2px">
                We sent a sign-in link. It expires in 10 minutes.
              </div>
            </div>
          </div>
        {:else}
          <form
            method="POST"
            use:enhance={handleMagicLink}
            style="display:flex;flex-direction:column;gap:9px"
          >
            <label for="email" class="v2-sr-only">Email address</label>
            <input
              id="email"
              type="email"
              name="email"
              class="v2-input"
              placeholder="you@company.com"
              required
              bind:value={email}
              disabled={isSendingLink}
            />
            <button type="submit" class="v2-btn v2-btn-block" disabled={isSendingLink}>
              {#if isSendingLink}
                <span class="v2-spin"></span>
                <span>Sending…</span>
              {:else}
                <Mail size={15} />
                <span>Continue with email</span>
              {/if}
            </button>
          </form>
          {#if magicLinkError}
            <div class="v2-auth-note v2-auth-note-bad" style="margin-top:11px">
              <span>{magicLinkError}</span>
            </div>
          {/if}
        {/if}
      </div>

      <p class="v2-sub" style="text-align:center;margin:14px 0 0">
        New here? Enter your email above to get started.
      </p>

      <div class="v2-auth-foot">
        <a href="https://bottlecrm.io/privacy-policy">Privacy</a>
        <span class="v2-auth-dot"></span>
        <a href="https://bottlecrm.io/terms-of-service">Terms</a>
        <span class="v2-auth-dot"></span>
        <a href="https://github.com/django-crm/Django-CRM" target="_blank" rel="noopener">GitHub</a>
      </div>
    </div>
  </main>
</div>
