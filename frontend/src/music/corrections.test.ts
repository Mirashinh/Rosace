import { describe, expect, it } from 'vitest';
import type { Correction, ModelRun, TabAnalysis, TabBeat, TabNote } from '@/api/types';
import {
  changeString,
  changeTime,
  copyBar,
  moveNote,
  pasteBar,
  neighbour,
  noteAt,
  removeNote,
  setFret,
  slotsOf,
  timeAt,
  type Edited,
} from './corrections';

const note = (string: number, fret: number, time: number, more: Partial<TabNote> = {}): TabNote => ({
  string,
  fret,
  time,
  tied: false,
  sure: true,
  ...more,
});
const beat = (start: number, value: number, notes: TabNote[] = [], triplet = false): TabBeat => ({
  start,
  value,
  dots: 0,
  triplet,
  notes,
});

const E = note(4, 2, 0.51); // heard just after beat 2
const G = note(3, 0, 0.51);

/** One beat of rest, an E minor chord that rings on, then a triplet in bar 2. */
const tab = (corrections: Correction[] = [], more: Partial<TabNote> = {}): TabAnalysis => ({
  bars: [
    {
      number: 1,
      start: 0,
      end: 2,
      beats: 4,
      edges: [0, 0.5, 1, 1.5, 2],
      content: [
        beat(0, 4),
        beat(0.5, 4, [G, { ...E, ...more }]),
        beat(1, 2, [{ ...E, tied: true }]),
      ],
    },
    {
      number: 2,
      start: 2,
      end: 3,
      beats: 2,
      edges: [2, 2.5, 3],
      content: [
        beat(2, 8, [note(1, 0, 2)], true),
        beat(2.167, 8, [note(1, 3, 2.167)], true),
        beat(2.333, 8, [], true),
        beat(2.5, 4),
      ],
    },
  ],
  notes: 4,
  sure: 4,
  left_out: 0,
  tuning: [64, 59, 55, 50, 45, 40],
  tuning_name: 'standard',
  capo: 0,
  run: {} as ModelRun,
  second: null,
  has_second: false,
  reading: 'combined',
  separator: '',
  corrected: corrections.length > 0,
  corrections,
});

const on = (string: number, tick = 24, bar = 0) => ({ bar, tick, string });
const only = (edited: Edited) => {
  expect(edited!.corrections).toHaveLength(1);
  return edited!.corrections[0];
};

describe('places on the tab', () => {
  it('are sixteenths, and thirds where the beat is a triplet', () => {
    expect(slotsOf(tab().bars[0]!)).toHaveLength(16);
    expect(slotsOf(tab().bars[1]!)).toEqual([0, 4, 8, 12, 16, 20, 24, 30, 36, 42]);
    expect(timeAt(tab().bars[0]!, 30)).toBeCloseTo(0.625);
  });
  it('hold only struck notes', () => {
    expect(noteAt(tab(), on(4))?.fret).toBe(2);
    expect(noteAt(tab(), on(4, 48))).toBeNull();
  });
  it('follow each other across bar lines, and end with the song', () => {
    expect(neighbour(tab(), on(2, 90), true)).toEqual(on(2, 0, 1));
    expect(neighbour(tab(), on(2, 0, 1), false)).toEqual(on(2, 90));
    expect(neighbour(tab(), on(2, 0), false)).toBeNull();
  });
});

describe('an edit', () => {
  it('refers to a note by when it was heard and its pitch', () => {
    expect(only(setFret(tab(), on(4), 3))).toEqual({
      time: 0.51,
      pitch: 52,
      to_time: null,
      to_pitch: 53,
      to_string: 4,
    });
  });
  it('adds a note on a free place', () => {
    expect(only(setFret(tab(), on(2, 30), 1))).toMatchObject({ time: 0.625, pitch: null, to_pitch: 60 });
  });
  it('keeps the pitch on another string, and skips strings in use', () => {
    // E is on string 4. String 3 is taken and too high; 5 and 6 can play it.
    const lower = changeString(tab(), on(4), false);
    expect(lower?.spot.string).toBe(5);
    expect(only(lower)).toMatchObject({ pitch: 52, to_pitch: 52, to_string: 5 });
    expect(changeString(tab(), on(4), true)).toBeNull();
  });
  it('moves a note in time, but not onto another one', () => {
    expect(only(changeTime(tab(), on(4), true))).toMatchObject({ to_time: 0.625, to_pitch: 52 });
    expect(changeTime(tab(), on(1, 4, 1), true)).toBeNull(); // nothing to move
    expect(changeTime(tab(), on(1, 0, 1), false)?.spot).toEqual(on(1, 90));
  });
  it('can carry a note to another string and moment at once', () => {
    const moved = moveNote(tab(), on(4), on(5, 60));
    expect(moved?.spot).toEqual(on(5, 60));
    expect(only(moved)).toMatchObject({ pitch: 52, to_pitch: 52, to_string: 5, to_time: 1.25 });
    expect(moveNote(tab(), on(4), on(3))).toBeNull(); // taken
  });
  it('that changes nothing or is impossible is refused', () => {
    expect(setFret(tab(), on(4), 2)).toBeNull();
    expect(setFret(tab(), on(4), 20)).toBeNull();
    expect(removeNote(tab(), on(6))).toBeNull();
  });
});

describe('editing a corrected note again', () => {
  const moved: Correction = { time: 0.51, pitch: 50, to_time: 0.5, to_pitch: 52, to_string: 4 };
  const added: Correction = { time: 0.5, pitch: null, to_time: null, to_pitch: 52, to_string: 4 };
  it('still refers to what the models heard', () => {
    const now = tab([moved], { correction: 0 });
    expect(only(setFret(now, on(4), 5))).toEqual({ ...moved, to_pitch: 55 });
    expect(only(removeNote(now, on(4)))).toEqual({
      time: 0.51,
      pitch: 50,
      to_time: null,
      to_pitch: null,
      to_string: null,
    });
  });
  it('changes or forgets a note that was added', () => {
    const now = tab([added], { correction: 0 });
    expect(only(changeTime(now, on(4), true))).toEqual({ ...added, time: 0.625 });
    expect(removeNote(now, on(4))?.corrections).toEqual([]);
  });
});

describe('copying a bar', () => {
  it('replaces what the other bar contains, and only that', () => {
    const now = tab([{ time: 0.625, pitch: null, to_time: null, to_pitch: 60, to_string: 2 }]);
    const list = pasteBar(now, 1, copyBar(now, 0));
    // The correction in bar 1 stays, two notes of bar 2 go, and two notes of beat 2 arrive.
    expect(list[0]).toBe(now.corrections[0]);
    expect(list.filter((c) => c.to_pitch === null).map((c) => c.time)).toEqual([2, 2.167]);
    expect(list.filter((c) => c.time === 2.5).map((c) => c.to_pitch)).toEqual([55, 52]);
  });
  it('forgets notes that were added to the replaced bar', () => {
    const added: Correction = { time: 0.5, pitch: null, to_time: null, to_pitch: 52, to_string: 4 };
    const now = tab([added], { correction: 0 });
    expect(pasteBar(now, 0, { notes: [] })).toEqual([
      { time: 0.51, pitch: 55, to_time: null, to_pitch: null, to_string: null },
    ]);
  });
});
