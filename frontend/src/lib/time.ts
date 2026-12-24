import type { LoopRange } from '../audio/engine';
import type { BeatEvent, Measure } from '../types/music';

/** 67.34 -> "1:07.3" */
export function formatTime(seconds: number, decimals = 1): string {
  const unit = 10 ** decimals;
  const ticks = Math.floor(Math.max(seconds, 0) * unit + 1e-6);
  const minutes = Math.floor(ticks / unit / 60);
  const rest = (ticks / unit - minutes * 60).toFixed(decimals);
  return `${minutes}:${rest.padStart(decimals ? 3 + decimals : 2, '0')}`;
}

/** Index of the last item starting at or before `time`, or -1. */
export function indexAt(starts: ArrayLike<number>, time: number): number {
  let low = 0;
  let high = starts.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (starts[middle]! <= time) low = middle + 1;
    else high = middle;
  }
  return low - 1;
}

export function snapToBeat(time: number, beats: BeatEvent[]): number {
  if (beats.length === 0) return time;
  const next = beats.findIndex((beat) => beat.time >= time);
  if (next === -1) return beats[beats.length - 1]!.time;
  if (next === 0) return beats[0]!.time;
  const [a, b] = [beats[next - 1]!.time, beats[next]!.time];
  return time - a < b - time ? a : b;
}

const FALLBACK_STEP = 5;

/** Next bar, or five seconds ahead when bars are unknown. */
export function nextPosition(time: number, measures: Measure[], duration: number): number {
  if (measures.length === 0) return Math.min(time + FALLBACK_STEP, duration);
  return measures.find((m) => m.start > time + 0.05)?.start ?? time;
}

/** Start of this bar, or the previous one if we are already near the start. */
export function previousPosition(time: number, measures: Measure[], rate: number): number {
  if (measures.length === 0) return Math.max(time - FALLBACK_STEP, 0);
  const current = measures.findLastIndex((m) => m.start <= time + 0.02);
  if (current < 0) return 0;
  // Judged in listening time, so it feels the same at every speed.
  const justStarted = (time - measures[current]!.start) / rate < 0.5;
  return justStarted ? (measures[current - 1]?.start ?? 0) : measures[current]!.start;
}

export const MIN_LOOP = 0.2;

export function makeLoop(a: number, b: number, duration: number): LoopRange | null {
  const start = Math.max(Math.min(a, b), 0);
  const end = Math.min(Math.max(a, b), duration);
  return end - start >= MIN_LOOP ? { start, end } : null;
}
