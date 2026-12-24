import type { ChordEvent, Measure } from '../../types/music';

export interface BarChord {
  chord: ChordEvent;
  /** Where in the bar it begins, from 0 to 1. */
  offset: number;
  /** It started in an earlier bar and is still sounding. */
  held: boolean;
}

export interface Bar extends Measure {
  chords: BarChord[];
}

/** Changes this close to a bar line belong to the bar they lead into. */
const TOLERANCE = 0.12;

/**
 * Lay chords out in bars. Models place changes a few hundredths of a second
 * around the bar line, so a strict cut would draw slivers in the wrong bar.
 */
export function layOutBars(measures: Measure[], chords: ChordEvent[]): Bar[] {
  let first = 0;
  return measures.map((measure) => {
    const length = measure.end - measure.start;
    const slack = Math.min(TOLERANCE, length / 4);
    while (first < chords.length && chords[first]!.end <= measure.start + slack) first++;
    const inside: BarChord[] = [];
    for (let i = first; i < chords.length && chords[i]!.start < measure.end - slack; i++) {
      const chord = chords[i]!;
      inside.push({
        chord,
        offset: Math.max((chord.start - measure.start) / length, 0),
        held: chord.start < measure.start - slack,
      });
    }
    return { ...measure, chords: inside };
  });
}
