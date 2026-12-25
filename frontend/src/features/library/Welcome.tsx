import { useApp } from '@/store';
import { Rosace } from '@/ui/Rosace';
import { AddSong } from './AddSong';

/** What a first visit shows, and what a dragged file opens up. */
export function Welcome({ dragging }: { dragging: boolean }) {
  const importing = useApp((s) => s.importing !== null);
  const hasSongs = useApp((s) => s.songs.length > 0);
  return (
    <main className="grid min-h-0 flex-1 place-items-center overflow-y-auto p-8">
      <div
        className={`flex w-[380px] flex-col items-center text-center transition-transform duration-300 ${dragging ? 'scale-105' : ''}`}
      >
        <Rosace size={148} waiting={importing || dragging} />
        <h2 className="pt-7 font-display text-[34px] leading-[1.1] tracking-[-0.02em] text-balance">
          {dragging
            ? 'Let go to add it'
            : importing
              ? 'Adding your song'
              : hasSongs
                ? 'What shall we play?'
                : 'Play any song you love'}
        </h2>
        <p className="pt-3 pb-7 text-[15px] leading-relaxed text-pretty text-muted">
          Add a song and Rosace finds its chords. Everything stays on this Mac.
        </p>
        <div className="w-full">
          <AddSong />
        </div>
      </div>
    </main>
  );
}
