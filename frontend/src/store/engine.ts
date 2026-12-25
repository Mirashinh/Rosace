import type { AudioEngine } from '@/audio/engine';
import { StretchEngine } from '@/audio/stretchEngine';

/** The one place that chooses an audio implementation. */
export const engine: AudioEngine = new StretchEngine();
