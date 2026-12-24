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
    <div className="flex h-[104px] shrink-0 items-center border-b border-line px-5">
      <Slot chord={now} label="Now" className="w-[290px] text-[46px]" diagram={84} />
      <Slot chord={next} label="Next" className="text-[28px] text-muted" diagram={66} />
    </div>
  );
}

function Slot({
  chord,
  label,
  className,
  diagram,
}: {
  chord: ChordEvent | undefined;
  label: string;
  className: string;
  diagram: number;
}) {
  const voicing = chord?.root && chord.quality ? suggestVoicing(chord.root, chord.quality) : null;
  return (
    <div className="flex items-center gap-4">
      <div className={`flex flex-col justify-center ${className}`}>
        <span className="text-[12px] leading-none text-faint">{label}</span>
        <span className="pt-1.5 leading-none font-semibold tracking-[-0.02em]">
          {chord ? <ChordName chord={chord} /> : <span className="text-faint">–</span>}
        </span>
      </div>
      <div
        className={label === 'Now' ? '-ml-[130px]' : ''}
        style={{ width: diagram }}
        title="A common shape for this chord. The recording may use another."
      >
        {voicing && <ChordDiagram voicing={voicing} size={diagram} />}
      </div>
    </div>
  );
}
