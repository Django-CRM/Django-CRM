import { describe, it, expect } from 'vitest';
import { readNote } from './record-notes.js';

function form(entries: Array<[string, string | File]>) {
  const data = new FormData();
  for (const [key, value] of entries) data.append(key, value);
  return data;
}

describe('readNote', () => {
  it('trims the comment and returns an empty string when missing', () => {
    expect(readNote(form([['comment', '  hello  ']])).comment).toBe('hello');
    expect(readNote(form([])).comment).toBe('');
  });

  it('returns a real File with a size', () => {
    const file = new File(['contents'], 'note.txt', { type: 'text/plain' });
    expect(
      readNote(
        form([
          ['comment', 'see attached'],
          ['attachment', file]
        ])
      ).file
    ).toBe(file);
  });

  it('returns null for an empty file, a string attachment, or no attachment', () => {
    expect(readNote(form([['attachment', new File([], 'empty.txt')]])).file).toBeNull();
    expect(readNote(form([['attachment', 'not-a-file']])).file).toBeNull();
    expect(readNote(form([['comment', 'no file']])).file).toBeNull();
  });
});
