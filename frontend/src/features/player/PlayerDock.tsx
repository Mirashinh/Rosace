import {
  Metronome,
  Minus,
  Pause,
  Play,
  Plus,
  Repeat,
  SkipBack,
  SkipForward,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { useRef } from 'react';
import { MAX_RATE, MIN_RATE } from '@/audio/engine';
import { useActiveIndex, useFrame } from '@/audio/usePosition';
import { formatTime } from '@/music/time';
import { barsOf, useApp } from '@/store';
import { Fader, IconButton } from '@/ui/controls';
import { useScheme } from '@/ui/useScheme';
import { Timeline } from './Timeline';

export const RATE_STEP = 0.05;

/** Everything that moves through the song, in one place at the bottom. */
export function PlayerDock() {
  const scheme = useScheme();
  return (
    <footer className="shrink-0 px-4 pb-4">
      <div className="overflow-hidden rounded-[20px] bg-card shadow-(--shadow-float)">
        <Timeline key={scheme} />
        <div className="grid h-[60px] grid-cols-[1fr_auto_1fr] items-center gap-4 px-4">
          <Position />
          <Buttons />
          <Options />
        </div>
      </div>
    </footer>
  );
}

function Buttons() {
  const ready = useApp((s) => s.audio.status === 'ready');
  const playing = useApp((s) => s.audio.playing);
  const hasBars = useApp((s) => barsOf(s).length > 0);
  const { togglePlay, previousBar, nextBar } = useApp.getState();
  return (
    <div className="flex items-center gap-2">
      <IconButton
        label={hasBars ? 'Previous bar' : 'Back 5 seconds'}
        shortcut="←"
        disabled={!ready}
        onClick={previousBar}
      >
        <SkipBack size={18} fill="currentColor" />
      </IconButton>
      <button
        type="button"
        aria-label={playing ? 'Pause' : 'Play'}
        title={`${playing ? 'Pause' : 'Play'} (Space)`}
        disabled={!ready}
        onClick={togglePlay}
        className="grid size-11 place-items-center rounded-full bg-rose-fill text-on-rose transition-[background,scale] enabled:hover:bg-rose-deep enabled:active:scale-95 disabled:opacity-35"
      >
        {playing ? (
          <Pause size={20} fill="currentColor" strokeWidth={0} />
        ) : (
          <Play size={20} fill="currentColor" strokeWidth={0} className="translate-x-px" />
        )}
      </button>
      <IconButton
        label={hasBars ? 'Next bar' : 'Forward 5 seconds'}
        shortcut="→"
        disabled={!ready}
        onClick={nextBar}
      >
        <SkipForward size={18} fill="currentColor" />
      </IconButton>
    </div>
  );
}

function Options() {
  const ready = useApp((s) => s.audio.status === 'ready');
  const rate = useApp((s) => s.rate);
  const volume = useApp((s) => s.volume);
  const loop = useApp((s) => s.loop);
  const looping = useApp((s) => s.looping);
  const metronome = useApp((s) => s.metronome);
  const hasBeats = useApp((s) => s.beats !== null);
  const { setRate, setVolume, toggleLoop, toggleMetronome } = useApp.getState();
  const lastVolume = useRef(volume || 0.8);
  return (
    <div className="flex items-center justify-end gap-1.5">
      <div role="group" aria-label="Speed" className="flex items-center rounded-full bg-raised">
        <IconButton
          label="Slower"
          shortcut="-"
          disabled={!ready || rate <= MIN_RATE}
          onClick={() => setRate(rate - RATE_STEP)}
        >
          <Minus size={14} />
        </IconButton>
        <button
          type="button"
          title="Speed. The pitch stays the same. Click for normal speed (0)"
          disabled={!ready}
          onClick={() => setRate(1)}
          className={`tabular w-[42px] text-center font-medium ${rate === 1 ? 'text-muted' : 'text-rose'}`}
        >
          {Math.round(rate * 100)}%
        </button>
        <IconButton
          label="Faster"
          shortcut="="
          disabled={!ready || rate >= MAX_RATE}
          onClick={() => setRate(rate + RATE_STEP)}
        >
          <Plus size={14} />
        </IconButton>
      </div>
      <IconButton
        label={looping ? 'Turn loop off' : loop ? 'Turn loop on' : 'Loop this bar'}
        shortcut="L"
        active={looping}
        disabled={!ready}
        onClick={toggleLoop}
      >
        <Repeat size={17} />
      </IconButton>
      <IconButton
        label="Metronome"
        shortcut="K"
        active={metronome && hasBeats}
        disabled={!hasBeats}
        onClick={toggleMetronome}
      >
        <Metronome size={17} />
      </IconButton>
      <IconButton
        label={volume ? 'Mute' : 'Unmute'}
        shortcut="M"
        onClick={() => {
          if (volume) lastVolume.current = volume;
          setVolume(volume ? 0 : lastVolume.current);
        }}
      >
        {volume ? <Volume2 size={17} /> : <VolumeX size={17} />}
      </IconButton>
      <Fader aria-label="Volume" value={volume} onChange={setVolume} className="w-20 max-[1180px]:hidden" />
    </div>
  );
}

function Position() {
  const status = useApp((s) => s.audio.status);
  const duration = useApp((s) => s.audio.duration);
  const bars = useApp(barsOf);
  const active = bars[useActiveIndex(bars)];
  const time = useRef<HTMLSpanElement>(null);
  useFrame((position) => {
    const text = formatTime(position, 0);
    if (time.current && time.current.textContent !== text) time.current.textContent = text;
  });

  if (status !== 'ready') {
    return (
      <span className={status === 'error' ? 'text-alert' : 'text-muted'}>
        {status === 'error' ? 'This song can’t be played' : 'Loading'}
      </span>
    );
  }
  return (
    <p className="tabular flex items-baseline gap-1.5 whitespace-nowrap text-faint">
      <span className="text-[15px] font-semibold text-ink" ref={time} />
      <span>/ {formatTime(duration, 0)}</span>
      {active && <span className="pl-2.5">{active.number ? `Bar ${active.number}` : 'Pickup'}</span>}
    </p>
  );
}
