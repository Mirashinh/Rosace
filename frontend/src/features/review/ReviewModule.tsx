import { X } from 'lucide-react';
import { useState } from 'react';
import { summary } from '../../lib/review';
import { Button, IconButton, Meter } from '../../lib/ui';
import { useApp } from '../../services/store';
import { ManageUsage } from './Account';
import { ReviewDialog } from './ReviewDialog';

const LISTED = 6;

/** The optional AI review, in the side panel. Only opening its dialog looks for an account. */
export function ReviewModule() {
  const review = useApp((s) => s.review);
  const [asking, setAsking] = useState(false);
  const { cancelReview, seek } = useApp.getState();
  if (!review || review.passages.length === 0) return null;

  const { status, passages } = review;
  const done = passages.filter((p) => p.status === 'done');
  const failed = passages.filter((p) => p.status === 'failed');
  const removed = done.flatMap((p) => p.removed);
  return (
    <div>
      <div className="flex h-7 items-center justify-between">
        <h3 className="font-medium">AI review</h3>
        {status === 'running' ? (
          <IconButton label="Stop the review" onClick={() => void cancelReview()}>
            <X size={14} />
          </IconButton>
        ) : (
          <Button className="h-7 px-2.5 text-[12px]" onClick={() => setAsking(true)}>
            {status === 'paused' ? 'Go on' : status === 'done' ? 'Again' : 'Review'}
          </Button>
        )}
      </div>
      <p className="text-[12px] text-faint">
        {review.model_name ?? 'Optional, with your ChatGPT plan'}
      </p>
      {status === 'running' && (
        <div className="pt-2.5">
          <Meter value={null} />
          <p className="pt-1.5 text-[12px] text-muted">{review.stage}</p>
          <p className="text-[12px] text-faint">
            Using ChatGPT plan. <ManageUsage />
          </p>
        </div>
      )}
      {done.length > 0 && (
        <p className="pt-1 text-[12px] leading-snug text-muted">
          {done.length < passages.length && `${done.length} of ${passages.length} passages. `}
          {summary(done) ?? 'Nothing was changed'}.
          {removed.length > 0 && (
            <>
              {' '}
              Removed in bar{' '}
              {removed.slice(0, LISTED).map((note, i) => (
                <span key={`${note.time}-${note.string}`}>
                  {i > 0 && ', '}
                  <button
                    type="button"
                    title={`String ${note.string}, fret ${note.fret}`}
                    onClick={() => seek(note.time)}
                    className="tabular text-ink underline decoration-line underline-offset-2 hover:decoration-muted"
                  >
                    {note.bar}
                  </button>
                </span>
              ))}
              {removed.length > LISTED && ` and ${removed.length - LISTED} more`}
            </>
          )}
        </p>
      )}
      {failed.length > 0 && status !== 'running' && (
        <p className="pt-1 text-[12px] leading-snug text-muted">
          {failed.length === 1 ? 'One passage was' : `${failed.length} passages were`} not reviewed:{' '}
          {failed[0]!.error}
        </p>
      )}
      {review.error && status !== 'running' && (
        <p role="alert" className="pt-1 text-[12px] leading-snug text-alert">
          {review.error}
        </p>
      )}
      {asking && <ReviewDialog onClose={() => setAsking(false)} />}
    </div>
  );
}
