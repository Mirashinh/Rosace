import { api } from '@/api/client';
import type { StemName } from '@/api/types';
import {
  applyPreset,
  FULL_MIX,
  gainOf,
  type Channel,
  type Mix,
  type Preset,
} from '@/music/mixer';
import type { Get, Set } from '.';
import { engine } from './engine';
import { loadingSignal } from './loading';
import { message } from './notices';

export interface SoundSlice {
  mix: Mix;
  /** Stems use much memory, so they load when the mixer is first touched. */
  mixing: 'off' | 'loading' | 'on';
  /** What somebody wants to hear as soon as the instruments are separated. */
  wish: Preset | null;
  /** Hear everyone, the guitar alone, or everyone else. Separates the song first if needed. */
  hear(preset: Preset): Promise<void>;
  setChannel(name: StemName, change: Partial<Channel>): void;
  applyWish(): void;
}

export const UNTOUCHED_MIX = { mix: FULL_MIX, mixing: 'off' as const, wish: null };

export const createSound = (set: Set, get: Get): SoundSlice => {
  /** Bring what you hear in line with the mixer, loading the instruments if needed. */
  const applyMix = async (mix: Mix) => {
    set({ mix });
    const { song, stems, mixing } = get();
    if (!song || !stems || mixing === 'loading') return; // a load in progress applies it
    if (mixing === 'on') {
      stems.stems.forEach((name) => engine.setSourceGain(name, gainOf(mix, name)));
      return;
    }
    const signal = loadingSignal();
    set({ mixing: 'loading' });
    try {
      const sources = stems.stems.map((id) => ({
        id,
        url: api.stemUrl(song.id, id, stems.run.id),
        gain: gainOf(mix, id),
      }));
      await engine.replace(sources, signal);
      if (signal.aborted) return;
      set({ mixing: 'on' });
      await applyMix(get().mix); // it may have changed while loading
    } catch (error) {
      if (signal.aborted) return;
      set({ mixing: 'off', mix: FULL_MIX });
      get().notify(`The instruments could not be loaded. ${message(error)}`, 'error');
    }
  };

  return {
    ...UNTOUCHED_MIX,
    async hear(preset) {
      if (get().stems) {
        void applyMix(applyPreset(get().mix, preset));
        return;
      }
      set({ wish: preset === 'all' ? null : preset });
      if (preset !== 'all') await get().analyze(['stems']);
    },
    applyWish() {
      const { wish, stems, mix } = get();
      if (!wish || !stems) return;
      set({ wish: null });
      void applyMix(applyPreset(mix, wish));
    },
    setChannel(name, change) {
      const { mix } = get();
      void applyMix({ ...mix, [name]: { ...mix[name], ...change } });
    },
  };
};
