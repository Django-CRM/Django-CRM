import { SvelteSet } from 'svelte/reactivity';
import { bulkSummaryText } from './bulk.js';
import type { BulkOutcome } from './bulk-batches.js';
import { count } from './format.js';

/** Where the ids of every match are read, and how many the list says there are. */
type Matching = { url: string; total: number };

/**
 * The rows picked on a list page. Only rows on screen count: `rows` is read
 * live, so one a filter has since taken away is never acted on unseen. The
 * exception is `pickMatching`, whose rows count for as long as the list still
 * has the filters they were picked with.
 */
export class BulkSelection {
  #picked = new SvelteSet<string>();
  #rows: () => { id: string }[];
  #matching: () => Matching | null;
  /** The `Matching.url` that `pickMatching` last answered for. */
  #matchedUrl = $state('');
  banner = $state('');

  constructor(rows: () => { id: string }[], matching: () => Matching | null = () => null) {
    this.#rows = rows;
    this.#matching = matching;
  }

  get #matched() {
    return this.#matchedUrl !== '' && this.#matchedUrl === this.#matching()?.url;
  }
  get ids() {
    if (this.#matched) return [...this.#picked];
    return this.#rows()
      .map((r) => r.id)
      .filter((id) => this.#picked.has(id));
  }
  get all() {
    const rows = this.#rows();
    return rows.length > 0 && rows.every((r) => this.#picked.has(r.id));
  }
  /** How many "select all" would pick, or 0 when it would add nothing. */
  get more() {
    const total = this.#matching()?.total ?? 0;
    return this.all && !this.#matched && total > this.#rows().length ? total : 0;
  }
  has = (id: string) => this.#picked.has(id);
  clear = () => {
    this.#picked.clear();
    this.#matchedUrl = '';
  };
  toggle = (id: string) => {
    if (!this.#matched) this.#matchedUrl = '';
    if (!this.#picked.delete(id)) this.#picked.add(id);
  };
  toggleAll = () => {
    const every = this.all;
    this.clear();
    if (!every) for (const row of this.#rows()) this.#picked.add(row.id);
  };

  /** Pick every record the list's filters match, on screen or not. */
  pickMatching = async () => {
    const url = this.#matching()?.url;
    if (!url) return;
    this.banner = '';
    let body: { count?: number; ids?: string[]; error?: string };
    try {
      body = (await (await fetch(url)).json()) as typeof body;
    } catch {
      body = {};
    }
    if (url !== this.#matching()?.url) return;
    if (!body.ids) {
      this.banner = body.error ?? 'Could not select them all. Try again.';
      return;
    }
    this.clear();
    for (const id of body.ids) this.#picked.add(id);
    this.#matchedUrl = url;
    if ((body.count ?? 0) > body.ids.length) {
      this.banner = `Only the newest ${count(body.ids.length)} of ${count(body.count)} are selected, the most one change can take.`;
    }
  };

  /** What the bulk bar's run came to. Rows it did not get to stay picked. */
  done = (outcome: BulkOutcome) => {
    if (outcome.ok && outcome.kind && outcome.summary) {
      this.banner = bulkSummaryText(outcome.kind, outcome.summary, outcome.reason);
      const left = new Set(outcome.left);
      for (const id of [...this.#picked]) if (!left.has(id)) this.#picked.delete(id);
      if (left.size === 0) this.clear();
    } else {
      this.banner = outcome.message ?? 'That did not go through. Try again.';
    }
  };
}
