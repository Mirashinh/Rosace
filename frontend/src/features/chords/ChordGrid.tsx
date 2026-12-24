import { memo, useEffect, useMemo, useRef, useState } from 'react';
import { useActiveIndex } from '../../audio/usePosition';
import type { LoopRange } from '../../audio/engine';
import { engine, useApp } from '../../services/store';
import type { BeatEvent, ChordEvent, Measure } from '../../types/music';
import { ChordName } from './ChordName';
import { layOutBars, type Bar } from './bars';

interface GridProps {
  measures: Measure[];
  chords: ChordEvent[];
  beats: BeatEvent[];
}

export function ChordGrid({ measures, chords, beats }: GridProps) {
  const bars = useMemo(() => layOutBars(measures, chords, beats), [measures, chords, beats]);
  const active = useActiveIndex(bars);
  const loop = useApp((s) => s.loop);
  const looping = useApp((s) => s.looping);
  const usualBeats = useApp((s) => s.beats?.beats_per_measure ?? null);
  const [selection, setSelection] = useState<[number, number] | null>(null);
  const grid = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (active < 0 || !engine.state.playing) return;
    grid.current?.children[active]?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [active]);

  useEffect(() => {
    if (!selection) return;
    const finish = () => {
      const { seek, setLoop } = useApp.getState();
      const [a, b] = [Math.min(...selection), Math.max(...selection)];
      const [first, last] = [bars[a], bars[b]];
      if (first && last) {
        if (a !== b) setLoop({ start: first.start, end: last.end });
        seek(first.start);
      }
      setSelection(null);
      // Mouse selection should not leave a keyboard focus ring behind.
      (document.activeElement as HTMLElement | null)?.blur();
    };
    window.addEventListener('pointerup', finish);
    return () => window.removeEventListener('pointerup', finish);
  }, [selection, bars]);

  const selected = (i: number) =>
    selection !== null &&
    selection[0] !== selection[1] &&
    i >= Math.min(...selection) &&
    i <= Math.max(...selection);

  return (
    <div className="min-h-0 flex-1 scroll-py-16 overflow-y-auto px-5 py-4">
      <div
        ref={grid}
        className="grid grid-cols-[repeat(auto-fill,minmax(max(25%,148px),1fr))] border-t border-l border-line @min-[1180px]:grid-cols-8"
      >
        {bars.map((bar, i) => (
          <BarCell
            key={bar.start}
            bar={bar}
            index={i}
            active={i === active}
            inLoop={(looping && overlaps(bar, loop)) || selected(i)}
            // The first and last bars are often incomplete, which is not worth noting.
            unusual={
              usualBeats !== null &&
              bar.number > 0 &&
              i < bars.length - 1 &&
              bar.beats !== usualBeats
            }
            onStart={() => setSelection([i, i])}
            onReach={() => setSelection((s) => s && [s[0], i])}
          />
        ))}
      </div>
    </div>
  );
}

function overlaps(bar: Measure, loop: LoopRange | null): boolean {
  if (!loop) return false;
  const middle = (bar.start + bar.end) / 2;
  return middle >= loop.start && middle < loop.end;
}

interface CellProps {
  bar: Bar;
  index: number;
  active: boolean;
  inLoop: boolean;
  unusual: boolean;
  onStart: () => void;
  onReach: () => void;
}

const BarCell = memo(
  function BarCell({ bar, active, inLoop, unusual, onStart, onReach }: CellProps) {
    const name = bar.number === 0 ? 'Pickup' : `Bar ${bar.number}`;
    const crowded = bar.chords.length > 2;
    return (
      <button
        type="button"
        aria-current={active || undefined}
        aria-label={name}
        onPointerDown={(event) => {
          if (event.button !== 0) return;
          event.currentTarget.releasePointerCapture(event.pointerId);
          onStart();
        }}
        onPointerEnter={onReach}
        onKeyDown={(event) => {
          if (event.key === 'Enter') useApp.getState().seek(bar.start);
        }}
        className={`relative h-[74px] overflow-hidden border-r border-b border-line text-left transition-colors duration-75 ${
          active ? 'bg-brass-dim' : inLoop ? 'bg-[#2a231a]' : 'hover:bg-surface'
        }`}
      >
        <span
          className={`tabular absolute top-1.5 left-2 text-[10px] leading-none ${active ? 'text-brass' : 'text-faint'}`}
        >
          {bar.number || '·'}
          {unusual && ` · ${bar.beats} ${bar.beats === 1 ? 'beat' : 'beats'}`}
        </span>
        <span className="absolute inset-x-2 top-[26px] flex h-7">
          {bar.chords.map(({ chord, offset, held }, i) => {
            const end = bar.chords[i + 1]?.offset ?? 1;
            return (
              <span
                key={chord.start}
                className={`overflow-hidden leading-7 font-semibold tracking-[-0.01em] ${
                  crowded ? 'text-[14px]' : 'text-[20px]'
                } ${held || !chord.root ? 'text-faint' : active ? 'text-ink' : ''}`}
                // Width follows duration, but a short chord still gets room for its name.
                style={{ flex: `${end - offset} 1 0`, minWidth: 'fit-content', marginLeft: i ? 5 : 0 }}
              >
                <ChordName chord={chord} />
              </span>
            );
          })}
        </span>
        <span aria-hidden className="absolute inset-x-2 bottom-2 flex gap-[3px]">
          {Array.from({ length: Math.min(bar.beats, 12) }, (_, i) => (
            <span key={i} className={`h-[2px] flex-1 ${active ? 'bg-brass/60' : 'bg-line'}`} />
          ))}
        </span>
      </button>
    );
  },
  (a, b) =>
    a.bar === b.bar &&
    a.active === b.active &&
    a.inLoop === b.inLoop &&
    a.unusual === b.unusual &&
    a.index === b.index,
);
