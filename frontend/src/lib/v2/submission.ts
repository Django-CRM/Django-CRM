/** Call after client validation. A second submit event can bypass a disabled button. */
export function beginSubmit(
  state: { busy: boolean },
  cancel: () => void,
  updateOptions?: { reset?: boolean }
) {
  if (state.busy) {
    cancel();
    return;
  }
  state.busy = true;
  return async ({ update }: { update: (options?: { reset?: boolean }) => Promise<void> }) => {
    try {
      await update(updateOptions);
    } finally {
      state.busy = false;
    }
  };
}
