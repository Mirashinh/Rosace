import { chordName, PITCH_CLASS, suggestVoicing, type Voicing } from './chords';
import type { ChordEvent, TuningChoice, TuningName } from '../types/music';

export const TUNINGS: Record<TuningName, string> = {
  standard: 'Standard',
  drop_d: 'Drop D',
  half_down: 'Half step down',
  whole_down: 'Whole step down',
  dadgad: 'DADGAD',
  open_g: 'Open G',
  open_d: 'Open D',
};

export const HIGHEST_CAPO = 9;

/** What is special about this guitar, for example "Drop D, capo 2". Empty for a plain one. */
export function describeSetup(tuning: TuningName, capo: number): string {
  return [...(tuning === 'standard' ? [] : [TUNINGS[tuning]]), ...(capo ? [`capo ${capo}`] : [])].join(', ');
}

/** How far the whole guitar is tuned down, or null if its strings are not in the usual relation. */
const LOWERED: Record<TuningChoice, number | null> = {
  auto: 0,
  standard: 0,
  drop_d: 0,
  half_down: 1,
  whole_down: 2,
  dadgad: null,
  open_g: null,
  open_d: null,
};

const ROOTS = Object.keys(PITCH_CLASS);
const WIDEST = 4; // frets a hand can reach

export interface Shape {
  voicing: Voicing;
  /** The chord this shape is known as, if the capo or the tuning makes it sound different. */
  known: string | null;
}

/**
 * The shape to hold so that this chord sounds, on a guitar set up this way. Our table only has
 * shapes for standard tuning, so there is none for open tunings.
 */
export function shapeFor(chord: ChordEvent, tuning: TuningChoice, capo: number): Shape | null {
  const lowered = LOWERED[tuning];
  if (!chord.root || !chord.quality || lowered === null) return null;
  const pitch = PITCH_CLASS[chord.root];
  if (pitch === undefined) return null;
  const root = ROOTS[(pitch + lowered - capo + 12) % 12]!;
  let voicing = suggestVoicing(root, chord.quality);
  if (voicing && tuning === 'drop_d' && voicing[0]! >= 0) {
    voicing = [voicing[0]! + 2, ...voicing.slice(1)];
    const fretted = voicing.filter((fret) => fret > 0);
    if (Math.max(...fretted) - Math.min(...fretted) > WIDEST) voicing = null;
  }
  if (!voicing) return null;
  const known = root === chord.root ? null : chordName({ label: '', root, quality: chord.quality }).full;
  return { voicing, known };
}
