<script lang="ts">
  /** Knowledge-base articles filed against the ticket. */
  import { resolve } from '$app/paths';
  import { enhance } from '#lib/enhance.js';
  import { relativeDays } from '#lib/v2/format.js';
  import { BookOpen } from '@lucide/svelte';
  import type { PageProps } from './$types';

  let { data, form }: Pick<PageProps, 'data' | 'form'> = $props();

  let { articles, canReply } = $derived(data);
</script>

<!-- Knowledge-base articles filed against this ticket. In the main
               column rather than the rail, which drops below the page under 1180px, so a
               phone sees them too. Linking and unlinking take the ticket's
               write rule (`comment_permission`), as on mobile. -->
<section class="v2-card articles-panel" id="articles">
  <div class="articles-head">
    <BookOpen size={14} />
    <div class="v2-label">Articles</div>
    {#if articles.length}<span class="v2-sub v2-num">{articles.length}</span>{/if}
  </div>

  {#if articles.length}
    <ul class="articles-list">
      {#each articles as a (a.id)}
        <li class="articles-row">
          <a href={resolve(`solutions/${a.id}`)} class="articles-link">
            <span class="articles-title">{a.title}</span>
            <span class="v2-sub articles-meta">
              {a.is_published ? 'Published' : 'Not published'} · updated {relativeDays(
                a.updated_at
              )}
            </span>
          </a>
          {#if canReply}
            <form method="POST" action="?/unlinkArticle" use:enhance>
              <input type="hidden" name="article_id" value={a.id} />
              <button class="v2-btn v2-btn-sm" aria-label={`Unlink ${a.title}`}> Unlink </button>
            </form>
          {/if}
        </li>
      {/each}
    </ul>
  {:else}
    <p class="v2-sub articles-empty">No article is linked to this ticket.</p>
  {/if}

  {#if canReply}
    <form method="GET" action="#articles" class="articles-search">
      <input
        name="aq"
        class="v2-input"
        placeholder="Find an article to link"
        value={data.articlePicker.q}
        aria-label="Find an article to link"
      />
      <button class="v2-btn">Search</button>
    </form>
    {#if data.articlePicker.candidates === null}
      <p class="v2-sub articles-empty">The articles could not be loaded.</p>
    {:else if data.articlePicker.candidates.length}
      <div class="v2-sub articles-sub">
        {data.articlePicker.q ? 'Matching published articles' : 'Suggested for this ticket'}
      </div>
      <ul class="articles-list">
        {#each data.articlePicker.q ? data.articlePicker.candidates : data.articlePicker.candidates.slice(0, 3) as c (c.id)}
          <li class="articles-row">
            <a href={resolve(`solutions/${c.id}`)} class="articles-link">
              <span class="articles-title">{c.title}</span>
              {#if c.snippet}<span class="v2-sub articles-meta">{c.snippet}</span>{/if}
            </a>
            <form method="POST" action="?/linkArticle" use:enhance>
              <input type="hidden" name="article_id" value={c.id} />
              <button class="v2-btn v2-btn-sm" aria-label={`Link ${c.title}`}> Link </button>
            </form>
          </li>
        {/each}
      </ul>
    {:else if data.articlePicker.q}
      <p class="v2-sub articles-empty">No published article matches that.</p>
    {/if}
  {/if}

  {#if form?.articleError}
    <p class="v2-error articles-empty">{form.articleError}</p>
  {/if}
</section>

<style>
  .articles-panel {
    margin-bottom: 18px;
    padding: 13px 15px;
  }
  .articles-head {
    display: flex;
    align-items: center;
    gap: 7px;
  }
  .articles-list {
    list-style: none;
    margin: 10px 0 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .articles-row {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .articles-link {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 2px;
    color: inherit;
    text-decoration: none;
    padding: 4px 0;
  }
  .articles-title {
    font-size: var(--v2-text-md);
    font-weight: 550;
    overflow-wrap: anywhere;
  }
  .articles-meta {
    font-size: var(--v2-text-xs);
    overflow-wrap: anywhere;
  }
  .articles-empty,
  .articles-sub {
    font-size: var(--v2-text-sm);
    margin: 10px 0 0;
  }
  .articles-search {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-top: 12px;
  }
  .articles-search .v2-input {
    flex: 1 1 12rem;
    min-width: 0;
  }
  @media (max-width: 768px) {
    .articles-panel .v2-btn,
    .articles-search .v2-input {
      min-height: 44px;
    }
    .articles-link {
      min-height: 44px;
      justify-content: center;
    }
  }
</style>
