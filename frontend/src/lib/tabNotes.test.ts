import { describe, expect, it } from 'vitest';
import { pluck } from '../audio/overlay';
import type { TabAnalysis } from '../types/music';
import { tabNotes } from './tabNotes';

const note = (string: number, fret: number, tied = false) => ({ string, fret, tied, sure: true });
const column = (start: number, ...notes: ReturnType<typeof note>[]) => ({
  start,
  value: 4,
  dots: 0,
  triplet: false,
  notes,
});

describe('tabNotes', () => {
  it('turns strings and frets into pitches, joins ties and skips rests', () => {
    const tab = {
      tuning: [64, 59, 55, 50, 45, 38], // Drop D
      capo: 0,
      bars: [
        { number: 1, start: 0, end: 2, beats: 4, content: [column(0, note(6, 0), note(1, 3)), column(0.5), column(1, note(5, 3))] },
        { number: 2, start: 2, end: 4, beats: 4, content: [column(2, note(5, 3, true)), column(3, note(5, 3))] },
      ],
    } as unknown as TabAnalysis;
    expect(tabNotes(tab)).toEqual([
      { time: 0, duration: 0.5, pitch: 38 },
      { time: 0, duration: 0.5, pitch: 67 },
      { time: 1, duration: 2, pitch: 48 },
      { time: 3, duration: 1, pitch: 48 },
    ]);
    expect(tabNotes({ ...tab, capo: 2 })[0]!.pitch).toBe(40);
  });
});

describe('pluck', () => {
  it.each([40, 57, 76, 83])('is in tune at MIDI pitch %s', (midi) => {
    const rate = 48000;
    const context = {
      sampleRate: rate,
      createBuffer: (_: number, length: number) => {
        const data = new Float32Array(length);
        return { getChannelData: () => data };
      },
    } as unknown as BaseAudioContext;
    const data = pluck(context, midi).getChannelData(0);
    const wanted = 440 * 2 ** ((midi - 69) / 12);
    // Strength at frequencies a few cents apart; the strongest is the pitch we hear.
    const strength = (hz: number) => {
      let re = 0;
      let im = 0;
      for (let i = 0; i < rate; i++) {
        const phase = (2 * Math.PI * hz * i) / rate;
        re += data[4800 + i]! * Math.cos(phase);
        im += data[4800 + i]! * Math.sin(phase);
      }
      return Math.hypot(re, im);
    };
    const cents = Array.from({ length: 31 }, (_, i) => (i - 15) * 4);
    const best = cents.reduce((a, b) =>
      strength(wanted * 2 ** (b / 1200)) > strength(wanted * 2 ** (a / 1200)) ? b : a,
    );
    expect(Math.abs(best)).toBeLessThanOrEqual(8);
  });
});
