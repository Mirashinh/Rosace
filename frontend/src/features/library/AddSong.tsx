import { ArrowRight, FileMusic, Link2 } from 'lucide-react';
import { useRef, useState } from 'react';
import { useApp } from '@/store';
import { Dialog } from '@/ui/Dialog';
import { Button, IconButton, Meter } from '@/ui/controls';

const ACCEPTED =
  '.mp3,.wav,.flac,.m4a,.mp4,.m4v,.mov,audio/mpeg,audio/wav,audio/flac,audio/mp4,audio/x-m4a,video/mp4,video/quicktime';

/** The two ways to add a song: a file, or a link. `onAdded` is called when one works. */
export function AddSong({ onAdded }: { onAdded?: () => void }) {
  const importing = useApp((s) => s.importing);
  if (importing) return <Importing />;
  return (
    <div className="flex flex-col gap-3">
      <ChooseFile onChosen={onAdded} />
      <div className="flex items-center gap-3 text-[12px] text-faint">
        <span className="h-px flex-1 bg-line" /> or <span className="h-px flex-1 bg-line" />
      </div>
      <PasteLink onAdded={onAdded} />
      <p className="text-center text-[12px] text-faint">Only add songs you have the right to use.</p>
    </div>
  );
}

export function AddSongDialog({ onClose }: { onClose: () => void }) {
  return (
    <Dialog title="Add a song" onClose={onClose} className="w-[420px]">
      <AddSong onAdded={onClose} />
    </Dialog>
  );
}

function ChooseFile({ onChosen }: { onChosen?: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const importFiles = useApp((s) => s.importFiles);
  return (
    <>
        <input
          ref={input}
          type="file"
          aria-label="Song files"
          accept={ACCEPTED}
          multiple
          hidden
          onChange={(event) => {
            const files = [...(event.target.files ?? [])];
            event.target.value = ''; // allow choosing the same file again
            if (files.length) void importFiles(files).then(onChosen);
          }}
        />
        <Button tone="primary" size="large" className="w-full" onClick={() => input.current?.click()}>
          <FileMusic size={17} /> Choose a file
        </Button>
    </>
  );
}

function PasteLink({ onAdded }: { onAdded?: () => void }) {
  const importLink = useApp((s) => s.importLink);
  const knowsTerms = useApp((s) => s.knowsYouTubeTerms);
  const [link, setLink] = useState('');
  const [asking, setAsking] = useState(false);
  const add = () => void importLink(link).then((worked) => worked && onAdded?.());
  return (
    <>
      {asking && <YouTubeTerms onClose={() => setAsking(false)} onAgree={add} />}
      <form
        className="relative"
        onSubmit={(event) => {
          event.preventDefault();
          if (!link.trim()) return;
          if (knowsTerms) add();
          else setAsking(true);
        }}
      >
        <Link2 size={16} aria-hidden className="absolute top-1/2 left-4 -translate-y-1/2 text-faint" />
        <input
          type="text"
          inputMode="url"
          spellCheck={false}
          aria-label="YouTube link"
          placeholder="Paste a YouTube link"
          value={link}
          onChange={(event) => setLink(event.target.value)}
          className="h-11 w-full rounded-full bg-raised pr-12 pl-11 text-[14px] outline-none select-text placeholder:text-faint focus:ring-2 focus:ring-rose"
        />
        <IconButton
          type="submit"
          label="Add from YouTube"
          disabled={!link.trim()}
          className="absolute top-1.5 right-1.5 bg-rose-fill text-on-rose enabled:hover:bg-rose-deep enabled:hover:text-on-rose disabled:bg-transparent disabled:text-faint"
        >
          <ArrowRight size={16} />
        </IconButton>
      </form>
    </>
  );
}

/** Shown once, before the first link. */
function YouTubeTerms({ onClose, onAgree }: { onClose: () => void; onAgree: () => void }) {
  const accept = useApp((s) => s.acceptYouTubeTerms);
  return (
    <Dialog title="Is this your video?" onClose={onClose}>
      <p className="text-left leading-relaxed text-muted">
        YouTube’s terms do not allow downloading, unless YouTube or the owner of the video permits it.
        Copyright applies too. Go on only with your own videos, or those you have permission for.
      </p>
      <div className="flex justify-end gap-2 pt-5">
        <Button autoFocus onClick={onClose}>
          Cancel
        </Button>
        <Button
          tone="primary"
          onClick={() => {
            accept();
            onClose();
            onAgree();
          }}
        >
          I have the right to use it
        </Button>
      </div>
    </Dialog>
  );
}

function Importing() {
  const importing = useApp((s) => s.importing)!;
  return (
    <div role="status" className="flex flex-col gap-2 py-3">
      <p className="truncate text-[14px] font-medium">{importing.name}</p>
      <Meter value={importing.progress} />
      <div className="flex h-8 items-center justify-between text-[12px] text-muted">
        {importing.stage}
        {importing.progress !== null && ` ${Math.round(importing.progress * 100)}%`}
        {importing.cancel && (
          <Button size="small" onClick={importing.cancel}>
            Cancel
          </Button>
        )}
      </div>
    </div>
  );
}
