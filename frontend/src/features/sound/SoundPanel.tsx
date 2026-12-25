import type { StemName, TuningChoice } from '@/api/types';
import { gainOf, isAbsent, presetOf, type Preset } from '@/music/mixer';
import { TUNINGS } from '@/music/tunings';
import { isBusy, shownTab, useApp } from '@/store';
import {
  Button,
  Fader,
  Meter,
  SectionTitle,
  Segments,
  Select,
  Switch,
  type Option,
} from '@/ui/controls';
import { Advanced } from './Advanced';

/** What you hear, how your guitar is set up, and the rest for the curious. */
export function SoundPanel() {
  return (
    <aside
      aria-label="Sound and guitar"
      className="mr-4 mb-4 flex w-[288px] shrink-0 flex-col gap-6 overflow-y-auto rounded-card bg-card p-5 shadow-(--shadow-float)"
    >
      <Listen />
      <MetronomeSettings />
      <TabSound />
      <Tuning />
      <Advanced />
    </aside>
  );
}

const PRESETS: Option<Preset>[] = [
  { value: 'all', label: 'Everyone', hint: 'The song as it was recorded' },
  { value: 'guitar', label: 'Guitar', hint: 'Only the guitars, to learn the part' },
  { value: 'backing', label: 'No guitar', hint: 'The band without the guitars, to play along' },
];

function Listen() {
  const mix = useApp((s) => s.mix);
  const wish = useApp((s) => s.wish);
  const separated = useApp((s) => s.stems !== null);
  const job = useApp((s) => s.jobs.stems);
  const { hear, cancel } = useApp.getState();
  const busy = isBusy(job);
  return (
    <section className="flex flex-col gap-3">
      <SectionTitle>Listen to</SectionTitle>
      <Segments
        label="Listen to"
        options={PRESETS}
        value={wish ?? presetOf(mix)}
        onChange={(preset) => void hear(preset)}
        wide
      />
      {busy ? (
        <div role="status">
          <Meter value={job!.progress} />
          <div className="flex items-center justify-between pt-1.5 text-[12px] text-muted">
            <span className="truncate">{job!.stage ?? 'Separating the instruments'}</span>
            <Button size="small" onClick={() => void cancel('stems')}>
              Cancel
            </Button>
          </div>
        </div>
      ) : separated ? (
        <Instruments />
      ) : (
        <p className="text-[12px] leading-snug text-faint">
          {job?.status === 'failed'
            ? job.error
            : 'The first time, separating the instruments takes a moment.'}
        </p>
      )}
    </section>
  );
}

const STEMS: Record<StemName, { label: string; hint: string }> = {
  guitar: { label: 'Guitar', hint: 'All guitars together: lead and rhythm are not separated' },
  vocals: { label: 'Vocals', hint: 'Lead and backing vocals' },
  bass: { label: 'Bass', hint: 'Bass guitar or synth bass' },
  drums: { label: 'Drums', hint: 'Drums and percussion' },
  piano: { label: 'Piano', hint: 'The least reliable: other instruments often leak into it' },
  other: { label: 'Other', hint: 'Everything the other five do not contain' },
};

function Instruments() {
  const { stems, levels } = useApp((s) => s.stems!);
  const mix = useApp((s) => s.mix);
  const loading = useApp((s) => s.mixing === 'loading');
  const { setChannel } = useApp.getState();
  return (
    <div aria-busy={loading}>
      <ul className="flex flex-col">
        {stems.map((name) => {
          const { label, hint } = STEMS[name];
          const absent = isAbsent(levels[name]);
          const silent = absent || gainOf(mix, name) === 0;
          const { volume, muted } = mix[name];
          return (
            <li key={name} className="flex h-8 items-center gap-3">
              <button
                type="button"
                aria-pressed={!muted}
                title={absent ? 'Almost silent in this song' : `${hint}. Click to mute`}
                onClick={() => setChannel(name, { muted: !muted, solo: false })}
                className={`w-[52px] shrink-0 text-left ${silent ? 'text-faint line-through decoration-1' : ''}`}
              >
                {label}
              </button>
              <Fader
                aria-label={`${label} volume`}
                value={volume}
                onChange={(value) => setChannel(name, { volume: value })}
                className={`min-w-0 flex-1 ${silent ? 'opacity-40' : ''}`}
              />
            </li>
          );
        })}
      </ul>
      {(loading || isAbsent(levels.guitar)) && (
        <p role="status" className="pt-1 text-[12px] text-faint">
          {loading ? 'Loading the instruments' : 'There is almost no guitar in this song.'}
        </p>
      )}
    </div>
  );
}

const CLICKS: Option<boolean>[] = [
  { value: false, label: 'Every beat' },
  { value: true, label: 'Every other', hint: 'For songs counted at half the shown tempo' },
];
const TIMINGS: Option<boolean>[] = [
  { value: false, label: 'Even', hint: 'A regular click that changes only when the tempo really does' },
  { value: true, label: 'As played', hint: 'Exactly on each beat of the recording' },
];

function MetronomeSettings() {
  const on = useApp((s) => s.metronome);
  const ready = useApp((s) => s.beats !== null);
  const volume = useApp((s) => s.clickVolume);
  const everyOther = useApp((s) => s.everyOtherClick);
  const followBeats = useApp((s) => s.followBeats);
  const { toggleMetronome, setClickVolume, setEveryOtherClick, setFollowBeats } = useApp.getState();
  return (
    <section className="flex flex-col gap-2.5">
      <Row title="Metronome">
        <Switch label="Metronome" on={on && ready} disabled={!ready} onChange={toggleMetronome} />
      </Row>
      {ready && on && (
        <>
          <Fader aria-label="Metronome volume" value={volume} onChange={setClickVolume} />
          <Segments
            label="Metronome clicks"
            options={CLICKS}
            value={everyOther}
            onChange={setEveryOtherClick}
            wide
          />
          <Segments
            label="Metronome timing"
            options={TIMINGS}
            value={followBeats}
            onChange={setFollowBeats}
            wide
          />
        </>
      )}
    </section>
  );
}

/** Only for songs with a tab. */
function TabSound() {
  const on = useApp((s) => s.hearTab);
  const exists = useApp((s) => shownTab(s) !== null);
  const volume = useApp((s) => s.tabVolume);
  const { toggleHearTab, setTabVolume } = useApp.getState();
  if (!exists) return null;
  return (
    <section className="flex flex-col gap-2.5">
      <Row title="Play the written tab">
        <Switch label="Play the written tab" on={on} onChange={toggleHearTab} />
      </Row>
      {on && <Fader aria-label="Tab volume" value={volume} onChange={setTabVolume} />}
    </section>
  );
}

function Row({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between">
      <h2 className="font-medium">{title}</h2>
      {children}
    </div>
  );
}

/** Belongs to the song, because it depends on the guitar in the recording. */
function Tuning() {
  const song = useApp((s) => s.song)!;
  const found = useApp((s) => s.tab?.tuning_name);
  const { updateSong } = useApp.getState();
  const automatic = song.tuning === 'auto' && found ? `Automatic: ${TUNINGS[found]}` : 'Automatic';
  return (
    <section className="flex flex-col gap-2">
      <SectionTitle>Tuning of the guitar</SectionTitle>
      <Select
        label="Tuning of the guitar"
        hint="Automatic only tells standard and Drop D apart"
        value={song.tuning}
        onChange={(tuning) => void updateSong(song.id, { tuning: tuning as TuningChoice })}
        options={[
          { value: 'auto', label: automatic },
          ...Object.entries(TUNINGS).map(([value, label]) => ({ value, label })),
        ]}
      />
    </section>
  );
}
