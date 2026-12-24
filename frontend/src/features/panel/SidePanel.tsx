import { RotateCcw, X } from 'lucide-react';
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
      <p className="text-[12px] text-faint">{run?.model_name ?? model?.name}</p>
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
      {!busy && run && <Cost run={run} />}
    </div>
  );
}

function Cost({ run }: { run: ModelRun }) {
  const seconds = run.load_seconds + run.process_seconds;
  return (
    <p
      className="text-[12px] text-faint"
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
      <p className="text-[12px] leading-relaxed text-faint">
        Separate guitar, bass, drums and vocals are not available yet.
      </p>
    </section>
  );
}
