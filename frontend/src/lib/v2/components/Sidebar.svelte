<script lang="ts">
  import { resolve } from '$app/paths';
  import { asInternalPath } from '#lib/utils/paths.js';
  import { page } from '$app/state';
  import {
    Sun,
    ChartColumn,
    Columns3,
    Target,
    Building2,
    Users,
    CircleCheck,
    LifeBuoy,
    BookOpen,
    Receipt,
    Trophy,
    Clock,
    UserCog,
    CircleUser,
    CircleHelp,
    FileText,
    Bell,
    SlidersHorizontal,
    Search,
    Smartphone,
    Boxes,
    Briefcase,
    ChevronsUpDown,
    PanelLeft,
    Plus,
    LogOut
  } from '@lucide/svelte';
  import { quickAdds, sidebarGroups } from '#lib/v2/nav.js';
  import { dismissable } from '#lib/v2/menu.js';
  import Avatar from '#lib/v2/components/Avatar.svelte';
  import type { ModuleRow } from '#lib/v2/modules.js';

  /**
   * One flat tree, grouped by what the person is doing rather than by which
   * Django app owns the model. Every label matches the route it lands on and
   * the page title it lands on; "Pipeline" goes to /v2/pipeline, which is
   * titled "Pipeline".
   *
   * v1 had /leads listed twice, as "Pipeline" and as "Leads", and a "Deals"
   * entry pointing at /opportunities while /deals 404'd.
   *
   * `isAdmin` is the server-derived admin fact (`isOrgAdmin` over the app
   * layout data, which reads the JWT). It only decides which destinations to
   * *show*. Every hidden one is still enforced
   * by the backend, so this is UX, not access control. An item marked `admin`
   * is one where a member gets nothing but a "for administrators" gate, so
   * showing it would only teach them to bounce off it.
   *
   * `termKey` marks the handful of entity destinations a vertical pack may
   * relabel (see `#lib/terminology.js`). The string in `label` below is only
   * ever the fallback an org with no pack, or no override for that key,
   * still renders; the derived `groups` below is what actually resolves it
   * against `terminology`. No other label branches on the org at all.
   */
  let {
    counts = {},
    org = { name: 'BottleCRM' },
    viewer = { name: '', email: '' },
    isAdmin = false,
    terminology = undefined,
    modules = null,
    objects = [],
    slim = false,
    onslim = undefined,
    onsearch = () => {}
  }: {
    counts?: Record<string, number>;
    org?: { name: string };
    viewer?: { name: string; email: string };
    isAdmin?: boolean;
    terminology?: Record<string, string> | null;
    modules?: ModuleRow[] | null;
    objects?: { href: string; label: string }[];
    /** Icons alone. The drawer passes no `onslim`, so it has no such button. */
    slim?: boolean;
    onslim?: () => void;
    onsearch?: () => void;
  } = $props();

  const ICONS: Record<string, typeof Sun> = {
    Sun,
    ChartColumn,
    Columns3,
    Target,
    Building2,
    Users,
    CircleCheck,
    LifeBuoy,
    BookOpen,
    Receipt,
    Trophy,
    Clock,
    UserCog,
    FileText,
    SlidersHorizontal,
    Boxes,
    Briefcase
  };

  // The groups come from `sidebarGroups`: admin-only items dropped for
  // members, relabelled entities resolved through `terminology`, items of
  // switched-off modules left out. Custom objects join as their own group.
  let groups = $derived(
    sidebarGroups(modules, { isAdmin, terminology })
      .map((group) => ({
        ...group,
        items: group.items.map((item) => ({ ...item, icon: ICONS[item.icon] }))
      }))
      .concat(
        objects.length
          ? [{ label: 'Objects', items: objects.map((o) => ({ ...o, icon: Boxes })) }]
          : []
      )
  );

  let adds = $derived(quickAdds(modules));

  // The drawer draws a second sidebar over the first, so ids cannot be fixed.
  const uid = $props.id();
  let account = $derived(viewer.name || viewer.email || 'Your account');

  // The shell listens for both keys; this names the one on the reader's keyboard.
  let searchKeys = $state('Ctrl K');
  $effect(() => {
    if (/Mac|iPhone|iPad/.test(navigator.platform)) searchKeys = '⌘K';
  });

  const isActive = (href: string, exact: boolean | undefined) =>
    exact ? page.url.pathname === href : page.url.pathname.startsWith(href);
</script>

<nav class="v2-nav" aria-label="Main" data-slim={slim ? '' : undefined}>
  <div class="v2-nav-top">
    <div class="v2-org">
      <span class="v2-mark">{org.name.slice(0, 1)}</span>
      <b>{org.name}</b>
      {#if onslim}
        <button
          class="v2-nav-tool"
          type="button"
          aria-expanded={!slim}
          aria-label="Menu labels"
          title={slim ? 'Show labels' : 'Show icons only'}
          onclick={onslim}
        >
          <PanelLeft />
        </button>
      {/if}
    </div>
    <div class="v2-nav-start">
      <button
        class="v2-link v2-nav-search"
        type="button"
        title={slim ? `Search (${searchKeys})` : undefined}
        onclick={onsearch}
      >
        <span class="v2-nav-icon"><Search /></span>
        <span class="v2-link-word">Search</span>
        <kbd>{searchKeys}</kbd>
      </button>
      {#if onslim && adds.length}
        <details class="v2-menu" {@attach dismissable()}>
          <summary class="v2-nav-new" aria-label="New" title="New"><Plus /></summary>
          <ul>
            {#each adds as add (add.href)}
              <li><a href={resolve(asInternalPath(add.href))}><Plus />{add.label}</a></li>
            {/each}
          </ul>
        </details>
      {/if}
    </div>
  </div>

  <!--
    No entry appears here without a route behind it. v1's "Deals" pointed at
    /opportunities while /deals 404'd; an Inbox link with nothing behind it
    would be the same mistake.
  -->
  <div class="v2-nav-list">
    {#each groups as group (group.label)}
      <h2
        id="{uid}-{group.label}"
        class={group.label === 'Home' ? 'v2-sr-only' : 'v2-nav-group v2-label'}
      >
        {group.label}
      </h2>
      <ul aria-labelledby="{uid}-{group.label}">
        {#each group.items as item (item.href)}
          <li>
            <a
              class="v2-link"
              href={resolve(asInternalPath(item.href))}
              title={slim ? item.label : undefined}
              aria-current={isActive(item.href, item.exact) ? 'page' : undefined}
            >
              <span class="v2-nav-icon"><item.icon /></span>
              <span class="v2-link-word">{item.label}</span>
              {#if item.count && counts[item.count]}
                <span class="v2-count">
                  {counts[item.count]}<span class="v2-sr-only"> waiting</span>
                </span>
              {/if}
            </a>
          </li>
        {/each}
      </ul>
    {/each}
  </div>

  <div class="v2-nav-foot">
    <!-- Personal, not work: your own feed sits with your own profile rather
         than in Serve, where it would read as a queue the team shares. -->
    <a
      class="v2-link"
      href={resolve('notifications')}
      title={slim ? 'Notifications' : undefined}
      aria-current={isActive('/notifications', false) ? 'page' : undefined}
    >
      <span class="v2-nav-icon"><Bell /></span>
      <span class="v2-link-word">Notifications</span>
      {#if counts.notifications}
        <span class="v2-count">
          {counts.notifications}<span class="v2-sr-only"> unread</span>
        </span>
      {/if}
    </a>
    <details class="v2-account" {@attach dismissable()}>
      <summary class="v2-link" title={slim ? account : undefined}>
        <Avatar name={account} size={26} />
        <span class="v2-link-word">
          <span class="v2-sr-only">Account: </span>{account}
          {#if viewer.name && viewer.email}<small>{viewer.email}</small>{/if}
        </span>
        <ChevronsUpDown />
      </summary>
      <ul>
        <li>
          <a
            class="v2-link"
            href={resolve('profile')}
            aria-current={isActive('/profile', false) ? 'page' : undefined}
          >
            <CircleUser />Profile
          </a>
        </li>
        <li>
          <a
            class="v2-link"
            href={resolve('help')}
            aria-current={page.url.pathname === '/help' || isActive('/help/', false)
              ? 'page'
              : undefined}
          >
            <CircleHelp />Help
          </a>
        </li>
        <!-- The phone app for people on the hosted service. -->
        <li>
          <a
            class="v2-link"
            href="https://play.google.com/store/apps/details?id=io.bottlecrm&hl=en"
            target="_blank"
            rel="noopener noreferrer"
          >
            <Smartphone />Download app<span class="v2-sr-only">, opens in a new tab</span>
          </a>
        </li>
        <!-- A plain link: /logout is a server load that clears the auth cookies
             and redirects to /login, so a GET navigation is all it takes. -->
        <li>
          <a class="v2-link" href={resolve('logout')} data-sveltekit-reload>
            <LogOut />Sign out
          </a>
        </li>
      </ul>
    </details>
  </div>
</nav>
