import { indexAt } from '@/music/time';
import type { LoopRange } from './engine';

/**
 * Maps audio-context time to a position in the recording.
 *
 * Every change (play, pause, seek, rate, loop) starts a new segment. The same
 * numbers are sent to the audio thread, so what is drawn and what is heard are
 * derived from one source of truth instead of being kept in sync by messages.
 */
export interface Segment {
  /** Context time at which this segment takes effect. */
  at: number;
  /** Position in the recording at that moment. */
  position: number;
  rate: number;
  playing: boolean;
  loop: LoopRange | null;
}

export class PlaybackClock {
  private segments: Segment[] = [{ at: 0, position: 0, rate: 1, playing: false, loop: null }];

  /** The most recently scheduled state, which may start slightly in the future. */
  get latest(): Segment {
    return this.segments[this.segments.length - 1]!;
  }

  schedule(at: number, change: Partial<Omit<Segment, 'at'>>): Segment {
    const next: Segment = { ...this.latest, position: this.positionAt(at), ...change, at };
    // A new segment replaces anything scheduled later; one older segment is
    // kept so the display stays correct until the new one becomes audible.
    this.segments = [...this.segments.filter((s) => s.at < at).slice(-2), next];
    return next;
  }

  positionAt(time: number): number {
    let segment = this.segments[0]!;
    for (const s of this.segments) if (s.at <= time) segment = s;
    if (!segment.playing || time <= segment.at) return segment.position;

    const position = segment.position + (time - segment.at) * segment.rate;
    const { loop } = segment;
    if (!loop || position < loop.end) return position;
    return loop.start + ((position - loop.start) % (loop.end - loop.start));
  }

  /**
   * When playback passes each of these positions, for context times from `from`
   * up to `to`. `positions` must be sorted. Loops pass the same one repeatedly.
   */
  crossings(positions: number[], from: number, to: number): { at: number; index: number }[] {
    const found: { at: number; index: number }[] = [];
    this.segments.forEach((segment, i) => {
      if (!segment.playing) return;
      const { rate, loop } = segment;
      const end = Math.min(to, this.segments[i + 1]?.at ?? Infinity);
      let at = Math.max(from, segment.at);
      if (at >= end) return;
      let position = this.positionAt(at);
      while (at < end) {
        // One straight run: to the end of the loop, or to the end of the window.
        const reach = position + (end - at) * rate;
        const stop = loop ? Math.min(reach, loop.end) : reach;
        let index = indexAt(positions, position);
        if (positions[index] !== position) index++;
        for (; index < positions.length && positions[index]! < stop; index++) {
          found.push({ at: at + (positions[index]! - position) / rate, index });
        }
        if (!loop || reach < loop.end) break;
        at += (loop.end - position) / rate;
        position = loop.start;
      }
    });
    return found;
  }
}
