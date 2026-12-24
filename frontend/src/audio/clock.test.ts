import { describe, expect, it } from 'vitest';
import { PlaybackClock } from './clock';

describe('PlaybackClock', () => {
  it('advances at the playback rate and freezes on pause', () => {
    const clock = new PlaybackClock();
    clock.schedule(10, { playing: true, position: 5 });
    expect(clock.positionAt(12)).toBeCloseTo(7);
    clock.schedule(12, { rate: 0.5 });
    expect(clock.positionAt(16)).toBeCloseTo(9);
    clock.schedule(16, { playing: false });
    expect(clock.positionAt(100)).toBeCloseTo(9);
  });

  it('keeps reporting the old position until a scheduled change is audible', () => {
    const clock = new PlaybackClock();
    clock.schedule(0, { playing: true, position: 0 });
    clock.schedule(5, { position: 60 });
    expect(clock.positionAt(4.9)).toBeCloseTo(4.9);
    expect(clock.positionAt(5.1)).toBeCloseTo(60.1);
  });

  it('wraps inside a loop without drifting, however many times it repeats', () => {
    const clock = new PlaybackClock();
    clock.schedule(0, { playing: true, position: 8, loop: { start: 10, end: 13 } });
    expect(clock.positionAt(1)).toBeCloseTo(9); // plays into the loop from before it
    expect(clock.positionAt(4.999)).toBeCloseTo(12.999);
    expect(clock.positionAt(5)).toBeCloseTo(10);
    expect(clock.positionAt(5 + 3 * 1000 + 1.5)).toBeCloseTo(11.5);
  });

  it('wraps in recording time, not wall-clock time, when slowed down', () => {
    const clock = new PlaybackClock();
    clock.schedule(0, { playing: true, position: 10, rate: 0.5, loop: { start: 10, end: 12 } });
    expect(clock.positionAt(3.9)).toBeCloseTo(11.95);
    expect(clock.positionAt(4.2)).toBeCloseTo(10.1);
  });

  it('drops changes scheduled later than a newer one', () => {
    const clock = new PlaybackClock();
    clock.schedule(0, { playing: true, position: 0 });
    clock.schedule(3, { position: 50 });
    clock.schedule(2, { position: 20 });
    expect(clock.positionAt(4)).toBeCloseTo(22);
  });
});

describe('crossings', () => {
  const BEATS = Array.from({ length: 200 }, (_, i) => i * 0.5);
  const playing = (change: object) => {
    const clock = new PlaybackClock();
    clock.schedule(1, { playing: true, position: 0, ...change });
    return clock;
  };
  const at = (clock: PlaybackClock, from: number, to: number) =>
    clock.crossings(BEATS, from, to).map((c) => c.at);

  it('starts on a beat and spreads out when slowed down', () => {
    expect(at(playing({ rate: 0.5 }), 0, 4)).toEqual([1, 2, 3]);
  });

  it('is silent while paused and after a scheduled pause', () => {
    const clock = playing({});
    clock.schedule(2.2, { playing: false });
    expect(at(clock, 0, 10)).toEqual([1, 1.5, 2]);
  });

  it('follows a seek from the moment it is heard', () => {
    const clock = playing({});
    clock.schedule(1.7, { position: 10.4 });
    const found = clock.crossings(BEATS, 0, 2.5);
    expect(found.map((c) => c.index)).toEqual([0, 1, 21, 22]);
    expect(found[2]!.at).toBeCloseTo(1.8);
  });

  it('repeats the beat at the loop start and never the one at its end', () => {
    const found = playing({ loop: { start: 0.5, end: 1.5 } }).crossings(BEATS, 0, 4);
    expect(found.map((c) => c.index)).toEqual([0, 1, 2, 1, 2, 1]);
  });

  it('gives the same clicks whatever the planning windows', () => {
    const clock = playing({ position: 3.21, rate: 0.73, loop: { start: 2.9, end: 7.13 } });
    const whole = at(clock, 0, 60);
    const pieces: number[] = [];
    for (let t = 0; t < 60; t += 0.37) pieces.push(...at(clock, t, Math.min(t + 0.37, 60)));
    expect(pieces.length).toBe(whole.length);
    pieces.forEach((time, i) => expect(time).toBeCloseTo(whole[i]!, 9));
    clock.crossings(BEATS, 0, 60).forEach((c) => {
      expect(clock.positionAt(c.at + 1e-9)).toBeCloseTo(BEATS[c.index]!, 6);
    });
  });
});
