import { Guitar, LoaderCircle } from 'lucide-react';
import { Button, Meter } from '../../lib/ui';
import { isBusy, useApp } from '../../services/store';

/** The separator that gives the best tabs. */
export const CLEANER = 'bs-roformer-sw';
const STEPS = ['beats', 'stems', 'tab', 'notes'] as const;

/** What stands in place of a tab that does not exist yet. */
export function TabPrompt() {
  const jobs = useApp((s) => s.jobs);
  const separator = useApp((s) => s.stems?.run.model_id);
  const absent = useApp((s) => s.stems !== null && s.guitarPeaks === null);
  const cleaner = useApp((s) => s.health?.models.find((m) => m.id === CLEANER));
  const { makeTab } = useApp.getState();
  const open = STEPS.map((kind) => jobs[kind]).filter(isBusy);
  const running = open.find((job) => job?.status === 'running');
  const failed = STEPS.map((kind) => jobs[kind]).find((job) => job?.status === 'failed');
  const offerCleaner = cleaner && separator !== CLEANER;

  return (
    <section
      aria-label="Tablature"
      className="grid min-h-0 flex-1 place-items-center overflow-y-auto p-6"
    >
      <div className="w-[380px] text-center">
        <h2 className="text-[18px] font-semibold tracking-[-0.01em]">
          {open.length ? 'Writing the tab' : 'Turn the guitar into tab'}
        </h2>
        {open.length > 0 ? (
          <div className="pt-4">
            <Meter value={running?.progress ?? null} />
            <p className="flex items-center justify-center gap-1.5 pt-3 text-[12px] text-faint">
              <LoaderCircle size={13} className="animate-spin" /> {running?.stage ?? 'Waiting'}
            </p>
          </div>
        ) : (
          <>
            <p className="pt-2 pb-5 leading-relaxed text-muted">
              {absent
                ? 'Almost no guitar was found in this recording, so expect little from a tab.'
                : 'A first draft to correct by ear: some notes will be missing or wrong.'}
            </p>
            <div className="flex flex-col items-center gap-2">
              <Button tone="primary" onClick={() => void makeTab(offerCleaner ? CLEANER : undefined)}>
                <Guitar size={15} /> {offerCleaner ? 'Make a better tab' : 'Make the tab'}
              </Button>
              {offerCleaner && (
                <>
                  <p className="text-[12px] text-faint">
                    Isolates the guitar more cleanly first, with {cleaner.name}. Takes a third of the
                    song’s length or more.
                    {!cleaner.installed && ` ${Math.ceil(cleaner.size_bytes / 1e6)} MB download.`} Private
                    use only: its licence is unclear.
                  </p>
                  <Button className="mt-2" onClick={() => void makeTab()}>
                    Make a quick tab
                  </Button>
                </>
              )}
            </div>
            {failed && <p className="pt-4 text-alert">{failed.error}</p>}
          </>
        )}
      </div>
    </section>
  );
}
