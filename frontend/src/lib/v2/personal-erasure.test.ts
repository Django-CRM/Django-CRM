import { describe, expect, it } from 'vitest';
import { keptText } from '#lib/v2/personal-erasure.js';

const none = {
  tickets: 0,
  shared_tickets: 0,
  deals: 0,
  tasks: 0,
  invoices: 0,
  estimates: 0,
  recurring_invoices: 0,
  orders: 0
};

describe('keptText', () => {
  it('names each kind that was kept', () => {
    expect(keptText({ ...none, tickets: 1, invoices: 3 })).toBe(
      'Kept: 1 emptied ticket, 3 invoices.'
    );
  });
  it('says so when nothing was', () => {
    expect(keptText(none)).toBe('No linked records were left.');
  });
});
