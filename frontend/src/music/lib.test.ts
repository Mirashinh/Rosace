import { describe, expect, it } from 'vitest';
import type { Measure } from '@/api/types';
import { chordName, PITCH_CLASS, spelled, suggestVoicing } from './chords';
import { formatTime, indexAt, makeLoop, nextPosition, previousPosition, snapToBeat } from './time';

const TONES: Record<string, number[]> = {
  maj: [0, 4, 7], min: [0, 3, 7], dim: [0, 3, 6], aug: [0, 4, 8],
  min6: [0, 3, 7, 9], maj6: [0, 4, 7, 9], min7: [0, 3, 7, 10], minmaj7: [0, 3, 7, 11],
  maj7: [0, 4, 7, 11], '7': [0, 4, 7, 10], dim7: [0, 3, 6, 9], hdim7: [0, 3, 6, 10],
  sus2: [0, 2, 7], sus4: [0, 5, 7],
};
const OPEN_STRINGS = [4, 9, 2, 7, 11, 4]; // E A D G B E

describe('chord shapes', () => {
  const all = Object.keys(PITCH_CLASS).flatMap((r) => Object.keys(TONES).map((q) => [r, q]));

  it.each(all)('%s:%s contains the right notes and is playable', (root, quality) => {
    const shape = suggestVoicing(root!, quality!)!;
    const pitch = PITCH_CLASS[root!]!;
    const notes = shape.flatMap((f, s) => (f < 0 ? [] : [(OPEN_STRINGS[s]! + f - pitch + 24) % 12]));
    const expected = TONES[quality!]!;
    expect(new Set(notes)).toEqual(
      // The fifth may be left out of seventh chords, as guitarists often do.
      new Set(notes.includes(7) || !expected.includes(7) ? expected : expected.filter((n) => n !== 7)),
    );
    expect(notes[0]).toBe(0); // root in the bass
    const fretted = shape.filter((f) => f > 0);
    expect(Math.max(...fretted) - Math.min(...fretted)).toBeLessThanOrEqual(4);
    expect(Math.max(...fretted)).toBeLessThanOrEqual(15);
  });
});

it('spells chords the way guitarists read them', () => {
  const name = (label: string) => {
    const [root, quality] = label.split(':');
    return chordName({ label, root: quality ? root! : null, quality: quality ?? null }).full;
  };
  expect(['C:maj', 'Gb:min', 'Db:min', 'Db:maj', 'Bb:7', 'B:hdim7', 'N', 'X'].map(name)).toEqual(
    ['C', 'F♯m', 'C♯m', 'D♭', 'B♭7', 'Bm7♭5', 'N.C.', '?'],
  );
});

it('formats time without rounding up to 60 seconds', () => {
  expect(formatTime(0)).toBe('0:00.0');
  expect(formatTime(67.34)).toBe('1:07.3');
  expect(formatTime(59.99)).toBe('0:59.9');
  expect(formatTime(232.9, 0)).toBe('3:52');
});

it('finds the active item', () => {
  expect([-1, 0, 0.9, 1, 9].map((t) => indexAt([0, 1, 2], t))).toEqual([-1, 0, 0, 1, 2]);
  expect(indexAt([], 1)).toBe(-1);
});

describe('moving between bars', () => {
  const measures: Measure[] = [0, 2, 4].map((start, i) => ({
    number: i + 1, start, end: start + 2, beats: 4,
  }));
  it('goes forward and back', () => {
    expect(nextPosition(0.5, measures, 6)).toBe(2);
    expect(nextPosition(5, measures, 6)).toBe(5); // stays in the last bar
    expect(previousPosition(3, measures, 1)).toBe(2); // back to the start of this bar
    expect(previousPosition(2.1, measures, 1)).toBe(0); // then to the previous one
    expect(previousPosition(2.3, measures, 0.5)).toBe(2); // at half speed 0.3 s is 0.6 s
  });
  it('moves by seconds when bars are unknown', () => {
    expect(nextPosition(3, [], 6)).toBe(6);
    expect(previousPosition(3, [], 1)).toBe(0);
  });
});

it('snaps to the nearest beat and rejects tiny loops', () => {
  const beats = [1, 2, 3].map((time) => ({ time, position: null, confidence: null }));
  expect([0, 1.4, 1.6, 9].map((t) => snapToBeat(t, beats))).toEqual([1, 1, 2, 3]);
  expect(snapToBeat(1.3, [])).toBe(1.3);
  expect(makeLoop(3, 1, 10)).toEqual({ start: 1, end: 3 });
  expect(makeLoop(1, 1.1, 10)).toBeNull();
});

describe('spelling a song', () => {
  const chord = (root: string, quality: string, start: number) => ({
    start,
    end: start + 1,
    label: `${root}:${quality}`,
    root,
    quality,
    confidence: null,
  });
  const names = (...list: ReturnType<typeof chord>[]) => spelled(list).map((c) => chordName(c).full);
  it('writes flats in keys with flats, and sharps elsewhere', () => {
    expect(names(chord('Eb', 'maj', 0), chord('Ab', 'min', 1), chord('Bb', '7', 2))[1]).toBe('A♭m');
    expect(names(chord('E', 'maj', 0), chord('Ab', 'min', 1), chord('A', 'maj', 2))[1]).toBe('G♯m');
    expect(names(chord('Ab', 'maj', 0), chord('Gb', 'maj', 1))[1]).toBe('G♭');
    expect(names(chord('D', 'maj', 0), chord('Gb', 'min', 1))[1]).toBe('F♯m');
  });
});
