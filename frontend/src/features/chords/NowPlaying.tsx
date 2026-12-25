import { useMemo } from 'react';
import { useActiveIndex } from '../../audio/usePosition';
import { shapeFor } from '../../lib/tunings';
import { useApp } from '../../services/store';
import type { ChordEvent } from '../../types/music';
import { ChordDiagram } from './ChordDiagram';
import { ChordName } from './ChordName';

interface Props {
  chords: ChordEvent[];
  /** One above the other next to a video, if the window is wide enough. */
  besideVideo: boolean;
}

/** The chord to play now, and the one to get ready for. */
export function NowPlaying({ chords, besideVideo }: Props) {
  const index = useActiveIndex(chords);
  const now = chords[index];
  const next = useMemo(
    () => chords.slice(index + 1).find((c) => c.root && c.label !== now?.label),
    [chords, index, now],
  );
  return (
    <div className={`flex h-[112px] shrink-0 items-stretch ${besideVideo ? '@min-[640px]:h-auto @min-[640px]:w-[300px] @min-[640px]:flex-col' : ''}`}>
      <Slot label="Now" chord={now} diagram={92} className={besideVideo ? 'min-h-[112px] min-w-0 flex-1' : 'w-[330px]'} name="text-[50px]" />
      <Slot
        label="Next"
        chord={next}
        diagram={72}
        className={`border-line text-muted ${besideVideo ? 'min-h-[92px] min-w-0 flex-1 border-l @min-[640px]:border-t @min-[640px]:border-l-0' : 'w-[270px] border-l'}`}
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
  const tuning = useApp((s) => s.song?.tuning ?? 'auto');
  const capo = useApp((s) => s.song?.capo ?? 0);
  const shape = chord ? shapeFor(chord, tuning, capo) : null;
  return (
    <div className={`flex items-center justify-between gap-3 px-5 ${className}`}>
      <div>
        <p className="text-[12px] leading-none text-faint">{label}</p>
        <p className={`pt-2 leading-none font-semibold tracking-[-0.02em] ${name}`}>
          {chord ? <ChordName chord={chord} /> : <span className="text-line">–</span>}
        </p>
        {shape?.known && <p className="pt-1.5 text-[12px] leading-none text-faint">{shape.known} shape</p>}
      </div>
      {shape && (
        <div title="A common shape for this chord. The recording may use another.">
          <ChordDiagram voicing={shape.voicing} size={diagram} />
        </div>
      )}
    </div>
  );
}
