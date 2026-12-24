import type { BeatEvent } from '../types/music';

const PEAKS_PER_SECOND = 200; // (min, max) pairs, see compute_peaks in the backend
/** This far below the music around it, a beat sounds silent. A choice, not a calibrated value. */
const REST_DB = -14;
const AROUND = 16; // beats on each side
/** The last part of a beat often holds the attack of the next one. */
const LISTEN = 0.85;

/**
 * Start times of the beats on which a signal falls silent: the whole recording,
 * or the guitar alone once the instruments are separated.
 *
 * Loudness is compared with the passage, not with the song, so a soft intro is
 * not full of rests. Do not use it on an instrument that is hardly there: what is
 * left is noise from the others, which comes and goes at random.
 */
export function findRests(beats: BeatEvent[], end: number, peaks: Int8Array): Set<number> {
  const levels = beats.map((beat, i) => {
    const next = beats[i + 1]?.time ?? end;
    const from = Math.round(beat.time * PEAKS_PER_SECOND);
    const to = Math.round((beat.time + (next - beat.time) * LISTEN) * PEAKS_PER_SECOND);
    let sum = 0;
    for (let k = from; k < to; k++) {
      sum += Math.max(-(peaks[2 * k] ?? 0), peaks[2 * k + 1] ?? 0) ** 2;
    }
    return Math.sqrt(sum / Math.max(to - from, 1));
  });
  const limit = 10 ** (REST_DB / 20);
  const rests = beats.filter((_, i) => {
    const near = levels.slice(Math.max(0, i - AROUND), i + AROUND + 1).sort((a, b) => a - b);
    return levels[i]! < limit * near[near.length >> 1]!;
  });
  return new Set(rests.map((beat) => beat.time));
}
