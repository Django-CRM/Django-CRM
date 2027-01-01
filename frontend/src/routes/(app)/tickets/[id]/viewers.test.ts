import { describe, expect, it } from 'vitest';
import { replyingText, viewersText } from './viewers.js';

const person = (name: string, replying = false) => ({ id: name, name, replying });

describe('who else is on the ticket', () => {
  it('says nothing when nobody is', () => {
    expect(viewersText([])).toBe('');
    expect(replyingText([])).toBe('');
  });

  it('names who is looking', () => {
    expect(viewersText([person('Ravi')])).toBe('Ravi is also looking at this ticket.');
    expect(viewersText([person('Ravi'), person('Priya')])).toBe(
      'Ravi and Priya are also looking at this ticket.'
    );
    expect(viewersText(['A', 'B', 'C'].map((n) => person(n)))).toBe(
      'A, B and 1 other are also looking at this ticket.'
    );
    expect(viewersText(['A', 'B', 'C', 'D'].map((n) => person(n)))).toBe(
      'A, B and 2 others are also looking at this ticket.'
    );
  });

  it('puts who is replying first', () => {
    expect(viewersText([person('Ravi', true)])).toBe('Ravi is replying to this ticket.');
    expect(viewersText([person('Priya'), person('Ravi', true)])).toBe(
      'Ravi is replying. Priya is also looking at this ticket.'
    );
  });

  it('leaves out of the reply box anyone only looking', () => {
    expect(replyingText([person('Priya')])).toBe('');
    expect(replyingText([person('Priya', true), person('Ravi', true)])).toBe(
      'Priya and Ravi are replying'
    );
  });
});
