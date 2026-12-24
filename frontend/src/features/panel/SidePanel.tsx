import { ChevronDown, Metronome as MetronomeIcon, RotateCcw, X } from 'lucide-react';
import type { ReactNode } from 'react';
import { Button, Fader, IconButton, Meter, SectionTitle } from '../../lib/ui';
import { isBusy, useApp } from '../../services/store';
import type { AnalysisKind, ModelRun } from '../../types/music';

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
      </section>
      <Mixer />
    </aside>
  );
}

function Module({ kind, title }: { kind: AnalysisKind; title: string }) {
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
        Analyze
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
        <p className="text-[12px] text-faint">{model?.name}</p>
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
      {!busy && run && <Cost run={run} />}
    </div>
  );
}

/** Which model this song uses. A plain name while there is nothing to choose from. */
function ModelChoice({ kind, title, run }: { kind: AnalysisKind; title: string; run: ModelRun }) {
  const models = useApp((s) => s.health?.models);
  const job = useApp((s) => s.jobs[kind]);
  const { chooseModel } = useApp.getState();
  const choices = models?.filter((m) => m.kind === kind) ?? [];
  if (choices.length < 2) return <p className="text-[12px] text-faint">{run.model_name}</p>;

  const selected = isBusy(job) ? job!.model_id : run.model_id;
  return (
    <div className="relative my-1">
      <select
        aria-label={`${title} model for this song`}
        title={choices.find((m) => m.id === selected)?.description}
        value={selected}
        disabled={isBusy(job)}
        onChange={(event) => void chooseModel(kind, event.target.value)}
        className="h-7 w-full appearance-none rounded-control bg-raised pr-7 pl-2.5 text-[12px] text-ink transition-colors enabled:hover:bg-hover disabled:opacity-60"
      >
        {choices.map((m) => (
          <option key={m.id} value={m.id}>
            {m.installed ? m.name : `${m.name} (${Math.ceil(m.size_bytes / 1e6)} MB download)`}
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
  return (
    <section className="flex flex-col gap-3">
      <SectionTitle>Mixer</SectionTitle>
      <div>
        <div className="flex items-center justify-between">
          <h3 className="font-medium">Original recording</h3>
          <span className="tabular text-[11px] text-faint">{Math.round(volume * 100)}</span>
        </div>
        <Fader
          aria-label="Original recording volume"
          value={volume}
          onChange={setVolume}
          className="w-full"
        />
      </div>
      <Metronome />
      <p className="text-[12px] leading-relaxed text-faint">
        Separate guitar, bass, drums and vocals are not available yet.
      </p>
    </section>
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

interface Option {
  value: boolean;
  label: string;
  hint: string;
}

function Choice(props: {
  label: string;
  options: Option[];
  value: boolean;
  onChange: (value: boolean) => void;
}) {
  return (
    <div
      role="radiogroup"
      aria-label={props.label}
      className="grid grid-cols-2 rounded-control bg-raised p-0.5 text-[12px] text-muted"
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
