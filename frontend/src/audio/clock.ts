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
}
