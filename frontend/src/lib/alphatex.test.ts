import * as alphaTab from '@coderline/alphatab';
import { describe, expect, it } from 'vitest';
import type { ChordEvent, ModelRun, Stroke, TabAnalysis, TabBeat } from '../types/music';
import { toAlphaTex } from './alphatex';
import { strokesOnTab } from './strokes';

const beat = (start: number, value: number, notes: [number, number][] = [], more = {}): TabBeat => ({
  start,
  value,
  dots: 0,
  triplet: false,
  notes: notes.map(([string, fret]) => ({ string, fret, tied: false, sure: true, time: start })),
  ...more,
});

const tab: TabAnalysis = {
  bars: [
    {
      number: 1,
      start: 0,
      end: 2,
      beats: 4,
      edges: [0, 0.5, 1, 1.5, 2],
      content: [
        beat(0, 8, [[1, 0], [3, 12]], { dots: 1 }),
        beat(0.375, 16),
        beat(0.5, 8, [[6, 3]], { triplet: true }),
        beat(0.667, 8, [[5, 2]], { triplet: true }),
        beat(0.833, 8, [], { triplet: true }),
        beat(1, 2, [[2, 1]]),
      ],
    },
    {
      number: 2,
      start: 2,
      end: 3.5,
      beats: 3,
      edges: [2, 2.5, 3, 3.5],
      content: [beat(2, 2), beat(3, 4, [[4, 0]])],
    },
  ],
  notes: 6,
  sure: 6,
  left_out: 0,
  tuning: [64, 59, 55, 50, 45, 38],
  tuning_name: 'drop_d',
  capo: 2,
  run: {} as ModelRun,
  second: null,
  has_second: false,
  reading: 'combined',
  separator: 'Demucs',
  corrected: false,
  corrections: [],
};
tab.bars[0]!.content[5]!.notes[0]!.tied = false;

const chord = (start: number, root: string | null, quality: string | null): ChordEvent => ({
  start,
  end: start + 1,
  label: `${root}:${quality}`,
  root,
  quality,
  confidence: null,
});

function read(tex: string) {
  const importer = new alphaTab.importer.AlphaTexImporter();
  importer.initFromString(tex, new alphaTab.Settings());
  return importer.readScore();
}

describe('toAlphaTex', () => {
  const about = { title: 'A "song" \\ here', artist: 'Me' };
  const score = read(toAlphaTex(tab, [chord(0.02, 'E', 'min'), chord(1.9, null, null), chord(2.1, 'Bb', 'hdim7')], about));
  const bars = score.tracks[0]!.staves[0]!.bars;
  const beats = bars.map((bar) => bar.voices[0]!.beats);

  it('marks a strummed chord with its direction', () => {
    const content = [
      beat(0, 4, [[1, 0], [2, 1], [3, 0]], { strum: 'down' }),
      beat(0.5, 4, [[1, 0], [2, 1], [3, 0]], { strum: 'up' }),
      beat(1, 2, [[1, 0]]),
    ];
    const strummed = read(toAlphaTex({ ...tab, bars: [{ ...tab.bars[0]!, content }] }, [], about));
    const { BrushDown, BrushUp, None } = alphaTab.model.BrushType;
    const signs = strummed.tracks[0]!.staves[0]!.bars[0]!.voices[0]!.beats.map((b) => b.brushType);
    expect(signs).toEqual([BrushDown, BrushUp, None]);
  });
  it('writes every column, string and fret', () => {
    expect(beats.map((b) => b.length)).toEqual([6, 2]);
    // alphaTab counts strings from the low E, we count from the high one.
    const first = beats[0]![0]!.notes.map((n) => [7 - n.string, n.fret]);
    expect(first).toEqual(expect.arrayContaining([[1, 0], [3, 12]]));
    expect(beats[0]![1]!.isRest).toBe(true);
  });

  it('fills every bar exactly, with dots, triplets and other meters', () => {
    const length = (i: number) => beats[i]!.reduce((sum, b) => sum + b.playbackDuration, 0);
    expect([length(0), length(1)]).toEqual([4 * 960, 3 * 960]);
    expect(score.masterBars[1]!.timeSignatureNumerator).toBe(3);
  });

  it('passes the tuning and the capo on, also to Guitar Pro', () => {
    const settings = new alphaTab.Settings();
    const file = new alphaTab.exporter.Gp7Exporter().export(score, settings);
    for (const read of [score, alphaTab.importer.ScoreLoader.loadScoreFromBytes(file, settings)]) {
      const staff = read.tracks[0]!.staves[0]!;
      expect(staff.stringTuning.tunings).toEqual([64, 59, 55, 50, 45, 38]);
      expect(staff.capo).toBe(2);
      // An open string sounds two frets higher.
      expect(staff.bars[1]!.voices[0]!.beats[1]!.notes[0]!.realValue).toBe(52);
    }
  });

  it('writes strokes as arrows on the screen and as pick strokes for Guitar Pro', () => {
    const stroke = (time: number, direction: Stroke['direction']): Stroke => ({ time, direction, score: 0.7 });
    const on = strokesOnTab(tab, [
      stroke(0.03, 'down'),
      stroke(0.48, 'up'),
      stroke(0.66, null),
      stroke(1.5, 'down'), // no notes nearby
    ]);
    const marks = (as: 'arrows' | 'pick strokes') =>
      read(toAlphaTex(tab, [chord(0, 'E', 'min')], about, { on, as }))
        .tracks[0]!.staves[0]!.bars[0]!.voices[0]!.beats.map((b) => b.text ?? b.pickStroke);
    expect(marks('arrows')).toEqual(['↓', 0, '↑', '•', 0, 0]);
    const { Down, Up, None } = alphaTab.model.PickStroke;
    expect(marks('pick strokes')).toEqual([Down, None, Up, None, None, None]);
  });

  it('puts chords above the nearest column', () => {
    expect(beats[0]![0]!.chord?.name).toBe('Em');
    expect(beats[1]![0]!.chord?.name).toBe('Bbm7b5');
  });

  it('survives any title and exports to Guitar Pro', () => {
    expect(score.title).toBe("A 'song' ' here");
    expect(score.tempo).toBe(120);
    const settings = new alphaTab.Settings();
    const file = new alphaTab.exporter.Gp7Exporter().export(score, settings);
    const back = alphaTab.importer.ScoreLoader.loadScoreFromBytes(file, settings);
    expect(back.tracks[0]!.staves[0]!.bars).toHaveLength(2);
  });
});
