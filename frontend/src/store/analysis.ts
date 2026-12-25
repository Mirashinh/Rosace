import { api } from '@/api/client';
import type {
  AnalysisKind,
  BeatAnalysis,
  ChordAnalysis,
  ChordLevel,
  Job,
  StemAnalysis,
  StrumAnalysis,
} from '@/api/types';
import { spelled } from '@/music/chords';
import { isAbsent } from '@/music/mixer';
import type { Get, Set } from '.';
import { attempt, forSong } from './notices';

export interface AnalysisSlice {
  beats: BeatAnalysis | null;
  chords: ChordAnalysis | null;
  stems: StemAnalysis | null;
  /** Null while not separated, and when the recording has hardly any guitar. */
  guitarPeaks: Int8Array | null;
  strums: StrumAnalysis | null;
  jobs: Partial<Record<AnalysisKind, Job>>;
  /** Everything that is already known about the open song. */
  loadAnalysis(): Promise<void>;
  loadResult(kind: AnalysisKind): Promise<void>;
  refreshJobs(): Promise<void>;
  receiveJob(job: Job): void;
  analyze(kinds: AnalysisKind[], force?: boolean): Promise<void>;
  /** Show another model's result for this song, running it only if that never happened. */
  chooseModel(kind: AnalysisKind, modelId: string): Promise<void>;
  cancel(kind: AnalysisKind): Promise<void>;
  setChordLevel(level: ChordLevel): Promise<void>;
  setSteadyBeats(steady: boolean): Promise<void>;
  setShowStrums(show: boolean): void;
}

export const NOTHING_ANALYZED = {
  beats: null,
  chords: null,
  stems: null,
  guitarPeaks: null,
  strums: null,
  jobs: {},
};

export const createAnalysis = (set: Set, get: Get): AnalysisSlice => {
  const loadBeats = () =>
    forSong(get, (id) => api.beats(id, get().steadyBeats), (beats) => {
      if (beats?.steady === !get().steadyBeats) return;
      // After a quick switch and back, an answer for the earlier model may arrive last.
      const job = get().jobs.beats;
      if (job?.status === 'done' && beats && beats.run.model_id !== job.model_id) return;
      set({ beats });
    });
  const loadChords = () =>
    forSong(get, (id) => api.chords(id, get().chordLevel), (chords) => {
      if (!chords) set({ chords });
      else if (chords.level === get().chordLevel)
        set({ chords: { ...chords, chords: spelled(chords.chords) } });
    });
  const loadStems = () =>
    forSong(
      get,
      async (id) => {
        const stems = await api.stems(id);
        const present = stems && !isAbsent(stems.levels.guitar);
        return { stems, guitarPeaks: present ? await api.guitarPeaks(id) : null };
      },
      (found) => {
        set(found);
        get().applyWish();
      },
    );
  const loadStrums = () =>
    forSong(
      get,
      async (id) => {
        const steady = get().steadyBeats;
        return { steady, strums: await api.strums(id, steady) };
      },
      ({ steady, strums }) => {
        if (steady === get().steadyBeats) set({ strums });
      },
    );
  const LOADERS: Record<AnalysisKind, () => Promise<void>> = {
    beats: loadBeats,
    chords: loadChords,
    stems: loadStems,
    strums: loadStrums,
    tab: () => get().loadTab(),
    notes: () => get().loadTab(),
  };

  /** What has to be read again when a kind of analysis finishes. */
  const AFFECTED: Record<AnalysisKind, AnalysisKind[]> = {
    beats: ['beats', 'chords', 'tab', 'strums'], // chords change on beats; tabs are written on them
    chords: ['chords'],
    stems: ['stems', 'tab', 'strums'], // a tab belongs to one separation
    tab: ['tab', 'strums'],
    notes: ['tab', 'strums'],
    strums: ['strums'],
  };

  return {
    ...NOTHING_ANALYZED,

    async loadAnalysis() {
      const kinds: AnalysisKind[] = ['beats', 'chords', 'stems', 'tab', 'strums'];
      // Jobs first: whatever finishes after that announces itself.
      await forSong(get, api.jobs, (jobs) => {
        const known = Object.values(get().jobs);
        const news = jobs.filter((job) => !known.some((k) => k.id === job.id && k.status === 'done'));
        set({ jobs: { ...get().jobs, ...Object.fromEntries(news.map((job) => [job.kind, job])) } });
      });
      await Promise.all(kinds.map((kind) => LOADERS[kind]()));
    },
    loadResult: (kind) => LOADERS[kind](),
    refreshJobs: () => forSong(get, api.jobs, (jobs) => jobs.forEach(get().receiveJob)),

    receiveJob(job) {
      if (job.status === 'done') noteFinished(set, get, job);
      if (job.song_id !== get().song?.id) return;
      const known = get().jobs[job.kind];
      if (known?.id === job.id && known.status === 'done') return; // told twice
      set({ jobs: { ...get().jobs, [job.kind]: job } });
      if (job.status !== 'done') return;
      void attempt(get, () => Promise.all(AFFECTED[job.kind].map((kind) => LOADERS[kind]())));
    },

    analyze: (kinds, force = false) =>
      attempt(get, () =>
        forSong(get, (id) => api.analyze(id, kinds, { force }), (jobs) =>
          jobs.forEach(get().receiveJob),
        ),
      ),
    chooseModel: (kind, modelId) =>
      attempt(get, () =>
        forSong(
          get,
          (id) => api.analyze(id, [kind], { models: { [kind]: modelId } }),
          (jobs) => jobs.forEach(get().receiveJob),
        ),
      ),
    async cancel(kind) {
      const job = get().jobs[kind];
      if (job) await attempt(get, async () => get().receiveJob(await api.cancel(job.id)));
    },

    async setChordLevel(chordLevel) {
      set({ chordLevel });
      await attempt(get, loadChords);
    },
    async setSteadyBeats(steadyBeats) {
      set({ steadyBeats });
      await attempt(get, () => Promise.all([loadBeats(), get().loadTab(), loadStrums()]));
    },
    setShowStrums: (showStrums) => set({ showStrums }),
  };
};

/** A finished job means that its model is installed, and that the song has one more result. */
function noteFinished(set: Set, get: Get, job: Job): void {
  const { health, songs } = get();
  if (health?.models.some((m) => m.id === job.model_id && !m.installed)) {
    const models = health.models.map((m) => (m.id === job.model_id ? { ...m, installed: true } : m));
    set({ health: { ...health, models } });
  }
  set({
    songs: songs.map((song) =>
      song.id === job.song_id && !song.analyzed.includes(job.kind)
        ? { ...song, analyzed: [...song.analyzed, job.kind].sort() }
        : song,
    ),
  });
}
