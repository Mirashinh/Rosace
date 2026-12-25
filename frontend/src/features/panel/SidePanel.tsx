import { ChevronDown, Metronome as MetronomeIcon, RotateCcw, X } from 'lucide-react';
import type { ReactNode } from 'react';
import { Button, Fader, IconButton, Meter, SectionTitle } from '../../lib/ui';
import { gainOf, isAbsent, presetOf, type Preset } from '../../lib/mixer';
import { HIGHEST_CAPO, TUNINGS } from '../../lib/tunings';
import { isBusy, useApp } from '../../services/store';
import { ReviewModule } from '../review/ReviewModule';
import type { AnalysisKind, ModelRun, StemName, TuningChoice } from '../../types/music';

export function SidePanel() {
  return (
    <aside
      aria-label="Analysis and mixer"
      className="flex w-[264px] shrink-0 flex-col gap-6 overflow-y-auto border-l border-line bg-surface p-4"
    >
      <section className="flex flex-col gap-4">
        <SectionTitle>Analysis</SectionTitle>
        <Module kind="beats" title="Beats and bars" />
        <Module kind="chords" title="Chords" />
        <Module kind="stems" title="Instruments" />
        <TabModule />
        <ReviewModule />
        <Module kind="strums" title="Strumming" />
      </section>
      <Mixer />
    </aside>
  );
}

function Module({ kind, title }: { kind: 'beats' | 'chords' | 'stems' | 'strums'; title: string }) {
  const job = useApp((s) => s.jobs[kind]);
  const run = useApp((s) => s[kind]?.run ?? null);
  const model = useApp((s) => s.health?.models.find((m) => m.kind === kind));
  const { analyze, cancel } = useApp.getState();
  const busy = isBusy(job);

  let action: ReactNode;
  if (busy) {
    action = (
      <IconButton label={`Cancel ${title.toLowerCase()}`} onClick={() => void cancel(kind)}>
        <X size={14} />
      </IconButton>
    );
  } else if (run) {
    action = (
      <IconButton
        label={`Analyze ${title.toLowerCase()} again`}
        onClick={() => void analyze([kind], true)}
      >
        <RotateCcw size={14} />
      </IconButton>
    );
  } else {
    action = (
      <Button className="h-7 px-2.5 text-[12px]" onClick={() => void analyze([kind])}>
        {kind === 'stems' ? 'Separate' : 'Analyze'}
      </Button>
    );
  }

  return (
    <div>
      <div className="flex h-7 items-center justify-between">
        <h3 className="font-medium">{title}</h3>
        {action}
      </div>
      {run ? (
        <ModelChoice kind={kind} title={title} run={run} />
      ) : (
        <p className="text-[12px] text-faint" title={model?.description}>
          {model?.name}
          {model && !model.installed && `, ${Math.ceil(model.size_bytes / 1e6)} MB download`}
        </p>
      )}
      {busy && (
        <div className="pt-2.5">
          <Meter value={job!.status === 'queued' ? 0 : job!.progress} />
          <p className="pt-1.5 text-[12px] text-muted">
            {job!.status === 'queued' ? 'Waiting' : (job!.stage ?? 'Working')}
          </p>
        </div>
      )}
      {!busy && job?.status === 'failed' && (
        <p role="alert" className="pt-1.5 text-[12px] leading-snug text-alert">
          {job.error}
        </p>
      )}
      {run && kind === 'beats' && <BeatReading />}
      {run && kind === 'strums' && <StrumReading />}
      {!busy && run && <Cost run={run} />}
    </div>
  );
}

/** Two models make one tab, so they share one entry. */
function TabModule() {
  const tab = useApp((s) => s.tab);
  const jobs = useApp((s) => s.jobs);
  const second = useApp((s) => s.health?.models.find((m) => m.kind === 'notes'));
  const { analyze, cancel, setView } = useApp.getState();
  const open = [jobs.tab, jobs.notes].filter(isBusy);
  const running = open.find((job) => job?.status === 'running') ?? open[0];
  const failed = [jobs.tab, jobs.notes].find((job) => job?.status === 'failed');
  return (
    <div>
      <div className="flex h-7 items-center justify-between">
        <h3 className="font-medium">Guitar tab</h3>
        {running ? (
          <IconButton
            label="Cancel guitar tab"
            onClick={() => open.forEach((job) => void cancel(job!.kind))}
          >
            <X size={14} />
          </IconButton>
        ) : tab ? (
          <IconButton
            label="Make the tab again"
            onClick={() => void analyze(second?.installed ? ['tab', 'notes'] : ['tab'], true)}
          >
            <RotateCcw size={14} />
          </IconButton>
        ) : (
          // The tab view explains the choice between a quick and a better tab.
          <Button className="h-7 px-2.5 text-[12px]" onClick={() => setView('tabs')}>
            Make
          </Button>
        )}
      </div>
      <p className="text-[12px] text-faint">
        {tab
          ? `${tab.run.model_name}${tab.second ? `, checked by ${tab.second.model_name}` : ''}, on the guitar from ${tab.separator}`
          : 'Guitab E25'}
      </p>
      <GuitarSetup />
      {running && (
        <div className="pt-2.5">
          <Meter value={running.status === 'queued' ? 0 : running.progress} />
          <p className="pt-1.5 text-[12px] text-muted">
            {running.status === 'queued' ? 'Waiting' : (running.stage ?? 'Working')}
          </p>
        </div>
      )}
      {!running && failed && (
        <p role="alert" className="pt-1.5 text-[12px] leading-snug text-alert">
          {failed.error}
        </p>
      )}
      {second && !second.installed && second.manual_page && (
        <p className="pt-1.5 text-[12px] leading-snug text-faint">
          {second.name} can check the notes.{' '}
          <a
            href={second.manual_page}
            target="_blank"
            rel="noreferrer"
            className="text-muted underline"
          >
            Accept its licence
          </a>
          , then save the file as weights/muscriptor-medium.safetensors.
        </p>
      )}
    </div>
  );
}

/** Which model this song uses. A plain name while there is nothing to choose from. */
function ModelChoice({ kind, title, run }: { kind: AnalysisKind; title: string; run: ModelRun }) {
  const models = useApp((s) => s.health?.models);
  const job = useApp((s) => s.jobs[kind]);
  const { chooseModel } = useApp.getState();
  const choices = models?.filter((m) => m.kind === kind) ?? [];
  if (choices.length < 2) {
    return (
      <p className="text-[12px] text-faint" title={choices[0]?.description}>
        {run.model_name}
      </p>
    );
  }

  const selected = isBusy(job) ? job!.model_id : run.model_id;
  return (
    <Select
      className="my-1"
      label={`${title} model for this song`}
      hint={choices.find((m) => m.id === selected)?.description}
      value={selected}
      disabled={isBusy(job)}
      onChange={(id) => void chooseModel(kind, id)}
      options={choices.map((m) => ({
        value: m.id,
        label: m.installed ? m.name : `${m.name} (${Math.ceil(m.size_bytes / 1e6)} MB download)`,
      }))}
    />
  );
}

/** Belongs to the song, because it depends on the guitar in the recording. */
function GuitarSetup() {
  const song = useApp((s) => s.song);
  const found = useApp((s) => s.tab?.tuning_name);
  const { updateSong } = useApp.getState();
  if (!song) return null;
  const automatic = song.tuning === 'auto' && found ? `Auto: ${TUNINGS[found]}` : 'Automatic';
  return (
    <div className="grid grid-cols-[1fr_84px] gap-1.5 pt-1.5">
      <Select
        label="Tuning for this song"
        hint="How the guitar in the recording is tuned. Automatic only tells standard and Drop D apart."
        value={song.tuning}
        onChange={(tuning) => void updateSong(song.id, { tuning: tuning as TuningChoice })}
        options={[
          { value: 'auto', label: automatic },
          ...Object.entries(TUNINGS).map(([value, label]) => ({ value, label })),
        ]}
      />
      <Select
        label="Capo for this song"
        hint="Frets in the tab are counted from the capo. Chord names stay as they sound."
        value={String(song.capo)}
        onChange={(capo) => void updateSong(song.id, { capo: Number(capo) })}
        options={Array.from({ length: HIGHEST_CAPO + 1 }, (_, fret) => ({
          value: String(fret),
          label: fret ? `Capo ${fret}` : 'No capo',
        }))}
      />
    </div>
  );
}

const SHOWN: Option[] = [
  { value: true, label: 'Show strokes', hint: 'In the chord grid and above the tab' },
  { value: false, label: 'Hide', hint: 'The result is kept' },
];
const LISTED = 8;

function StrumReading() {
  const strums = useApp((s) => s.strums!);
  const show = useApp((s) => s.showStrums);
  const absent = useApp((s) => s.stems !== null && isAbsent(s.stems.levels.guitar));
  const { setShowStrums, seek } = useApp.getState();
  if (strums.passages.length === 0) {
    return (
      <p className="pt-1 text-[12px] leading-snug text-muted">
        {absent || strums.bars === 0
          ? 'Almost no guitar was found in this recording, so there is nothing to show.'
          : strums.clean
            ? 'This guitar is picked rather than strummed, so no strokes are shown.'
            : 'No strumming was found, but some may be missing: this guitar still contains other instruments.'}
      </p>
    );
  }
  const more = strums.passages.length - LISTED;
  return (
    <div className="flex flex-col gap-1.5 pt-1.5 text-[12px] leading-snug">
      <Choice label="Strokes" options={SHOWN} value={show} onChange={setShowStrums} />
      <p className="text-muted">
        {strums.strummed_bars < strums.bars / 2 && 'Mostly picked. '}
        Strummed in {strums.strummed_bars === 1 ? 'bar' : 'bars'}{' '}
        {strums.passages.slice(0, LISTED).map((p, i) => (
          <span key={p.start}>
            {i > 0 && ', '}
            <button
              type="button"
              aria-label={`Go to bar ${p.first_bar}`}
              onClick={() => seek(p.start)}
              className="tabular text-ink underline decoration-line underline-offset-2 hover:decoration-muted"
            >
              {p.first_bar === p.last_bar ? p.first_bar : `${p.first_bar}–${p.last_bar}`}
            </button>
          </span>
        ))}
        {more > 0 && ` and ${more} more`}
      </p>
      <p className="text-faint">
        {strums.clean
          ? 'Check the directions by ear: the model partly guesses them from the rhythm.'
          : 'Expect wrong directions: this guitar still contains other instruments. In a test, one in four was reversed.'}
      </p>
    </div>
  );
}

function Select(props: {
  label: string;
  hint?: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
  disabled?: boolean;
  className?: string;
}) {
  return (
    <div className={`relative min-w-0 ${props.className ?? ''}`}>
      <select
        aria-label={props.label}
        title={props.hint}
        value={props.value}
        disabled={props.disabled}
        onChange={(event) => props.onChange(event.target.value)}
        className="h-7 w-full appearance-none rounded-control bg-raised pr-6 pl-2 text-[12px] text-ellipsis text-ink transition-colors enabled:hover:bg-hover disabled:opacity-60"
      >
        {props.options.map(({ value, label }) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
      <ChevronDown
        size={14}
        aria-hidden
        className="pointer-events-none absolute top-1/2 right-2 -translate-y-1/2 text-muted"
      />
    </div>
  );
}

function Cost({ run }: { run: ModelRun }) {
  const seconds = run.load_seconds + run.process_seconds;
  return (
    <p
      className="pt-1 text-[12px] text-faint"
      title={`Version ${run.model_version} on ${run.device.toUpperCase()}, ${Math.round(run.peak_memory_mb)} MB peak memory`}
    >
      Took {seconds < 10 ? seconds.toFixed(1) : Math.round(seconds)} s
    </p>
  );
}

function Mixer() {
  const volume = useApp((s) => s.volume);
  const setVolume = useApp((s) => s.setVolume);
  const separated = useApp((s) => s.stems !== null);
  return (
    <section className="flex flex-col gap-3">
      <SectionTitle>Mixer</SectionTitle>
      <div>
        <div className="flex items-center justify-between">
          <h3 className="font-medium">{separated ? 'Everything' : 'Original recording'}</h3>
          <span className="tabular text-[11px] text-faint">{Math.round(volume * 100)}</span>
        </div>
        <Fader
          aria-label="Volume"
          value={volume}
          onChange={setVolume}
          className="w-full"
        />
      </div>
      {separated ? (
        <Instruments />
      ) : (
        <p className="text-[12px] leading-relaxed text-faint">
          Separate the instruments to mute the guitar, or to hear it alone.
        </p>
      )}
      <TabSound />
      <Metronome />
    </section>
  );
}

const PRESETS: Option<Preset>[] = [
  { value: 'all', label: 'Full mix', hint: 'Everyone, exactly as in the recording' },
  { value: 'guitar', label: 'Guitar', hint: 'Only the guitars, to learn the part' },
  { value: 'backing', label: 'No guitar', hint: 'Everyone but the guitars, to play it yourself' },
];

const STEM_LABELS: Record<StemName, { label: string; hint: string }> = {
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
  const { setChannel, setPreset } = useApp.getState();
  return (
    <div className="flex flex-col gap-2" aria-busy={loading}>
      <Choice label="What to hear" options={PRESETS} value={presetOf(mix)} onChange={setPreset} />
      <ul className="flex flex-col">
        {stems.map((name) => {
          const { label, hint } = STEM_LABELS[name];
          const absent = isAbsent(levels[name]);
          const dim = absent || gainOf(mix, name) === 0;
          const { volume, muted, solo } = mix[name];
          return (
            <li key={name} className="flex h-7 items-center gap-2">
              <span
                title={absent ? 'Almost silent in this recording' : hint}
                className={`w-[46px] shrink-0 text-[12px] ${dim ? 'text-faint' : ''}`}
              >
                {label}
              </span>
              <Fader
                aria-label={`${label} volume`}
                value={volume}
                onChange={(value) => setChannel(name, { volume: value })}
                className={`min-w-0 flex-1 ${dim ? 'opacity-45' : ''}`}
              />
              <Toggle
                label={`Mute ${label.toLowerCase()}`}
                on={muted}
                onClick={() => setChannel(name, { muted: !muted })}
              >
                M
              </Toggle>
              <Toggle
                label={`Solo ${label.toLowerCase()}`}
                on={solo}
                onClick={() => setChannel(name, { solo: !solo })}
              >
                S
              </Toggle>
            </li>
          );
        })}
      </ul>
      <p role="status" className="min-h-4 text-[12px] leading-snug text-faint">
        {loading
          ? 'Loading the instruments'
          : isAbsent(levels.guitar) && 'Almost no guitar was found in this recording.'}
      </p>
    </div>
  );
}

function Toggle(props: { label: string; on: boolean; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      aria-label={props.label}
      aria-pressed={props.on}
      title={props.label}
      onClick={props.onClick}
      className={`grid size-5 shrink-0 place-items-center rounded-[4px] text-[11px] font-semibold transition-colors ${
        props.on ? 'bg-brass-dim text-brass' : 'bg-raised text-muted hover:bg-hover hover:text-ink'
      }`}
    >
      {props.children}
    </button>
  );
}

const CLICKS: Option[] = [
  { value: false, label: 'Every beat', hint: 'Click on each beat' },
  { value: true, label: 'Every other', hint: 'For songs counted at half the shown tempo' },
];

const TIMINGS: Option[] = [
  { value: false, label: 'Even', hint: 'A regular click that changes only when the tempo really does' },
  { value: true, label: 'As played', hint: 'Click on each beat exactly where it was detected' },
];

const READINGS: Option[] = [
  { value: true, label: 'Steady', hint: 'Without stray beats, and with bars that stay logical' },
  { value: false, label: 'As detected', hint: 'Exactly what the model heard, mistakes included' },
];

interface Option<T = boolean> {
  value: T;
  label: string;
  hint: string;
}

function Choice<T>(props: {
  label: string;
  options: Option<T>[];
  value: T | null;
  onChange: (value: T) => void;
}) {
  return (
    <div
      role="radiogroup"
      aria-label={props.label}
      className="grid auto-cols-fr grid-flow-col rounded-control bg-raised p-0.5 text-[12px] text-muted"
    >
      {props.options.map(({ value, label, hint }) => (
        <button
          key={label}
          type="button"
          role="radio"
          aria-checked={props.value === value}
          title={hint}
          onClick={() => props.onChange(value)}
          className={`h-6 rounded-[4px] whitespace-nowrap transition-colors ${
            props.value === value ? 'bg-hover text-ink' : 'hover:text-ink'
          }`}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

function BeatReading() {
  const steady = useApp((s) => s.steadyBeats);
  const { setSteadyBeats } = useApp.getState();
  return (
    <Choice
      label="Beat reading"
      options={READINGS}
      value={steady}
      onChange={(value) => void setSteadyBeats(value)}
    />
  );
}

/** Appears once the tab can be heard, next to the other volumes. */
function TabSound() {
  const on = useApp((s) => s.hearTab && s.tab !== null);
  const volume = useApp((s) => s.tabVolume);
  const { setTabVolume } = useApp.getState();
  if (!on) return null;
  return (
    <div>
      <div className="flex items-center justify-between">
        <h3 className="font-medium">Written tab</h3>
        <span className="tabular text-[11px] text-faint">{Math.round(volume * 100)}</span>
      </div>
      <Fader aria-label="Tab volume" value={volume} onChange={setTabVolume} className="w-full" />
    </div>
  );
}

function Metronome() {
  const on = useApp((s) => s.metronome);
  const ready = useApp((s) => s.beats !== null);
  const volume = useApp((s) => s.clickVolume);
  const everyOther = useApp((s) => s.everyOtherClick);
  const followBeats = useApp((s) => s.followBeats);
  const { toggleMetronome, setClickVolume, setEveryOtherClick, setFollowBeats } =
    useApp.getState();
  return (
    <div>
      <div className="flex h-7 items-center justify-between">
        <h3 className="font-medium">Metronome</h3>
        <IconButton
          label="Metronome"
          shortcut="K"
          active={on && ready}
          disabled={!ready}
          onClick={toggleMetronome}
        >
          <MetronomeIcon size={15} />
        </IconButton>
      </div>
      {!ready && <p className="text-[12px] text-faint">Analyze beats and bars to use it.</p>}
      {ready && on && (
        <div className="flex flex-col gap-2 pt-1">
          <div className="flex items-center gap-3">
            <Fader
              aria-label="Metronome volume"
              value={volume}
              onChange={setClickVolume}
              className="min-w-0 flex-1"
            />
            <span className="tabular w-6 text-right text-[11px] text-faint">
              {Math.round(volume * 100)}
            </span>
          </div>
          <Choice
            label="Metronome clicks"
            options={CLICKS}
            value={everyOther}
            onChange={setEveryOtherClick}
          />
          <Choice
            label="Metronome timing"
            options={TIMINGS}
            value={followBeats}
            onChange={setFollowBeats}
          />
        </div>
      )}
    </div>
  );
}
