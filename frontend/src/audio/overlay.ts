import type { PlaybackClock } from './clock';
import type { Click, Note } from './engine';

/** Browsers slow timers of hidden pages to one per second, so plan further than that. */
const LOOKAHEAD = 1.5;
/** Fades a sound that is cut short, so it does not click. */
const RELEASE = 0.04;

interface Sound {
  buffer: AudioBuffer;
  /** How long it sounds, in seconds of the recording. Omitted: the whole buffer. */
  length?: number;
}

interface Planned {
  at: number;
  end: number;
  source: AudioBufferSourceNode;
  level: GainNode;
}

/**
 * Plays short sounds at exact positions in the recording: metronome clicks, or a tab.
 *
 * Sounds are handed to the audio thread ahead of time instead of being fired by
 * a timer, so a busy page cannot make them late. Whenever playback changes, the
 * ones planned after that change are withdrawn and planned again.
 */
class Overlay<T extends { time: number }> {
  private items: T[] = [];
  private times: number[] = [];
  private planned: Planned[] = [];
  private until = 0;
  private output: GainNode;

  constructor(
    private context: BaseAudioContext,
    private soundOf: (item: T) => Sound,
  ) {
    this.output = context.createGain();
    this.output.connect(context.destination);
  }

  setGain(gain: number): void {
    this.output.gain.setTargetAtTime(gain, this.context.currentTime, 0.015);
  }

  setItems(items: T[]): void {
    this.items = items;
    this.times = items.map((item) => item.time);
    this.withdraw(this.context.currentTime);
  }

  /** Sound one item right now, apart from everything planned. */
  playNow(item: T): void {
    const { buffer, length } = this.soundOf(item);
    const source = this.context.createBufferSource();
    const level = this.context.createGain();
    source.buffer = buffer;
    source.connect(level).connect(this.output);
    source.start();
    const end = this.context.currentTime + (length ?? buffer.duration);
    level.gain.setTargetAtTime(0, end, RELEASE);
    source.stop(end + RELEASE * 5);
  }

  /** Forget everything planned from this moment on, and end what is still sounding then. */
  withdraw(from: number): void {
    this.planned = this.planned.filter((sound) => {
      if (sound.at < from) {
        if (sound.end > from) end(sound, Math.max(from, this.context.currentTime));
        return true;
      }
      sound.source.stop();
      sound.level.disconnect();
      return false;
    });
    this.until = Math.min(this.until, from);
  }

  /** Call regularly while playing. */
  plan(clock: PlaybackClock): void {
    const now = this.context.currentTime;
    const from = Math.max(this.until, now);
    const to = now + LOOKAHEAD;
    this.planned = this.planned.filter((sound) => sound.end >= now);
    const { rate } = clock.latest;
    for (const { at, index } of clock.crossings(this.times, from, to)) {
      const { buffer, length } = this.soundOf(this.items[index]!);
      const source = this.context.createBufferSource();
      const level = this.context.createGain();
      source.buffer = buffer;
      source.connect(level).connect(this.output);
      source.start(at);
      const sound = { at, end: at + buffer.duration, source, level };
      if (length !== undefined && length / rate < buffer.duration) end(sound, at + length / rate);
      this.planned.push(sound);
    }
    this.until = to;
  }
}

function end(sound: Planned, at: number): void {
  sound.level.gain.cancelScheduledValues(at);
  sound.level.gain.setTargetAtTime(0, at, RELEASE / 4);
  sound.source.stop(at + RELEASE);
  sound.end = at + RELEASE;
}

export class ClickTrack extends Overlay<Click> {
  constructor(context: BaseAudioContext) {
    const accent = blip(context, 1760, 1);
    const normal = blip(context, 1175, 0.6);
    super(context, (click) => ({ buffer: click.accent ? accent : normal }));
  }
}

export class NoteTrack extends Overlay<Note> {
  constructor(context: BaseAudioContext) {
    const strings = new Map<number, AudioBuffer>();
    super(context, ({ pitch, duration }) => {
      const buffer = strings.get(pitch) ?? pluck(context, pitch);
      strings.set(pitch, buffer);
      return { buffer, length: duration };
    });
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

/** A plucked string (Karplus-Strong): noise in a loop as long as one period, softened each time. */
export function pluck(context: BaseAudioContext, midi: number): AudioBuffer {
  const rate = context.sampleRate;
  const period = rate / (440 * 2 ** ((midi - 69) / 12));
  const whole = Math.floor(period - 0.5);
  const part = period - 0.5 - whole; // the rest of the period, or high notes would be out of tune
  const buffer = context.createBuffer(1, Math.round(rate * 3), rate);
  const data = buffer.getChannelData(0);
  let seed = midi + 1;
  let previous = 0;
  for (let i = 0; i <= whole; i++) {
    seed = (seed * 16807) % 2147483647; // the same string always sounds the same
    const noise = (seed / 2147483647) * 2 - 1;
    data[i] = (noise + previous) / 4;
    previous = noise;
  }
  const at = (i: number) => (i < 0 ? 0 : data[i]!);
  for (let i = whole + 1; i < data.length; i++) {
    const near = (1 - part) * at(i - whole) + part * at(i - whole - 1);
    const next = (1 - part) * at(i - whole - 1) + part * at(i - whole - 2);
    data[i] = 0.498 * (near + next);
  }
  return buffer;
}
