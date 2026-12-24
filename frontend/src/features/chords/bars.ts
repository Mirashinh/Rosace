import { snapToBeat } from '../../lib/time';
import type { BeatEvent, ChordEvent, Measure } from '../../types/music';

export interface BarChord {
  chord: ChordEvent;
  /** Where in the bar it begins, from 0 to 1. */
  offset: number;
  /** It started in an earlier bar and is still sounding. */
  held: boolean;
}

export interface Bar extends Measure {
  chords: BarChord[];
  /** Beats of this bar, counted from 0, on which a silence starts or carries over. */
  rests: number[];
}

const EPSILON = 0.001;

/**
 * Lay chords out in bars for reading.
 *
 * Models place a change a little before or after the beat it belongs to, so
 * the chart shows each chord on its nearest beat, as a musician would write it.
 * Only this layout is rounded: the timeline, the active chord and the stored
 * analysis keep the detected times.
 */
export function layOutBars(
  measures: Measure[],
  chords: ChordEvent[],
  beats: BeatEvent[],
  silent: ReadonlySet<number> = new Set(),
): Bar[] {
  const placed = chords.map((chord) => ({ chord, at: snapToBeat(chord.start, beats) }));
  let next = 0;
  return measures.map((measure) => {
    while (next < placed.length && placed[next]!.at < measure.start - EPSILON) next++;
    const held = placed[next - 1];
    const inside: BarChord[] = [];
    while (next < placed.length && placed[next]!.at < measure.end - EPSILON) {
      const { chord, at } = placed[next++]!;
      const offset = Math.max((at - measure.start) / (measure.end - measure.start), 0);
      inside.push({ chord, offset, held: false });
    }
    const startsOpen = inside.length === 0 || inside[0]!.offset > EPSILON;
    if (held && startsOpen) inside.unshift({ chord: held.chord, offset: 0, held: true });
    const rests = beats
      .filter((b) => b.time >= measure.start - EPSILON && b.time < measure.end - EPSILON)
      .flatMap((beat, i, bar) =>
        silent.has(beat.time) && !(i > 0 && silent.has(bar[i - 1]!.time)) ? [i] : [],
      );
    return { ...measure, chords: inside, rests };
  });
}
