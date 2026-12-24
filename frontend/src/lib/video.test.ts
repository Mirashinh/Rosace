import { describe, expect, it } from 'vitest';
import { follow } from './video';

const video = (time: number, rate = 1, seeking = false) => ({ time, rate, seeking });

describe('follow', () => {
  it('jumps to the exact place while paused', () => {
    expect(follow(12.5, false, 1, video(10)).seek).toBe(12.5);
    expect(follow(12.5, false, 1, video(12.5)).seek).toBeUndefined();
  });

  it('leaves a picture that is on time alone', () => {
    expect(follow(10, true, 0.5, video(10.01, 0.5))).toEqual({ rate: 0.5 });
  });

  it('jumps after a seek or a loop, in both directions', () => {
    expect(follow(4, true, 1, video(8)).seek).toBe(4);
    expect(follow(8, true, 1, video(4)).seek).toBe(8);
  });

  it('waits for a jump to finish instead of jumping again', () => {
    expect(follow(8, true, 1, video(4, 0.75, true))).toEqual({ rate: 0.75 });
  });

  it.each([0.25, 1, 1.5])('closes a small gap without jumping at speed %s', (rate) => {
    for (const start of [-0.2, 0.2]) {
      let position = 10;
      let time = position + start;
      for (let frame = 0; frame < 60 * 8; frame++) {
        const next = follow(position, true, rate, video(time, rate));
        expect(next.seek).toBeUndefined();
        position += rate / 60;
        time += next.rate / 60;
      }
      expect(Math.abs(position - time)).toBeLessThan(0.02);
    }
  });
});
