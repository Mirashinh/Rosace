import { memo, useEffect, useMemo, useRef, useState } from 'react';
import { useActiveIndex } from '../../audio/usePosition';
import type { LoopRange } from '../../audio/engine';
import { engine, useApp } from '../../services/store';
import type { BeatEvent, ChordEvent, Measure } from '../../types/music';
import { ChordName } from './ChordName';
import { layOutBars, type Bar } from './bars';
import { findRests } from '../../lib/rests';
import { strokesInBars, type PlacedStroke } from '../../lib/strokes';

interface GridProps {
  measures: Measure[];
  chords: ChordEvent[];
  beats: BeatEvent[];
}

export function ChordGrid({ measures, chords, beats }: GridProps) {
  // Rests of the guitar once it is separated, otherwise of the whole recording.
  const peaks = useApp((s) => s.guitarPeaks ?? s.peaks);
  const duration = useApp((s) => s.song?.duration ?? 0);
  const rests = useMemo(
    () => (peaks ? findRests(beats, duration, peaks) : undefined),
    [beats, duration, peaks],
  );
  const bars = useMemo(
    () => layOutBars(measures, chords, beats, rests),
    [measures, chords, beats, rests],
  );
  const strums = useApp((s) => (s.showStrums ? s.strums : null));
  const strokes = useMemo(
    () => (strums?.strokes.length ? strokesInBars(measures, beats, strums.strokes) : null),
    [measures, beats, strums],
  );
  const active = useActiveIndex(bars);
  const loop = useApp((s) => s.loop);
  const looping = useApp((s) => s.looping);
  const usualBeats = useApp((s) => s.beats?.beats_per_measure ?? null);
  const [selection, setSelection] = useState<[number, number] | null>(null);
  const grid = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (active < 0) return;
    const behavior = engine.state.playing ? 'smooth' : 'instant';
    grid.current?.children[active]?.scrollIntoView({ block: 'nearest', behavior });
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
            strokes={strokes?.[i] ?? NO_STROKES}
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

const NO_STROKES: PlacedStroke[] = [];

interface CellProps {
  bar: Bar;
  strokes: PlacedStroke[];
  index: number;
  active: boolean;
  inLoop: boolean;
  unusual: boolean;
  onStart: () => void;
  onReach: () => void;
}

const BarCell = memo(
  function BarCell({ bar, strokes, active, inLoop, unusual, onStart, onReach }: CellProps) {
    const name = bar.number === 0 ? 'Pickup' : `Bar ${bar.number}`;
    // A chord held over from the bar before is not worth naming if the bar opens in silence.
    const names = bar.chords.filter(({ held }) => !held || !bar.rests.includes(0));
    const crowded = bar.chords.length > 2;
    const taken = names.map(({ offset }) => Math.round(offset * bar.beats));
    return (
      <button
        type="button"
        aria-current={active || undefined}
        aria-label={[name, bar.rests.length && 'with rests', strokes.length && `strummed ${spoken(strokes)}`]
          .filter(Boolean)
          .join(', ')}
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
        <span className={`absolute inset-x-2 flex h-7 ${strokes.length ? 'top-[21px]' : 'top-[26px]'}`}>
          {names.map(({ chord, offset, held }, i) => {
            const end = names[i + 1]?.offset ?? 1;
            return (
              <span
                key={chord.start}
                className={`overflow-hidden leading-7 font-semibold tracking-[-0.01em] ${
                  crowded ? 'text-[14px]' : 'text-[20px]'
                } ${held || !chord.root ? 'text-faint' : active ? 'text-ink' : ''}`}
                // Width follows duration, but a short chord still gets room for its name.
                style={{ flex: `${end - offset} 1 0`, minWidth: 'fit-content', marginLeft: i ? 5 : `${offset * 100}%` }}
              >
                <ChordName chord={chord} />
              </span>
            );
          })}
        </span>
        <span aria-hidden className="absolute inset-x-2 top-[27px] h-6">
          {bar.rests
            .filter((beat) => !taken.includes(beat))
            .map((beat) => (
              <QuarterRest key={beat} left={`${((beat + 0.5) / bar.beats) * 100}%`} />
            ))}
        </span>
        {strokes.map(({ stroke, offset }) => (
          <StrokeMark key={stroke.time} direction={stroke.direction} offset={offset} active={active} />
        ))}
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
    a.strokes === b.strokes &&
    a.active === b.active &&
    a.inLoop === b.inLoop &&
    a.unusual === b.unusual &&
    a.index === b.index,
);

const spoken = (strokes: PlacedStroke[]) =>
  strokes.map(({ stroke }) => stroke.direction ?? 'unclear').join(' ');

/** Between the chord names and the beats, at the moment of the stroke. */
function StrokeMark(props: { direction: 'down' | 'up' | null; offset: number; active: boolean }) {
  return (
    <span aria-hidden className="absolute inset-x-2 bottom-[12px] h-[10px]">
      <svg
        viewBox="0 0 7 10"
        className={`absolute h-[10px] w-[7px] ${props.active ? 'text-ink' : 'text-muted'}`}
        style={{ left: `${props.offset * 100}%` }}
      >
        {props.direction ? (
          <path
            d="M3.5 .5v8.6M.8 6.4 3.5 9.2 6.2 6.4"
            transform={props.direction === 'up' ? 'rotate(180 3.5 5)' : undefined}
            fill="none"
            stroke="currentColor"
            strokeWidth={1.2}
          />
        ) : (
          <circle cx={3.5} cy={5} r={1.5} fill="currentColor" />
        )}
      </svg>
    </span>
  );
}

function QuarterRest({ left }: { left: string }) {
  return (
    <svg
      viewBox="0 0 46 120"
      className="absolute h-6 -translate-x-1/2 fill-muted"
      style={{ left }}
    >
      <path d="M17 0 43 30C34 40 27 48 27 60c0 12 9 26 19 38-16-7-32-2-23 22C8 108-2 84 27 84L8 52c10-8 20-18 20-28C28 16 22 8 17 0Z" />
    </svg>
  );
}
