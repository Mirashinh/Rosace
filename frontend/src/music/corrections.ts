import type { Correction, TabAnalysis, TabBeat, TabNote, WrittenTab } from '@/api/types';

/** A place on the tab: a bar (index), a moment in it (24 ticks per beat) and a string (1 is the high E). */
export interface Spot {
  bar: number;
  tick: number;
  string: number;
}

/** The corrections after an edit, and where the edited note is now. Null: that can't be done. */
export type Edited = { corrections: Correction[]; spot: Spot } | null;

type Bar = WrittenTab['bars'][number];

const BEAT = 24;
const HIGHEST_FRET = 19;

const ticksOf = (beat: TabBeat) =>
  Math.round(((4 * BEAT) / beat.value) * (beat.dots ? 1.5 : 1) * (beat.triplet ? 2 / 3 : 1));

/** Where every written column of a bar starts, in ticks. */
export function columnTicks(bar: Bar): number[] {
  let at = 0;
  return bar.content.map((beat) => {
    const start = at;
    at += ticksOf(beat);
    return start;
  });
}

const isStruck = (beat: TabBeat) => beat.notes.some((note) => !note.tied);

/**
 * Where a note can stand in a bar: on every struck column, and on the sixteenths between them, or on
 * the parts of a triplet if the beat has one. The backend places notes by the same rule.
 */
export function slotsOf(bar: Bar): number[] {
  const ticks = columnTicks(bar);
  const struck = ticks.filter((_, i) => isStruck(bar.content[i]!));
  const slots = new Set(struck);
  for (let beat = 0; beat < bar.beats; beat++) {
    const triplet = struck.some((tick) => Math.floor(tick / BEAT) === beat && tick % 3);
    for (let inside = 0; inside < BEAT; inside += triplet ? 4 : 6) slots.add(beat * BEAT + inside);
  }
  return [...slots].sort((a, b) => a - b);
}

export function timeAt(bar: Bar, tick: number): number {
  const beat = Math.min(Math.floor(tick / BEAT), bar.edges.length - 2);
  const [start, end] = [bar.edges[beat]!, bar.edges[beat + 1]!];
  return start + ((tick - beat * BEAT) / BEAT) * (end - start);
}

/** The note struck at this place, if there is one. A note that only rings on does not count. */
export function noteAt(tab: TabAnalysis, { bar, tick, string }: Spot): TabNote | null {
  const here = tab.bars[bar];
  if (!here) return null;
  const column = here.content[columnTicks(here).indexOf(tick)];
  return column?.notes.find((note) => note.string === string && !note.tied) ?? null;
}

export const highestFret = (tab: TabAnalysis) => HIGHEST_FRET - tab.capo;
export const pitchAt = (tab: TabAnalysis, string: number, fret: number) =>
  tab.tuning[string - 1]! + tab.capo + fret;

/** Write a fret: the note there changes, or a new one starts. */
export function setFret(tab: TabAnalysis, spot: Spot, fret: number): Edited {
  if (fret < 0 || fret > highestFret(tab)) return null;
  const note = noteAt(tab, spot);
  if (note?.fret === fret) return null;
  const to = { to_pitch: pitchAt(tab, spot.string, fret), to_string: spot.string };
  if (note) return { corrections: changed(tab, note, to), spot };
  const added = { time: timeAt(tab.bars[spot.bar]!, spot.tick), pitch: null, to_time: null, ...to };
  return { corrections: [...tab.corrections, added], spot };
}

export function removeNote(tab: TabAnalysis, spot: Spot): Edited {
  const note = noteAt(tab, spot);
  if (!note) return null;
  const own = correctionOf(tab, note);
  // A note that somebody added is simply no longer added.
  if (own?.pitch === null) return { corrections: tab.corrections.filter((c) => c !== own), spot };
  return { corrections: changed(tab, note, { to_time: null, to_pitch: null, to_string: null }), spot };
}

/** Play the same pitch on the next string that can: up is towards the high E. */
export function changeString(tab: TabAnalysis, spot: Spot, up: boolean): Edited {
  const note = noteAt(tab, spot);
  if (!note) return null;
  const pitch = pitchAt(tab, note.string, note.fret);
  for (let string = spot.string + (up ? -1 : 1); string >= 1 && string <= 6; string += up ? -1 : 1) {
    const fret = pitch - pitchAt(tab, string, 0);
    if (fret < 0 || fret > highestFret(tab) || noteAt(tab, { ...spot, string })) continue;
    return {
      corrections: changed(tab, note, { to_pitch: pitch, to_string: string }),
      spot: { ...spot, string },
    };
  }
  return null;
}

/** Play the same pitch on this very string, if it can and is free. */
export function moveToString(tab: TabAnalysis, spot: Spot, string: number): Edited {
  return moveNote(tab, spot, { ...spot, string });
}

/** Put a note elsewhere: another moment, another string, or both. Its pitch stays. */
export function moveNote(tab: TabAnalysis, from: Spot, to: Spot): Edited {
  const note = noteAt(tab, from);
  if (!note || noteAt(tab, to)) return null;
  const pitch = pitchAt(tab, note.string, note.fret);
  const fret = pitch - pitchAt(tab, to.string, 0);
  if (fret < 0 || fret > highestFret(tab)) return null;
  const moved = from.bar !== to.bar || from.tick !== to.tick;
  const target = { to_pitch: pitch, to_string: to.string };
  const time = moved ? { to_time: timeAt(tab.bars[to.bar]!, to.tick) } : {};
  return { corrections: changed(tab, note, { ...target, ...time }), spot: to };
}

/** Everything struck in a bar, to put into another one. */
export interface CopiedBar {
  notes: { tick: number; string: number; fret: number }[];
}

export function copyBar(tab: TabAnalysis, index: number): CopiedBar {
  const bar = tab.bars[index]!;
  const ticks = columnTicks(bar);
  return {
    notes: bar.content.flatMap((column, i) =>
      column.notes
        .filter((note) => !note.tied)
        .map(({ string, fret }) => ({ tick: ticks[i]!, string, fret })),
    ),
  };
}

/** Replace what a bar contains. Beats that this bar does not have are left out. */
export function pasteBar(tab: TabAnalysis, index: number, copied: CopiedBar): Correction[] {
  const bar = tab.bars[index]!;
  const old = bar.content.flatMap((column) => column.notes.filter((note) => !note.tied));
  const own = new Set(old.map((note) => note.correction));
  const gone = { to_time: null, to_pitch: null, to_string: null };
  const kept = tab.corrections.flatMap((c, i) =>
    !own.has(i) ? [c] : c.pitch === null ? [] : [{ ...c, ...gone }],
  );
  const removed = old
    .filter((note) => note.correction == null)
    .map((note) => ({ time: note.time, pitch: pitchAt(tab, note.string, note.fret), ...gone }));
  const added = copied.notes
    .filter(({ tick }) => tick < bar.beats * BEAT)
    .map(({ tick, string, fret }) => ({
      time: timeAt(bar, tick),
      pitch: null,
      to_time: null,
      to_pitch: pitchAt(tab, string, fret),
      to_string: string,
    }));
  return [...kept, ...removed, ...added];
}

/** Let the note start one place earlier or later. */
export function changeTime(tab: TabAnalysis, spot: Spot, later: boolean): Edited {
  const next = neighbour(tab, spot, later);
  return next && moveNote(tab, spot, next);
}

/** The next place on the same string, also across bar lines. */
export function neighbour(tab: TabAnalysis, spot: Spot, later: boolean): Spot | null {
  const slots = slotsOf(tab.bars[spot.bar]!);
  const tick = later ? slots.find((t) => t > spot.tick) : slots.findLast((t) => t < spot.tick);
  if (tick !== undefined) return { ...spot, tick };
  const bar = spot.bar + (later ? 1 : -1);
  const beside = tab.bars[bar] && slotsOf(tab.bars[bar]!);
  const edge = later ? beside?.[0] : beside?.at(-1);
  return edge === undefined ? null : { ...spot, bar, tick: edge };
}

const correctionOf = (tab: TabAnalysis, note: TabNote): Correction | undefined =>
  note.correction == null ? undefined : tab.corrections[note.correction];

type Target = Pick<Correction, 'to_pitch' | 'to_string'> & Partial<Pick<Correction, 'to_time'>>;

/** One note has one correction, however often it is edited. */
function changed(tab: TabAnalysis, note: TabNote, to: Target): Correction[] {
  const own = correctionOf(tab, note);
  if (!own) {
    const pitch = pitchAt(tab, note.string, note.fret);
    return [...tab.corrections, { time: note.time, pitch, to_time: null, ...to }];
  }
  const next =
    own.pitch === null
      ? { ...own, time: to.to_time ?? own.time, to_pitch: to.to_pitch, to_string: to.to_string }
      : { ...own, ...to };
  return tab.corrections.map((c) => (c === own ? next : c));
}
