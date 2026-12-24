import { chordName } from '../../lib/chords';
import type { ChordEvent } from '../../types/music';

/** Root large, quality smaller: the way chord charts are read at a glance. */
export function ChordName({ chord }: { chord: ChordEvent }) {
  const { root, suffix } = chordName(chord);
  return (
    <span className="whitespace-nowrap">
      {root}
      {suffix && <span className="ml-[0.04em] text-[0.68em] font-medium">{suffix}</span>}
    </span>
  );
}
