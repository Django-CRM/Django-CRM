import { tick } from 'svelte';
import { enhance as kitEnhance, type SubmitFunction } from '$app/forms';

/**
 * `enhance` that stays on the page as it is addressed. SvelteKit's own goes to
 * the form's address after a submit, and `?/save` has none of the query string
 * that holds a list's filters or an open panel. Redirects are still followed.
 *
 * A refused save scrolls to the form's notice, which a long form shows out of
 * sight above its button.
 */
export function enhance<
  Success extends Record<string, unknown> | undefined,
  Failure extends Record<string, unknown> | undefined
>(form: HTMLFormElement, submit?: SubmitFunction<Success, Failure>) {
  const stay: SubmitFunction<Success, Failure> = async (input) => {
    const done = await submit?.(input);
    return async (outcome) => {
      const update: typeof outcome.update = (options) =>
        outcome.update({ navigate: false, ...options });
      await (done ? done({ ...outcome, update }) : update());
      if (outcome.result.type !== 'failure') return;
      await tick();
      form.querySelector('.v2-next')?.scrollIntoView({ block: 'nearest' });
    };
  };
  return kitEnhance(form, stay);
}
