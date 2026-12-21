import { describe, it, expect } from 'vitest';
import {
  leadListQuery,
  contactListQuery,
  accountListQuery,
  ticketListQuery,
  invoiceListQuery,
  dealListQuery
} from './list-queries.js';

const url = (query: string) => new URL(`https://example.test/list${query}`);

describe('leadListQuery', () => {
  it('forwards its own params and drops unknown ones', () => {
    const params = leadListQuery(url('?search=acme&limit=10&evil=1'));
    expect(params.get('search')).toBe('acme');
    expect(params.get('limit')).toBe('10');
    expect(params.has('evil')).toBe(false);
  });

  it('forwards unanswered only when true', () => {
    expect(leadListQuery(url('?unanswered=true')).get('unanswered')).toBe('true');
    expect(leadListQuery(url('?unanswered=false')).has('unanswered')).toBe(false);
  });
});

describe('contactListQuery', () => {
  it('adds is_active=true by default and omits it for ?inactive=1', () => {
    expect(contactListQuery(url('?search=ada')).get('is_active')).toBe('true');
    expect(contactListQuery(url('?inactive=1')).has('is_active')).toBe(false);
  });

  it('drops unknown params', () => {
    expect(contactListQuery(url('?evil=1')).has('evil')).toBe(false);
  });
});

describe('accountListQuery', () => {
  it('forwards search and limit and drops unknown params', () => {
    const params = accountListQuery(url('?search=acme&limit=5&evil=1'));
    expect(params.get('search')).toBe('acme');
    expect(params.get('limit')).toBe('5');
    expect(params.has('evil')).toBe(false);
  });
});

describe('ticketListQuery', () => {
  it('defaults to the open statuses', () => {
    expect(ticketListQuery(url('')).getAll('status')).toEqual(['New', 'Assigned', 'Pending']);
  });

  it('omits the open-status default for ?all=1', () => {
    expect(ticketListQuery(url('?all=1')).has('status')).toBe(false);
  });

  it('drops unknown params', () => {
    expect(ticketListQuery(url('?evil=1')).has('evil')).toBe(false);
  });
});

describe('invoiceListQuery', () => {
  it('always sorts most overdue first', () => {
    expect(invoiceListQuery(url('')).get('sort')).toBe('due_date');
  });

  it('drops unknown params', () => {
    expect(invoiceListQuery(url('?evil=1')).has('evil')).toBe(false);
  });
});

describe('dealListQuery', () => {
  const pipelines = [{ id: 'p1' }, { id: 'p2', is_default: true }];

  it('uses the picked pipeline in list mode', () => {
    const { params, boardMode, picked } = dealListQuery(url('?pipeline=p1'), pipelines);
    expect(boardMode).toBe(false);
    expect(picked?.id).toBe('p1');
    expect(params.get('pipeline')).toBe('p1');
  });

  it('uses the default pipeline and open=true in board mode', () => {
    const { params, boardMode, boardPipeline } = dealListQuery(url('?view=board'), pipelines);
    expect(boardMode).toBe(true);
    expect(boardPipeline?.id).toBe('p2');
    expect(params.get('pipeline')).toBe('p2');
    expect(params.get('open')).toBe('true');
  });

  it('forwards search in board mode and drops unknown params', () => {
    const { params } = dealListQuery(url('?view=board&search=acme&evil=1'), pipelines);
    expect(params.get('search')).toBe('acme');
    expect(params.has('evil')).toBe(false);
  });
});
