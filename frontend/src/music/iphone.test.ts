import { expect, it } from 'vitest';
import type { ChordEvent, TuningChoice } from '@/api/types';
import { layOutBars } from './bars';
import { chordName, PITCH_CLASS, spelled } from './chords';
import { findRests } from './rests';
import { formatTime, makeLoop, nextPosition, previousPosition, snapToBeat } from './time';
import { shapeFor } from './tunings';

/**
 * The iPhone app has these rules a second time, in Swift. This file writes down what they answer
 * here, and `swift test` in ios/RosaceKit checks that Swift answers the same. If this test fails after
 * a change on purpose: run `npx vitest run -u`, then change ios/RosaceKit until its tests pass too.
 */
const ANSWERS = '../../../ios/RosaceKit/Tests/RosaceKitTests/Fixtures/music.json';

const QUALITIES = ['maj', 'min', 'dim', 'aug', 'min6', 'maj6', 'min7', 'minmaj7', 'maj7', '7', 'dim7', 'hdim7', 'sus2', 'sus4'];
const TUNINGS: TuningChoice[] = ['auto', 'drop_d', 'half_down', 'whole_down', 'open_g'];
const CAPOS = [0, 1, 2, 5, 9];

const chord = (label: string, start = 0, end = 1): ChordEvent => {
  const [root, quality] = label.split(':');
  return { label, start, end, root: quality ? root! : null, quality: quality ?? null, confidence: null };
};

/** The same "random" numbers on every run. */
function dice(seed: number) {
  let state = seed;
  return () => (state = (state * 48271) % 2147483647) / 2147483647;
}

function invented(seed: number) {
  const roll = dice(seed);
  const perBar = 3 + (seed % 3);
  const beats = Array.from({ length: 24 * perBar }, (_, i) => ({
    time: Math.round((i * 0.5 + 0.3 + roll() * 0.06) * 1000) / 1000,
    position: (i % perBar) + 1,
    confidence: null,
  }));
  const end = beats.at(-1)!.time + 0.5;
  const measures = beats
    .filter((beat) => beat.position === 1)
    .map((beat, i, all) => ({ number: i + 1, start: beat.time, end: all[i + 1]?.time ?? end, beats: perBar }));
  const roots = Object.keys(PITCH_CLASS);
  const chords: ChordEvent[] = [];
  for (let at = 0; at < end; ) {
    const next = Math.min(at + Math.round((0.4 + roll() * 3) * 1000) / 1000, end);
    const label = roll() < 0.1 ? 'N' : `${roots[Math.floor(roll() * 12)]}:${QUALITIES[Math.floor(roll() * 14)]}`;
    chords.push(chord(label, at, next));
    at = next;
  }
  const levels = beats.map(() => (roll() < 0.2 ? 1 : 60 + Math.floor(roll() * 40)));
  const peaks = new Int8Array(Math.ceil(end * 200) * 2);
  for (let k = 0; k < peaks.length / 2; k++) {
    const beat = beats.findLastIndex((b) => b.time <= k / 200);
    peaks[2 * k] = -(levels[beat] ?? 70);
    peaks[2 * k + 1] = levels[beat] ?? 70;
  }
  return { beats, measures, chords, end, levels, peaks };
}

const song = (seed: number) => {
  const { beats, measures, chords, end, levels, peaks } = invented(seed);
  const rests = findRests(beats, end, peaks);
  const times = [0, 0.29, 1, 3.33, 7.05, end / 2, end - 0.1];
  return {
    end,
    levels,
    beats,
    measures,
    chords: chords.map(({ start, end: until, label }) => ({ start, end: until, label })),
    names: spelled(chords).map((c) => chordName(c).full),
    rests: [...rests],
    bars: layOutBars(measures, chords, beats, rests).map((bar) => ({
      chords: bar.chords.map((c) => [c.chord.label, Math.round(c.offset * 1e6) / 1e6, c.held ? 1 : 0]),
      rests: bar.rests,
    })),
    moves: times.map((t) => [
      t,
      nextPosition(t, measures, end),
      previousPosition(t, measures, 1),
      previousPosition(t, measures, 0.5),
      snapToBeat(t, beats),
      nextPosition(t, [], end),
      previousPosition(t, [], 1),
    ]),
  };
};

it('gives the answers that the iPhone app must give', async () => {
  const labels = Object.keys(PITCH_CLASS).flatMap((root) => QUALITIES.map((q) => `${root}:${q}`));
  const answers = {
    names: Object.fromEntries(
      [...labels, 'N', 'X'].map((label) => [
        label,
        [false, true].map((flats) => chordName({ ...chord(label), flats }).full),
      ]),
    ),
    shapes: Object.fromEntries(
      labels.flatMap((label) =>
        TUNINGS.map((tuning) => [
          `${label} ${tuning}`,
          CAPOS.map((capo) => {
            const shape = shapeFor(chord(label), tuning, capo);
            return shape ? `${shape.voicing.join(' ')}|${shape.known ?? ''}` : '';
          }),
        ]),
      ),
    ),
    capos: CAPOS,
    times: [0, 59.99, 67.34, 232.9, 3725].map((t) => [t, formatTime(t), formatTime(t, 0)]),
    loops: [[3, 1, 10], [1, 1.1, 10], [-2, 4, 10], [8, 14, 10]].map(([a, b, d]) => {
      const loop = makeLoop(a!, b!, d!);
      return { from: [a, b, d], loop: loop && [loop.start, loop.end] };
    }),
    songs: [1, 2, 3, 4].map(song),
  };
  // One entry on a line: small, and a change shows where it is.
  const text = JSON.stringify(answers).replace(/("[A-G]b?:[^"]*":|"songs":|\{"end")/g, '\n$1');
  await expect(`${text}\n`).toMatchFileSnapshot(ANSWERS);
});
