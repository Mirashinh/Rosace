import type { ChordEvent } from '@/api/types';

const SUFFIX: Record<string, string> = {
  maj: '',
  min: 'm',
  dim: 'dim',
  aug: 'aug',
  min6: 'm6',
  maj6: '6',
  min7: 'm7',
  minmaj7: 'm(maj7)',
  maj7: 'maj7',
  '7': '7',
  dim7: 'dim7',
  hdim7: 'm7♭5',
  sus2: 'sus2',
  sus4: 'sus4',
};

/** Spellings guitarists expect: F#m and C#m, but E♭ and B♭. */
const SHARP_IF_MINOR: Record<string, string> = { Db: 'C♯', Ab: 'G♯' };

export interface ChordName {
  root: string;
  suffix: string;
  full: string;
}

export function chordName(
  chord: Pick<ChordEvent, 'label' | 'root' | 'quality' | 'flats'>,
): ChordName {
  if (!chord.root || !chord.quality) {
    const full = chord.label === 'N' ? 'N.C.' : '?';
    return { root: full, suffix: '', full };
  }
  const minor = /^(min|dim|hdim)/.test(chord.quality);
  const root =
    chord.root === 'Gb' && !chord.flats
      ? 'F♯'
      : ((minor && !chord.flats && SHARP_IF_MINOR[chord.root]) || chord.root.replace('b', '♭'));
  const suffix = SUFFIX[chord.quality] ?? chord.quality;
  return { root, suffix, full: root + suffix };
}

/** Major chords that only keys with flats, or only keys with sharps, have much use for. */
const FLAT_SIDE = ['F', 'Bb', 'Eb', 'Ab', 'Db'];
const SHARP_SIDE = ['G', 'D', 'A', 'E', 'B'];

/** Decide once for a whole song: in E flat it is A♭m, and never G♯m. */
export function spelled(chords: ChordEvent[]): ChordEvent[] {
  const time = (roots: string[]) =>
    chords
      .filter((c) => c.root && roots.includes(c.root) && !/^(min|dim|hdim)/.test(c.quality ?? ''))
      .reduce((sum, c) => sum + c.end - c.start, 0);
  const flats = time(FLAT_SIDE) > time(SHARP_SIDE);
  return chords.map((chord) => ({ ...chord, flats }));
}

export const PITCH_CLASS: Record<string, number> = {
  C: 0, Db: 1, D: 2, Eb: 3, E: 4, F: 5, Gb: 6, G: 7, Ab: 8, A: 9, Bb: 10, B: 11,
};

/** Frets from the low E string to the high E string; -1 is a muted string. */
export type Voicing = readonly number[];

const parse = (shape: string): Voicing =>
  [...shape].map((c) => (c === 'x' ? -1 : Number(c)));

const OPEN: Record<string, string> = {
  'C:maj': 'x32010', 'D:maj': 'xx0232', 'E:maj': '022100', 'G:maj': '320003', 'A:maj': 'x02220',
  'D:min': 'xx0231', 'E:min': '022000', 'A:min': 'x02210',
  'C:7': 'x32310', 'D:7': 'xx0212', 'E:7': '020100', 'G:7': '320001', 'A:7': 'x02020', 'B:7': 'x21202',
  'C:maj7': 'x32000', 'D:maj7': 'xx0222', 'F:maj7': 'xx3210', 'G:maj7': '320002', 'A:maj7': 'x02120',
  'D:min7': 'xx0211', 'E:min7': '020000', 'A:min7': 'x02010',
  'D:sus2': 'xx0230', 'A:sus2': 'x02200',
  'D:sus4': 'xx0233', 'E:sus4': '022200', 'A:sus4': 'x02230',
};

/** Movable shapes with the root on the low E string, then on the A string. */
const MOVABLE: Record<string, [string, string]> = {
  maj: ['022100', 'x02220'],
  min: ['022000', 'x02210'],
  dim: ['0120xx', 'x0121x'],
  aug: ['032110', 'x03221'],
  min6: ['022020', 'x02212'],
  maj6: ['022120', 'x02222'],
  min7: ['020000', 'x02010'],
  minmaj7: ['021000', 'x02110'],
  maj7: ['0x110x', 'x02120'],
  '7': ['020100', 'x02020'],
  dim7: ['012020', 'x01212'],
  hdim7: ['0100xx', 'x0101x'],
  sus2: ['024400', 'x02200'],
  sus4: ['022200', 'x02230'],
};

/**
 * A common, playable shape for a chord. This is a suggestion from a table: the
 * model recognises harmony and knows nothing about the player's fingers.
 */
export function suggestVoicing(root: string, quality: string): Voicing | null {
  const open = OPEN[`${root}:${quality}`];
  if (open) return parse(open);
  const shapes = MOVABLE[quality];
  const pitch = PITCH_CLASS[root];
  if (!shapes || pitch === undefined) return null;
  const onLowE = (pitch - 4 + 12) % 12 || 12;
  const onA = (pitch - 9 + 12) % 12 || 12;
  const [shape, fret] = onLowE < onA ? [shapes[0], onLowE] : [shapes[1], onA];
  return parse(shape).map((f) => (f < 0 ? f : f + fret));
}
