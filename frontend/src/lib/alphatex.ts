import { chordName } from './chords';
import type { ChordEvent, Stroke, WrittenTab, TabBeat } from '../types/music';

interface Strokes {
  /** From strokesOnTab. */
  on: Map<string, Stroke>;
  /** Arrows to read on the screen, or the pick strokes that Guitar Pro knows. */
  as: 'arrows' | 'pick strokes';
}

/** alphaTex is alphaTab's text format. Writing it keeps our own types free of theirs. */
export function toAlphaTex(
  tab: WrittenTab,
  chords: ChordEvent[],
  about: { title: string; artist: string | null },
  strokes?: Strokes,
): string {
  const names = chordNames(tab, chords);
  const head = [
    `\\title ${quote(about.title)}`,
    ...(about.artist ? [`\\artist ${quote(about.artist)}`] : []),
    `\\tempo ${typicalTempo(tab)}`,
    '\\track "Guitar"',
    '\\staff {tabs}',
    `\\tuning (${tab.tuning.map(pitchName).join(' ')})`,
    ...(tab.capo ? [`\\capo ${tab.capo}`] : []),
  ];
  let meter = 0;
  const bars = tab.bars.map((bar, i) => {
    const sign = bar.beats === meter ? '' : `\\ts ${bar.beats} 4 `;
    meter = bar.beats;
    return sign + bar.content
      .map((beat, j) => column(beat, names.get(`${i}.${j}`), strokeEffect(strokes, `${i}.${j}`)))
      .join(' ');
  });
  return `${head.join('\n')}\n${bars.join(' |\n')} |`;
}

function strokeEffect(strokes: Strokes | undefined, key: string): string[] {
  const stroke = strokes?.on.get(key);
  if (!strokes || !stroke) return [];
  if (strokes.as === 'arrows') return [`txt ${quote(ARROWS[stroke.direction ?? 'unclear'])}`];
  return stroke.direction ? [stroke.direction === 'down' ? 'sd' : 'su'] : [];
}

function column(beat: TabBeat, chord: string | undefined, stroke: string[]): string {
  const notes = beat.notes.map((n) => `${n.tied ? '-' : n.fret}.${n.string}`);
  const what = notes.length ? `(${notes.join(' ')})` : 'r';
  const effects = [
    ...(beat.dots ? ['d'] : []),
    ...(beat.triplet ? ['tu 3'] : []),
    ...(beat.strum ? [beat.strum === 'down' ? 'bd' : 'bu'] : []),
    ...stroke,
    ...(chord ? [`ch ${quote(chord)}`] : []),
  ];
  return `${what}.${beat.value}${effects.length ? `{${effects.join(' ')}}` : ''}`;
}

/** The way the hand moves, as in chord books. A dot: a stroke whose direction is unclear. */
export const ARROWS = { down: '↓', up: '↑', unclear: '•' } as const;

const NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
export const pitchName = (midi: number) => `${NOTES[midi % 12]}${Math.floor(midi / 12) - 1}`;

/** Guitar Pro and its fonts expect plain # and b. */
const plain = (name: string) => name.replace(/♯/g, '#').replace(/♭/g, 'b');

const quote = (text: string) => `"${text.replace(/["\\\n\r]/g, "'")}"`;

function typicalTempo(tab: WrittenTab): number {
  const tempos = tab.bars
    .filter((bar) => bar.end > bar.start)
    .map((bar) => (60 * bar.beats) / (bar.end - bar.start))
    .sort((a, b) => a - b);
  return Math.min(Math.max(Math.round(tempos[tempos.length >> 1] ?? 120), 20), 400);
}

/** Each chord goes above the column nearest to where it starts: "bar.column" -> name. */
function chordNames(tab: WrittenTab, chords: ChordEvent[]): Map<string, string> {
  const columns = tab.bars.flatMap((bar, i) =>
    bar.content.map((beat, j) => ({ key: `${i}.${j}`, start: beat.start })),
  );
  const names = new Map<string, string>();
  let at = 0;
  let previous = '';
  for (const chord of chords) {
    if (!chord.root || chord.label === previous) continue;
    while (at + 1 < columns.length && distance(at + 1) <= distance(at)) at++;
    const column = columns[at];
    if (column) names.set(column.key, plain(chordName(chord).full));
    previous = chord.label;

    function distance(i: number) {
      return Math.abs(columns[i]!.start - chord.start);
    }
  }
  return names;
}
