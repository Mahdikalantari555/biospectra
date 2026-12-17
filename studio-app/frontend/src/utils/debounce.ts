/** Debounce with stale-response protection (race-safe latest-wins). */

export interface Sequencer {
  /** Schedule a task; only the most recent task's result is applied. */
  schedule<T>(task: () => Promise<T>, apply: (value: T) => void, onError?: (error: unknown) => void): void;
  /** Drop any pending/awaits results without running anything. */
  invalidate(): void;
  /** True while a task is scheduled or in flight. */
  readonly pending: boolean;
}

export function createSequencer(delayMs: number): Sequencer {
  let timer: number | undefined;
  let seq = 0;
  let inflight = 0;
  let scheduled = false;

  const clear = (): void => {
    if (timer !== undefined) {
      window.clearTimeout(timer);
      timer = undefined;
    }
    scheduled = false;
  };

  return {
    schedule<T>(task: () => Promise<T>, apply: (value: T) => void, onError?: (error: unknown) => void): void {
      clear();
      scheduled = true;
      const mySeq = ++seq;
      timer = window.setTimeout(() => {
        scheduled = false;
        timer = undefined;
        inflight += 1;
        void task()
          .then((value) => {
            // Discard stale responses: a newer schedule invalidates this one.
            if (mySeq === seq) apply(value);
          })
          .catch((error: unknown) => {
            if (mySeq === seq) onError?.(error);
          })
          .finally(() => {
            inflight -= 1;
          });
      }, delayMs);
    },
    invalidate(): void {
      clear();
      seq += 1;
    },
    get pending(): boolean {
      return scheduled || inflight > 0;
    },
  };
}
