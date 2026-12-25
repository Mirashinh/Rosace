import { expect, it } from 'vitest';
import type { BeatEvent, Stroke } from '../types/music';
import { strokesInBars } from './strokes';

const stroke = (time: number): Stroke => ({ time, direction: 'down', score: 0.7 });
const beat = (time: number): BeatEvent => ({ time, position: null, confidence: null });

it('places strokes between beats that are drawn evenly, whatever their real length', () => {
  const measures = [
    { number: 1, start: 1, end: 3, beats: 4 },
    { number: 2, start: 3, end: 6, beats: 3 },
  ];
  const beats = [1, 1.5, 2, 2.5, 3, 3.5, 4.5].map(beat); // the second bar slows down
  const strokes = [0.5, 0.98, 1.75, 2.98, 4, 5.25, 7].map(stroke);
  const placed = strokesInBars(measures, beats, strokes).map((bar) => bar.map((s) => s.offset));
  expect(placed[0]).toEqual([0, 0.375]);
  expect(placed[1]!.map((x) => x * 3)).toEqual([0, expect.closeTo(1.5), expect.closeTo(2.5)]);
});
