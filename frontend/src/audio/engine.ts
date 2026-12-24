/**
 * The only audio API the rest of the app may use.
 *
 * The UI never touches the time-stretching library directly, so the
 * implementation can be replaced (native audio under Tauri, for example)
 * without changing a single component.
 */
export interface AudioSource {
  id: string;
  url: string;
  gain: number;
}

export interface LoopRange {
  start: number;
  end: number;
}

export type EngineStatus = 'empty' | 'loading' | 'ready' | 'error';

export interface EngineState {
  status: EngineStatus;
  playing: boolean;
  duration: number;
  error: string | null;
}

export interface AudioEngine {
  readonly state: EngineState;
  /** Load one or more sources that always play in lockstep on one clock. */
  load(sources: AudioSource[], signal?: AbortSignal): Promise<void>;
  play(): Promise<void>;
  pause(): void;
  seek(seconds: number): void;
  setRate(rate: number): void;
  setLoop(loop: LoopRange | null): void;
  setSourceGain(id: string, gain: number): void;
  setMasterGain(gain: number): void;
  /** Position in the recording that is audible right now, in seconds. */
  position(): number;
  subscribe(listener: (state: EngineState) => void): () => void;
  dispose(): void;
}

export const MIN_RATE = 0.25;
export const MAX_RATE = 1.5;
