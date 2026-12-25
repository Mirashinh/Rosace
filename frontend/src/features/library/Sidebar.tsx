import { LoaderCircle, Plus, Settings, Trash2 } from 'lucide-react';
import { useState } from 'react';
import type { Song } from '@/api/types';
import { formatTime } from '@/music/time';
import { isBusy, useApp } from '@/store';
import { Button, IconButton, Meter, SectionTitle } from '@/ui/controls';
import { Rosace } from '@/ui/Rosace';
import { ConfirmDelete } from './ConfirmDelete';

const recent = (song: Song) => song.last_opened_at ?? song.created_at;

export function Sidebar({ onAdd, onSettings }: { onAdd: () => void; onSettings: () => void }) {
  const songs = useApp((s) => s.songs);
  const importing = useApp((s) => s.importing);
  const [deleting, setDeleting] = useState<Song | null>(null);
  // Sorted when songs load, so the list does not jump around while you click.
  const sorted = [...songs].sort((a, b) => recent(b) - recent(a));

  return (
    <aside className="flex min-h-0 flex-col bg-sidebar">
      <div className="flex h-[68px] shrink-0 items-center justify-between pr-3 pl-5">
        <h1 className="flex items-center gap-2.5 font-display text-[21px] tracking-[-0.02em]">
          <Rosace size={26} /> Rosace
        </h1>
        <IconButton label="Settings" onClick={onSettings}>
          <Settings size={17} />
        </IconButton>
      </div>
      <div className="px-4 pb-5">
        <Button tone="primary" className="w-full" onClick={onAdd}>
          <Plus size={16} strokeWidth={2.4} /> Add a song
        </Button>
      </div>
      <div className="px-5 pb-1.5">
        <SectionTitle>Songs</SectionTitle>
      </div>
      <ul className="min-h-0 flex-1 overflow-y-auto px-2.5 pb-3">
        {importing && (
          <li className="px-2.5 py-2" aria-live="polite">
            <span className="block truncate pb-1.5 text-muted">{importing.name}</span>
            <Meter value={importing.progress} />
          </li>
        )}
        {sorted.map((song) => (
          <SongRow key={song.id} song={song} onDelete={() => setDeleting(song)} />
        ))}
        {songs.length === 0 && !importing && (
          <li className="px-2.5 py-1 leading-relaxed text-faint">Your songs will appear here.</li>
        )}
      </ul>
      {deleting && <ConfirmDelete song={deleting} onClose={() => setDeleting(null)} />}
    </aside>
  );
}

function SongRow({ song, onDelete }: { song: Song; onDelete: () => void }) {
  const current = useApp((s) => s.song?.id === song.id);
  const busy = useApp((s) => current && Object.values(s.jobs).some(isBusy));
  const open = useApp((s) => s.openSong);
  return (
    <li className="group relative">
      <button
        type="button"
        aria-current={current || undefined}
        title={song.title}
        onClick={() => void open(song.id)}
        className={`w-full rounded-control py-2 pr-9 pl-2.5 text-left transition-colors ${
          current ? 'bg-rose-soft' : 'hover:bg-raised'
        }`}
      >
        <span className={`block truncate text-[13.5px] ${current ? 'font-semibold' : 'font-medium'}`}>
          {song.title}
        </span>
        <span className={`block truncate text-[12px] ${current ? 'text-muted' : 'text-faint'}`}>
          {song.artist && `${song.artist} · `}
          {formatTime(song.duration, 0)}
        </span>
      </button>
      {busy && (
        <LoaderCircle
          size={15}
          aria-label="Working on this song"
          className="absolute top-4 right-3 animate-spin text-rose group-hover:opacity-0"
        />
      )}
      <IconButton
        label={`Delete ${song.title}`}
        onClick={onDelete}
        className="absolute top-2 right-1 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
      >
        <Trash2 size={15} />
      </IconButton>
    </li>
  );
}
