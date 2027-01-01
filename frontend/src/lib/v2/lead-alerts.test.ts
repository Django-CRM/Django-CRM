import { describe, it, expect } from 'vitest';
import {
  REMINDER_CHOICES,
  reminderExtra,
  reminderLabel,
  webhookFormatName
} from '#lib/v2/lead-alerts.js';

describe('reminderLabel', () => {
  it('reads a set reminder in minutes', () => {
    expect(reminderLabel(1)).toBe('1 minute');
    expect(reminderLabel(30)).toBe('30 minutes');
    expect(reminderLabel(45)).toBe('45 minutes');
  });

  it.each([0, null, undefined])('reads %s as off', (minutes) => {
    expect(reminderLabel(minutes)).toBe('Off');
  });
});

describe('reminderExtra', () => {
  it.each(REMINDER_CHOICES)('adds nothing for %s, already a choice', (minutes) => {
    expect(reminderExtra(minutes)).toEqual([]);
  });

  it('keeps a stored value the choices lack', () => {
    expect(reminderExtra(45)).toEqual([45]);
  });

  it.each([0, null, undefined])('adds nothing when %s means off', (minutes) => {
    expect(reminderExtra(minutes)).toEqual([]);
  });
});

describe('webhookFormatName', () => {
  it('names each known format', () => {
    expect(webhookFormatName('json')).toBe('Signed JSON message');
    expect(webhookFormatName('slack')).toBe('Slack message');
    expect(webhookFormatName('teams')).toBe('Teams message');
  });

  it('returns an unknown format unchanged', () => {
    expect(webhookFormatName('discord')).toBe('discord');
  });
});
