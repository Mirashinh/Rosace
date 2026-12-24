import { LoaderCircle, Plus } from 'lucide-react';
import { useRef } from 'react';
import { Button } from '../../lib/ui';
import { useApp } from '../../services/store';

export const ACCEPTED =
  '.mp3,.wav,.flac,.m4a,.mp4,.m4v,.mov,audio/mpeg,audio/wav,audio/flac,audio/mp4,audio/x-m4a,video/mp4,video/quicktime';

export function ImportButton({
  className = '',
  tone = 'primary',
}: {
  className?: string;
  tone?: 'primary' | 'quiet';
}) {
  const input = useRef<HTMLInputElement>(null);
  const importing = useApp((s) => s.importing);
  const importFiles = useApp((s) => s.importFiles);
  return (
    <>
      <input
        ref={input}
        type="file"
        accept={ACCEPTED}
        multiple
        hidden
        onChange={(event) => {
          void importFiles([...(event.target.files ?? [])]);
          event.target.value = ''; // allow choosing the same file again
        }}
      />
      <Button
        tone={tone}
        className={className}
        disabled={importing !== null}
        onClick={() => input.current?.click()}
      >
        {importing ? <LoaderCircle size={15} className="animate-spin" /> : <Plus size={15} />}
        {importing ? 'Importing' : 'Import recording'}
      </Button>
    </>
  );
}
