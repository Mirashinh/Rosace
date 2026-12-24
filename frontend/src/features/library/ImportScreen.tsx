import { useApp } from '../../services/store';
import { ImportButton } from './ImportButton';
import { LinkImport } from './LinkImport';

/** Six strings that open up when a file hovers over the window. */
export function ImportScreen({ dragging }: { dragging: boolean }) {
  const importing = useApp((s) => s.importing);
  const hasSongs = useApp((s) => s.songs.length > 0);
  return (
    <main className="relative grid min-w-0 flex-1 place-items-center overflow-hidden">
      <svg
        aria-hidden
        viewBox="0 0 1000 400"
        preserveAspectRatio="none"
        className="absolute inset-0 h-full w-full"
      >
        {[0, 1, 2, 3, 4, 5].map((i) => {
          const y = 75 + i * 50;
          const bend = dragging ? (i < 3 ? -1 : 1) * (70 - Math.abs(i - 2.5) * 12) : 0;
          return (
            <path
              key={i}
              d={`M0 ${y} Q500 ${y + bend} 1000 ${y}`}
              fill="none"
              vectorEffect="non-scaling-stroke"
              stroke={dragging ? 'var(--color-brass)' : 'var(--color-line)'}
              strokeWidth={1 + i * 0.35}
              style={{ transition: 'd 260ms cubic-bezier(.2,.9,.3,1.2), stroke 160ms' }}
            />
          );
        })}
      </svg>
      <div className="relative max-w-[430px] bg-night px-8 py-7 text-center">
        <h2 className="text-[22px] leading-tight font-semibold tracking-[-0.015em]">
          {dragging
            ? 'Let go to import'
            : importing
              ? 'Importing'
              : hasSongs
                ? 'Choose a song, or drop in a new one'
                : 'Drop in a song to practice'}
        </h2>
        <p className="mx-auto max-w-[350px] pt-2.5 pb-5 leading-relaxed text-muted">
          {importing
            ? `${importing.name}: ${importing.stage.toLowerCase()}`
            : 'Slow it down without changing pitch, loop the hard parts, and follow the chords. MP3, WAV, FLAC, M4A or MP4. Your recordings never leave this Mac.'}
        </p>
        <ImportButton />
        <LinkImport className="mx-auto mt-3 w-[300px]" />
        <p className="pt-2 text-[12px] text-faint">Only import videos you have the right to use.</p>
      </div>
    </main>
  );
}
