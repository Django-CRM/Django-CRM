import { SvelteSet } from 'svelte/reactivity';
import { bulkSummaryText } from './bulk.js';

type Outcome = {
  ok?: boolean;
  kind?: 'update' | 'delete';
  summary?: Record<string, number>;
  reason?: string;
  message?: string;
} | null;

/**
 * The rows picked on a list page. Only rows on screen count: `rows` is read
 * live, so one a filter has since taken away is never acted on unseen.
 */
export class BulkSelection {
  #picked = new SvelteSet<string>();
  #rows: () => { id: string }[];
  banner = $state('');

  constructor(rows: () => { id: string }[]) {
    this.#rows = rows;
  }

  get ids() {
    return this.#rows()
      .map((r) => r.id)
      .filter((id) => this.#picked.has(id));
  }
  get all() {
    const rows = this.#rows();
    return rows.length > 0 && rows.every((r) => this.#picked.has(r.id));
  }
  has = (id: string) => this.#picked.has(id);
  clear = () => this.#picked.clear();
  toggle = (id: string) => {
    if (!this.#picked.delete(id)) this.#picked.add(id);
  };
  toggleAll = () => {
    const every = this.all;
    this.clear();
    if (!every) for (const row of this.#rows()) this.#picked.add(row.id);
  };

  /** The form action returned. A refused batch stays picked, to be tried again. */
  done = (outcome: Outcome | undefined) => {
    if (outcome?.ok && outcome.kind && outcome.summary) {
      this.banner = bulkSummaryText(outcome.kind, outcome.summary, outcome.reason);
      this.clear();
    } else {
      this.banner = outcome?.message ?? '';
    }
  };
}
