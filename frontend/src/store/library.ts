import { api, type SongChange } from '@/api/client';
import type { Health, Song } from '@/api/types';
import type { Get, Set } from '.';
import { NOTHING_ANALYZED } from './analysis';
import { engine } from './engine';
import { restartLoading } from './loading';
import { attempt, forSong, message } from './notices';
import { UNTOUCHED_MIX } from './sound';
import { NO_TAB } from './tab';

export interface Importing {
  name: string;
  stage: string;
  progress: number | null;
  /** Only downloads can be stopped. */
  cancel?: () => void;
}

export interface LibrarySlice {
  /** Whether the library was read. */
  ready: boolean;
  songs: Song[];
  health: Health | null;
  importing: Importing | null;
  song: Song | null;
  peaks: Int8Array | null;
  loadLibrary(): Promise<void>;
  importFiles(files: File[]): Promise<void>;
  /** Import a YouTube video. Tells whether it worked. */
  importLink(link: string): Promise<boolean>;
  acceptYouTubeTerms(): void;
  openSong(id: string): Promise<void>;
  updateSong(id: string, change: SongChange): Promise<void>;
  deleteSong(id: string): Promise<void>;
}

/** What is known about a song before anything of it is loaded. */
const BLANK = {
  peaks: null,
  loop: null,
  looping: false,
  ...NOTHING_ANALYZED,
  ...UNTOUCHED_MIX,
  ...NO_TAB,
  review: null,
};

export const createLibrary = (set: Set, get: Get): LibrarySlice => ({
  ready: false,
  songs: [],
  health: null,
  importing: null,
  song: null,
  peaks: null,

  async loadLibrary() {
    await attempt(get, async () => {
      const [songs, health] = await Promise.all([api.songs(), api.health()]);
      set({ songs, health });
      const last = songs.find((song) => song.id === get().lastSongId);
      if (last) await get().openSong(last.id);
    });
    set({ ready: true });
  },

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

  acceptYouTubeTerms: () => set({ knowsYouTubeTerms: true }),

  async openSong(id) {
    const song = get().songs.find((s) => s.id === id);
    if (!song || get().song?.id === id) return;
    const signal = restartLoading();
    engine.setLoop(null);
    set({ ...BLANK, song, lastSongId: id });
    const audio = engine.load([{ id: 'original', url: api.audioUrl(id), gain: 1 }], signal);
    try {
      await Promise.all([
        audio,
        forSong(get, api.peaks, (peaks) => set({ peaks })),
        get().loadAnalysis(),
        get().loadOriginal(),
        api.open(id),
      ]);
    } catch (error) {
      if (!signal.aborted) get().notify(message(error), 'error');
    }
    // The chords are what the app is for, so nobody has to ask for them.
    if (!signal.aborted && !(get().chords && get().beats)) {
      await get().analyze(['beats', 'chords']);
    }
  },

  async updateSong(id, change) {
    await attempt(get, async () => {
      const saved = await api.update(id, change);
      // Only what changed: the answer to an earlier change may arrive after a later one.
      const fields = Object.keys(change) as (keyof SongChange)[];
      const changed = Object.fromEntries(fields.map((field) => [field, saved[field]]));
      const merge = (s: Song): Song => (s.id === id ? { ...s, ...changed } : s);
      const { song, songs } = get();
      set({ songs: songs.map(merge), song: song && merge(song) });
      if (get().song?.id === id && ('tuning' in change || 'capo' in change)) {
        await Promise.all([get().loadResult('tab'), get().loadResult('strums')]);
      }
    });
  },

  async deleteSong(id) {
    await attempt(get, async () => {
      await api.remove(id);
      if (get().song?.id === id) {
        restartLoading();
        await engine.load([]);
        set({ ...BLANK, song: null, lastSongId: null });
      }
      set({ songs: get().songs.filter((s) => s.id !== id) });
    });
  },
});
