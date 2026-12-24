import { describe, expect, it } from 'vitest';
import type { StemName } from '../types/music';
import { applyPreset, FULL_MIX, gainOf, presetOf, type Mix } from './mixer';

const names = Object.keys(FULL_MIX) as StemName[];
const heard = (mix: Mix) => names.filter((name) => gainOf(mix, name) > 0);

describe('mixer', () => {
  it('plays every instrument at the level of the recording by default', () => {
    expect(names.map((name) => gainOf(FULL_MIX, name))).toEqual(names.map(() => 1));
  });

  it('lets several solos sound together, and mute win over solo', () => {
    const channel = FULL_MIX.guitar;
    const mix = {
      ...FULL_MIX,
      guitar: { ...channel, solo: true },
      bass: { ...channel, solo: true },
    };
    expect(heard(mix)).toEqual(['guitar', 'bass']);
    expect(heard({ ...mix, bass: { ...mix.bass, muted: true } })).toEqual(['guitar']);
  });

  it('has presets for the guitar alone and for playing along without it', () => {
    expect(heard(applyPreset(FULL_MIX, 'guitar'))).toEqual(['guitar']);
    expect(heard(applyPreset(FULL_MIX, 'backing'))).toEqual(names.filter((n) => n !== 'guitar'));
  });

  it('keeps volumes when a preset changes, and recognises each preset', () => {
    const quiet = { ...FULL_MIX, drums: { ...FULL_MIX.drums, volume: 0.5 } };
    for (const preset of ['all', 'guitar', 'backing'] as const) {
      const mix = applyPreset(quiet, preset);
      expect(mix.drums.volume).toBe(0.5);
      expect(presetOf(mix)).toBe(preset);
    }
    expect(presetOf({ ...quiet, drums: { ...quiet.drums, muted: true } })).toBeNull();
  });
});
