import { describe, expect, it } from 'vitest';
import {
  bulkSummaryText,
  contactBulkActions,
  dealBulkActions,
  leadBulkActions,
  taskBulkActions,
  ticketBulkActions
} from './bulk.js';

const one = [{ id: 'x', name: 'X' }];
const pickers = { people: one, tags: one, teams: one };
const keys = (actions: { key: string }[]) => actions.map((a) => a.key);

describe('bulk actions', () => {
  it('offers a status or stage only where the module has one', () => {
    const shared = ['add_tags', 'remove_tags', 'add_teams'];
    expect(keys(contactBulkActions(pickers))).toEqual(['assigned_to', ...shared]);
    expect(keys(leadBulkActions(pickers))).toEqual(['assigned_to', 'status', ...shared]);
    expect(keys(taskBulkActions(pickers))).toEqual(['assigned_to', 'status', ...shared]);
    expect(keys(dealBulkActions(pickers, [{ code: 'A', label: 'A', kind: 'open' }]))).toEqual([
      'assigned_to',
      'stage',
      ...shared
    ]);
  });

  it('leaves out what has nothing to pick from', () => {
    expect(keys(contactBulkActions({ people: one, tags: [], teams: [] }))).toEqual(['assigned_to']);
  });

  it('never offers the values the API refuses', () => {
    const status = leadBulkActions(pickers).find((a) => a.key === 'status');
    expect(status?.options.map((o) => o.id)).not.toContain('converted');
    const ticket = ticketBulkActions(pickers).find((a) => a.key === 'status');
    expect(ticket?.options.map((o) => o.id)).not.toContain('Duplicate');
  });

  it('lists a stage code once and asks a date only for closing ones', () => {
    const stages = [
      { code: 'NEW', label: 'New', kind: 'open' },
      { code: 'WON', label: 'Won', kind: 'won' },
      { code: 'NEW', label: 'New elsewhere', kind: 'open' },
      { code: 'LOST', label: 'Lost', kind: 'lost' }
    ];
    const stage = dealBulkActions(pickers, stages).find((a) => a.key === 'stage');
    expect(stage?.options.map((o) => o.name)).toEqual(['New', 'Won', 'Lost']);
    expect(stage?.dated?.ids).toEqual(['WON', 'LOST']);
  });
});

describe('bulkSummaryText', () => {
  it('says how many, what was refused, and the first reason', () => {
    expect(bulkSummaryText('update', { updated: 3 })).toBe('3 updated');
    expect(bulkSummaryText('update', { updated: 1, invalid: 2 }, 'No amount.')).toBe(
      '1 updated · 2 invalid. No amount.'
    );
    expect(bulkSummaryText('delete', { no_access: 1, blocked: 1 })).toBe(
      '0 deleted · 1 skipped (no access) · 1 kept (other records depend on them)'
    );
  });
});
