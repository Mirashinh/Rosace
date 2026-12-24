import { ArrowRight } from 'lucide-react';
import { useState } from 'react';
import { IconButton } from '../../lib/ui';
import { useApp } from '../../services/store';

/** Paste a YouTube link, press Enter. */
export function LinkImport({ className = '' }: { className?: string }) {
  const importing = useApp((s) => s.importing !== null);
  const importLink = useApp((s) => s.importLink);
  const [link, setLink] = useState('');
  return (
    <form
      className={`relative ${className}`}
      onSubmit={(event) => {
        event.preventDefault();
        if (!link.trim() || importing) return;
        void importLink(link).then((worked) => worked && setLink(''));
      }}
    >
      <input
        type="text"
        inputMode="url"
        spellCheck={false}
        aria-label="YouTube link"
        placeholder="Paste a YouTube link"
        title="Only import videos you have the right to use"
        value={link}
        disabled={importing}
        onChange={(event) => setLink(event.target.value)}
        className="h-8 w-full rounded-control border border-line bg-night pr-8 pl-2.5 outline-none select-text placeholder:text-faint focus:border-brass disabled:opacity-45"
      />
      <IconButton
        type="submit"
        label="Import from YouTube"
        disabled={importing || !link.trim()}
        className="absolute top-0.5 right-0.5"
      >
        <ArrowRight size={14} />
      </IconButton>
    </form>
  );
}
