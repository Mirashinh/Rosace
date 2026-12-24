import { expect, it } from 'vitest';
import type { ChordEvent } from '../../types/music';
import { layOutBars } from './bars';

const song = (...parts: [string, number][]): ChordEvent[] =>
  parts.map(([label, start], i) => ({
    label, start, end: parts[i + 1]?.[1] ?? 6, root: label, quality: 'maj', confidence: null,
  }));
const measures = [0, 2, 4].map((start, i) => ({ number: i + 1, start, end: start + 2, beats: 4 }));
const beats = Array.from({ length: 12 }, (_, i) => ({ time: i / 2, position: null, confidence: null }));
const labels = (chords: ChordEvent[]) =>
  layOutBars(measures, chords, beats).map((bar) =>
    bar.chords.map((c) => (c.held ? `(${c.chord.label})` : c.chord.label)),
  );

it('puts chords on the beat they belong to', () => {
  const chords = song(['C', 0], ['F', 1.82], ['G', 4.1], ['A', 5.05]);
  expect(labels(chords)).toEqual([['C'], ['F'], ['G', 'A']]);
  const last = layOutBars(measures, chords, beats)[2]!.chords[1]!;
  expect(last.offset).toBeCloseTo(0.5);
  expect(last.chord.start).toBe(5.05); // the detected time is untouched
});

it('marks a chord that carries over into later bars', () => {
  expect(labels(song(['C', 0], ['F', 5]))).toEqual([['C'], ['(C)'], ['(C)', 'F']]);
});

it('never drops a chord, however short', () => {
  const chords = song(['C', 0], ['D', 0.95], ['E', 1.02], ['C', 1.1], ['F', 2]);
  expect(labels(chords)).toEqual([['C', 'D', 'E', 'C'], ['F'], ['(F)']]);
});

it('shows one rest per silence, and again in the next bar', () => {
  const bars = layOutBars(measures, song(['C', 0]), beats, new Set([0.5, 1.5, 2.5, 3, 3.5, 4, 4.5]));
  expect(bars.map((bar) => bar.rests)).toEqual([[1, 3], [1], [0]]);
});
