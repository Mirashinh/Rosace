import {
  Minus,
  PanelRight,
  Pause,
  Play,
  Plus,
  Repeat,
  SkipBack,
  SkipForward,
  Video,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { useRef, useState } from 'react';
import { MAX_RATE, MIN_RATE } from '../../audio/engine';
import { useActiveIndex, useFrame } from '../../audio/usePosition';
import { formatTime } from '../../lib/time';
import { Fader, IconButton } from '../../lib/ui';
import { useApp } from '../../services/store';
import type { Measure, TempoSection } from '../../types/music';

export const RATE_STEP = 0.05;
const NO_MEASURES: Measure[] = [];

export function Transport() {
  const { audio, rate, volume, loop, looping, panelOpen, videoSize } = useApp();
  const app = useApp.getState();
  const ready = audio.status === 'ready';
  const hasBars = useApp((s) => (s.beats?.measures.length ?? 0) > 0);
  const hasVideo = useApp((s) => s.song?.has_video);
  const lastVolume = useRef(volume || 0.8);

  return (
    <header className="flex h-14 shrink-0 items-center gap-4 border-b border-line px-4 max-[1120px]:gap-2 max-[1120px]:px-2">
      <Title />
      <div className="flex items-center gap-1">
        <IconButton
          label={hasBars ? 'Previous bar' : 'Back 5 seconds'}
          shortcut="←"
          disabled={!ready}
          onClick={app.previousBar}
        >
          <SkipBack size={16} />
        </IconButton>
        <button
          type="button"
          aria-label={audio.playing ? 'Pause' : 'Play'}
          title={`${audio.playing ? 'Pause' : 'Play'} (Space)`}
          disabled={!ready}
          onClick={app.togglePlay}
          className="grid size-9 place-items-center rounded-full bg-ink text-night transition-colors enabled:hover:bg-white disabled:opacity-35"
        >
          {audio.playing ? (
            <Pause size={17} fill="currentColor" strokeWidth={0} />
          ) : (
            <Play size={17} fill="currentColor" strokeWidth={0} className="translate-x-px" />
          )}
        </button>
        <IconButton
          label={hasBars ? 'Next bar' : 'Forward 5 seconds'}
          shortcut="→"
          disabled={!ready}
          onClick={app.nextBar}
        >
          <SkipForward size={16} />
        </IconButton>
      </div>

      <Position />

      <div className="ml-auto flex items-center gap-4 max-[1120px]:gap-2">
        <div className="flex items-center gap-0.5" role="group" aria-label="Playback speed">
          <IconButton
            label="Slower"
            shortcut="-"
            disabled={!ready || rate <= MIN_RATE}
            onClick={() => app.setRate(rate - RATE_STEP)}
          >
            <Minus size={14} />
          </IconButton>
          <button
            type="button"
            title="Speed, pitch unchanged. Click to return to 100% (0)"
            disabled={!ready}
            onClick={() => app.setRate(1)}
            className={`tabular w-[46px] rounded-control py-1 text-center text-[13px] enabled:hover:bg-raised disabled:opacity-35 ${rate === 1 ? 'text-muted' : 'font-medium text-brass'}`}
          >
            {Math.round(rate * 100)}%
          </button>
          <IconButton
            label="Faster"
            shortcut="="
            disabled={!ready || rate >= MAX_RATE}
            onClick={() => app.setRate(rate + RATE_STEP)}
          >
            <Plus size={14} />
          </IconButton>
        </div>

        <IconButton
          label={looping ? 'Turn loop off' : loop ? 'Turn loop on' : 'Loop this bar'}
          shortcut="L"
          active={looping}
          disabled={!ready}
          onClick={app.toggleLoop}
        >
          <Repeat size={16} />
        </IconButton>

        <Tempo />

        <div className="flex items-center gap-1.5">
          <IconButton
            label={volume ? 'Mute' : 'Unmute'}
            shortcut="M"
            onClick={() => {
              if (volume) lastVolume.current = volume;
              app.setVolume(volume ? 0 : lastVolume.current);
            }}
          >
            {volume ? <Volume2 size={16} /> : <VolumeX size={16} />}
          </IconButton>
          <Fader aria-label="Volume" value={volume} onChange={app.setVolume} className="w-20 max-[1120px]:hidden" />
        </div>
        {hasVideo && (
          <IconButton
            label={videoSize === 'hidden' ? 'Show video' : 'Hide video'}
            active={videoSize !== 'hidden'}
            onClick={() => app.setVideoSize(videoSize === 'hidden' ? 'small' : 'hidden')}
          >
            <Video size={16} />
          </IconButton>
        )}
        <IconButton
          label={panelOpen ? 'Hide panel' : 'Show panel'}
          active={panelOpen}
          onClick={app.togglePanel}
        >
          <PanelRight size={16} />
        </IconButton>
      </div>
    </header>
  );
}

function Title() {
  const song = useApp((s) => s.song)!;
  const update = useApp((s) => s.updateSong);
  const [editing, setEditing] = useState(false);

  if (editing) {
    return (
      <input
        autoFocus
        aria-label="Song title"
        defaultValue={song.title}
        maxLength={300}
        onFocus={(event) => event.target.select()}
        onBlur={(event) => {
          const title = event.target.value.trim();
          if (title && title !== song.title) void update(song.id, { title });
          setEditing(false);
        }}
        onKeyDown={(event) => {
          if (event.key === 'Escape') event.currentTarget.value = song.title;
          if (event.key === 'Enter' || event.key === 'Escape') event.currentTarget.blur();
        }}
        className="h-8 w-[220px] min-w-0 rounded-control border border-line bg-surface px-2 font-semibold outline-none focus:border-brass"
      />
    );
  }
  return (
    <button
      type="button"
      title={`${song.title}\nClick to rename`}
      onClick={() => setEditing(true)}
      className="max-w-[240px] min-w-[80px] shrink rounded-control px-2 py-1 text-left hover:bg-raised"
    >
      <span className="block truncate text-[14px] leading-tight font-semibold">{song.title}</span>
      {song.artist && (
        <span className="block truncate text-[12px] leading-tight text-faint">{song.artist}</span>
      )}
    </button>
  );
}

function Position() {
  const { status, duration } = useApp((s) => s.audio);
  const measures = useApp((s) => s.beats?.measures ?? NO_MEASURES);
  const active = measures[useActiveIndex(measures)];
  const time = useRef<HTMLSpanElement>(null);
  useFrame((position) => {
    const text = formatTime(position);
    if (time.current && time.current.textContent !== text) time.current.textContent = text;
  });

  if (status !== 'ready') {
    return (
      <span className={`text-[13px] ${status === 'error' ? 'text-alert' : 'text-muted'}`}>
        {status === 'error' ? 'Audio unavailable' : 'Loading audio'}
      </span>
    );
  }
  return (
    <div className="flex items-baseline gap-3 whitespace-nowrap">
      <span className="tabular text-[15px] font-medium" ref={time} />
      <span className="tabular text-[12px] text-faint">{formatTime(duration, 0)}</span>
      {measures.length > 0 && (
        <span className="w-[62px] text-[12px] text-muted">
          {active ? (active.number === 0 ? 'Pickup' : `Bar ${active.number}`) : ''}
        </span>
      )}
    </div>
  );
}

const NO_SECTIONS: TempoSection[] = [];

function Tempo() {
  const beats = useApp((s) => s.beats);
  const rate = useApp((s) => s.rate);
  const sections = beats?.sections ?? NO_SECTIONS;
  const section = sections[useActiveIndex(sections)];
  const bpm = section ? (section.start_bpm + section.end_bpm) / 2 : beats?.tempo.bpm;
  if (!beats || !bpm) return null;
  return (
    <div
      className="text-right leading-tight whitespace-nowrap"
      title={
        beats.tempo.varies
          ? 'Tempo of this passage at the current speed. It varies in this recording.'
          : 'Tempo of this passage at the current speed'
      }
    >
      <span className="tabular text-[14px] font-medium">
        {!section && beats.tempo.varies && '~'}
        {Math.round(bpm * rate)}
      </span>{' '}
      <span className="text-[12px] text-faint">BPM</span>
    </div>
  );
}
