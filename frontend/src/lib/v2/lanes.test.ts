import { describe, it, expect } from 'vitest';
import {
  daysPast,
  dueText,
  estimateLanes,
  invoiceLanes,
  stageGroups,
  taskLanes,
  scheduleLanes
} from '#lib/v2/lanes.js';

const TODAY = '2026-12-26';
const keys = (lanes: { key: string; rows: { id: string }[] }[]) =>
  Object.fromEntries(lanes.map((l) => [l.key, l.rows.map((r) => r.id)]));

describe('daysPast and dueText', () => {
  it('counts calendar days across a month and a year end', () => {
    expect(daysPast('2026-12-24', TODAY)).toBe(2);
    expect(daysPast('2027-01-01', TODAY)).toBe(-6);
  });
  it('reads a timestamp by its date', () => {
    expect(daysPast('2026-12-26T23:59:00Z', TODAY)).toBe(0);
  });
  it('says so when there is no usable date', () => {
    expect(daysPast(null, TODAY)).toBeNull();
    expect(daysPast('soon', TODAY)).toBeNull();
    expect(dueText(null, TODAY)).toBe('no date');
  });
  it('words each side of today', () => {
    expect(dueText('2026-12-23', TODAY)).toBe('3d late');
    expect(dueText(TODAY, TODAY)).toBe('today');
    expect(dueText('2026-12-27', TODAY)).toBe('tomorrow');
    expect(dueText('2026-12-31', TODAY)).toBe('in 5d');
  });
});

describe('taskLanes', () => {
  const task = (id: string, due_date: string | null, is_done = false) => ({
    id,
    due_date,
    is_done
  });
  it('puts every task in exactly one lane, soonest first', () => {
    const lanes = taskLanes(
      [
        task('later', '2027-01-02'),
        task('late1', '2026-12-25'),
        task('late9', '2026-12-17'),
        task('today', TODAY),
        task('edge', '2027-01-01'),
        task('none', null),
        task('done', '2026-12-01', true)
      ],
      TODAY
    );
    expect(keys(lanes)).toEqual({
      late: ['late9', 'late1'],
      week: ['today', 'edge'],
      later: ['later'],
      none: ['none'],
      done: ['done']
    });
  });
  it('draws no empty lane', () => {
    expect(taskLanes([], TODAY)).toEqual([]);
  });
});

describe('invoiceLanes', () => {
  it('keeps drafts and settled invoices out of the due lanes', () => {
    const inv = (id: string, status: string, due_date: string | null) => ({ id, status, due_date });
    expect(
      keys(
        invoiceLanes(
          [
            inv('paid', 'Paid', '2026-01-01'),
            inv('draft', 'Draft', '2026-01-01'),
            inv('late', 'Sent', '2026-12-25'),
            inv('soon', 'Sent', '2026-12-28'),
            inv('undated', 'Sent', null)
          ],
          TODAY
        )
      )
    ).toEqual({
      late: ['late'],
      week: ['soon'],
      later: ['undated'],
      draft: ['draft'],
      settled: ['paid']
    });
  });
});

describe('estimateLanes', () => {
  it('tells an accepted estimate nobody billed from one that was', () => {
    const est = (id: string, status: string, converted_invoice: unknown = null) => ({
      id,
      status,
      converted_invoice
    });
    expect(
      keys(
        estimateLanes([
          est('a', 'Accepted'),
          est('b', 'Accepted', { id: 1 }),
          est('c', 'Viewed'),
          est('d', 'Draft'),
          est('e', 'Declined')
        ])
      )
    ).toEqual({ bill: ['a'], reply: ['c'], draft: ['d'], closed: ['b', 'e'] });
  });
});

describe('stageGroups', () => {
  it('follows the pipeline order and keeps a stage it does not know', () => {
    const deal = (stage: string) => ({ stage, stage_label: stage.toLowerCase() });
    const groups = stageGroups([deal('OLD'), deal('B'), deal('A'), deal('B')], ['A', 'B']);
    expect(groups.map((g) => [g.code, g.rows.length])).toEqual([
      ['A', 1],
      ['B', 2],
      ['OLD', 1]
    ]);
  });
});

describe('scheduleLanes', () => {
  const on = (next_generation_date: string | null, is_active = true) => ({
    next_generation_date,
    is_active
  });
  const keys = (rows: ReturnType<typeof on>[]) =>
    scheduleLanes(rows, '2026-12-26').map((lane) => lane.key);

  it('counts a run due today as due now', () => {
    expect(keys([on('2026-12-26')])).toEqual(['now']);
  });
  it('separates the coming week from later, and a missing date is later', () => {
    expect(keys([on('2027-01-01'), on('2027-01-02'), on(null)])).toEqual(['week', 'later']);
  });
  it('keeps a paused schedule out of the due lanes however late it is', () => {
    expect(keys([on('2026-01-01', false)])).toEqual(['paused']);
  });
});
