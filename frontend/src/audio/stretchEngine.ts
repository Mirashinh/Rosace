import SignalsmithStretch, { type StretchNode } from 'signalsmith-stretch';
import { ClickTrack } from './clickTrack';
import { PlaybackClock, type Segment } from './clock';
import type { AudioEngine, AudioSource, Click, EngineState, LoopRange } from './engine';
import { MAX_RATE, MIN_RATE } from './engine';

/** Smooths gain changes so they never click. */
const GAIN_RAMP = 0.015;
/** Safety margin for a message to reach the audio thread. */
const MESSAGE_MARGIN = 0.02;

export function sendSegment(node: StretchNode, segment: Segment): Promise<unknown> {
  return node.schedule({
    output: segment.at,
    active: segment.playing,
    input: segment.position,
    rate: segment.rate,
    // Equal values mean "no loop" to the library.
    loopStart: segment.loop?.start ?? 0,
    loopEnd: segment.loop?.end ?? 0,
  });
}

/**
 * Web Audio engine built on Signalsmith Stretch (WASM in an AudioWorklet).
 *
 * All sources run through a *single* stretch node with two channels each, then
 * split into one gain per source. Stems therefore share one clock and cannot
 * drift apart, whatever the speed, loop or seek.
 */
export class StretchEngine implements AudioEngine {
  private context: AudioContext | null = null;
  private node: StretchNode | null = null;
  private master: GainNode | null = null;
  private gains = new Map<string, GainNode>();
  private clock = new PlaybackClock();
  private lead = 0.1;
  private masterGain = 1;
  private clickTrack: ClickTrack | null = null;
  private clicks: Click[] = [];
  private clickGain = 1;
  private listeners = new Set<(state: EngineState) => void>();
  private endTimer: number | undefined;
  private suspendTimer: number | undefined;
  private current: EngineState = { status: 'empty', playing: false, duration: 0, error: null };

  get state(): EngineState {
    return this.current;
  }

  subscribe(listener: (state: EngineState) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  async load(sources: AudioSource[], signal?: AbortSignal): Promise<void> {
    this.teardownGraph();
    const { rate } = this.clock.latest;
    this.clock = new PlaybackClock();
    this.clock.schedule(0, { rate });
    if (sources.length === 0) {
      this.update({ status: 'empty', playing: false, duration: 0, error: null });
      return;
    }
    this.update({ status: 'loading', playing: false, duration: 0, error: null });

    try {
      const context = (this.context ??= new AudioContext({ latencyHint: 'interactive' }));
      if (!this.clickTrack) {
        this.clickTrack = new ClickTrack(context);
        this.clickTrack.setGain(this.clickGain);
        this.clickTrack.setClicks(this.clicks);
      }
      const buffers = await Promise.all(
        sources.map(async ({ url }) => {
          const response = await fetch(url, { signal });
          if (!response.ok) throw new Error(`Audio could not be read (${response.status})`);
          return context.decodeAudioData(await response.arrayBuffer());
        }),
      );
      signal?.throwIfAborted();

      const node = await SignalsmithStretch(context, {
        // Unused, but required: with no inputs the idle processor throws and dies.
        numberOfInputs: 1,
        numberOfOutputs: 1,
        outputChannelCount: [sources.length * 2],
      });
      if (signal?.aborted) {
        node.disconnect();
        signal.throwIfAborted();
      }

      // The worklet pads short channels with nothing, so equalise lengths here.
      const length = Math.max(...buffers.map((b) => b.length));
      const channels = buffers.flatMap((buffer) =>
        [0, 1].map((c) => {
          const data = new Float32Array(length);
          data.set(buffer.getChannelData(Math.min(c, buffer.numberOfChannels - 1)));
          return data;
        }),
      );
      await node.addBuffers(channels, channels.map((c) => c.buffer));
      this.lead = (await node.latency()) + MESSAGE_MARGIN;
      this.connect(context, node, sources);
      signal?.throwIfAborted();
      this.update({ status: 'ready', duration: length / context.sampleRate });
    } catch (error) {
      if (signal?.aborted) return;
      this.teardownGraph();
      const message = error instanceof Error ? error.message : 'Audio could not be loaded';
      this.update({ status: 'error', error: message });
    }
  }

  private connect(context: AudioContext, node: StretchNode, sources: AudioSource[]) {
    const master = context.createGain();
    master.gain.value = this.masterGain;
    master.connect(context.destination);
    const splitter = context.createChannelSplitter(sources.length * 2);
    node.connect(splitter);
    sources.forEach((source, i) => {
      const merger = context.createChannelMerger(2);
      splitter.connect(merger, i * 2, 0);
      splitter.connect(merger, i * 2 + 1, 1);
      const gain = context.createGain();
      gain.gain.value = source.gain;
      merger.connect(gain).connect(master);
      this.gains.set(source.id, gain);
    });
    this.node = node;
    this.master = master;
  }

  async play(): Promise<void> {
    const { context, node } = this;
    if (!context || !node || this.current.status !== 'ready') return;
    window.clearTimeout(this.suspendTimer);
    if (context.state !== 'running') await context.resume();
    const atEnd = this.clock.latest.position >= this.current.duration - 0.05;
    this.apply({ playing: true, ...(atEnd && { position: this.clock.latest.loop?.start ?? 0 }) });
    this.update({ playing: true });
    window.clearInterval(this.endTimer);
    this.endTimer = window.setInterval(() => {
      this.clickTrack?.plan(this.clock);
      this.stopAtEnd();
    }, 50);
  }

  pause(): void {
    if (!this.current.playing) return;
    this.apply({ playing: false });
    this.halt();
  }

  private stopAtEnd() {
    // A change that is scheduled but not audible yet may lead away from the end.
    if (this.heardAt() < this.clock.latest.at) return;
    if (this.position() < this.current.duration) return;
    this.apply({ playing: false, position: this.current.duration });
    this.halt();
  }

  private halt() {
    window.clearInterval(this.endTimer);
    // An idle worklet still costs CPU, so sleep once the tail has faded out.
    window.clearTimeout(this.suspendTimer);
    this.suspendTimer = window.setTimeout(() => void this.context?.suspend(), 1000);
    this.update({ playing: false });
  }

  seek(seconds: number): void {
    const position = Math.min(Math.max(seconds, 0), this.current.duration);
    this.apply({ position });
  }

  setRate(rate: number): void {
    this.apply({ rate: Math.min(Math.max(rate, MIN_RATE), MAX_RATE) });
  }

  setLoop(loop: LoopRange | null): void {
    const past = loop && this.clock.positionAt(this.now() + this.lead) >= loop.end;
    this.apply({ loop, ...(past && { position: loop.start }) });
  }

  setSourceGain(id: string, gain: number): void {
    this.gains.get(id)?.gain.setTargetAtTime(gain, this.now(), GAIN_RAMP);
  }

  setMasterGain(gain: number): void {
    this.masterGain = gain;
    this.master?.gain.setTargetAtTime(gain, this.now(), GAIN_RAMP);
  }

  setClicks(clicks: Click[]): void {
    this.clicks = clicks;
    this.clickTrack?.setClicks(clicks);
    if (this.current.playing) this.clickTrack?.plan(this.clock);
  }

  setClickGain(gain: number): void {
    this.clickGain = gain;
    this.clickTrack?.setGain(gain);
  }

  position(): number {
    if (!this.context) return this.clock.latest.position;
    // While paused, show a seek at once instead of waiting for the lead time.
    if (!this.clock.latest.playing) return this.clock.latest.position;
    return Math.min(this.clock.positionAt(this.heardAt()), this.current.duration || Infinity);
  }

  /** Context time of the sound leaving the speakers now. */
  private heardAt(): number {
    return this.now() - (this.context?.outputLatency || 0);
  }

  /** Schedule a change just far enough ahead for the stretcher to prepare it. */
  private apply(change: Partial<Omit<Segment, 'at'>>) {
    const segment = this.clock.schedule(this.now() + this.lead, change);
    if (this.node) void sendSegment(this.node, segment);
    this.clickTrack?.withdraw(segment.at);
    if (segment.playing) this.clickTrack?.plan(this.clock);
  }

  private now(): number {
    return this.context?.currentTime ?? 0;
  }

  private update(change: Partial<EngineState>) {
    this.current = { ...this.current, ...change };
    this.listeners.forEach((listener) => listener(this.current));
  }

  private teardownGraph() {
    window.clearInterval(this.endTimer);
    window.clearTimeout(this.suspendTimer);
    this.clickTrack?.withdraw(0);
    void this.node?.dropBuffers(); // frees the decoded audio held by the worklet
    this.node?.disconnect();
    this.master?.disconnect();
    this.node = this.master = null;
    this.gains.clear();
  }

  dispose(): void {
    this.teardownGraph();
    void this.context?.close();
    this.context = null;
    this.clickTrack = null;
    this.listeners.clear();
  }
}
