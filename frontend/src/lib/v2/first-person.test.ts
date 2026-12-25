import { describe, expect, it } from 'vitest';
import { followUpChoices, isPersonKind, personName, personProblem } from './first-person.js';

const person = (over = {}) => ({ first_name: '', last_name: '', email: '', phone: '', ...over });

describe('personProblem', () => {
  it('lets a lead through on one name, and a contact only on both', () => {
    expect(personProblem('leads', person({ first_name: 'Ravi' }))).toBeNull();
    expect(personProblem('leads', person({ last_name: 'Kumar' }))).toBeNull();
    expect(personProblem('contacts', person({ first_name: 'Ravi' }))).toMatch(/first and a last/);
    expect(
      personProblem('contacts', person({ first_name: 'Ravi', last_name: 'Kumar' }))
    ).toBeNull();
  });

  it('refuses no name, and one made of spaces', () => {
    expect(personProblem('leads', person())).toMatch(/name first/);
    expect(personProblem('leads', person({ first_name: '  ' }))).toMatch(/name first/);
  });

  it('checks an email and a phone only when there is one', () => {
    const ravi = { first_name: 'Ravi' };
    expect(personProblem('leads', person({ ...ravi, email: 'ravi' }))).toMatch(/email/);
    expect(personProblem('leads', person({ ...ravi, email: ' ravi@shop.in ' }))).toBeNull();
    expect(personProblem('leads', person({ ...ravi, phone: '123' }))).toMatch(/phone/);
    expect(personProblem('leads', person({ ...ravi, phone: '+91 98765 43210' }))).toBeNull();
  });
});

it('names a person from whichever halves there are', () => {
  expect(personName(person({ first_name: ' Ravi ', last_name: 'Kumar' }))).toBe('Ravi Kumar');
  expect(personName(person({ last_name: 'Kumar' }))).toBe('Kumar');
});

it('counts the follow-up dates over the end of a year', () => {
  expect(followUpChoices('2026-12-30').map((c) => c.date)).toEqual([
    '2026-12-31',
    '2027-01-02',
    '2027-01-06'
  ]);
});

it('knows only the two kinds of person', () => {
  expect(isPersonKind('leads')).toBe(true);
  expect(isPersonKind('accounts')).toBe(false);
  expect(isPersonKind(null)).toBe(false);
});
