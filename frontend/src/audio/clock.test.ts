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
