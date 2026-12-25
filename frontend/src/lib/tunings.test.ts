import { describe, expect, it } from 'vitest';
import type { ChordEvent } from '../types/music';
import { describeSetup, shapeFor } from './tunings';

const chord = (root: string, quality: string): ChordEvent => ({
  start: 0, end: 1, label: `${root}:${quality}`, root, quality, confidence: null,
});

describe('shapeFor', () => {
  it('counts from the capo and follows a guitar that is tuned down', () => {
    expect(shapeFor(chord('A', 'maj'), 'auto', 0)).toEqual({ voicing: [-1, 0, 2, 2, 2, 0], known: null });
    // With the capo at 2, a G shape sounds like A. Tuned down a half step, E sounds like E flat.
    expect(shapeFor(chord('A', 'maj'), 'standard', 2)).toEqual({ voicing: [3, 2, 0, 0, 0, 3], known: 'G' });
    expect(shapeFor(chord('Eb', 'min'), 'half_down', 0)).toEqual({ voicing: [0, 2, 2, 0, 0, 0], known: 'Em' });
    expect(shapeFor(chord('C', 'maj'), 'whole_down', 9)?.known).toBe('F');
  });

  it('moves the low string in Drop D, and knows no shapes for open tunings', () => {
    expect(shapeFor(chord('E', 'min'), 'drop_d', 0)?.voicing).toEqual([2, 2, 2, 0, 0, 0]);
    expect(shapeFor(chord('D', 'maj'), 'drop_d', 0)?.voicing).toEqual([-1, -1, 0, 2, 3, 2]);
    expect(shapeFor(chord('G', 'maj'), 'open_g', 0)).toBeNull();
  });
});

it('describes only what is special', () => {
  expect(describeSetup('standard', 0)).toBe('');
  expect(describeSetup('drop_d', 2)).toBe('Drop D, capo 2');
  expect(describeSetup('standard', 3)).toBe('capo 3');
});
