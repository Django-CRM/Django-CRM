/**
 * An attachment for a `<details>` menu. It closes on Escape (handing focus back
 * to its button), on a click outside it, once a GET form inside it is sent, and
 * when one of its `choices` is picked.
 */
export function dismissable(choices = 'a') {
  return (menu: HTMLDetailsElement) => {
    function onclick(event: MouseEvent) {
      // The path, because a click can remove the very button it landed on.
      const inside = event.composedPath().includes(menu);
      if (inside && !(event.target as Element).closest(choices)) return;
      menu.open = false;
    }
    function onkeydown(event: KeyboardEvent) {
      if (event.key !== 'Escape' || !menu.open) return;
      menu.open = false;
      menu.querySelector('summary')?.focus();
    }
    function onsubmit(event: SubmitEvent) {
      if ((event.target as HTMLFormElement).method === 'get') menu.open = false;
    }
    window.addEventListener('click', onclick);
    window.addEventListener('keydown', onkeydown);
    menu.addEventListener('submit', onsubmit);
    return () => {
      window.removeEventListener('click', onclick);
      window.removeEventListener('keydown', onkeydown);
      menu.removeEventListener('submit', onsubmit);
    };
  };
}
