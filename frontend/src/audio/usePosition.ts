import { useEffect, useMemo, useRef, useState } from 'react';
import { indexAt } from '../lib/time';
import { engine } from '../services/store';

type FrameListener = (position: number) => void;
const listeners = new Set<FrameListener>();
let frame = 0;

function tick() {
  const position = engine.position();
  listeners.forEach((listener) => listener(position));
  frame = listeners.size ? requestAnimationFrame(tick) : 0;
}

/**
 * Calls back on every animation frame with the audible position.
 *
 * All moving elements share this one loop and read the engine clock in the same
 * frame, so the playhead, active bar and active chord can never disagree. It
 * bypasses React state on purpose: re-rendering the app 60 times a second
 * would be wasteful.
 */
export function useFrame(listener: FrameListener) {
  const latest = useRef(listener);
  latest.current = listener;
  useEffect(() => {
    const call: FrameListener = (position) => latest.current(position);
    listeners.add(call);
    if (!frame) frame = requestAnimationFrame(tick);
    return () => void listeners.delete(call);
  }, []);
}

/** Index of the item being played. Re-renders only when that changes. */
export function useActiveIndex(items: readonly { start: number; end: number }[]): number {
  const starts = useMemo(() => Float64Array.from(items, (item) => item.start), [items]);
  const find = (position: number) => {
    const i = indexAt(starts, position);
    // Past the end of the last item nothing is active.
    return i >= 0 && position < items[i]!.end ? i : -1;
  };
  const [index, setIndex] = useState(() => find(engine.position()));
  useFrame((position) => setIndex(find(position)));
  return index;
}
