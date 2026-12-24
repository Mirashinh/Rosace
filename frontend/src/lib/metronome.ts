import type { Click } from '../audio/engine';
import type { BeatEvent } from '../types/music';

/**
 * Turn detected beats into metronome clicks, with the 1 of each bar accented.
 *
 * "Every other" counts from the 1 of each bar and skips a beat right before the
 * next 1, so bars with an odd number of beats never give two clicks in a row.
 */
export function buildClicks(beats: BeatEvent[], everyOther: boolean): Click[] {
  const first = beats.findIndex((beat) => beat.position !== null);
  return beats.flatMap((beat, i) => {
    const click = { time: beat.time, accent: beat.position === 1 };
    if (!everyOther || click.accent) return [click];
    // Before the first known 1, count backwards from it.
    if (beat.position === null) return Math.abs(first < 0 ? i : first - i) % 2 === 0 ? [click] : [];
    return beat.position % 2 === 1 && beats[i + 1]?.position !== 1 ? [click] : [];
  });
}
