import { create } from 'zustand';
import { mediaUrl } from '@/api/session';
import type { Job, Measure, WrittenTab } from '@/api/types';
import { createAnalysis, type AnalysisSlice } from './analysis';
import { createLibrary, type LibrarySlice } from './library';
import { createNotices, type NoticeSlice } from './notices';
import { createPhone, type PhoneSlice } from './phone';
import { createPlayer, type PlayerSlice } from './player';
import { readPreferences, savePreferences, type Preferences, type View } from './preferences';
import { createReview, type ReviewSlice } from './review';
import { createSound, type SoundSlice } from './sound';
import { createTab, type TabSlice } from './tab';

export { engine } from './engine';
export type { View } from './preferences';

/** Each part of the app keeps its own state and actions in its own file. */
export type AppState = Preferences &
  NoticeSlice &
  LibrarySlice &
  PlayerSlice &
  AnalysisSlice &
  SoundSlice &
  TabSlice &
  ReviewSlice &
  PhoneSlice & {
    /** The panel with sound, guitar and advanced settings. Closed until somebody wants it. */
    panelOpen: boolean;
    setView(view: View): void;
    togglePanel(): void;
  };

export type Set = (change: Partial<AppState>) => void;
export type Get = () => AppState;

export const useApp = create<AppState>()((set, get) => ({
  ...readPreferences(),
  panelOpen: false,
  setView: (view) => set({ view }),
  togglePanel: () => set({ panelOpen: !get().panelOpen }),
  ...createNotices(set, get),
  ...createLibrary(set, get),
  ...createPlayer(set, get),
  ...createAnalysis(set, get),
  ...createSound(set, get),
  ...createTab(set, get),
  ...createReview(set, get),
  ...createPhone(set, get),
}));

/** Connect the store to the sound, the server and the saved preferences. Returns how to stop. */
export function startApp(): () => void {
  const app = useApp.getState();
  const stops = [
    app.connectPlayer(useApp.subscribe),
    useApp.subscribe(savePreferences),
    listenToServer(),
  ];
  void app.loadLibrary();
  return () => stops.forEach((stop) => stop());
}

function listenToServer(): () => void {
  const { receiveJob, receiveReview, refreshJobs } = useApp.getState();
  const events = new EventSource(mediaUrl('/api/events'));
  events.onmessage = (event) => receiveJob(JSON.parse(event.data) as Job);
  events.addEventListener('review', (event) => receiveReview(JSON.parse(event.data)));
  events.addEventListener('chatgpt', (event) =>
    useApp.setState({ chatgpt: JSON.parse(event.data) }),
  );
  // Also fires after a reconnection, when updates may have been missed.
  events.onopen = () => void refreshJobs().catch(() => undefined);
  return () => events.close();
}

export const isBusy = (job?: Job) => job?.status === 'queued' || job?.status === 'running';

/** The tab in view: the original if there is one, unless somebody asked for the generated one. */
export const shownTab = (state: AppState): WrittenTab | null =>
  state.showOriginal && state.original ? state.original.tab : state.tab;

const NO_BARS: Measure[] = [];
/** The detected bars, or those of the original tab if the song was not analyzed. */
export const barsOf = ({ beats, original }: AppState): Measure[] =>
  beats?.measures ?? original?.tab.bars ?? NO_BARS;
