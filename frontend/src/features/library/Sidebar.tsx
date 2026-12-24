import { Settings, Trash2, X } from 'lucide-react';
import { useState } from 'react';
import { formatTime } from '../../lib/time';
import { IconButton, Meter, SectionTitle } from '../../lib/ui';
import { isBusy, useApp } from '../../services/store';
import type { AnalysisKind, Song } from '../../types/music';
import { ConfirmDelete } from './ConfirmDelete';
import { ImportButton } from './ImportButton';
import { LinkImport } from './LinkImport';

const recent = (song: Song) => song.last_opened_at ?? song.created_at;

export function Sidebar({ onSettings }: { onSettings: () => void }) {
  const songs = useApp((s) => s.songs);
  const importing = useApp((s) => s.importing);
  const [deleting, setDeleting] = useState<Song | null>(null);
  // Sorted when songs load, so the list does not jump around while you click.
  const sorted = [...songs].sort((a, b) => recent(b) - recent(a));

  return (
    <aside className="flex min-h-0 flex-col border-r border-line bg-surface">
      <div className="flex h-14 shrink-0 items-center gap-2.5 px-4">
        <img src="/icon.svg" alt="" className="size-[22px]" />
        <h1 className="text-[15px] font-semibold tracking-[-0.01em]">GuitarAI</h1>
      </div>
      <div className="px-3 pb-4">
        <ImportButton tone="quiet" className="w-full" />
        <LinkImport className="mt-2" />
      </div>
      <div className="flex items-baseline justify-between px-4 pb-1.5">
        <SectionTitle>Library</SectionTitle>
        <span className="tabular text-[11px] text-faint">{songs.length || ''}</span>
      </div>
      <ul className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
        {importing && (
          <li className="relative py-2 pr-9 pl-2.5 text-muted" aria-live="polite">
            <span className="block truncate">{importing.name}</span>
            <span className="block truncate pb-1.5 text-[12px] text-faint">
              {importing.stage}
              {importing.progress !== null && ` ${Math.round(importing.progress * 100)}%`}
            </span>
            <Meter value={importing.progress} />
            {importing.cancel && (
              <IconButton
                label="Cancel import"
                onClick={importing.cancel}
                className="absolute top-2 right-1"
              >
                <X size={14} />
              </IconButton>
            )}
          </li>
        )}
        {sorted.map((song) => (
          <SongRow key={song.id} song={song} onDelete={() => setDeleting(song)} />
        ))}
        {songs.length === 0 && !importing && (
          <li className="px-2 py-1 text-[12px] leading-relaxed text-faint">
            Recordings you import are kept here, on this Mac.
          </li>
        )}
      </ul>
      <div className="border-t border-line p-2">
        <button
          type="button"
          onClick={onSettings}
          className="flex h-8 w-full items-center gap-2 rounded-control px-2 text-muted transition-colors hover:bg-raised hover:text-ink"
        >
          <Settings size={15} /> Settings and shortcuts
        </button>
      </div>
      {deleting && <ConfirmDelete song={deleting} onClose={() => setDeleting(null)} />}
    </aside>
  );
}

function SongRow({ song, onDelete }: { song: Song; onDelete: () => void }) {
  const current = useApp((s) => s.song?.id === song.id);
  const busy = useApp((s) => current && Object.values(s.jobs).some(isBusy));
  const open = useApp((s) => s.openSong);
  const done = ['beats', 'chords'].filter((kind) => song.analyzed.includes(kind as AnalysisKind));
  const status = busy
    ? 'Analyzing'
    : done.length === 2
      ? 'Analyzed'
      : done.length === 1
        ? 'Partly analyzed'
        : null;
  return (
    <li className="group relative">
      <button
        type="button"
        aria-current={current || undefined}
        onClick={() => void open(song.id)}
        className={`w-full rounded-control py-1.5 pr-8 pl-2.5 text-left transition-colors ${
          current ? 'bg-raised' : 'hover:bg-raised/60'
        }`}
      >
        <span className={`block truncate ${current ? 'font-semibold' : ''}`}>{song.title}</span>
        <span className="flex gap-2 truncate text-[12px] text-faint">
          <span className="tabular text-[11px] leading-[17px]">{formatTime(song.duration, 0)}</span>
          {status && <span className={busy ? 'text-brass' : ''}>{status}</span>}
          {song.artist && <span className="truncate">{song.artist}</span>}
        </span>
      </button>
      <IconButton
        label={`Delete ${song.title}`}
        onClick={onDelete}
        className="absolute top-2 right-1 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
      >
        <Trash2 size={14} />
      </IconButton>
    </li>
  );
}
