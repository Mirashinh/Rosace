import type { AlphaTabApi, Settings } from '@coderline/alphatab';
import { Download, Ear, Minus, Pencil, Plus } from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type PointerEvent } from 'react';
import { useActiveIndex, useFrame } from '../../audio/usePosition';
import { toAlphaTex } from '../../lib/alphatex';
import { noteAt, slotsOf, timeAt, type Spot } from '../../lib/corrections';
import { strokesOnTab } from '../../lib/strokes';
import { indexAt } from '../../lib/time';
import { describeSetup } from '../../lib/tunings';
import { Button, IconButton, Segments } from '../../lib/ui';
import { engine, isBusy, useApp } from '../../services/store';
import type {
  ChordEvent,
  OriginalTab,
  TabAnalysis,
  TabReading,
  WrittenTab,
} from '../../types/music';
import type { BarBox, Place, Strings } from './score';
import { TabEditor } from './TabEditor';
import { CLEANER } from './TabPrompt';

type Tools = typeof import('./score');
type Score = ReturnType<Tools['readScore']>;

interface Drawing {
  tools: Tools;
  api: AlphaTabApi;
  settings: Settings;
}

interface Layout {
  places: Place[];
  boxes: BarBox[];
  strings: Strings | null;
}

/** One of the two: what was really played, or what the models heard. They are never mixed. */
type Props =
  | { original: OriginalTab; generated?: undefined }
  | { generated: TabAnalysis; original?: undefined };

const NO_CHORDS: ChordEvent[] = [];
const ZOOMS = [0.7, 0.8, 0.9, 1, 1.15, 1.3, 1.5];

/** Tablature that follows the recording. alphaTab only draws; time comes from our engine. */
export default function TabView(props: Props) {
  const { original, generated } = props;
  const tab: WrittenTab = props.original ? props.original.tab : props.generated;
  const detected = useApp((s) => s.chords?.chords ?? NO_CHORDS);
  const chords = original?.chords ?? detected;
  const zoom = useApp((s) => s.tabZoom);
  const song = useApp((s) => s.song);
  const loop = useApp((s) => (s.looping ? s.loop : null));
  const hearTab = useApp((s) => s.hearTab);
  const strums = useApp((s) => (generated && s.showStrums ? s.strums : null));
  const strokes = useMemo(() => strokesOnTab(tab, strums?.strokes ?? []), [tab, strums]);
  const { setTabZoom, toggleHearTab, notify } = useApp.getState();
  const host = useRef<HTMLDivElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const cursor = useRef<HTMLDivElement>(null);
  const [drawing, setDrawing] = useState<Drawing | null>(null);
  const [layout, setLayout] = useState<Layout | null>(null);
  const shown = useRef<{ score: Score; tab: WrittenTab } | null>(null);
  const [selection, setSelection] = useState<[number, number] | null>(null);
  const [editing, setEditing] = useState(false);
  const [chosen, setChosen] = useState<Spot | null>(null);
  // Other beats make other bars.
  const spot = editing && generated && chosen && tab.bars[chosen.bar] ? chosen : null;

  useEffect(() => {
    let api: AlphaTabApi | undefined;
    let gone = false;
    void import('./score').then((tools) => {
      if (gone || !host.current) return;
      const settings = tools.makeSettings();
      settings.display.scale = useApp.getState().tabZoom;
      api = tools.createView(host.current, settings);
      const made = { tools, api, settings };
      api.postRenderFinished.on(() => {
        const now = shown.current;
        if (now && !gone) setLayout(tools.readLayout(made.api, now.score, now.tab));
      });
      api.error.on((error) => notify(`The tab can’t be drawn: ${error.message}`, 'error'));
      setDrawing(made);
    });
    return () => {
      gone = true;
      api?.destroy();
    };
  }, [notify]);

  const title = song?.title ?? '';
  const artist = song?.artist ?? null;
  useEffect(() => {
    if (!drawing) return;
    const { tools, api, settings } = drawing;
    const tex = toAlphaTex(tab, chords, { title, artist }, { on: strokes, as: 'arrows' });
    const score = tools.readScore(tex, tab, settings);
    shown.current = { score, tab };
    // After an edit the old layout serves until the new one is there, so nothing flickers.
    setLayout((old) => (old?.boxes.length === tab.bars.length ? old : null));
    api.renderScore(score, [0]);
  }, [drawing, tab, chords, strokes, title, artist]);

  useEffect(() => {
    if (!drawing || drawing.settings.display.scale === zoom) return;
    drawing.settings.display.scale = zoom;
    drawing.api.updateSettings();
    drawing.api.render();
  }, [drawing, zoom]);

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

  /** Where a place on the tab is drawn. */
  const pixels = ({ bar, tick, string }: Spot) => {
    const box = layout?.boxes[bar];
    if (!box || !layout?.strings) return null;
    const columns = layout.places.filter((place) => place.bar === bar);
    const i = columns.findLastIndex((place) => place.tick <= tick);
    const from = columns[i];
    if (!from) return null;
    const to = columns[i + 1] ?? { tick: tab.bars[bar]!.beats * 24, x: box.x + box.width };
    const part = (tick - from.tick) / Math.max(to.tick - from.tick, 1);
    const { top, gap } = layout.strings;
    return { x: from.x + part * (to.x - from.x), y: top[bar]! + (string - 1) * gap, gap };
  };

  const select = (next: Spot | null) => {
    setChosen(next);
    const bar = next && tab.bars[next.bar];
    // Then Space plays from the note that is being corrected.
    if (bar && !engine.state.playing) useApp.getState().seek(timeAt(bar, next.tick));
    const at = next && pixels(next);
    const area = scroller.current;
    if (!at || !area) return;
    if (at.y < area.scrollTop + 40) area.scrollTo({ top: at.y - 80 });
    if (at.y > area.scrollTop + area.clientHeight - 60)
      area.scrollTo({ top: at.y - area.clientHeight + 120 });
  };

  const startEditing = (on: boolean) => {
    if (!generated) return; // nothing to correct in what was measured
    setEditing(on);
    setChosen(null);
    if (on && !useApp.getState().corrected) void useApp.getState().setCorrected(true);
  };
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const typing = (event.target as HTMLElement).matches('input:not([type=range]), textarea');
      if (event.key.toLowerCase() !== 'e' || event.metaKey || event.ctrlKey || event.altKey) return;
      if (!typing && !document.querySelector('dialog[open]')) startEditing(!editing);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  /** The bar under the pointer, and the time of the column nearest to it. */
  const under = (event: { clientX: number; clientY: number }) => {
    const origin = host.current?.getBoundingClientRect();
    if (!origin || !layout) return null;
    const x = event.clientX - origin.left;
    const y = event.clientY - origin.top;
    const bar = layout.boxes.findIndex(
      (b) => b && x >= b.x && x <= b.x + b.width && y >= b.y - 20 && y <= b.y + b.height + 20,
    );
    if (bar < 0) return null;
    const columns = layout.places.filter((place) => place.bar === bar);
    const nearest = columns.reduce(
      (best, place) => (Math.abs(place.x - x) < Math.abs(best.x - x) ? place : best),
      columns[0]!,
    );
    return { bar, time: nearest?.start ?? tab.bars[bar]!.start };
  };

  /** The place to edit nearest to the pointer. Written notes attract it. */
  const spotUnder = (event: { clientX: number; clientY: number }): Spot | null => {
    const origin = host.current?.getBoundingClientRect();
    const bar = under(event)?.bar;
    if (!origin || bar === undefined || !layout?.strings) return null;
    const { top, gap } = layout.strings;
    const line = Math.round((event.clientY - origin.top - top[bar]!) / gap) + 1;
    const string = Math.min(Math.max(line, 1), 6);
    const far = (tick: number) => {
      const at = pixels({ bar, tick, string });
      const away = Math.abs((at?.x ?? Infinity) - (event.clientX - origin.left));
      return generated && noteAt(generated, { bar, tick, string }) ? away - gap : away;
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
        const spot = under(event);
        if (spot) seek(spot.time);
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

  const save = () => {
    if (!drawing) return;
    const tex = toAlphaTex(tab, chords, { title, artist }, { on: strokes, as: 'pick strokes' });
    const score = drawing.tools.readScore(tex, tab, drawing.settings);
    const url = URL.createObjectURL(new Blob([drawing.tools.toGuitarPro(score, drawing.settings)]));
    const link = document.createElement('a');
    link.href = url;
    link.download = `${title.replace(/[\\/:*?"<>|]/g, '-') || 'tab'}.gp`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const step = (by: number) => {
    const at = ZOOMS.reduce((best, z, i) => (Math.abs(z - zoom) < Math.abs(ZOOMS[best]! - zoom) ? i : best), 0);
    setTabZoom(ZOOMS[Math.min(Math.max(at + by, 0), ZOOMS.length - 1)]!);
  };

  return (
    <section aria-label="Tablature" className="flex min-h-0 flex-1 flex-col">
      <div className="flex h-9 shrink-0 items-center justify-between gap-3 px-5 text-[12px] text-muted">
        {original ? (
          <Source original={original} />
        ) : editing ? (
          <TabEditor tab={generated} spot={spot} onSelect={select} onClose={() => startEditing(false)} />
        ) : (
          <Legend tab={generated} />
        )}
        <div className="flex shrink-0 items-center gap-0.5">
          {generated && (
            <IconButton
              label={editing ? 'Stop correcting' : 'Correct notes'}
              shortcut="E"
              active={editing}
              onClick={() => startEditing(!editing)}
            >
              <Pencil size={14} />
            </IconButton>
          )}
          <IconButton label="Hear the tab" shortcut="T" active={hearTab} onClick={toggleHearTab}>
            <Ear size={14} />
          </IconButton>
          <IconButton label="Smaller tab" disabled={zoom <= ZOOMS[0]!} onClick={() => step(-1)}>
            <Minus size={14} />
          </IconButton>
          <span className="tabular w-10 text-center">{Math.round(zoom * 100)}%</span>
          <IconButton label="Larger tab" disabled={zoom >= ZOOMS.at(-1)!} onClick={() => step(1)}>
            <Plus size={14} />
          </IconButton>
          <IconButton label="Save as Guitar Pro" disabled={!layout} onClick={save}>
            <Download size={14} />
          </IconButton>
        </div>
      </div>
      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto px-3">
        <div
          className="relative cursor-pointer touch-none"
          onPointerDown={(event: PointerEvent) => {
            if (event.button !== 0) return;
            if (editing) {
              select(spotUnder(event));
              return;
            }
            const bar = under(event)?.bar;
            if (bar !== undefined) setSelection([bar, bar]);
          }}
          onPointerMove={(event) => {
            const bar = selection && under(event)?.bar;
            if (selection && bar != null && bar !== selection[1]) setSelection([selection[0], bar]);
          }}
        >
          {layout?.boxes.map((box, i) =>
            i === active || marked(i) ? (
              <div
                key={i}
                aria-hidden
                className={`absolute rounded-[3px] ${i === active ? 'bg-brass-dim/60' : 'bg-[#2a231a]'}`}
                style={{ left: box.x, top: box.y, width: box.width, height: box.height }}
              />
            ) : null,
          )}
          {layout?.boxes.map((box, i) => (
            <span
              key={i}
              aria-hidden
              className={`tabular absolute text-[10px] leading-none ${i === active ? 'text-brass' : 'text-faint'}`}
              style={{ left: box.x + 3, top: box.y - 12 }}
            >
              {tab.bars[i]!.number || '·'}
            </span>
          ))}
          {spot && <Selected at={pixels(spot)} />}
          <div ref={host} className="relative" />
          <div
            ref={cursor}
            aria-hidden
            className="pointer-events-none absolute top-0 left-0 w-[2px] rounded-full bg-brass opacity-0"
          />
        </div>
      </div>
    </section>
  );
}

function Selected({ at }: { at: { x: number; y: number; gap: number } | null }) {
  if (!at) return null;
  const [width, height] = [at.gap * 1.7, at.gap * 1.25];
  return (
    <div
      aria-hidden
      className="absolute rounded-[3px] border border-corrected bg-corrected/20"
      style={{ left: at.x - width / 2, top: at.y - height / 2, width, height }}
    />
  );
}

function Source({ original: { source, clip, tab } }: { original: OriginalTab }) {
  return (
    <p className="truncate" title={`${clip}, licensed CC BY 4.0`}>
      <span className="text-ink">Original tab</span> from {source}: {tab.notes} notes, recorded string by
      string
      {tab.left_out > 0 && (
        <span title="Ornaments faster than a thirty-second note">, {tab.left_out} too fast to write</span>
      )}
    </p>
  );
}

const READINGS: { id: TabReading; label: string; hint: string }[] = [
  { id: 'combined', label: 'Combined', hint: 'Notes checked by two models' },
  { id: 'guitab', label: 'Guitab only', hint: 'What Guitab hears, on the strings where it hears it' },
  { id: 'reviewed', label: 'Reviewed', hint: 'With the changes of the AI review' },
];

function Legend({ tab }: { tab: TabAnalysis }) {
  const quick = useApp((s) => s.stems?.run.model_id !== CLEANER);
  const cleaner = useApp((s) => s.health?.models.find((m) => m.id === CLEANER));
  const busy = useApp((s) => Object.values(s.jobs).some(isBusy));
  const { makeTab, setCorrected, setTabReading } = useApp.getState();
  const count = tab.corrections.length;
  const reviewed = tab.reading === 'reviewed';
  const pale = !reviewed && tab.second !== null && tab.sure < tab.notes;
  const setup = describeSetup(tab.tuning_name, tab.capo);
  const download = cleaner?.installed ? '' : ` (${Math.ceil((cleaner?.size_bytes ?? 0) / 1e6)} MB download)`;
  const readings = READINGS.filter(
    ({ id }) =>
      id === 'combined' || (id === 'guitab' && tab.has_second) || (id === 'reviewed' && tab.has_review),
  );
  return (
    <div className="flex min-w-0 items-center gap-3">
      {readings.length > 1 && (
        <div role="radiogroup" aria-label="Notes">
          <Segments options={readings} value={tab.reading} onChange={(id) => void setTabReading(id)} />
        </div>
      )}
      <p className="truncate">
        {tab.notes} notes{setup && `, ${setup}`}
        {tab.left_out > 0 && (
          <span title="No hand can play them in this tuning, or they lie outside every bar">
            , {tab.left_out} left out
          </span>
        )}
        {pale && (
          <>
            . <span className="text-faint">Paler ones</span> are less certain
          </>
        )}
        {reviewed && (
          <>
            . <span className="text-reviewed">Green</span>: AI review
          </>
        )}
      </p>
      {count > 0 && (
        <button
          type="button"
          aria-pressed={tab.corrected}
          title={tab.corrected ? 'Show what the models heard' : 'Show your corrections again'}
          onClick={() => void setCorrected(!tab.corrected)}
          className={`h-6 shrink-0 rounded-control px-2 transition-colors hover:bg-raised ${
            tab.corrected ? 'text-corrected' : 'text-faint line-through'
          }`}
        >
          {count} {count === 1 ? 'correction' : 'corrections'}
        </button>
      )}
      {quick && cleaner && (
        <Button
          className="h-6 shrink-0 px-2 text-[12px]"
          disabled={busy}
          title={`This tab was made from a guitar that still contains other instruments. ${cleaner.name} isolates it better, in about a third of the song’s length${download}. Private use only: its licence is unclear.`}
          onClick={() => void makeTab(CLEANER)}
        >
          {busy ? 'Working' : 'Make a better tab'}
        </Button>
      )}
    </div>
  );
}
