<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import '../../app.css';
  import '#lib/v2/styles/v2.css';
  import { page } from '$app/state';
  import { afterNavigate } from '$app/navigation';
  import Sidebar from '#lib/v2/components/Sidebar.svelte';
  import { isOrgAdmin } from '#lib/admin.js';
  import { objectNavItems } from '#lib/v2/custom-objects.js';
  import { BILLING_HREF, shellNotice } from '#lib/v2/billing.js';
  import CommandPalette from '#lib/v2/components/CommandPalette.svelte';
  import {
    Search,
    Sun,
    Columns3,
    LifeBuoy,
    Receipt,
    Target,
    CircleCheck,
    Plus,
    Menu
  } from '@lucide/svelte';
  import { tabBar, fabAction } from '#lib/v2/nav.js';
  import type { LayoutProps } from './$types';

  let { data, children }: LayoutProps = $props();

  let paletteOpen = $state(false);

  // The sidebar is hidden below 768px, and the tab bar only carries four of the
  // ~16 destinations. This drawer is how a phone reaches the rest of the nav and
  // the footer: profile, notifications, help, sign out. It reuses the same
  // <Sidebar>, so the two can never drift apart. Closes itself on navigation.
  let menuOpen = $state(false);
  afterNavigate(() => (menuOpen = false));

  /** Focus the panel on open so Escape reaches it and keyboard users land inside. */
  function autofocus(node: HTMLElement) {
    node.focus();
  }

  const ICONS: Record<string, typeof Sun> = {
    Sun,
    Columns3,
    LifeBuoy,
    Receipt,
    Target,
    CircleCheck,
    Plus
  };

  /** The tab bar and the button follow the org's switched-on modules. */
  let tabs = $derived(
    tabBar(data.modules, data.org.terminology).map((tab) => ({ ...tab, icon: ICONS[tab.icon] }))
  );
  let fab = $derived(fabAction(data.modules));
  let billingNotice = $derived(shellNotice(data, page.url.pathname));

  const isActive = (href: string, exact: boolean | undefined) =>
    exact ? page.url.pathname === href : page.url.pathname.startsWith(href);

  function onkeydown(e: KeyboardEvent) {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      paletteOpen = !paletteOpen;
    } else if (e.key === 'Escape' && menuOpen) {
      menuOpen = false;
    }
  }
</script>

<svelte:head>
  <title>BottleCRM v2</title>
  <meta name="robots" content="noindex" />
</svelte:head>

<svelte:window {onkeydown} />

<div class="v2-root v2-shell">
  <Sidebar
    counts={data.counts}
    org={data.org}
    isAdmin={isOrgAdmin(data)}
    terminology={data.org.terminology}
    modules={data.modules}
    objects={objectNavItems(data.customObjects)}
    onsearch={() => (paletteOpen = true)}
  />
  <div class="v2-main">
    <!-- Phone top bar. The sidebar is hidden below 768px; this replaces the
         org mark and the search affordance it carried. -->
    <div class="v2-mobile-top">
      <button
        class="v2-btn v2-btn-quiet"
        type="button"
        onclick={() => (menuOpen = true)}
        aria-label="Open menu"
        aria-expanded={menuOpen}
      >
        <Menu />
      </button>
      <span class="v2-mark">{data.org.name.slice(0, 1)}</span>
      <h2>{data.org.name}</h2>
      <button
        class="v2-btn v2-btn-quiet"
        type="button"
        style="margin-left:auto"
        onclick={() => (paletteOpen = true)}
        aria-label="Search"
      >
        <Search />
      </button>
    </div>

    {#if billingNotice}
      <div class="billing-notice" role="status">
        <span>{billingNotice}</span>
        <a href={resolve(asInternalPath(BILLING_HREF))}>Open Billing</a>
      </div>
    {/if}

    {@render children()}

    <nav class="v2-tabbar" aria-label="Sections">
      {#each tabs as tab (tab.href)}
        <a
          href={resolve(asInternalPath(tab.href))}
          aria-current={isActive(tab.href, tab.exact) ? 'page' : undefined}
        >
          <tab.icon />
          {tab.label}
        </a>
      {/each}
    </nav>
  </div>

  <!-- Both live inside .v2-root so they inherit the scoped tokens; both are
       position:fixed, so the shell's overflow:hidden does not clip them. -->
  {#if fab}
    <a class="v2-fab" href={resolve(asInternalPath(fab.href))} aria-label={fab.label}>
      <Plus size={21} />
    </a>
  {/if}

  <!-- Mobile navigation drawer. Only openable from the mobile top bar, so it
       never surfaces on desktop; a backdrop click, Escape, or navigating all
       close it. It renders the same <Sidebar> the desktop shows. -->
  {#if menuOpen}
    <div
      class="v2-drawer-scrim"
      role="presentation"
      onclick={(e) => {
        if (e.target === e.currentTarget) menuOpen = false;
      }}
    >
      <div
        class="v2-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Navigation"
        tabindex="-1"
        use:autofocus
        onkeydown={(e) => {
          if (e.key === 'Escape') {
            e.preventDefault();
            menuOpen = false;
          }
        }}
      >
        <Sidebar
          counts={data.counts}
          org={data.org}
          isAdmin={isOrgAdmin(data)}
          terminology={data.org.terminology}
          modules={data.modules}
          objects={objectNavItems(data.customObjects)}
          onsearch={() => {
            menuOpen = false;
            paletteOpen = true;
          }}
        />
      </div>
    </div>
  {/if}

  <CommandPalette open={paletteOpen} modules={data.modules} onclose={() => (paletteOpen = false)} />
</div>

<style>
  .billing-notice {
    flex: none;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 12px;
    padding: 9px var(--v2-pad);
    border-bottom: 1px solid color-mix(in srgb, var(--v2-rust) 28%, transparent);
    background: color-mix(in srgb, var(--v2-rust) 9%, transparent);
    font-size: 12.5px;
    font-weight: 600;
  }
  .billing-notice a {
    color: var(--v2-rust);
  }
  @media (max-width: 768px) {
    .billing-notice a {
      display: inline-flex;
      align-items: center;
      min-height: 44px;
    }
  }
</style>
