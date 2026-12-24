import { create } from 'zustand';
import type { AudioEngine, LoopRange } from '../audio/engine';
import { MAX_RATE, MIN_RATE } from '../audio/engine';
import { StretchEngine } from '../audio/stretchEngine';
import { makeLoop, nextPosition, previousPosition } from '../lib/time';
import type {
  AnalysisKind,
  BeatAnalysis,
  ChordAnalysis,
  Health,
  Job,
  Smoothing,
  Song,
} from '../types/music';
import { api } from './api';

/** The one place that chooses an audio implementation. */
export const engine: AudioEngine = new StretchEngine();

interface Preferences {
  volume: number;
  smoothing: Smoothing;
  panelOpen: boolean;
  lastSongId: string | null;
}

const PREFERENCES_KEY = 'guitar-ai';

function readPreferences(): Preferences {
  const defaults: Preferences = {
    volume: 0.8,
    smoothing: 'standard',
    panelOpen: true,
    lastSongId: null,
  };
  try {
    return { ...defaults, ...JSON.parse(localStorage.getItem(PREFERENCES_KEY) ?? '{}') };
  } catch {
    return defaults;
  }
}

export interface Notice {
  id: number;
  text: string;
  tone: 'info' | 'error';
}

interface AppState extends Preferences {
  ready: boolean;
  songs: Song[];
  health: Health | null;
  importing: string | null;
  notices: Notice[];

  song: Song | null;
  peaks: Int8Array | null;
  beats: BeatAnalysis | null;
  chords: ChordAnalysis | null;
  jobs: Partial<Record<AnalysisKind, Job>>;

  audio: AudioEngine['state'];
  rate: number;
  loop: LoopRange | null;
  looping: boolean;

  start(): () => void;
  notify(text: string, tone?: Notice['tone']): void;
  dismiss(id: number): void;
  importFiles(files: File[]): Promise<void>;
  openSong(id: string): Promise<void>;
  updateSong(id: string, change: { title?: string; artist?: string | null }): Promise<void>;
  deleteSong(id: string): Promise<void>;

  togglePlay(): void;
  seek(time: number): void;
  previousBar(): void;
  nextBar(): void;
  setRate(rate: number): void;
  setVolume(volume: number): void;
  setLoop(loop: LoopRange | null): void;
  setLoopEdge(edge: 'start' | 'end'): void;
  toggleLoop(): void;

  analyze(kinds: AnalysisKind[], force?: boolean): Promise<void>;
  cancel(kind: AnalysisKind): Promise<void>;
  setSmoothing(level: Smoothing): Promise<void>;
  togglePanel(): void;
}

const message = (error: unknown) => (error instanceof Error ? error.message : String(error));
let loading: AbortController | null = null;
let noticeId = 0;

export const useApp = create<AppState>()((set, get) => {
  /** Run something for the open song, ignoring the answer if another opened meanwhile. */
  const forSong = async <T>(load: (id: string) => Promise<T>, apply: (value: T) => void) => {
    const id = get().song?.id;
    if (!id) return;
    const value = await load(id);
    if (get().song?.id === id) apply(value);
  };

  const loadResult = (kind: AnalysisKind) =>
    kind === 'beats'
      ? forSong(api.beats, (beats) => set({ beats }))
      : forSong(
          (id) => api.chords(id, get().smoothing),
          (chords) => {
            if (!chords || chords.smoothing === get().smoothing) set({ chords });
          },
        );

  const receive = (job: Job) => {
    if (job.status === 'done') {
      set({
        songs: get().songs.map((song) =>
          song.id === job.song_id && !song.analyzed.includes(job.kind)
            ? { ...song, analyzed: [...song.analyzed, job.kind].sort() }
            : song,
        ),
      });
    }
    if (job.song_id !== get().song?.id) return;
    set({ jobs: { ...get().jobs, [job.kind]: job } });
    if (job.status === 'done') void loadResult(job.kind).catch((e) => get().notify(message(e), 'error'));
  };

  const refreshJobs = () => forSong(api.jobs, (jobs) => jobs.forEach(receive));

  return {
    ...readPreferences(),
    ready: false,
    songs: [],
    health: null,
    importing: null,
    notices: [],
    song: null,
    peaks: null,
    beats: null,
    chords: null,
    jobs: {},
    audio: engine.state,
    rate: 1,
    loop: null,
    looping: false,

    start() {
      engine.setMasterGain(get().volume ** 2);
      const stopEngine = engine.subscribe((audio) => set({ audio }));
      const stopSaving = useApp.subscribe((state) => {
        const { volume, smoothing, panelOpen, lastSongId } = state;
        const saved = JSON.stringify({ volume, smoothing, panelOpen, lastSongId });
        if (localStorage.getItem(PREFERENCES_KEY) !== saved) {
          localStorage.setItem(PREFERENCES_KEY, saved);
        }
      });
      const events = new EventSource('/api/events');
      events.onmessage = (event) => receive(JSON.parse(event.data) as Job);
      // Also fires after a reconnection, when updates may have been missed.
      events.onopen = () => void refreshJobs().catch(() => undefined);

      void (async () => {
        try {
          const [songs, health] = await Promise.all([api.songs(), api.health()]);
          set({ songs, health });
          const last = songs.find((song) => song.id === get().lastSongId);
          if (last) await get().openSong(last.id);
        } catch (error) {
          get().notify(message(error), 'error');
        } finally {
          set({ ready: true });
        }
      })();
      return () => {
        events.close();
        stopEngine();
        stopSaving();
      };
    },

    notify(text, tone = 'info') {
      const id = ++noticeId;
      set({ notices: [...get().notices.filter((n) => n.text !== text), { id, text, tone }] });
      window.setTimeout(() => get().dismiss(id), tone === 'error' ? 9000 : 4000);
    },
    dismiss: (id) => set({ notices: get().notices.filter((n) => n.id !== id) }),

    async importFiles(files) {
      if (get().importing || files.length === 0) return;
      let opened: string | null = null;
      for (const file of files) {
        set({ importing: file.name });
        try {
          const { song, already_in_library } = await api.import(file);
          opened ??= song.id;
          if (already_in_library) get().notify(`“${song.title}” is already in your library`);
          else set({ songs: [song, ...get().songs] });
        } catch (error) {
          get().notify(`${file.name}: ${message(error)}`, 'error');
        }
      }
      set({ importing: null });
      if (opened) await get().openSong(opened);
    },

    async openSong(id) {
      const song = get().songs.find((s) => s.id === id);
      if (!song || get().song?.id === id) return;
      loading?.abort();
      const { signal } = (loading = new AbortController());
      engine.setLoop(null);
      set({
        song,
        lastSongId: id,
        peaks: null,
        beats: null,
        chords: null,
        jobs: {},
        loop: null,
        looping: false,
      });
      const audio = engine.load([{ id: 'original', url: api.audioUrl(id), gain: 1 }], signal);
      try {
        await Promise.all([
          audio,
          forSong(api.peaks, (peaks) => set({ peaks })),
          loadResult('beats'),
          loadResult('chords'),
          refreshJobs(),
          api.open(id),
        ]);
      } catch (error) {
        if (!signal.aborted) get().notify(message(error), 'error');
      }
    },

    async updateSong(id, change) {
      try {
        const song = await api.update(id, change);
        set({
          songs: get().songs.map((s) => (s.id === id ? song : s)),
          ...(get().song?.id === id && { song }),
        });
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },

    async deleteSong(id) {
      try {
        await api.remove(id);
        if (get().song?.id === id) {
          loading?.abort();
          await engine.load([]);
          set({ song: null, lastSongId: null, peaks: null, beats: null, chords: null, jobs: {} });
        }
        set({ songs: get().songs.filter((s) => s.id !== id) });
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },

    togglePlay() {
      if (engine.state.playing) engine.pause();
      else void engine.play();
    },
    seek(time) {
      const { loop, looping } = get();
      // Jumping past the loop means leaving it; before it is a run-up into it.
      if (looping && loop && time >= loop.end) {
        set({ looping: false });
        engine.setLoop(null);
      }
      engine.seek(time);
    },
    previousBar() {
      get().seek(previousPosition(engine.position(), get().beats?.measures ?? [], get().rate));
    },
    nextBar() {
      const measures = get().beats?.measures ?? [];
      get().seek(nextPosition(engine.position(), measures, engine.state.duration));
    },
    setRate(value) {
      const rate = Math.round(Math.min(Math.max(value, MIN_RATE), MAX_RATE) * 100) / 100;
      engine.setRate(rate);
      set({ rate });
    },
    setVolume(volume) {
      engine.setMasterGain(volume ** 2); // closer to how loudness is perceived
      set({ volume });
    },
    setLoop(loop) {
      set({ loop, looping: loop !== null });
      engine.setLoop(loop);
    },
    setLoopEdge(edge) {
      const now = engine.position();
      const { loop, audio } = get();
      const end = edge === 'end' ? now : loop && loop.end > now ? loop.end : audio.duration;
      const start = edge === 'start' ? now : loop && loop.start < now ? loop.start : 0;
      const next = makeLoop(start, end, audio.duration);
      if (next) get().setLoop(next);
    },
    toggleLoop() {
      const { loop, looping, beats, audio } = get();
      if (loop) {
        engine.setLoop(looping ? null : loop);
        set({ looping: !looping });
        return;
      }
      const now = engine.position();
      const bar = beats?.measures.findLast((m) => m.start <= now);
      get().setLoop(bar ? { start: bar.start, end: bar.end } : makeLoop(now, now + 4, audio.duration));
    },

    async analyze(kinds, force = false) {
      try {
        await forSong(
          (id) => api.analyze(id, kinds, force),
          (jobs) => jobs.forEach(receive),
        );
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },
    async cancel(kind) {
      const job = get().jobs[kind];
      if (!job) return;
      try {
        receive(await api.cancel(job.id));
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },
    async setSmoothing(smoothing) {
      set({ smoothing });
      try {
        await loadResult('chords');
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },
    togglePanel: () => set({ panelOpen: !get().panelOpen }),
  };
});

export const isBusy = (job?: Job) => job?.status === 'queued' || job?.status === 'running';
