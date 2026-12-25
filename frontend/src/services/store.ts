import { create } from 'zustand';
import type { AudioEngine, LoopRange } from '../audio/engine';
import { MAX_RATE, MIN_RATE } from '../audio/engine';
import { StretchEngine } from '../audio/stretchEngine';
import { buildClicks } from '../lib/metronome';
import { tabNotes } from '../lib/tabNotes';
import {
  applyPreset,
  FULL_MIX,
  gainOf,
  isAbsent,
  type Channel,
  type Mix,
  type Preset,
} from '../lib/mixer';
import { makeLoop, nextPosition, previousPosition } from '../lib/time';
import type {
  AnalysisKind,
  BeatAnalysis,
  ChatGPTStatus,
  ChordAnalysis,
  Correction,
  Health,
  Job,
  OriginalTab,
  ChordLevel,
  Measure,
  ReviewState,
  Song,
  StemAnalysis,
  StemName,
  StrumAnalysis,
  TabAnalysis,
  TabReading,
  WrittenTab,
} from '../types/music';
import { api, type ReviewOptions, type SongChange } from './api';

/** The one place that chooses an audio implementation. */
export const engine: AudioEngine = new StretchEngine();

interface Preferences {
  volume: number;
  clickVolume: number;
  tabVolume: number;
  everyOtherClick: boolean;
  followBeats: boolean;
  steadyBeats: boolean;
  chordLevel: ChordLevel;
  panelOpen: boolean;
  videoSize: VideoSize;
  view: View;
  tabZoom: number;
  tabReading: TabReading;
  showStrums: boolean;
  lastSongId: string | null;
}

export type View = 'chords' | 'tabs' | 'both';

export type VideoSize = 'small' | 'large' | 'hidden';

export interface Importing {
  name: string;
  stage: string;
  progress: number | null;
  /** Only downloads can be stopped. */
  cancel?: () => void;
}

const PREFERENCES_KEY = 'guitar-ai';

function readPreferences(): Preferences {
  const defaults: Preferences = {
    volume: 0.8,
    clickVolume: 0.7,
    tabVolume: 0.7,
    everyOtherClick: false,
    followBeats: false,
    steadyBeats: true,
    chordLevel: 'standard',
    panelOpen: true,
    videoSize: 'small',
    view: 'chords',
    tabZoom: 1,
    tabReading: 'combined',
    showStrums: true,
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
  importing: Importing | null;
  notices: Notice[];

  song: Song | null;
  peaks: Int8Array | null;
  beats: BeatAnalysis | null;
  chords: ChordAnalysis | null;
  stems: StemAnalysis | null;
  /** Null while not separated, and when the recording has hardly any guitar. */
  guitarPeaks: Int8Array | null;
  tab: TabAnalysis | null;
  /** The real tab, if this recording belongs to a data set that has one. Never mixed with `tab`. */
  original: OriginalTab | null;
  showOriginal: boolean;
  /** Whether the tab shows the corrections, or what the models heard. */
  corrected: boolean;
  /** Earlier and undone lists of corrections, since this song was opened. */
  undoable: Correction[][];
  redoable: Correction[][];
  strums: StrumAnalysis | null;
  /** What a review of this tab would send, or has done. Null without a tab. */
  review: ReviewState | null;
  /** Null until somebody opens the review: before that, not even the Keychain is read. */
  chatgpt: ChatGPTStatus | null;
  jobs: Partial<Record<AnalysisKind, Job>>;
  mix: Mix;
  /** Stems use much memory, so they load when the mixer is first touched. */
  mixing: 'off' | 'loading' | 'on';

  audio: AudioEngine['state'];
  rate: number;
  loop: LoopRange | null;
  looping: boolean;
  metronome: boolean;
  /** Whether the written tab is played along with the recording. */
  hearTab: boolean;

  start(): () => void;
  notify(text: string, tone?: Notice['tone']): void;
  dismiss(id: number): void;
  importFiles(files: File[]): Promise<void>;
  /** Import a YouTube video. Tells whether it worked. */
  importLink(link: string): Promise<boolean>;
  openSong(id: string): Promise<void>;
  updateSong(id: string, change: SongChange): Promise<void>;
  deleteSong(id: string): Promise<void>;

  togglePlay(): void;
  seek(time: number): void;
  previousBar(): void;
  nextBar(): void;
  setRate(rate: number): void;
  setVolume(volume: number): void;
  toggleMetronome(): void;
  setClickVolume(volume: number): void;
  setEveryOtherClick(everyOther: boolean): void;
  /** Click on each beat as played, instead of on the even pulse. */
  setFollowBeats(follow: boolean): void;
  setLoop(loop: LoopRange | null): void;
  setLoopEdge(edge: 'start' | 'end'): void;
  toggleLoop(): void;

  analyze(kinds: AnalysisKind[], force?: boolean): Promise<void>;
  /** Show another model's result for this song, running it only if that never happened. */
  chooseModel(kind: AnalysisKind, modelId: string): Promise<void>;
  cancel(kind: AnalysisKind): Promise<void>;
  /** Run whatever a tab still needs, first separating with another model if one is named. */
  makeTab(separator?: string): Promise<void>;
  setView(view: View): void;
  setTabZoom(zoom: number): void;
  toggleHearTab(): void;
  setTabVolume(volume: number): void;
  setTabReading(reading: TabReading): Promise<void>;
  setCorrected(corrected: boolean): Promise<void>;
  /**
   * Change the corrections of the tab as it is by then: edits wait for each other. Null changes
   * nothing. `join`: one step with the previous edit, for undo.
   */
  correct(change: (tab: TabAnalysis) => Correction[] | null, join?: boolean): Promise<void>;
  undo(): Promise<void>;
  redo(): Promise<void>;
  setShowOriginal(show: boolean): void;
  setShowStrums(show: boolean): void;
  loadAccount(): Promise<void>;
  /** Opens the browser. Without an account, another one is added. */
  signIn(account: string | null): Promise<void>;
  cancelSignIn(): Promise<void>;
  signOut(): Promise<void>;
  startReview(options: ReviewOptions): Promise<void>;
  cancelReview(): Promise<void>;
  setChannel(name: StemName, change: Partial<Channel>): void;
  setPreset(preset: Preset): void;
  setChordLevel(level: ChordLevel): Promise<void>;
  setSteadyBeats(steady: boolean): Promise<void>;
  togglePanel(): void;
  setVideoSize(size: VideoSize): void;
}

const message = (error: unknown) => (error instanceof Error ? error.message : String(error));
let loading: AbortController | null = null;
let noticeId = 0;
let tabRequests = 0;
let lastEdit: Promise<void> = Promise.resolve();

export const useApp = create<AppState>()((set, get) => {
  /** Run something for the open song, ignoring the answer if another opened meanwhile. */
  const forSong = async <T>(load: (id: string) => Promise<T>, apply: (value: T) => void) => {
    const id = get().song?.id;
    if (!id) return;
    const value = await load(id);
    if (get().song?.id === id) apply(value);
  };

  const loadResult = (kind: AnalysisKind) =>
    kind === 'tab' || kind === 'notes'
      ? forSong(
          async (id) => {
            const request = ++tabRequests;
            const { steadyBeats: steady, tabReading: reading, corrected } = get();
            const [tab, review] = await Promise.all([
              api.tab(id, steady, reading, corrected),
              api.review(id, steady),
            ]);
            return { request, tab, review };
          },
          ({ request, tab, review }) => {
            // After quick changes, only the last one counts.
            if (request === tabRequests) set({ tab, review });
          },
        )
      : kind === 'strums'
      ? forSong(
          async (id) => {
            const steady = get().steadyBeats;
            return { steady, strums: await api.strums(id, steady) };
          },
          ({ steady, strums }) => {
            if (steady === get().steadyBeats) set({ strums });
          },
        )
      : kind === 'stems'
      ? forSong(
          async (id) => {
            const stems = await api.stems(id);
            const present = stems && !isAbsent(stems.levels.guitar);
            return { stems, guitarPeaks: present ? await api.guitarPeaks(id) : null };
          },
          (result) => set(result),
        )
      : kind === 'beats'
      ? forSong((id) => api.beats(id, get().steadyBeats), (beats) => {
          if (beats?.steady === !get().steadyBeats) return;
          // After a quick switch and back, an answer for the earlier model may arrive last.
          const job = get().jobs.beats;
          if (job?.status === 'done' && beats && beats.run.model_id !== job.model_id) return;
          set({ beats });
        })
      : forSong(
          (id) => api.chords(id, get().chordLevel),
          (chords) => {
            if (!chords || chords.level === get().chordLevel) set({ chords });
          },
        );

  const receive = (job: Job) => {
    if (job.status === 'done') {
      const { health } = get();
      if (health?.models.some((m) => m.id === job.model_id && !m.installed)) {
        const models = health.models.map((m) =>
          m.id === job.model_id ? { ...m, installed: true } : m,
        );
        set({ health: { ...health, models } });
      }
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
    if (job.status !== 'done') return;
    const results = [loadResult(job.kind)];
    // The play-along levels are built from both analyses, so new beats change the chords too.
    if (job.kind === 'beats' && get().chordLevel !== 'standard') results.push(loadResult('chords'));
    // A tab is written on the beats, and belongs to one separation.
    if (job.kind === 'beats' || job.kind === 'stems') results.push(loadResult('tab'));
    // Strums are read in bars, with the notes of the tab.
    if (job.kind !== 'chords' && job.kind !== 'strums') results.push(loadResult('strums'));
    void Promise.all(results).catch((e) => get().notify(message(e), 'error'));
  };

  /** Bring what you hear in line with the mixer, loading the instruments if needed. */
  const applyMix = async (mix: Mix) => {
    set({ mix });
    const { song, stems, mixing } = get();
    if (!song || !stems || mixing === 'loading') return; // a load in progress applies it
    if (mixing === 'on') {
      stems.stems.forEach((name) => engine.setSourceGain(name, gainOf(mix, name)));
      return;
    }
    const signal = loading?.signal;
    set({ mixing: 'loading' });
    try {
      const sources = stems.stems.map((id) => ({
        id,
        url: api.stemUrl(song.id, id, stems.run.id),
        gain: gainOf(mix, id),
      }));
      await engine.replace(sources, signal);
      if (signal?.aborted) return;
      set({ mixing: 'on' });
      await applyMix(get().mix); // it may have changed while loading
    } catch (error) {
      if (signal?.aborted) return;
      set({ mixing: 'off', mix: FULL_MIX });
      get().notify(`The instruments could not be loaded. ${message(error)}`, 'error');
    }
  };

  const receiveReview = (review: ReviewState) => {
    const { song, steadyBeats } = get();
    if (review.song_id !== song?.id || review.steady !== steadyBeats) return;
    const count = (state: ReviewState | null) =>
      state?.passages.filter((p) => p.status === 'done').length;
    const more = count(review) !== count(get().review);
    set({ review });
    if (more) void loadResult('tab').catch((e) => get().notify(message(e), 'error'));
  };

  /** Everything about the account answers with the new state, or with what went wrong. */
  const account = async (ask: () => Promise<ChatGPTStatus>) => {
    try {
      set({ chatgpt: await ask() });
    } catch (error) {
      get().notify(message(error), 'error');
    }
  };

  type History = Pick<AppState, 'undoable' | 'redoable'>;

  /** One edit after the other, each on the tab that the one before it left. */
  const edit = (change: (tab: TabAnalysis) => { list: Correction[]; history: History } | null) => {
    lastEdit = lastEdit.then(async () => {
      const { song, tab, steadyBeats, tabReading } = get();
      const next = tab && change(tab);
      if (!song || !next) return;
      const request = ++tabRequests;
      try {
        const saved = await api.correct(song.id, steadyBeats, tabReading, next.list);
        if (get().song?.id !== song.id) return;
        set({ ...next.history, corrected: true });
        // Something else asked for a tab meanwhile, maybe before this was saved.
        if (request === tabRequests) set({ tab: saved });
        else await loadResult('tab');
      } catch (error) {
        get().notify(`That correction was not saved. ${message(error)}`, 'error');
      }
    });
    return lastEdit;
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
    stems: null,
    guitarPeaks: null,
    tab: null,
    original: null,
    showOriginal: true,
    corrected: true,
    undoable: [],
    redoable: [],
    strums: null,
    review: null,
    chatgpt: null,
    jobs: {},
    mix: FULL_MIX,
    mixing: 'off',
    audio: engine.state,
    rate: 1,
    loop: null,
    looping: false,
    metronome: false,
    hearTab: false,

    start() {
      engine.setMasterGain(get().volume ** 2);
      engine.setClickGain(get().clickVolume ** 2);
      engine.setNoteGain(get().tabVolume ** 2);
      const stopNotes = useApp.subscribe((state, before) => {
        const { hearTab } = state;
        const tab = shownTab(state);
        if (tab === shownTab(before) && hearTab === before.hearTab) return;
        engine.setNotes(hearTab && tab ? tabNotes(tab) : []);
      });
      const stopClicks = useApp.subscribe((state, before) => {
        const { beats, metronome, everyOtherClick, followBeats } = state;
        if (
          beats === before.beats &&
          metronome === before.metronome &&
          everyOtherClick === before.everyOtherClick &&
          followBeats === before.followBeats
        )
          return;
        const source = followBeats ? beats?.beats : (beats?.pulse ?? beats?.beats);
        engine.setClicks(metronome && source ? buildClicks(source, everyOtherClick) : []);
      });
      const stopEngine = engine.subscribe((audio) => set({ audio }));
      const stopSaving = useApp.subscribe((state) => {
        const {
          volume,
          clickVolume,
          tabVolume,
          everyOtherClick,
          followBeats,
          steadyBeats,
          chordLevel,
          panelOpen,
          videoSize,
          view,
          tabZoom,
          tabReading,
          showStrums,
          lastSongId,
        } = state;
        const saved = JSON.stringify({
          volume,
          clickVolume,
          tabVolume,
          everyOtherClick,
          followBeats,
          steadyBeats,
          chordLevel,
          panelOpen,
          videoSize,
          view,
          tabZoom,
          tabReading,
          showStrums,
          lastSongId,
        });
        if (localStorage.getItem(PREFERENCES_KEY) !== saved) {
          localStorage.setItem(PREFERENCES_KEY, saved);
        }
      });
      const events = new EventSource('/api/events');
      events.onmessage = (event) => receive(JSON.parse(event.data) as Job);
      events.addEventListener('review', (event) => receiveReview(JSON.parse(event.data)));
      events.addEventListener('chatgpt', (event) => set({ chatgpt: JSON.parse(event.data) }));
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
        stopClicks();
        stopNotes();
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
        set({ importing: { name: file.name, stage: 'Preparing', progress: null } });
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

    async importLink(link) {
      if (get().importing) return false;
      const controller = new AbortController();
      const cancel = () => controller.abort();
      const show = (stage: string, progress: number | null) =>
        set({ importing: { name: 'YouTube video', stage, progress, cancel } });
      show('Contacting YouTube', null);
      try {
        const { song, already_in_library } = await api.importLink(link, show, controller.signal);
        if (already_in_library) get().notify(`“${song.title}” is already in your library`);
        else set({ songs: [song, ...get().songs] });
        set({ importing: null });
        await get().openSong(song.id);
        return true;
      } catch (error) {
        if (!controller.signal.aborted) get().notify(message(error), 'error');
        return false;
      } finally {
        set({ importing: null });
      }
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
        stems: null,
        guitarPeaks: null,
        tab: null,
        original: null,
        showOriginal: true,
        corrected: true,
        undoable: [],
        redoable: [],
        strums: null,
        review: null,
        jobs: {},
        mix: FULL_MIX,
        mixing: 'off',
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
          loadResult('stems'),
          loadResult('tab'),
          loadResult('strums'),
          forSong(api.original, (original) => {
            // Somebody who opens such a recording wants to see its tab.
            if (original) set({ original, view: get().view === 'chords' ? 'tabs' : get().view });
          }),
          refreshJobs(),
          api.open(id),
        ]);
      } catch (error) {
        if (!signal.aborted) get().notify(message(error), 'error');
      }
    },

    async updateSong(id, change) {
      try {
        const saved = await api.update(id, change);
        // Only what changed: the answer to an earlier change may arrive after a later one.
        const fields = Object.keys(change) as (keyof SongChange)[];
        const changed = Object.fromEntries(fields.map((field) => [field, saved[field]]));
        const merge = (s: Song): Song => (s.id === id ? { ...s, ...changed } : s);
        const { song, songs } = get();
        set({ songs: songs.map(merge), song: song && merge(song) });
        if (get().song?.id === id && ('tuning' in change || 'capo' in change)) {
          await Promise.all([loadResult('tab'), loadResult('strums')]);
        }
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
          set({ song: null, lastSongId: null, peaks: null, beats: null, chords: null });
          set({ stems: null, guitarPeaks: null, tab: null, original: null });
          set({ strums: null, review: null });
          set({ jobs: {}, mix: FULL_MIX, mixing: 'off' });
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
      get().seek(previousPosition(engine.position(), barsOf(get()), get().rate));
    },
    nextBar() {
      get().seek(nextPosition(engine.position(), barsOf(get()), engine.state.duration));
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
    toggleMetronome() {
      if (get().beats) set({ metronome: !get().metronome });
      else get().notify('The metronome needs beats. Analyze this recording first.');
    },
    setClickVolume(clickVolume) {
      engine.setClickGain(clickVolume ** 2);
      set({ clickVolume });
    },
    setEveryOtherClick: (everyOtherClick) => set({ everyOtherClick }),
    setFollowBeats: (followBeats) => set({ followBeats }),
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
      const { loop, looping, audio } = get();
      if (loop) {
        engine.setLoop(looping ? null : loop);
        set({ looping: !looping });
        return;
      }
      const now = engine.position();
      const bar = barsOf(get()).findLast((m) => m.start <= now);
      get().setLoop(bar ? { start: bar.start, end: bar.end } : makeLoop(now, now + 4, audio.duration));
    },

    async analyze(kinds, force = false) {
      try {
        await forSong(
          (id) => api.analyze(id, kinds, { force }),
          (jobs) => jobs.forEach(receive),
        );
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },
    async chooseModel(kind, modelId) {
      try {
        await forSong(
          (id) => api.analyze(id, [kind], { models: { [kind]: modelId } }),
          (jobs) => jobs.forEach(receive),
        );
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },
    async makeTab(separator) {
      const { beats, health, strums } = get();
      // The second opinion only runs if somebody accepted its licence and has the file.
      const second = health?.models.some((m) => m.kind === 'notes' && m.installed);
      const kinds: AnalysisKind[] = ['tab'];
      if (!beats) kinds.push('beats');
      if (second) kinds.push('notes');
      if (separator) kinds.push('stems');
      if (strums) kinds.push('strums'); // they belong to the separation, like the tab
      try {
        await forSong(
          (id) => api.analyze(id, kinds, separator ? { models: { stems: separator } } : {}),
          (jobs) => jobs.forEach(receive),
        );
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },
    setView: (view) => set({ view }),
    setTabZoom: (tabZoom) => set({ tabZoom }),
    toggleHearTab() {
      if (shownTab(get())) set({ hearTab: !get().hearTab });
      else get().notify('There is no tab to hear yet. Make one first.');
    },
    setTabVolume(tabVolume) {
      engine.setNoteGain(tabVolume ** 2);
      set({ tabVolume });
    },
    async setTabReading(tabReading) {
      set({ tabReading });
      try {
        await loadResult('tab');
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },
    async setCorrected(corrected) {
      set({ corrected });
      try {
        await loadResult('tab');
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },
    correct: (change, join = false) =>
      edit((tab) => {
        // Without the corrections in view, an edit would not know what it changes.
        const list = tab.corrections.length && !tab.corrected ? null : change(tab);
        const { undoable } = get();
        const past = join && undoable.length ? undoable : [...undoable, tab.corrections];
        return list && { list, history: { undoable: past, redoable: [] } };
      }),
    undo: () =>
      edit((tab) => {
        const { undoable, redoable } = get();
        const list = undoable.at(-1);
        if (!list) return null;
        const history = { undoable: undoable.slice(0, -1), redoable: [...redoable, tab.corrections] };
        return { list, history };
      }),
    redo: () =>
      edit((tab) => {
        const { undoable, redoable } = get();
        const list = redoable.at(-1);
        if (!list) return null;
        const history = { undoable: [...undoable, tab.corrections], redoable: redoable.slice(0, -1) };
        return { list, history };
      }),
    setShowOriginal: (showOriginal) => set({ showOriginal }),
    setShowStrums: (showStrums) => set({ showStrums }),
    loadAccount: () => account(api.chatgpt),
    signIn: (id) => account(() => api.signIn(id)),
    cancelSignIn: () => account(api.cancelSignIn),
    signOut: () => account(api.signOut),
    async startReview(options) {
      const { steadyBeats } = get();
      try {
        await forSong((id) => api.startReview(id, steadyBeats, options), (review) => {
          // Whoever asks for a review wants to see it. "Combined" shows the draft again.
          set({ review, tabReading: 'reviewed' });
        });
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },
    async cancelReview() {
      try {
        await forSong(api.cancelReview, () => undefined);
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
    setChannel(name, change) {
      const { mix } = get();
      void applyMix({ ...mix, [name]: { ...mix[name], ...change } });
    },
    setPreset: (preset) => void applyMix(applyPreset(get().mix, preset)),
    async setChordLevel(chordLevel) {
      set({ chordLevel });
      try {
        await loadResult('chords');
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },
    async setSteadyBeats(steadyBeats) {
      set({ steadyBeats });
      try {
        await Promise.all([loadResult('beats'), loadResult('tab'), loadResult('strums')]);
      } catch (error) {
        get().notify(message(error), 'error');
      }
    },
    togglePanel: () => set({ panelOpen: !get().panelOpen }),
    setVideoSize: (videoSize) => set({ videoSize }),
  };
});

/** The tab in view: the original if there is one, unless somebody asked for the generated one. */
export const shownTab = (state: AppState): WrittenTab | null =>
  state.showOriginal && state.original ? state.original.tab : state.tab;

const NO_BARS: Measure[] = [];
/** The detected bars, or those of the original tab if the song was not analyzed. */
const barsOf = ({ beats, original }: AppState): Measure[] =>
  beats?.measures ?? original?.tab.bars ?? NO_BARS;

export const isBusy = (job?: Job) => job?.status === 'queued' || job?.status === 'running';
