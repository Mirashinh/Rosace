import { useEffect, useMemo, useRef, useState, type PointerEvent } from 'react';
import type { ChordEvent, OriginalTab, TabAnalysis, WrittenTab } from '@/api/types';
import { useActiveIndex, useFrame } from '@/audio/usePosition';
import { moveNote, noteAt, slotsOf, timeAt, type Spot } from '@/music/corrections';
import { indexAt } from '@/music/time';
import { engine, useApp } from '@/store';
import { useScheme } from '@/ui/useScheme';
import { TabEditor } from './TabEditor';
import { TabToolbar } from './TabToolbar';
import { barAt, pixelsOf, useTabDrawing } from './useTabDrawing';

/** One of the two: what was really played, or what the models heard. They are never mixed. */
type Props =
  | { original: OriginalTab; generated?: undefined }
  | { generated: TabAnalysis; original?: undefined };

const NO_CHORDS: ChordEvent[] = [];

/** Drawn again from scratch when macOS switches between light and dark. */
export default function TabView(props: Props) {
  return <Sheet key={useScheme()} {...props} />;
}

/** Tablature that follows the recording. alphaTab only draws; time comes from our engine. */
function Sheet(props: Props) {
  const { original, generated } = props;
  const tab: WrittenTab = props.original ? props.original.tab : props.generated;
  const detected = useApp((s) => s.chords?.chords ?? NO_CHORDS);
  const strums = useApp((s) => (generated && s.showStrums ? s.strums : null));
  const loop = useApp((s) => (s.looping ? s.loop : null));
  const { host, layout, saveGuitarPro } = useTabDrawing(tab, original?.chords ?? detected, strums);
  const scroller = useRef<HTMLDivElement>(null);
  const cursor = useRef<HTMLDivElement>(null);
  const [selection, setSelection] = useState<[number, number] | null>(null);
  const [editing, setEditing] = useState(false);
  const [chosen, setChosen] = useState<Spot | null>(null);
  const [carried, setCarried] = useState<Spot | null>(null); // where a dragged note would land
  // Other beats make other bars.
  const spot = editing && generated && chosen && tab.bars[chosen.bar] ? chosen : null;

  const starts = useMemo(() => layout?.places.map((place) => place.start) ?? [], [layout]);
  const active = useActiveIndex(tab.bars);

  useFrame((position) => {
    const line = cursor.current;
    if (!line) return;
    const i = indexAt(starts, position);
    const here = layout?.places[i];
    const box = here && layout?.boxes[here.bar];
    const visible = Boolean(here && box && position < tab.bars[tab.bars.length - 1]!.end);
    line.style.opacity = visible ? '1' : '0';
    if (!here || !box || !visible) return;
    // Glide to the next column, or to the end of the bar if that is on another line.
    const next = layout!.places[i + 1];
    const nextBox = next && layout!.boxes[next.bar];
    const sameLine = next && nextBox && nextBox.y === box.y;
    const end = sameLine ? next.start : tab.bars[here.bar]!.end;
    const to = sameLine ? next.x : box.x + box.width;
    const part = Math.min(Math.max((position - here.start) / Math.max(end - here.start, 0.001), 0), 1);
    line.style.transform = `translate(${here.x + (to - here.x) * part}px, ${box.y}px)`;
    line.style.height = `${box.height}px`;
  });

  const line = layout?.boxes[active]?.y;
  useEffect(() => {
    const area = scroller.current;
    const box = layout?.boxes[active];
    if (!area || !box || (editing && !engine.state.playing)) return;
    // Keep the current line near the top, so the next ones can be read ahead.
    const top = box.y - 12;
    if (top < area.scrollTop || box.y + box.height * 2 > area.scrollTop + area.clientHeight)
      area.scrollTo({ top, behavior: engine.state.playing ? 'smooth' : 'instant' });
    // Only when the line changes, not on every bar.
  }, [line, layout]);

  const select = (next: Spot | null) => {
    setChosen(next);
    const bar = next && tab.bars[next.bar];
    // Then Space plays from the note that is being corrected.
    if (bar && !engine.state.playing) useApp.getState().seek(timeAt(bar, next.tick));
  };
  // The neck opens below and takes room, so look after it did.
  useEffect(() => {
    const area = scroller.current;
    const at = spot && layout && pixelsOf(layout, tab, spot);
    if (!at || !area) return;
    if (at.y < area.scrollTop + 40) area.scrollTo({ top: at.y - 80 });
    if (at.y > area.scrollTop + area.clientHeight - 60)
      area.scrollTo({ top: at.y - area.clientHeight + 120 });
  }, [spot, layout, tab]);

  const startEditing = (on: boolean) => {
    if (!generated) return; // nothing to correct in what was measured
    setEditing(on);
    setChosen(null);
    if (on && !useApp.getState().corrected) void useApp.getState().setCorrected(true);
  };
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const typing = (event.target as HTMLElement).matches('input:not([type=range]), textarea, select');
      if (event.key.toLowerCase() !== 'e' || event.metaKey || event.ctrlKey || event.altKey) return;
      if (!typing && !document.querySelector('dialog[open]')) startEditing(!editing);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  const point = (event: { clientX: number; clientY: number }) => {
    const origin = host.current!.getBoundingClientRect();
    return { x: event.clientX - origin.left, y: event.clientY - origin.top };
  };
  const barUnder = (event: { clientX: number; clientY: number }) => {
    const { x, y } = point(event);
    return layout && barAt(layout, x, y);
  };
  /** The time of the written column nearest to the pointer. */
  const timeUnder = (event: { clientX: number; clientY: number }) => {
    const bar = barUnder(event);
    if (bar === null) return null;
    const { x } = point(event);
    const columns = layout!.places.filter((place) => place.bar === bar);
    const nearest = columns.reduce(
      (best, place) => (Math.abs(place.x - x) < Math.abs(best.x - x) ? place : best),
      columns[0]!,
    );
    return nearest?.start ?? tab.bars[bar]!.start;
  };
  /** The place to edit nearest to the pointer. Written notes attract it. */
  const spotUnder = (event: { clientX: number; clientY: number }): Spot | null => {
    const bar = barUnder(event);
    if (bar === null || !layout?.strings || !generated) return null;
    const { x, y } = point(event);
    const { top, gap } = layout.strings;
    const string = Math.min(Math.max(Math.round((y - top[bar]!) / gap) + 1, 1), 6);
    const far = (tick: number) => {
      const at = pixelsOf(layout, tab, { bar, tick, string });
      const away = Math.abs((at?.x ?? Infinity) - x);
      return noteAt(generated, { bar, tick, string }) ? away - gap : away;
    };
    const slots = slotsOf(tab.bars[bar]!);
    return { bar, string, tick: slots.reduce((best, tick) => (far(tick) < far(best) ? tick : best)) };
  };

  useEffect(() => {
    if (!selection) return;
    const finish = (event: globalThis.PointerEvent) => {
      const { seek, setLoop } = useApp.getState();
      const [first, last] = [tab.bars[Math.min(...selection)], tab.bars[Math.max(...selection)]];
      if (first && last && first !== last) {
        setLoop({ start: first.start, end: last.end });
        seek(first.start);
      } else {
        const time = timeUnder(event);
        if (time !== null) seek(time);
      }
      setSelection(null);
    };
    window.addEventListener('pointerup', finish, { once: true });
    return () => window.removeEventListener('pointerup', finish);
  });

  const marked = (i: number) => {
    if (selection && selection[0] !== selection[1])
      return i >= Math.min(...selection) && i <= Math.max(...selection);
    const middle = (tab.bars[i]!.start + tab.bars[i]!.end) / 2;
    return loop !== null && middle >= loop.start && middle < loop.end;
  };

  const down = (event: PointerEvent<HTMLDivElement>) => {
    if (event.button !== 0) return;
    if (editing) {
      const at = spotUnder(event);
      select(at);
      if (at && generated && noteAt(generated, at)) {
        event.currentTarget.setPointerCapture(event.pointerId);
        setCarried(at);
      }
      return;
    }
    const bar = barUnder(event);
    if (bar !== null) setSelection([bar, bar]);
  };
  const move = (event: PointerEvent<HTMLDivElement>) => {
    if (carried) {
      const at = spotUnder(event);
      if (at) setCarried(at);
      return;
    }
    const bar = selection && barUnder(event);
    if (selection && bar !== null && bar !== selection[1]) setSelection([selection[0], bar]);
  };
  const drop = () => {
    const [from, to] = [spot, carried];
    setCarried(null);
    if (!from || !to || (from.bar === to.bar && from.tick === to.tick && from.string === to.string)) return;
    void useApp.getState().correct((now) => {
      const moved = moveNote(now, from, to);
      if (moved) select(moved.spot);
      else useApp.getState().notify('That note can’t be played there.');
      return moved?.corrections ?? null;
    });
  };

  const shownSpot = carried ?? spot;
  return (
    <>
      <TabToolbar
        original={original}
        generated={generated}
        editing={editing}
        onEdit={() => startEditing(true)}
        onSave={saveGuitarPro}
      />
      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto px-4">
        <div
          className={`relative touch-none ${editing ? 'cursor-crosshair' : 'cursor-pointer'}`}
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={drop}
          onPointerCancel={() => setCarried(null)}
        >
          {layout?.boxes.map((box, i) =>
            i === active || marked(i) ? (
              <div
                key={i}
                aria-hidden
                className={`absolute rounded-[10px] ${i === active ? 'bg-rose-soft' : 'bg-rose-mist'}`}
                style={{ left: box.x, top: box.y, width: box.width, height: box.height }}
              />
            ) : null,
          )}
          {layout?.boxes.map((box, i) => (
            <span
              key={i}
              aria-hidden
              className={`tabular absolute text-[11px] leading-none ${i === active ? 'font-semibold text-rose' : 'text-faint'}`}
              style={{ left: box.x + 3, top: box.y - 13 }}
            >
              {tab.bars[i]!.number || '·'}
            </span>
          ))}
          {shownSpot && layout && <Selected at={pixelsOf(layout, tab, shownSpot)} />}
          <div ref={host} className="relative" />
          <div
            ref={cursor}
            aria-hidden
            className="pointer-events-none absolute top-0 left-0 w-[2.5px] rounded-full bg-rose-fill opacity-0"
          />
        </div>
      </div>
      {editing && generated && (
        <TabEditor tab={generated} spot={spot} onSelect={select} onClose={() => startEditing(false)} />
      )}
    </>
  );
}

function Selected({ at }: { at: { x: number; y: number; gap: number } | null }) {
  if (!at) return null;
  const [width, height] = [at.gap * 1.8, at.gap * 1.35];
  return (
    <div
      aria-hidden
      className="absolute rounded-[6px] border-2 border-rose bg-rose-soft"
      style={{ left: at.x - width / 2, top: at.y - height / 2, width, height }}
    />
  );
}
