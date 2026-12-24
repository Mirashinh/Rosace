/** Mirrors backend/src/guitar_ai/schemas.py. All times are in seconds. */
export type AnalysisKind = 'beats' | 'chords';
export type Smoothing = 'off' | 'light' | 'standard';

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

export interface BeatAnalysis {
  beats: BeatEvent[];
  measures: Measure[];
  tempo: { bpm: number | null; points: { time: number; bpm: number }[]; varies: boolean };
  beats_per_measure: number | null;
  meter_agreement: number | null;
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
  smoothing: Smoothing;
  raw_count: number;
  run: ModelRun;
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
}

export interface Health {
  status: 'ok' | 'degraded';
  version: string;
  ffmpeg: boolean;
  models: ModelInfo[];
}
