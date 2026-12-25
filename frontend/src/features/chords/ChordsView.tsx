import type { ChordLevel } from '@/api/types';
import { HIGHEST_CAPO } from '@/music/tunings';
import { isBusy, useApp } from '@/store';
import { Button, Segments, Select, type Option } from '@/ui/controls';
import { Rosace } from '@/ui/Rosace';
import { VideoView } from '../video/VideoView';
import { ChordGrid } from './ChordGrid';
import { NowNext } from './NowNext';

/** What the app is for: which chord to play now, which one next, and the whole song in bars. */
export function ChordsView() {
  const song = useApp((s) => s.song)!;
  const beats = useApp((s) => s.beats);
  const chords = useApp((s) => s.chords);
  const large = useApp((s) => s.videoSize === 'large');
  const watching = useApp((s) => s.videoSize !== 'hidden' && s.song?.has_video === true);
  const complete = beats && chords;
  return (
    <main aria-label="Chords" className="flex min-h-0 min-w-0 flex-1 flex-col">
      {(watching || complete) && (
        <div className={`flex shrink-0 gap-3 px-6 ${watching ? (large ? 'h-[46vh]' : 'h-[232px]') : ''}`}>
          {watching && (
            <div className="min-w-0 flex-1">
              <VideoView key={song.id} song={song} />
            </div>
          )}
          {complete && !watching && (
            <div className="min-w-0 flex-1">
              <NowNext chords={chords.chords} stacked={false} />
            </div>
          )}
          {complete && watching && <NowNext chords={chords.chords} stacked />}
        </div>
      )}
      {complete ? (
        <>
          <Toolbar />
          <ChordGrid measures={beats.measures} chords={chords.chords} beats={beats.beats} />
        </>
      ) : (
        <Listening />
      )}
    </main>
  );
}

const LEVELS: Option<ChordLevel>[] = [
  { value: 'simple', label: 'Simple', hint: 'The chords of the song, changing on the beat' },
  { value: 'beginner', label: 'Beginner', hint: 'Only major and minor chords, with fewer changes' },
];

function Toolbar() {
  const level = useApp((s) => s.chordLevel);
  const song = useApp((s) => s.song)!;
  const bars = useApp((s) => s.beats!.measures.filter((m) => m.number > 0).length);
  const bpm = useApp((s) => s.beats!.tempo.bpm);
  const { setChordLevel, updateSong } = useApp.getState();
  return (
    <div className="flex shrink-0 items-center gap-3 px-6 pt-4 pb-1">
      <Segments
        label="Chords"
        options={LEVELS}
        value={level}
        onChange={(value) => void setChordLevel(value)}
      />
      <Select
        className="w-[104px]"
        label="Capo"
        hint="Put a capo here, and the diagrams show the shapes to play with it"
        value={String(song.capo)}
        onChange={(capo) => void updateSong(song.id, { capo: Number(capo) })}
        options={Array.from({ length: HIGHEST_CAPO + 1 }, (_, fret) => ({
          value: String(fret),
          label: fret ? `Capo ${fret}` : 'No capo',
        }))}
      />
      <p className="tabular ml-auto text-[12px] text-faint">
        {bars} bars{bpm && `, ${Math.round(bpm)} BPM`}
      </p>
    </div>
  );
}

/** While the chords are being found, or if that went wrong. */
function Listening() {
  const jobs = useApp((s) => s.jobs);
  const loading = useApp((s) => s.audio.status === 'loading');
  const analyze = useApp((s) => s.analyze);
  const steps = [jobs.beats, jobs.chords];
  const failed = steps.find((job) => job?.status === 'failed' || job?.status === 'cancelled');
  const busy = steps.some(isBusy);
  if (!busy && !failed) return loading ? null : <div className="flex-1" />;
  const done = steps.reduce(
    (sum, job) => sum + (job?.status === 'done' ? 1 : job?.status === 'running' ? (job.progress ?? 0.3) : 0),
    0,
  );
  const stage = steps.find((job) => job?.status === 'running')?.stage;
  return (
    <div className="grid min-h-0 flex-1 place-items-center">
      <div className="flex w-[320px] flex-col items-center text-center" role="status">
        <Rosace size={120} progress={busy ? done / 2 : 0} waiting={busy && done === 0} />
        <h2 className="pt-6 font-display text-[26px] leading-tight tracking-[-0.02em]">
          {busy ? 'Finding the chords' : 'The chords were not found'}
        </h2>
        <p className="pt-2 text-[14px] leading-relaxed text-pretty text-muted">
          {busy
            ? (stage ?? 'You can already listen in the meantime.')
            : (failed?.error ?? 'The search was stopped.')}
        </p>
        {!busy && (
          <Button tone="primary" className="mt-5" onClick={() => void analyze(['beats', 'chords'])}>
            Try again
          </Button>
        )}
      </div>
    </div>
  );
}
