import { describe, expect, it } from 'vitest';
import { findRests } from './rests';

/** One level (0 to 127) per half-second beat. */
function recording(levels: number[]) {
  const beats = levels.map((_, i) => ({ time: i / 2, position: null, confidence: null }));
  const peaks = new Int8Array(levels.length * 200);
  levels.forEach((level, i) => {
    for (let k = i * 100; k < (i + 1) * 100; k++) {
      peaks[2 * k] = -level;
      peaks[2 * k + 1] = level;
    }
  });
  return { beats, peaks, end: levels.length / 2 };
}
const rests = (levels: number[]) => {
  const { beats, peaks, end } = recording(levels);
  return [...findRests(beats, end, peaks)].map((time) => time * 2);
};
const steady = (level: number, count = 20) => Array<number>(count).fill(level);

describe('findRests', () => {
  it('finds beats where everything stops', () => {
    expect(rests([...steady(80), 3, 1, ...steady(80)])).toEqual([20, 21]);
  });

  it('does not take a softer beat or a soft passage for silence', () => {
    expect(rests([...steady(80), 30, ...steady(80)])).toEqual([]);
    expect(rests([...steady(12, 40), ...steady(100, 40)])).toEqual([]);
  });

  it('ignores the next attack arriving a little early', () => {
    const { beats, peaks, end } = recording([...steady(80), 0, ...steady(80)]);
    peaks.fill(80, 2 * 2090, 2 * 2100);
    expect(findRests(beats, end, peaks).has(10)).toBe(true);
  });

  it('copes with complete silence', () => {
    expect(rests(steady(0))).toEqual([]);
  });
});
