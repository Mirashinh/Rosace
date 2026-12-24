import type { StemName } from '../types/music';

export interface Channel {
  volume: number;
  muted: boolean;
  solo: boolean;
}

export type Mix = Record<StemName, Channel>;
export type Preset = 'all' | 'guitar' | 'backing';

/** Full volume is the level in the recording, so an untouched mix is the recording. */
const OPEN: Channel = { volume: 1, muted: false, solo: false };

export const FULL_MIX: Mix = {
  guitar: OPEN,
  vocals: OPEN,
  bass: OPEN,
  drums: OPEN,
  piano: OPEN,
  other: OPEN,
};

/** Mute always wins. Otherwise, if anything is on solo, only solos are heard. */
export function gainOf(mix: Mix, name: StemName): number {
  const { volume, muted, solo } = mix[name];
  const anySolo = Object.values(mix).some((channel) => channel.solo);
  return muted || (anySolo && !solo) ? 0 : volume ** 2; // closer to how loudness is perceived
}

/** An instrument this far below the recording is absent, or only leaks from the others. */
const ABSENT_DB = -25;
export const isAbsent = (level: number) => level < ABSENT_DB;

/** Presets switch instruments on and off, and keep the volumes. */
export function applyPreset(mix: Mix, preset: Preset): Mix {
  const names = Object.keys(mix) as StemName[];
  return Object.fromEntries(
    names.map((name) => [
      name,
      {
        ...mix[name],
        muted: preset === 'backing' && name === 'guitar',
        solo: preset === 'guitar' && name === 'guitar',
      },
    ]),
  ) as Mix;
}

/** The preset the switches amount to, or null for a mix of your own. */
export function presetOf(mix: Mix): Preset | null {
  const same = (preset: Preset) => {
    const wanted = applyPreset(mix, preset);
    return (Object.keys(mix) as StemName[]).every(
      (name) => mix[name].muted === wanted[name].muted && mix[name].solo === wanted[name].solo,
    );
  };
  return (['all', 'guitar', 'backing'] as const).find(same) ?? null;
}
