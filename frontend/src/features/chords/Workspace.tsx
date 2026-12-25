import { AudioLines, LoaderCircle } from 'lucide-react';
import { lazy, Suspense, useMemo } from 'react';
import { Button, Meter, Segments } from '@/ui/controls';
import { isBusy, useApp, type View } from '@/store';
import type { BeatEvent, ChordEvent, Measure, ChordLevel } from '@/api/types';
import { TabPrompt } from '@/features/tab/TabPrompt';
import { VideoView } from '@/features/video/VideoView';
import { ChordGrid } from './ChordGrid';
import { NowPlaying } from './NowPlaying';

const LEVELS: { id: ChordLevel; label: string; hint: string }[] = [
  { id: 'standard', label: 'Standard', hint: 'Everything the model heard, down to half a second' },
  { id: 'simple', label: 'Simple', hint: 'To play along: changes on the beat, chords that last' },
  { id: 'beginner', label: 'Beginner', hint: 'Only major and minor chords, with fewer changes' },
];

const VIEWS: { id: View; label: string; hint: string }[] = [
  { id: 'chords', label: 'Chords', hint: 'The chord grid' },
  { id: 'tabs', label: 'Tabs', hint: 'Strings and frets of the guitar' },
  { id: 'both', label: 'Both', hint: 'The chord grid above the tab' },
];

// alphaTab is large, so it is only fetched when a tab is shown.
const TabView = lazy(() => import('@/features/tab/TabView'));

const SOURCES: { id: 'original' | 'generated'; label: string; hint: string }[] = [
  { id: 'original', label: 'Original', hint: 'What was really played, from the data set of this recording' },
  { id: 'generated', label: 'Generated', hint: 'What the models hear, with mistakes' },
];

const NO_CHORDS: ChordEvent[] = [];
const NO_BEATS: BeatEvent[] = [];

/** The main practice area: chord grid, tablature, or both. */
export function Workspace() {
  const beats = useApp((s) => s.beats);
  const chords = useApp((s) => s.chords);
  const chordItems = chords?.chords ?? NO_CHORDS;
  const loose = useMemo(() => asMeasures(chordItems), [chordItems]);
  const song = useApp((s) => s.song);
  const watching = useApp((s) => s.videoSize !== 'hidden' && s.song?.has_video === true);
  const top = (watching || chords) && (
    <div className="@container shrink-0 border-b border-line">
      <div className="flex flex-col @min-[640px]:flex-row">
        {watching && song && (
          <div className="min-w-0 flex-1">
            <VideoView key={song.id} song={song} />
          </div>
        )}
        {chords && <NowPlaying chords={chords.chords} besideVideo={watching} />}
      </div>
    </div>
  );
  const view = useApp((s) => s.view);
  const tab = useApp((s) => s.tab);
  const original = useApp((s) => s.original);
  const showOriginal = useApp((s) => s.showOriginal);
  const analyzed = beats || chords;
  if (!analyzed && !original) {
    return (
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        {top}
        <AnalyzePrompt />
      </div>
    );
  }
  return (
    <section aria-label="Chords" className="@container flex min-h-0 min-w-0 flex-1 flex-col">
      {top}
      <div className="flex shrink-0 items-center justify-between gap-4 px-5 pt-3 text-[12px] text-muted">
        <Summary />
        <div className="flex items-center gap-4">
          {original && view !== 'chords' && (
            <div role="radiogroup" aria-label="Which tab">
              <Segments
                options={SOURCES}
                value={showOriginal ? 'original' : 'generated'}
                onChange={(id) => useApp.getState().setShowOriginal(id === 'original')}
              />
            </div>
          )}
          {chords && <LevelControl />}
          <ViewControl />
        </div>
      </div>
      {view !== 'tabs' && (
        <div className={`flex min-h-0 flex-col ${view === 'both' ? 'flex-[2]' : 'flex-1'}`}>
          {!analyzed ? (
            <AnalyzePrompt />
          ) : beats && beats.measures.length > 0 ? (
            <ChordGrid measures={beats.measures} chords={chordItems} beats={beats.beats} />
          ) : (
            <ChordGrid measures={loose} chords={chordItems} beats={NO_BEATS} />
          )}
        </div>
      )}
      {view !== 'chords' && (
        <div
          className={`flex min-h-0 flex-col ${view === 'both' ? 'flex-[3] border-t border-line' : 'flex-1'}`}
        >
          {original && showOriginal ? (
            <Suspense fallback={null}>
              <TabView key="original" original={original} />
            </Suspense>
          ) : tab ? (
            <Suspense fallback={null}>
              <TabView key="generated" generated={tab} />
            </Suspense>
          ) : (
            <TabPrompt />
          )}
        </div>
      )}
    </section>
  );
}

/** Without bars, give each chord its own cell. */
function asMeasures(chords: ChordEvent[]): Measure[] {
  return chords.map((c, i) => ({ number: i + 1, start: c.start, end: c.end, beats: 1 }));
}

function Summary() {
  const beats = useApp((s) => s.beats);
  const chords = useApp((s) => s.chords);
  if (!beats && !chords) return <p className="truncate">Not analyzed yet</p>;
  const parts = [];
  if (beats) {
    const bars = beats.measures.filter((m) => m.number > 0).length;
    parts.push(bars ? `${bars} bars` : 'No bars found');
    const { beats_per_measure: meter, meter_agreement: agreement } = beats;
    if (meter) parts.push(`${agreement! < 0.8 ? 'mostly ' : ''}${meter} beats per bar`);
  } else {
    parts.push('Find beats to arrange chords in bars');
  }
  if (chords) {
    const { length } = chords.chords;
    const merged = chords.raw_count - length;
    parts.push(`${length} chords${merged > 0 ? ` (${chords.raw_count} raw)` : ''}`);
  }
  return <p className="truncate">{parts.join(', ')}</p>;
}

function LevelControl() {
  const level = useApp((s) => s.chordLevel);
  const raw = useApp((s) => s.chords?.raw_count);
  const setChordLevel = useApp((s) => s.setChordLevel);
  return (
    <div className="flex items-center gap-2" role="radiogroup" aria-label="Chord level">
      <span title={`The model reported ${raw} chords. They are always kept.`}>Level</span>
      <Segments options={LEVELS} value={level} onChange={(id) => void setChordLevel(id)} />
    </div>
  );
}

function ViewControl() {
  const view = useApp((s) => s.view);
  const setView = useApp((s) => s.setView);
  return (
    <div role="radiogroup" aria-label="View">
      <Segments options={VIEWS} value={view} onChange={setView} />
    </div>
  );
}

function AnalyzePrompt() {
  const jobs = useApp((s) => s.jobs);
  const analyze = useApp((s) => s.analyze);
  const models = useApp((s) => s.health?.models);
  // The first model of each kind is the one a first analysis uses.
  const defaults = ['beats', 'chords'].map((kind) => models?.find((m) => m.kind === kind));
  const missing = defaults.filter((model) => model !== undefined && !model.installed);
  const running = [jobs.beats, jobs.chords].find((job) => job?.status === 'running');
  const busy = isBusy(jobs.beats) || isBusy(jobs.chords);
  const failed = [jobs.beats, jobs.chords].find((job) => job?.status === 'failed');
  const megabytes = Math.ceil(missing.reduce((sum, m) => sum + m!.size_bytes, 0) / 1e6);
  return (
    <section className="grid min-h-0 min-w-0 flex-1 place-items-center p-8">
      <div className="w-[340px] text-center">
        <h2 className="text-[18px] font-semibold tracking-[-0.01em]">
          {busy ? 'Listening to your recording' : 'Find the beat and the chords'}
        </h2>
        <p className="pt-2 pb-5 leading-relaxed text-muted">
          {busy
            ? 'You can keep playing in the meantime.'
            : 'Bars and chords will appear here, in time with the music. Everything runs on this Mac.'}
        </p>
        {busy ? (
          <>
            <Meter value={running?.progress ?? null} />
            <p className="flex items-center justify-center gap-1.5 pt-3 text-[12px] text-faint">
              <LoaderCircle size={13} className="animate-spin" /> {running?.stage ?? 'Waiting'}
            </p>
          </>
        ) : (
          <Button tone="primary" onClick={() => void analyze(['beats', 'chords'])}>
            <AudioLines size={15} /> Analyze recording
          </Button>
        )}
        {!busy && failed && <p className="pt-4 text-alert">{failed.error}</p>}
        {!busy && missing.length > 0 && (
          <p className="pt-4 text-[12px] text-faint">
            The first analysis downloads {megabytes} MB of models. After that it works offline.
          </p>
        )}
      </div>
    </section>
  );
}
