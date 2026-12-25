import { useMemo } from 'react';
import type { ChordEvent } from '@/api/types';
import { useActiveIndex } from '@/audio/usePosition';
import { shapeFor } from '@/music/tunings';
import { useApp } from '@/store';
import { ChordDiagram } from './ChordDiagram';
import { ChordName } from './ChordName';

/** The chord to play now, and the one to get ready for. */
export function NowNext({ chords }: { chords: ChordEvent[] }) {
  const index = useActiveIndex(chords);
  const now = chords[index];
  const next = useMemo(
    () => chords.slice(index + 1).find((c) => c.root && c.label !== now?.label),
    [chords, index, now],
  );
  return (
    <div className="@container h-full min-w-0 flex-1">
      <div className="flex h-full min-h-[148px] flex-col gap-3 @min-[470px]:flex-row">
        <Slot chord={now} label="Now" main />
        <Slot chord={next} label="Next" />
      </div>
    </div>
  );
}

/** Side by side with enough room, otherwise one above the other. */
function Slot({ label, chord, main = false }: { label: string; chord?: ChordEvent; main?: boolean }) {
  const tuning = useApp((s) => s.song?.tuning ?? 'auto');
  const capo = useApp((s) => s.song?.capo ?? 0);
  const shape = chord ? shapeFor(chord, tuning, capo) : null;
  return (
    <section
      aria-label={label}
      className={`flex min-h-0 items-center justify-between gap-2 rounded-card px-6 ${main ? 'flex-[3] bg-rose-fill text-on-rose' : 'flex-[2] bg-rose-mist'}`}
    >
      <div className="min-w-0">
        <p className="text-[12px] leading-none font-medium opacity-75">{label}</p>
        <p
          className={`pt-2 leading-none font-semibold tracking-[-0.035em] ${main ? 'text-[42px] @min-[600px]:text-[66px]' : 'text-[26px] @min-[600px]:text-[38px]'}`}
        >
          {chord?.root ? <ChordName chord={chord} /> : <span className="opacity-40">–</span>}
        </p>
        {shape?.known && <p className="pt-2 text-[12px] leading-none opacity-75">Play {shape.known}</p>}
      </div>
      {shape && (
        <ChordDiagram
          voicing={shape.voicing}
          className={main ? 'w-[92px] @min-[600px]:w-[122px]' : 'w-[64px] @min-[600px]:w-[92px]'}
        />
      )}
    </section>
  );
}
