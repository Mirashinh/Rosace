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

/** A metronome click at a position in the recording. */
export interface Click {
  time: number;
  accent: boolean;
}

/** A note of the tab, at a position in the recording. */
export interface Note {
  time: number;
  duration: number;
  /** MIDI pitch. */
  pitch: number;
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
  /**
   * Swap the sources without interrupting: position, speed, loop and playback
   * continue. The current sources keep sounding until the new ones are ready.
   */
  replace(sources: AudioSource[], signal?: AbortSignal): Promise<void>;
  play(): Promise<void>;
  pause(): void;
  seek(seconds: number): void;
  setRate(rate: number): void;
  setLoop(loop: LoopRange | null): void;
  setSourceGain(id: string, gain: number): void;
  setMasterGain(gain: number): void;
  /** Clicks that sound with the recording, in time order. Empty means no metronome. */
  setClicks(clicks: Click[]): void;
  /** Independent of the master gain, so the click can play alone. */
  setClickGain(gain: number): void;
  /** Notes that sound with the recording, in time order. Empty means none. */
  setNotes(notes: Note[]): void;
  setNoteGain(gain: number): void;
  /** Sound one note right now, to hear what was just written. */
  pluck(pitch: number): void;
  /** Position in the recording that is audible right now, in seconds. */
  position(): number;
  subscribe(listener: (state: EngineState) => void): () => void;
  dispose(): void;
}

export const MIN_RATE = 0.25;
export const MAX_RATE = 1.5;
