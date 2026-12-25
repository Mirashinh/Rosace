import { lazy, Suspense } from 'react';
import type { AnalysisKind } from '@/api/types';
import { isBusy, useApp } from '@/store';
import { Button, Segments, type Option } from '@/ui/controls';
import { Rosace } from '@/ui/Rosace';

// alphaTab is large, so it is only fetched when a tab is shown.
const TabView = lazy(() => import('./TabView'));

const SOURCES: Option<boolean>[] = [
  { value: true, label: 'Original', hint: 'What was really played, from the data set of this recording' },
  { value: false, label: 'Generated', hint: 'What the models hear, with mistakes' },
];

/** The guitar part, for whoever wants more than chords. Made only when somebody asks for it. */
export function TabPage() {
  const tab = useApp((s) => s.tab);
  const original = useApp((s) => s.original);
  const showOriginal = useApp((s) => s.showOriginal);
  const { setShowOriginal } = useApp.getState();
  return (
    <main aria-label="Tab" className="flex min-h-0 min-w-0 flex-1 flex-col">
      {original && (
        <div className="px-6 pb-2">
          <Segments label="Which tab" options={SOURCES} value={showOriginal} onChange={setShowOriginal} />
        </div>
      )}
      {original && showOriginal ? (
        <Suspense fallback={null}>
          <TabView key="original" original={original} />
        </Suspense>
      ) : tab ? (
        <Suspense fallback={null}>
          <TabView key="generated" generated={tab} />
        </Suspense>
      ) : (
        <CreateTab />
      )}
    </main>
  );
}

const STEPS: AnalysisKind[] = ['stems', 'beats', 'tab', 'notes'];

function CreateTab() {
  const jobs = useApp((s) => s.jobs);
  const loading = useApp((s) => s.audio.status === 'loading');
  const { makeTab, cancel } = useApp.getState();
  const steps = STEPS.map((kind) => jobs[kind]);
  const open = steps.filter(isBusy);
  const failed = steps.find((job) => job?.status === 'failed');
  if (loading && !open.length) return null; // it may exist
  const running = open.find((job) => job?.status === 'running');
  const known = steps.filter((job) => job !== undefined);
  const done = known.filter((job) => !isBusy(job)).length + (running?.progress ?? 0);
  return (
    <section className="grid min-h-0 flex-1 place-items-center p-8">
      <div className="flex w-[350px] flex-col items-center text-center">
        <Rosace size={110} progress={open.length ? done / known.length : 0} waiting={open.length > 0 && done === 0} />
        <h2 className="pt-6 font-display text-[26px] leading-tight tracking-[-0.02em]">
          {open.length ? 'Writing the tab' : 'Want to play it note by note?'}
        </h2>
        <p role="status" className="pt-2 pb-5 text-[14px] leading-relaxed text-pretty text-muted">
          {open.length
            ? (running?.stage ?? 'Waiting')
            : 'Rosace listens to the guitar alone and writes a first draft, which you can correct. It takes a minute or two.'}
        </p>
        {open.length ? (
          <Button onClick={() => open.forEach((job) => void cancel(job!.kind))}>Cancel</Button>
        ) : (
          <Button tone="primary" size="large" onClick={() => void makeTab()}>
            Create the tab
          </Button>
        )}
        {!open.length && failed && <p className="pt-4 text-alert">{failed.error}</p>}
      </div>
    </section>
  );
}
