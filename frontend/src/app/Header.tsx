import { SlidersHorizontal, Video } from 'lucide-react';
import { useState } from 'react';
import { useApp, type View } from '@/store';
import { IconButton, Segments, type Option } from '@/ui/controls';

const VIEWS: Option<View>[] = [
  { value: 'chords', label: 'Chords' },
  { value: 'tab', label: 'Tab', hint: 'The guitar part, note by note' },
];

export function Header() {
  const view = useApp((s) => s.view);
  const panelOpen = useApp((s) => s.panelOpen);
  const videoSize = useApp((s) => s.videoSize);
  const hasVideo = useApp((s) => s.song?.has_video);
  const { setView, setVideoSize, togglePanel } = useApp.getState();
  return (
    <header className="grid h-[68px] shrink-0 grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-4 px-6">
      <Title />
      <Segments label="View" options={VIEWS} value={view} onChange={setView} large />
      <div className="flex justify-end gap-1">
        {hasVideo && view === 'chords' && (
          <IconButton
            label={videoSize === 'hidden' ? 'Show video' : 'Hide video'}
            active={videoSize !== 'hidden'}
            onClick={() => setVideoSize(videoSize === 'hidden' ? 'small' : 'hidden')}
          >
            <Video size={18} />
          </IconButton>
        )}
        <IconButton label="Sound and guitar" active={panelOpen} onClick={togglePanel}>
          <SlidersHorizontal size={18} />
        </IconButton>
      </div>
    </header>
  );
}

function Title() {
  const song = useApp((s) => s.song)!;
  const update = useApp((s) => s.updateSong);
  const [editing, setEditing] = useState(false);

  if (editing) {
    return (
      <input
        autoFocus
        aria-label="Song title"
        defaultValue={song.title}
        maxLength={300}
        onFocus={(event) => event.target.select()}
        onBlur={(event) => {
          const title = event.target.value.trim();
          if (title && title !== song.title) void update(song.id, { title });
          setEditing(false);
        }}
        onKeyDown={(event) => {
          if (event.key === 'Escape') event.currentTarget.value = song.title;
          if (event.key === 'Enter' || event.key === 'Escape') event.currentTarget.blur();
        }}
        className="h-9 min-w-0 rounded-control bg-raised px-2.5 text-[16px] font-semibold outline-none select-text focus:ring-2 focus:ring-rose"
      />
    );
  }
  return (
    <button
      type="button"
      title={`${song.title}\nClick to rename`}
      onClick={() => setEditing(true)}
      className="-ml-2.5 max-w-full min-w-0 justify-self-start rounded-control px-2.5 py-1 text-left hover:bg-raised"
    >
      <span className="block truncate text-[16px] leading-tight font-semibold tracking-[-0.015em]">
        {song.title}
      </span>
      {song.artist && <span className="block truncate text-[12px] text-faint">{song.artist}</span>}
    </button>
  );
}
