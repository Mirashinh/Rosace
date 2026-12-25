/** Mirrors backend/src/guitar_ai/schemas.py. All times are in seconds. */
export type AnalysisKind = 'beats' | 'chords' | 'stems' | 'tab' | 'notes';
export type StemName = 'guitar' | 'vocals' | 'bass' | 'drums' | 'piano' | 'other';
export type ChordLevel = 'standard' | 'simple' | 'beginner';

export interface Song {
  id: string;
  title: string;
  artist: string | null;
  original_filename: string;
  format: string;
  sample_rate: number;
  channels: number;
  duration: number;
  created_at: number;
  last_opened_at: number | null;
  has_video: boolean;
  /** The web address it was imported from, or null for a file. */
  source_url: string | null;
  analyzed: AnalysisKind[];
}

export interface ModelRun {
  id: string;
  model_id: string;
  model_name: string;
  model_version: string;
  device: string;
  audio_seconds: number;
  load_seconds: number;
  process_seconds: number;
  peak_memory_mb: number;
  created_at: number;
}

export interface BeatEvent {
  time: number;
  position: number | null;
  confidence: number | null;
}

export interface Measure {
  number: number;
  start: number;
  end: number;
  beats: number;
}

/** One tempo, or one that changes gradually from start to end. */
export interface TempoSection {
  start: number;
  end: number;
  start_bpm: number;
  end_bpm: number;
}

export interface BeatAnalysis {
  beats: BeatEvent[];
  measures: Measure[];
  tempo: { bpm: number | null; points: { time: number; bpm: number }[]; varies: boolean };
  beats_per_measure: number | null;
  meter_agreement: number | null;
  steady: boolean;
  /** Steady beats evened out section by section, for the metronome. */
  pulse: BeatEvent[];
  sections: TempoSection[];
  run: ModelRun;
}

export interface ChordEvent {
  start: number;
  end: number;
  label: string;
  root: string | null;
  quality: string | null;
  confidence: number | null;
}

export interface ChordAnalysis {
  chords: ChordEvent[];
  level: ChordLevel;
  raw_count: number;
  run: ModelRun;
}

export interface StemAnalysis {
  /** In mixer order. Together they add up to the recording. */
  stems: StemName[];
  /** Average loudness against the whole recording, in dB. */
  levels: Record<StemName, number>;
  run: ModelRun;
}

export interface TabNote {
  /** 1 is the high E. */
  string: number;
  fret: number;
  /** Still sounding, not struck again. */
  tied: boolean;
  /** Heard by both models; null when only one listened. */
  sure: boolean | null;
}

/** One column of the tab. No notes means a rest. */
export interface TabBeat {
  start: number;
  value: number;
  dots: number;
  triplet: boolean;
  notes: TabNote[];
}

/** "combined": the best tab of everything known. "guitab": Guitab's own notes and strings. */
export type TabReading = 'combined' | 'guitab';

export interface TabAnalysis {
  reading: TabReading;
  bars: { number: number; start: number; end: number; beats: number; content: TabBeat[] }[];
  notes: number;
  sure: number;
  left_out: number;
  /** MIDI pitch of the open strings, high E first. */
  tuning: number[];
  run: ModelRun;
  second: ModelRun | null;
  has_second: boolean;
  separator: string;
}

export interface Job {
  id: string;
  song_id: string;
  kind: AnalysisKind;
  model_id: string;
  status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled';
  stage: string | null;
  progress: number | null;
  error: string | null;
  from_cache: boolean;
}

export interface ModelInfo {
  id: string;
  kind: AnalysisKind;
  name: string;
  description: string;
  version: string;
  weights_license: string;
  size_bytes: number;
  installed: boolean;
  /** Where to accept a licence and download the file by hand. */
  manual_page: string | null;
}

export interface Health {
  status: 'ok' | 'degraded';
  version: string;
  ffmpeg: boolean;
  models: ModelInfo[];
}
