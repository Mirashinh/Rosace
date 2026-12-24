import { useMemo } from 'react';
import { useActiveIndex } from '../../audio/usePosition';
import { suggestVoicing } from '../../lib/chords';
import type { ChordEvent } from '../../types/music';
import { ChordDiagram } from './ChordDiagram';
import { ChordName } from './ChordName';

/** The chord to play now, and the one to get ready for. */
export function NowPlaying({ chords }: { chords: ChordEvent[] }) {
  const index = useActiveIndex(chords);
  const now = chords[index];
  const next = useMemo(
    () => chords.slice(index + 1).find((c) => c.root && c.label !== now?.label),
    [chords, index, now],
  );
  return (
    <div className="flex h-[112px] shrink-0 items-stretch border-b border-line">
      <Slot label="Now" chord={now} diagram={92} className="w-[330px]" name="text-[50px]" />
      <Slot
        label="Next"
        chord={next}
        diagram={72}
        className="w-[270px] border-l border-line text-muted"
        name="text-[30px]"
      />
    </div>
  );
}

interface SlotProps {
  label: string;
  chord: ChordEvent | undefined;
  diagram: number;
  className: string;
  name: string;
}

/** Fixed widths, so nothing shifts sideways when the chord changes. */
function Slot({ label, chord, diagram, className, name }: SlotProps) {
  const voicing = chord?.root && chord.quality ? suggestVoicing(chord.root, chord.quality) : null;
  return (
    <div className={`flex items-center justify-between gap-3 px-5 ${className}`}>
      <div>
        <p className="text-[12px] leading-none text-faint">{label}</p>
        <p className={`pt-2 leading-none font-semibold tracking-[-0.02em] ${name}`}>
          {chord ? <ChordName chord={chord} /> : <span className="text-line">–</span>}
        </p>
      </div>
      {voicing && (
        <div title="A common shape for this chord. The recording may use another.">
          <ChordDiagram voicing={voicing} size={diagram} />
        </div>
      )}
    </div>
  );
}
