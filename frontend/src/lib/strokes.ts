import { indexAt } from './time';
import type { BeatEvent, Measure, Stroke, TabAnalysis } from '../types/music';

const EARLY = 0.04; // seconds that a stroke on the 1 may come before the bar line, as in strums.py
const NEAR = 0.12; // seconds between a stroke and the column of the tab it belongs to

export interface PlacedStroke {
  stroke: Stroke;
  /** Where in the bar, from 0 to 1, with every beat equally wide. */
  offset: number;
}

/** The strokes of each bar. They keep their own time: only the beats are drawn evenly. */
export function strokesInBars(
  measures: Measure[],
  beats: BeatEvent[],
  strokes: Stroke[],
): PlacedStroke[][] {
  const starts = measures.map((m) => m.start - EARLY);
  const bars: PlacedStroke[][] = measures.map(() => []);
  for (const stroke of strokes) {
    const i = indexAt(starts, stroke.time);
    const bar = measures[i];
    if (!bar || stroke.time >= bar.end) continue;
    const edges = beats.map((b) => b.time).filter((t) => t >= bar.start - 0.001 && t < bar.end - 0.001);
    edges.push(bar.end);
    const time = Math.max(stroke.time, edges[0]!);
    const beat = Math.max(indexAt(edges, time), 0);
    const [from, to] = [edges[beat]!, edges[beat + 1] ?? bar.end];
    const inside = to > from ? (time - from) / (to - from) : 0;
    bars[i]!.push({ stroke, offset: Math.min((beat + inside) / (edges.length - 1), 1) });
  }
  return bars;
}

/** The column of the tab that each stroke strikes: "bar.column" -> stroke. */
export function strokesOnTab(tab: TabAnalysis, strokes: Stroke[]): Map<string, Stroke> {
  const columns = tab.bars.flatMap((bar, i) =>
    bar.content.flatMap((beat, j) =>
      beat.notes.some((note) => !note.tied) ? [{ key: `${i}.${j}`, start: beat.start }] : [],
    ),
  );
  const starts = columns.map((column) => column.start);
  const marks = new Map<string, Stroke>();
  for (const stroke of strokes) {
    const before = indexAt(starts, stroke.time);
    const nearest = [columns[before], columns[before + 1]]
      .filter((column) => column !== undefined)
      .sort((a, b) => Math.abs(a.start - stroke.time) - Math.abs(b.start - stroke.time))[0];
    if (nearest && Math.abs(nearest.start - stroke.time) <= NEAR) marks.set(nearest.key, stroke);
  }
  return marks;
}
