import { describe, expect, it } from 'vitest';
import { buildClicks } from './metronome';

const beats = (positions: (number | null)[]) =>
  positions.map((position, time) => ({ time, position, confidence: null }));
const times = (positions: (number | null)[]) =>
  buildClicks(beats(positions), true).map((c) => c.time);

describe('buildClicks', () => {
  it('clicks on every beat and accents the 1', () => {
    const clicks = buildClicks(beats([null, 1, 2, 3, 1]), false);
    expect(clicks.map((c) => c.accent)).toEqual([false, true, false, false, true]);
  });

  it('keeps 1 and 3 in bars of four', () => {
    expect(times([1, 2, 3, 4, 1, 2, 3, 4])).toEqual([0, 2, 4, 6]);
  });

  it('never drops a 1 or clicks twice in a row around odd bars', () => {
    expect(times([1, 2, 3, 1, 2, 3, 4, 5, 1])).toEqual([0, 3, 5, 8]);
  });

  it('counts a pickup backwards from the first 1', () => {
    expect(times([null, null, null, 1, 2])).toEqual([1, 3]);
  });
});
