import { useMemo } from 'react';
import type { ChordEvent } from '@/api/types';
import { useActiveIndex } from '@/audio/usePosition';
import { shapeFor } from '@/music/tunings';
import { useApp } from '@/store';
import { ChordDiagram } from './ChordDiagram';
import { ChordName } from './ChordName';

interface Props {
  chords: ChordEvent[];
  /** One above the other, beside a video. */
  stacked: boolean;
}

/** The chord to play now, and the one to get ready for. */
export function NowNext({ chords, stacked }: Props) {
  const index = useActiveIndex(chords);
  const now = chords[index];
  const next = useMemo(
    () => chords.slice(index + 1).find((c) => c.root && c.label !== now?.label),
    [chords, index, now],
  );
  return (
    <div className={stacked ? 'flex w-[290px] shrink-0 flex-col gap-3' : 'flex gap-3'}>
      <section
        aria-label="Now"
        className={`flex items-center justify-between rounded-card bg-rose-fill px-6 text-on-rose ${stacked ? 'min-h-0 flex-[3]' : 'h-[148px] flex-[3]'}`}
      >
        <Slot chord={now} label="Now" name={stacked ? 'text-[46px]' : 'text-[68px]'} diagram={stacked ? 92 : 122} />
      </section>
      <section
        aria-label="Next"
        className={`flex items-center justify-between rounded-card bg-rose-mist px-6 ${stacked ? 'min-h-0 flex-[2]' : 'h-[148px] flex-[2]'}`}
      >
        <Slot chord={next} label="Next" name={stacked ? 'text-[28px]' : 'text-[38px]'} diagram={stacked ? 70 : 92} />
      </section>
    </div>
  );
}

function Slot(props: {
  label: string;
  chord: ChordEvent | undefined;
  name: string;
  diagram: number;
}) {
  const { label, chord, name, diagram } = props;
  const tuning = useApp((s) => s.song?.tuning ?? 'auto');
  const capo = useApp((s) => s.song?.capo ?? 0);
  const shape = chord ? shapeFor(chord, tuning, capo) : null;
  return (
    <>
      <div className="min-w-0">
        <p className="text-[12px] leading-none font-medium opacity-75">{label}</p>
        <p className={`pt-2 leading-none font-semibold tracking-[-0.035em] ${name}`}>
          {chord?.root ? <ChordName chord={chord} /> : <span className="opacity-40">–</span>}
        </p>
        {shape?.known && <p className="pt-2 text-[12px] leading-none opacity-75">Play {shape.known}</p>}
      </div>
      {shape && <ChordDiagram voicing={shape.voicing} size={diagram} />}
    </>
  );
}
