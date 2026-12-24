declare module 'signalsmith-stretch' {
  interface StretchSchedule {
    /**
     * Context time of the change. Version 1.3.2 also accepts an undocumented
     * `outputTime`; never pass it, because it applies future changes at once.
     */
    output: number;
    active?: boolean;
    input?: number;
    rate?: number;
    loopStart?: number;
    loopEnd?: number;
  }

  export interface StretchNode extends AudioWorkletNode {
    schedule(change: StretchSchedule): Promise<unknown>;
    addBuffers(channels: Float32Array[], transfer?: Transferable[]): Promise<number>;
    dropBuffers(): Promise<unknown>;
    latency(): Promise<number>;
  }

  export default function SignalsmithStretch(
    context: BaseAudioContext,
    options?: AudioWorkletNodeOptions,
  ): Promise<StretchNode>;
}
