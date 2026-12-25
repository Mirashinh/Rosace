/** Loading for the open song. Opening another one stops it. */
let current = new AbortController();

export const loadingSignal = () => current.signal;

export function restartLoading(): AbortSignal {
  current.abort();
  current = new AbortController();
  return current.signal;
}
