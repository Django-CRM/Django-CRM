<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import '../../app.css';
  import '#lib/v2/styles/v2.css';
  import { tick, untrack } from 'svelte';
  import { page } from '$app/state';
  import { afterNavigate } from '$app/navigation';
  import Sidebar from '#lib/v2/components/Sidebar.svelte';
  import { isOrgAdmin } from '#lib/admin.js';
  import { objectNavItems } from '#lib/v2/custom-objects.js';
  import { BILLING_HREF, shellNotice } from '#lib/v2/billing.js';
  import CommandPalette from '#lib/v2/components/CommandPalette.svelte';
  import TabBar from '#lib/v2/components/TabBar.svelte';
  import { Search, Menu, X } from '@lucide/svelte';
  import type { LayoutProps, Snapshot } from './$types';

  let { data, children }: LayoutProps = $props();

  let paletteOpen = $state(false);

  // The sidebar is hidden below 1024px, and a phone's bottom bar only carries
  // four of the ~16 destinations. This drawer is how a phone or an upright tablet
  // reaches the rest of the nav and the footer. It reuses the same <Sidebar>, so
  // the two can never drift apart. Closes itself on navigation.
  let menuOpen = $state(false);
  let slim = $state(untrack(() => data.slimNav));
  function toggleSlim() {
    slim = !slim;
    // A cookie, so the server draws the right width before any script runs.
    document.cookie = `nav=${slim ? 'slim' : 'full'}; path=/; max-age=31536000; samesite=lax`;
  }
  let menuButton: HTMLButtonElement | undefined = $state();
  let content: HTMLElement | undefined = $state();

  // On a phone the content element scrolls, and it outlives the page inside it.
  // Going back is left to the snapshot, which returns to the same place.
  afterNavigate(({ from, to, type }) => {
    menuOpen = false;
    if (type !== 'popstate' && !to?.url.hash && from?.url.pathname !== to?.url.pathname) {
      content?.scrollTo(0, 0);
    }
  });
  export const snapshot: Snapshot<number> = {
    capture: () => content?.scrollTop ?? 0,
    restore: (top) => content?.scrollTo(0, top)
  };

  /** Closing without going anywhere puts focus back where it was. */
  async function closeMenu() {
    menuOpen = false;
    await tick();
    menuButton?.focus();
  }

  /** Focus the panel on open so Escape reaches it and keyboard users land inside. */
  function autofocus(node: HTMLElement) {
    node.focus();
  }

  let billingNotice = $derived(shellNotice(data, page.url.pathname));

  function onkeydown(e: KeyboardEvent) {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      paletteOpen = !paletteOpen;
    } else if (e.key === 'Escape' && menuOpen) {
      closeMenu();
    }
  }
</script>

<svelte:head>
  <title>BottleCRM</title>
  <meta name="robots" content="noindex" />
</svelte:head>

<!-- Turned on its side, a tablet has the sidebar again; an open drawer would
     leave the page behind it inert. -->
<svelte:window {onkeydown} onresize={() => innerWidth >= 1024 && (menuOpen = false)} />

<div class="v2-root v2-shell">
  <a class="v2-skip" href="#content" data-sveltekit-reload>Skip to content</a>
  <Sidebar
    counts={data.counts}
    org={data.org}
    viewer={data.viewer}
    isAdmin={isOrgAdmin(data)}
    terminology={data.org.terminology}
    modules={data.modules}
    objects={objectNavItems(data.customObjects)}
    {slim}
    onslim={toggleSlim}
    onsearch={() => (paletteOpen = true)}
  />
  <!-- Inert under the drawer, so Tab stays in the menu that covers it. -->
  <div class="v2-main" inert={menuOpen}>
    <!-- Phone and tablet top bar. The sidebar is hidden below 1024px; this replaces the
         org mark and the search affordance it carried. -->
    <div class="v2-mobile-top">
      <button
        class="v2-btn v2-btn-quiet"
        type="button"
        bind:this={menuButton}
        onclick={() => (menuOpen = true)}
        aria-label="Open menu"
        aria-expanded={menuOpen}
      >
        <Menu />
      </button>
      <span class="v2-mark">{data.org.name.slice(0, 1)}</span>
      <span class="v2-mobile-org">{data.org.name}</span>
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

    <main class="v2-content" id="content" tabindex="-1" bind:this={content}>
      {@render children()}
    </main>

    <TabBar modules={data.modules} terminology={data.org.terminology} />
  </div>

  <!-- Mobile navigation drawer. Only openable from the mobile top bar, so it
       never surfaces on desktop; a backdrop click, Escape, or navigating all
       close it. It renders the same <Sidebar> the desktop shows. -->
  {#if menuOpen}
    <div
      class="v2-drawer-scrim"
      role="presentation"
      onclick={(e) => {
        if (e.target === e.currentTarget) closeMenu();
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
            // The window listens for Escape too.
            e.stopPropagation();
            closeMenu();
          }
        }}
      >
        <Sidebar
          counts={data.counts}
          org={data.org}
          viewer={data.viewer}
          isAdmin={isOrgAdmin(data)}
          terminology={data.org.terminology}
          modules={data.modules}
          objects={objectNavItems(data.customObjects)}
          onsearch={() => {
            menuOpen = false;
            paletteOpen = true;
          }}
        />
        <button class="menu-close" type="button" aria-label="Close menu" onclick={closeMenu}>
          <X size={20} />
        </button>
      </div>
    </div>
  {/if}

  <CommandPalette open={paletteOpen} modules={data.modules} onclose={() => (paletteOpen = false)} />
</div>

<style>
  .menu-close {
    position: absolute;
    top: 7px;
    right: 8px;
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    border: 0;
    border-radius: 6px;
    background: none;
    color: var(--v2-nav-ink);
    cursor: pointer;
  }
  .billing-notice {
    flex: none;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 12px;
    padding: 9px var(--v2-pad);
    border-bottom: 1px solid color-mix(in srgb, var(--v2-rust) 28%, transparent);
    background: color-mix(in srgb, var(--v2-rust) 9%, transparent);
    font-size: var(--v2-text-sm);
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
