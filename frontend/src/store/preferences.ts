import type { ChordLevel, TabReading } from '@/api/types';

export type View = 'chords' | 'tab';
export type VideoSize = 'small' | 'large' | 'hidden';

/** What the app remembers between visits. */
export interface Preferences {
  view: View;
  chordLevel: ChordLevel;
  volume: number;
  clickVolume: number;
  tabVolume: number;
  everyOtherClick: boolean;
  followBeats: boolean;
  steadyBeats: boolean;
  videoSize: VideoSize;
  tabZoom: number;
  tabReading: TabReading;
  showStrums: boolean;
  lastSongId: string | null;
  /** Whether somebody read what YouTube allows. Asked before the first link. */
  knowsYouTubeTerms: boolean;
}

const DEFAULTS: Preferences = {
  view: 'chords',
  chordLevel: 'simple',
  volume: 0.8,
  clickVolume: 0.7,
  tabVolume: 0.7,
  everyOtherClick: false,
  followBeats: false,
  steadyBeats: true,
  videoSize: 'small',
  tabZoom: 1,
  tabReading: 'combined',
  showStrums: true,
  lastSongId: null,
  knowsYouTubeTerms: false,
};
const KEY = 'rosace';
const EARLIER_KEY = 'guitar-ai';

export function readPreferences(): Preferences {
  try {
    const saved = localStorage.getItem(KEY) ?? localStorage.getItem(EARLIER_KEY) ?? '{}';
    const found = { ...DEFAULTS, ...JSON.parse(saved) } as Preferences;
    // Choices that an earlier version offered.
    if (!['simple', 'beginner'].includes(found.chordLevel)) found.chordLevel = 'simple';
    if (!['chords', 'tab'].includes(found.view)) found.view = 'chords';
    return pick(found);
  } catch {
    return DEFAULTS;
  }
}

export function savePreferences(state: Preferences): void {
  const text = JSON.stringify(pick(state));
  if (localStorage.getItem(KEY) !== text) localStorage.setItem(KEY, text);
}

const pick = (state: Preferences) =>
  Object.fromEntries(
    Object.keys(DEFAULTS).map((key) => [key, state[key as keyof Preferences]]),
  ) as unknown as Preferences;
