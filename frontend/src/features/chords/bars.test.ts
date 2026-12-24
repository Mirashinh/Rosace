import { expect, it } from 'vitest';
import type { ChordEvent } from '../../types/music';
import { layOutBars } from './bars';

const chord = (label: string, start: number, end: number): ChordEvent => ({
  label, start, end, root: label[0]!, quality: 'maj', confidence: null,
});
const measures = [0, 2, 4].map((start, i) => ({ number: i + 1, start, end: start + 2, beats: 4 }));

it('assigns chords to bars despite small timing errors at the bar line', () => {
  const bars = layOutBars(measures, [
    chord('C', 0, 2.06), // ends slightly late: must not leak into bar 2
    chord('F', 2.06, 3.95),
    chord('G', 3.95, 5), // starts slightly early: belongs to bar 3 only
    chord('A', 5, 6),
  ]);
  expect(bars.map((b) => b.chords.map((c) => c.chord.label))).toEqual([['C'], ['F'], ['G', 'A']]);
  expect(bars[2]!.chords[0]).toMatchObject({ offset: 0, held: false });
  expect(bars[2]!.chords[1]!.offset).toBeCloseTo(0.5);
});

it('marks a chord that carries over', () => {
  const bars = layOutBars(measures, [chord('C', 0, 6)]);
  expect(bars.map((b) => b.chords[0]!.held)).toEqual([false, true, true]);
});

it('keeps very short chords inside a bar', () => {
  const bars = layOutBars(measures, [chord('C', 0, 0.9), chord('D', 0.9, 1), chord('C', 1, 6)]);
  expect(bars[0]!.chords.map((c) => c.chord.label)).toEqual(['C', 'D', 'C']);
});
