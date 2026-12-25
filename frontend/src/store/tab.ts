import { api } from '@/api/client';
import type {
  AnalysisKind,
  Correction,
  OriginalTab,
  TabAnalysis,
  TabReading,
} from '@/api/types';
import { spelled } from '@/music/chords';
import { shownTab, type Get, type Set } from '.';
import { engine } from './engine';
import { attempt, forSong, message } from './notices';

export interface TabSlice {
  tab: TabAnalysis | null;
  /** The real tab, if this recording belongs to a data set that has one. Never mixed with `tab`. */
  original: OriginalTab | null;
  showOriginal: boolean;
  /** Whether the tab shows the corrections, or what the models heard. */
  corrected: boolean;
  /** Earlier and undone lists of corrections, since this song was opened. */
  undoable: Correction[][];
  redoable: Correction[][];
  /** Whether the written tab is played along with the recording. */
  hearTab: boolean;
  loadTab(): Promise<void>;
  loadOriginal(): Promise<void>;
  /** Run whatever a tab still needs, with the best models on this Mac. */
  makeTab(): Promise<void>;
  /**
   * Change the corrections of the tab as it is by then: edits wait for each other. Null changes
   * nothing. `join`: one step with the previous edit, for undo.
   */
  correct(change: (tab: TabAnalysis) => Correction[] | null, join?: boolean): Promise<void>;
  undo(): Promise<void>;
  redo(): Promise<void>;
  setCorrected(corrected: boolean): Promise<void>;
  setShowOriginal(show: boolean): void;
  setTabReading(reading: TabReading): Promise<void>;
  setTabZoom(zoom: number): void;
  toggleHearTab(): void;
  setTabVolume(volume: number): void;
}

/** The separator that gives the best tabs. Its licence is unclear, so it is never downloaded unasked. */
export const CLEANEST = 'bs-roformer-sw';

export const NO_TAB = {
  tab: null,
  original: null,
  showOriginal: true,
  corrected: true,
  undoable: [],
  redoable: [],
};

let requests = 0;
let lastEdit: Promise<void> = Promise.resolve();

type History = Pick<TabSlice, 'undoable' | 'redoable'>;

export const createTab = (set: Set, get: Get): TabSlice => {
  /** One edit after the other, each on the tab that the one before it left. */
  const edit = (change: (tab: TabAnalysis) => { list: Correction[]; history: History } | null) => {
    lastEdit = lastEdit.then(async () => {
      const { song, tab, steadyBeats, tabReading } = get();
      const next = tab && change(tab);
      if (!song || !next) return;
      const request = ++requests;
      try {
        const saved = await api.correct(song.id, steadyBeats, tabReading, next.list);
        if (get().song?.id !== song.id) return;
        set({ ...next.history, corrected: true });
        // Something else asked for a tab meanwhile, maybe before this was saved.
        if (request === requests) set({ tab: saved });
        else await get().loadTab();
      } catch (error) {
        get().notify(`That correction was not saved. ${message(error)}`, 'error');
      }
    });
    return lastEdit;
  };

  return {
    ...NO_TAB,
    hearTab: false,

    loadTab: () =>
      forSong(
        get,
        async (id) => {
          const request = ++requests;
          const { steadyBeats: steady, tabReading: reading, corrected } = get();
          const [tab, review] = await Promise.all([
            api.tab(id, steady, reading, corrected),
            api.review(id, steady),
          ]);
          return { request, tab, review };
        },
        ({ request, tab, review }) => {
          // After quick changes, only the last one counts.
          if (request === requests) set({ tab, review });
        },
      ),
    loadOriginal: () => forSong(get, api.original, (original) =>
        set({ original: original && { ...original, chords: spelled(original.chords) } }),
      ),

    async makeTab() {
      const { beats, stems, health, strums } = get();
      const installed = (id: string) => health?.models.some((m) => m.id === id && m.installed);
      const separator =
        installed(CLEANEST) && stems?.run.model_id !== CLEANEST ? CLEANEST : undefined;
      const kinds: AnalysisKind[] = ['tab'];
      if (!beats) kinds.push('beats');
      // The second opinion only runs if somebody accepted its licence and has the file.
      if (health?.models.some((m) => m.kind === 'notes' && m.installed)) kinds.push('notes');
      if (separator) kinds.push('stems');
      if (strums) kinds.push('strums'); // they belong to the separation, like the tab
      await attempt(get, () =>
        forSong(
          get,
          (id) => api.analyze(id, kinds, separator ? { models: { stems: separator } } : {}),
          (jobs) => jobs.forEach(get().receiveJob),
        ),
      );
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

    async setCorrected(corrected) {
      set({ corrected });
      await attempt(get, get().loadTab);
    },
    setShowOriginal: (showOriginal) => set({ showOriginal }),
    async setTabReading(tabReading) {
      set({ tabReading });
      await attempt(get, get().loadTab);
    },
    setTabZoom: (tabZoom) => set({ tabZoom }),
    toggleHearTab() {
      if (shownTab(get())) set({ hearTab: !get().hearTab });
      else get().notify('There is no tab to hear yet. Create one first.');
    },
    setTabVolume(tabVolume) {
      engine.setNoteGain(tabVolume ** 2);
      set({ tabVolume });
    },
  };
};
