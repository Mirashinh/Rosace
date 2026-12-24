import { Dialog } from '../../lib/Dialog';
import { Button } from '../../lib/ui';
import { useApp } from '../../services/store';
import type { Song } from '../../types/music';

export function ConfirmDelete({ song, onClose }: { song: Song; onClose: () => void }) {
  const remove = useApp((s) => s.deleteSong);
  return (
    <Dialog title={`Delete “${song.title}”?`} onClose={onClose}>
      <p className="leading-relaxed text-muted">
        This removes GuitarAI’s copy of the recording and its analysis, and can’t be undone.{' '}
        {song.source_url
          ? 'You can import it again from YouTube while it is available there.'
          : 'The file you imported it from stays where it is.'}
      </p>
      <div className="flex justify-end gap-2 pt-5">
        <Button autoFocus onClick={onClose}>
          Keep
        </Button>
        <Button
          tone="danger"
          onClick={() => {
            void remove(song.id);
            onClose();
          }}
        >
          Delete
        </Button>
      </div>
    </Dialog>
  );
}
