import type { AudioEngine, LoopRange } from '@/audio/engine';
import { MAX_RATE, MIN_RATE } from '@/audio/engine';
import { buildClicks } from '@/music/metronome';
import { tabNotes } from '@/music/tabNotes';
import { makeLoop, nextPosition, previousPosition } from '@/music/time';
import { barsOf, shownTab, type AppState, type Get, type Set } from '.';
import { engine } from './engine';
import type { VideoSize } from './preferences';

type Subscribe = (listener: (state: AppState, before: AppState) => void) => () => void;

export interface PlayerSlice {
  audio: AudioEngine['state'];
  rate: number;
  loop: LoopRange | null;
  looping: boolean;
  metronome: boolean;
  /** Keeps the sound in step with the state. Returns how to stop. */
  connectPlayer(subscribe: Subscribe): () => void;
  togglePlay(): void;
  seek(time: number): void;
  previousBar(): void;
  nextBar(): void;
  setRate(rate: number): void;
  setVolume(volume: number): void;
  setLoop(loop: LoopRange | null): void;
  setLoopEdge(edge: 'start' | 'end'): void;
  toggleLoop(): void;
  toggleMetronome(): void;
  setClickVolume(volume: number): void;
  setEveryOtherClick(everyOther: boolean): void;
  /** Click on each beat as played, instead of on the even pulse. */
  setFollowBeats(follow: boolean): void;
  setVideoSize(size: VideoSize): void;
}

/** Closer to how loudness is perceived. */
const gain = (volume: number) => volume ** 2;

export const createPlayer = (set: Set, get: Get): PlayerSlice => ({
  audio: engine.state,
  rate: 1,
  loop: null,
  looping: false,
  metronome: false,

  connectPlayer(subscribe) {
    const { volume, clickVolume, tabVolume } = get();
    engine.setMasterGain(gain(volume));
    engine.setClickGain(gain(clickVolume));
    engine.setNoteGain(gain(tabVolume));
    const stops = [
      engine.subscribe((audio) => set({ audio })),
      subscribe((state, before) => {
        const tab = shownTab(state);
        if (tab === shownTab(before) && state.hearTab === before.hearTab) return;
        engine.setNotes(state.hearTab && tab ? tabNotes(tab) : []);
      }),
      subscribe((state, before) => {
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
      }),
    ];
    return () => stops.forEach((stop) => stop());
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
    engine.setMasterGain(gain(volume));
    set({ volume });
  },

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

  toggleMetronome() {
    if (get().beats) set({ metronome: !get().metronome });
    else get().notify('The metronome starts once the beats are found.');
  },
  setClickVolume(clickVolume) {
    engine.setClickGain(gain(clickVolume));
    set({ clickVolume });
  },
  setEveryOtherClick: (everyOtherClick) => set({ everyOtherClick }),
  setFollowBeats: (followBeats) => set({ followBeats }),
  setVideoSize: (videoSize) => set({ videoSize }),
});
