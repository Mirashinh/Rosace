import type { PlaybackClock } from './clock';
import type { Click } from './engine';

/** Browsers slow timers of hidden pages to one per second, so plan further than that. */
const LOOKAHEAD = 1.5;

/**
 * Plays metronome clicks at exact audio times.
 *
 * Clicks are handed to the audio thread ahead of time instead of being fired by
 * a timer, so a busy page cannot make them late. Whenever playback changes, the
 * clicks planned after that change are withdrawn and planned again.
 */
export class ClickTrack {
  private clicks: Click[] = [];
  private times: number[] = [];
  private planned: { at: number; source: AudioBufferSourceNode }[] = [];
  private until = 0;
  private output: GainNode;
  private sounds: { accent: AudioBuffer; normal: AudioBuffer };

  constructor(private context: BaseAudioContext) {
    this.output = context.createGain();
    this.output.connect(context.destination);
    this.sounds = { accent: blip(context, 1760, 1), normal: blip(context, 1175, 0.6) };
  }

  setGain(gain: number): void {
    this.output.gain.setTargetAtTime(gain, this.context.currentTime, 0.015);
  }

  setClicks(clicks: Click[]): void {
    this.clicks = clicks;
    this.times = clicks.map((click) => click.time);
    this.withdraw(this.context.currentTime);
  }

  /** Forget everything planned from this moment on. */
  withdraw(from: number): void {
    this.planned = this.planned.filter(({ at, source }) => {
      if (at < from) return true;
      source.stop();
      source.disconnect();
      return false;
    });
    this.until = Math.min(this.until, from);
  }

  /** Call regularly while playing. */
  plan(clock: PlaybackClock): void {
    const now = this.context.currentTime;
    const from = Math.max(this.until, now);
    const to = now + LOOKAHEAD;
    this.planned = this.planned.filter(({ at }) => at >= now);
    for (const { at, index } of clock.crossings(this.times, from, to)) {
      const source = this.context.createBufferSource();
      source.buffer = this.clicks[index]!.accent ? this.sounds.accent : this.sounds.normal;
      source.connect(this.output);
      source.start(at);
      this.planned.push({ at, source });
    }
    this.until = to;
  }
}

/** A short decaying tone that starts at full strength, so its timing is clear. */
function blip(context: BaseAudioContext, frequency: number, level: number): AudioBuffer {
  const length = Math.round(context.sampleRate * 0.05);
  const buffer = context.createBuffer(1, length, context.sampleRate);
  const data = buffer.getChannelData(0);
  for (let i = 0; i < length; i++) {
    const t = i / context.sampleRate;
    data[i] = level * Math.sin(2 * Math.PI * frequency * t) * Math.exp(-t * 90) * (1 - i / length);
  }
  return buffer;
}
