import { useEffect, useState } from 'react';
import { Dialog } from '../../lib/Dialog';
import { passageAt, preferredModel, unfinished } from '../../lib/review';
import { Button, Segments } from '../../lib/ui';
import { api } from '../../services/api';
import { engine, useApp } from '../../services/store';
import type { ReviewModel } from '../../types/music';
import { Account } from './Account';

type Scope = 'short' | 'all';

/** Says what a review sends, to whom and at what cost. Nothing is sent before the last button. */
export function ReviewDialog({ onClose }: { onClose: () => void }) {
  const review = useApp((s) => s.review);
  const ready = useApp((s) => s.chatgpt?.plan_allowed ?? false);
  const { startReview } = useApp.getState();
  const [models, setModels] = useState<ReviewModel[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);
  const [scope, setScope] = useState<Scope>('short');
  const [video, setVideo] = useState(true);
  const [here] = useState(() => engine.position());

  useEffect(() => {
    if (!ready) return;
    let gone = false;
    setProblem(null);
    api.reviewModels().then(
      (list) => !gone && setModels(list),
      (error: Error) => !gone && setProblem(error.message),
    );
    return () => {
      gone = true;
    };
  }, [ready]);

  if (!review) return null;
  const again = review.status === 'done';
  const open = again ? review.passages : unfinished(review);
  const near = passageAt(open, here)!;
  const passages = scope === 'short' ? [near] : open;
  const requests = passages.length * review.requests_per_passage;
  const frames = video ? review.frames_per_passage : 0;
  const model = models?.find((m) => m.id === chosen) ?? (models ? preferredModel(models) : undefined);
  const bars =
    near.first_bar === near.last_bar
      ? `Bar ${near.first_bar}`
      : `Bars ${near.first_bar}–${near.last_bar}`;

  const start = () => {
    if (!model) return;
    const all = scope === 'all';
    void startReview({ model, passages: all ? null : [near.number], video, fresh: again && all });
    onClose();
  };

  return (
    <Dialog title="Let an AI model check this tab" onClose={onClose} className="w-[480px]">
      <div className="flex flex-col gap-4">
        <p className="leading-relaxed text-muted">
          The model gets the draft and a picture of the guitar’s sound, and proposes corrections. It{' '}
          <strong className="font-semibold text-ink">can’t hear the recording</strong>, and nobody has
          measured whether tabs get better. Your draft is kept, and you can switch back at any time.
        </p>
        <Account />
        {ready && (
          <>
            <div role="radiogroup" aria-label="How much to review" className="self-start text-[12px] text-muted">
              <Segments
                value={scope}
                onChange={setScope}
                options={[
                  { id: 'short', label: `${bars} first`, hint: 'The passage at the playhead' },
                  {
                    id: 'all',
                    label: open.length === review.passages.length ? 'Whole song' : 'Everything left',
                    hint: `${open.length} passages of up to 15 seconds`,
                  },
                ]}
              />
            </div>
            <label className="flex items-center gap-2">
              <span className="text-muted">Model</span>
              <select
                aria-label="Model"
                value={model?.id ?? ''}
                disabled={!models?.length}
                onChange={(event) => setChosen(event.target.value)}
                className="h-7 min-w-0 flex-1 rounded-control bg-raised px-2 text-[12px] text-ink"
              >
                {models?.map(({ id, name }) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            {models?.length === 0 && (
              <p className="text-alert">OpenAI offers no model for this account.</p>
            )}
            {review.frames_per_passage > 0 && (
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={video}
                  onChange={(event) => setVideo(event.target.checked)}
                  className="accent-brass"
                />
                Also send still frames of the video. Useful if it shows the hands.
              </label>
            )}
            <div className="rounded-control bg-raised p-3 text-[12px] leading-relaxed">
              <p>
                <strong className="font-semibold">Sent to OpenAI:</strong> the notes of this draft with
                their times, bars, chords, tuning and capo; a picture of the isolated guitar’s sound
                {frames > 0 && `; up to ${frames} video frames with each request`}.
              </p>
              <p>
                <strong className="font-semibold">Not sent:</strong> audio, the title, the artist or any
                file{frames === 0 && review.frames_per_passage > 0 && ', and no video'}.
              </p>
              <p>
                <strong className="font-semibold">Cost:</strong> up to {requests} requests, which count
                towards the limits of your ChatGPT plan.
              </p>
            </div>
          </>
        )}
        {problem && (
          <p role="alert" className="text-alert">
            {problem}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Not now</Button>
          {ready && (
            <Button tone="primary" disabled={!model} onClick={start}>
              Send and review
            </Button>
          )}
        </div>
      </div>
    </Dialog>
  );
}
