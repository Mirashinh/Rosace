import { describe, expect, it } from 'vitest';
import type { ReviewPassage } from '../types/music';
import { passageAt, preferredModel, summary } from './review';

const passage = (number: number, more: Partial<ReviewPassage> = {}): ReviewPassage => ({
  number,
  start: number * 10,
  end: number * 10 + 8, // two silent seconds before the next one
  first_bar: number,
  last_bar: number,
  notes: 5,
  status: 'waiting',
  error: null,
  moved: 0,
  changed: 0,
  added: 0,
  removed: [],
  refused: 0,
  ...more,
});

describe('review', () => {
  it('finds the passage at the playhead, also in silence and past the end', () => {
    const passages = [passage(1), passage(2)];
    expect([0, 12, 19, 25, 99].map((t) => passageAt(passages, t)?.number)).toEqual([1, 1, 2, 2, 2]);
    expect(passageAt([], 5)).toBeUndefined();
  });

  it('prefers the asked model and otherwise keeps the order of the account', () => {
    const sol = { id: 'gpt-6.2-sol', name: 'GPT-6.2 Sol' };
    const astra = { id: 'gpt-6.3-astra', name: 'GPT-6.3 Astra' };
    expect(preferredModel([sol, astra])).toBe(astra);
    expect(preferredModel([sol])).toBe(sol);
    expect(preferredModel([])).toBeUndefined();
  });

  it('adds up what changed', () => {
    const removed = [{ bar: 1, time: 0, string: 1, fret: 0 }];
    expect(summary([passage(1, { moved: 2 }), passage(2, { moved: 1, removed })])).toBe(
      '3 moved, 1 removed',
    );
    expect(summary([passage(1)])).toBeNull();
  });
});
