import { ChevronRight, RotateCcw, X } from 'lucide-react';
import type { ReactNode } from 'react';
import type { AnalysisKind, ModelRun, TabReading } from '@/api/types';
import { isAbsent } from '@/music/mixer';
import { isBusy, useApp } from '@/store';
import { Button, IconButton, Meter, Segments, Select, type Option } from '@/ui/controls';
import { ReviewModule } from '../review/ReviewModule';

/** For the curious: which models listened, and other ways to read what they heard. Folded away. */
export function Advanced() {
  return (
    <details className="group">
      <summary className="flex h-8 items-center justify-between rounded-control text-[13px] font-semibold text-muted hover:text-ink">
        Advanced
        <ChevronRight size={15} className="transition-transform group-open:rotate-90" />
      </summary>
      <div className="flex flex-col gap-5 pt-3">
        <Module kind="beats" title="Beats and bars" />
        <Module kind="chords" title="Chords" />
        <Module kind="stems" title="Instruments" />
        <TabModule />
        <ReviewModule />
        <Module kind="strums" title="Strumming" />
      </div>
    </details>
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
      <Button size="small" onClick={() => void analyze([kind])}>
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
          <Button size="small" onClick={() => setView('tab')}>
            Make
          </Button>
        )}
      </div>
      <p className="text-[12px] text-faint">
        {tab
          ? `${tab.run.model_name}${tab.second ? `, checked by ${tab.second.model_name}` : ''}, on the guitar from ${tab.separator}`
          : 'Guitab E25'}
      </p>
      <TabReadings />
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

const TAB_READINGS: Option<TabReading>[] = [
  { value: 'combined', label: 'Combined', hint: 'Notes checked by two models' },
  { value: 'guitab', label: 'Guitab only', hint: 'What Guitab hears, on the strings where it hears it' },
  { value: 'reviewed', label: 'Reviewed', hint: 'With the changes of the AI review' },
];

function TabReadings() {
  const tab = useApp((s) => s.tab);
  const { setTabReading } = useApp.getState();
  const options = TAB_READINGS.filter(
    ({ value }) =>
      value === 'combined' ||
      (value === 'guitab' && tab?.has_second) ||
      (value === 'reviewed' && tab?.has_review),
  );
  if (!tab || options.length < 2) return null;
  return (
    <div className="pt-1.5">
      <Segments
        label="Notes of the tab"
        options={options}
        value={tab.reading}
        onChange={(value) => void setTabReading(value)}
        wide
      />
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

const SHOWN: Option<boolean>[] = [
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
      <Segments label="Strokes" options={SHOWN} value={show} onChange={setShowStrums} wide />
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

const READINGS: Option<boolean>[] = [
  { value: true, label: 'Steady', hint: 'Without stray beats, and with bars that stay logical' },
  { value: false, label: 'As detected', hint: 'Exactly what the model heard, mistakes included' },
];

function BeatReading() {
  const steady = useApp((s) => s.steadyBeats);
  const { setSteadyBeats } = useApp.getState();
  return (
    <Segments
      label="Beat reading"
      options={READINGS}
      value={steady}
      onChange={(value) => void setSteadyBeats(value)}
      wide
    />
  );
}
