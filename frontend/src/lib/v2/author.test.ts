import { describe, expect, it } from 'vitest';
import { authorText } from './author.js';

describe('authorText', () => {
  it('shows the name when there is one', () => {
    expect(authorText({ name: 'Zapier', email: 'bot@zapier.com' })).toBe('Zapier');
  });

  it('falls back to the email when there is no name', () => {
    expect(authorText({ email: 'ravi@shop.in' })).toBe('ravi@shop.in');
    expect(authorText({ name: null, email: 'ravi@shop.in' })).toBe('ravi@shop.in');
    expect(authorText({ name: '', email: 'ravi@shop.in' })).toBe('ravi@shop.in');
  });

  it('shows nothing when there is neither', () => {
    expect(authorText({})).toBe('');
    expect(authorText({ name: null, email: null })).toBe('');
  });

  it('shows nothing for null or missing details', () => {
    expect(authorText(null)).toBe('');
    expect(authorText(undefined)).toBe('');
  });
});
