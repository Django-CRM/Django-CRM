import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { dismissable } from '#lib/v2/menu.js';

type Handler = (event: any) => void;
const doubles = () => {
  const handlers: Record<string, Handler> = {};
  return {
    handlers,
    addEventListener: (name: string, fn: Handler) => (handlers[name] = fn),
    removeEventListener: (name: string) => delete handlers[name]
  };
};

let win: ReturnType<typeof doubles>;
let focus: ReturnType<typeof vi.fn>;
let menu: any;
let detach: () => void;

/** A click on something matching `tag`, inside the menu or not. */
const click = (tag: string, inside: boolean) =>
  win.handlers.click({
    composedPath: () => (inside ? [{}, menu] : [{}]),
    target: { closest: (choices: string) => (choices.split(', ').includes(tag) ? {} : null) }
  });

beforeEach(() => {
  win = doubles();
  vi.stubGlobal('window', win);
  focus = vi.fn();
  menu = { ...doubles(), open: true, querySelector: () => ({ focus }) };
  detach = dismissable()(menu);
});
afterEach(() => vi.unstubAllGlobals());

describe('dismissable', () => {
  it('closes on a click outside and on a choice, not on anything else inside', () => {
    click('button', true);
    expect(menu.open).toBe(true);
    click('a', true);
    expect(menu.open).toBe(false);
    menu.open = true;
    click('p', false);
    expect(menu.open).toBe(false);
  });

  it('counts a button as a choice where the menu says so', () => {
    dismissable('a, button')(menu);
    click('button', true);
    expect(menu.open).toBe(false);
  });

  it('hands focus back on Escape, and only from an open menu', () => {
    win.handlers.keydown({ key: 'Tab' });
    expect(menu.open).toBe(true);
    win.handlers.keydown({ key: 'Escape' });
    expect(menu.open).toBe(false);
    win.handlers.keydown({ key: 'Escape' });
    expect(focus).toHaveBeenCalledOnce();
  });

  it('closes when a filter form is applied and stays for a form that saves', () => {
    menu.handlers.submit({ target: { method: 'post' } });
    expect(menu.open).toBe(true);
    menu.handlers.submit({ target: { method: 'get' } });
    expect(menu.open).toBe(false);
  });

  it('stops listening once it is gone', () => {
    detach();
    expect({ ...win.handlers, ...menu.handlers }).toEqual({});
  });
});
