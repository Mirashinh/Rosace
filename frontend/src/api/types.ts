/** Mirrors backend/src/rosace/schemas.py. All times are in seconds. */
export type AnalysisKind = 'beats' | 'chords' | 'stems' | 'tab' | 'notes' | 'strums';
export type StemName = 'guitar' | 'vocals' | 'bass' | 'drums' | 'piano' | 'other';
/** How the guitar is tuned. "auto": standard, or Drop D if its low notes say so. */
export type TuningName =
  | 'standard'
  | 'drop_d'
  | 'half_down'
  | 'whole_down'
  | 'dadgad'
  | 'open_g'
  | 'open_d';
export type TuningChoice = 'auto' | TuningName;
export type ChordLevel = 'simple' | 'beginner';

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
  tuning: TuningChoice;
  /** Fret of the capo, 0 without one. */
  capo: number;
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
  /** Set by `spelled`: whether black keys are written with flats in this song. */
  flats?: boolean;
}

export interface ChordAnalysis {
  chords: ChordEvent[];
  level: ChordLevel;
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
  /** Counted from the capo. */
  fret: number;
  /** Still sounding, not struck again. */
  tied: boolean;
  /** Heard by both models; null when only one listened. */
  sure: boolean | null;
  /** What an AI review did to it. "moved": the same pitch elsewhere on the neck. */
  review?: 'moved' | 'changed' | 'added' | null;
  /** When it was heard, which is not exactly where it is written. */
  time: number;
  /** Its number in the list of corrections, if somebody corrected it. */
  correction?: number | null;
}

/**
 * What somebody says about one note: at this moment there is not `pitch` but `to_pitch`.
 * Without `pitch` the note is new; without `to_pitch` there is none.
 */
export interface Correction {
  time: number;
  pitch: number | null;
  /** Null: where it was. */
  to_time: number | null;
  to_pitch: number | null;
  to_string: number | null;
}

/** One column of the tab. No notes means a rest. */
export interface TabBeat {
  /** The strings were struck one by one. Down: from the low E to the high E. */
  strum?: 'down' | 'up' | null;
  start: number;
  value: number;
  dots: number;
  triplet: boolean;
  notes: TabNote[];
}

/**
 * "combined": the best tab of everything known. "guitab": Guitab's own notes and strings.
 * "reviewed": the combined tab with the changes of an AI review, if there is one.
 */
export type TabReading = 'combined' | 'guitab' | 'reviewed';

export interface WrittenTab {
  bars: {
    number: number;
    start: number;
    end: number;
    beats: number;
    /** When every beat starts, and the end of the bar. */
    edges: number[];
    content: TabBeat[];
  }[];
  notes: number;
  left_out: number;
  /** MIDI pitch of the open strings without capo, high E first. */
  tuning: number[];
  tuning_name: TuningName;
  capo: number;
}

/** What was really played, from a data set that has this very recording. No model made it. */
export interface OriginalTab {
  source: string;
  clip: string;
  likeness: number;
  tab: WrittenTab;
  chords: ChordEvent[];
}

/** What the models heard. */
export interface TabAnalysis extends WrittenTab {
  reading: TabReading;
  sure: number;
  run: ModelRun;
  second: ModelRun | null;
  has_second: boolean;
  separator: string;
  /** Whether a review changed anything in this very draft. */
  has_review?: boolean;
  /** Whether the corrections are in it. They are listed either way. */
  corrected: boolean;
  corrections: Correction[];
}

export interface ChatGPTStatus {
  /** False when the app was started offline. */
  available: boolean;
  signed_in: boolean;
  /** Signed in, and allowed to use the ChatGPT plan. */
  plan_allowed: boolean;
  email: string | null;
  /** Accounts used on this Mac before. */
  accounts: { id: string; email: string | null }[];
  signing_in: boolean;
  message: string | null;
}

export interface ReviewModel {
  id: string;
  name: string;
}

export interface ReviewPassage {
  number: number;
  start: number;
  end: number;
  first_bar: number;
  last_bar: number;
  notes: number;
  status: 'waiting' | 'done' | 'failed';
  error: string | null;
  moved: number;
  changed: number;
  added: number;
  removed: { bar: number; time: number; string: number; fret: number }[];
  refused: number;
}

/** The review of one draft. Another tuning, or other beats, make another draft. */
export interface ReviewState {
  song_id: string;
  steady: boolean;
  status: 'none' | 'running' | 'paused' | 'done';
  stage: string | null;
  error: string | null;
  model_name: string | null;
  passages: ReviewPassage[];
  /** At most. */
  requests_per_passage: number;
  /** Video frames sent with every request, 0 without a video. */
  frames_per_passage: number;
}

export interface Stroke {
  time: number;
  /** Null when the model scores both directions about the same. */
  direction: 'down' | 'up' | null;
  /** The model's own score for its best guess. Not calibrated. */
  score: number;
}

/** Only the strummed passages. The model also reports strokes where a guitar is picked. */
export interface StrumAnalysis {
  strokes: Stroke[];
  passages: { start: number; end: number; first_bar: number; last_bar: number }[];
  strummed_bars: number;
  /** Bars in which the guitar plays. */
  bars: number;
  /** Whether the guitar was isolated well enough to rely on the directions. */
  clean: boolean;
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
  /** Where to accept a licence and download the file by hand. */
  manual_page: string | null;
}

export interface Health {
  status: 'ok' | 'degraded';
  version: string;
  ffmpeg: boolean;
  models: ModelInfo[];
}

export interface Phone {
  id: string;
  name: string;
  paired_at: number;
  last_seen_at: number | null;
}

/** Whether iPhones may connect, and the code that lets a new one in. */
export interface PhoneStatus {
  on: boolean;
  /** Of this Mac in the home network, while it is on. */
  address: string | null;
  port: number;
  /** Null once it was used, expired or was guessed at too often. */
  code: string | null;
  code_seconds: number | null;
  /** Address and code together, for the QR code. */
  link: string | null;
  phones: Phone[];
  message: string | null;
}
