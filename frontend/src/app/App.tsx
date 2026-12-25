import { X } from 'lucide-react';
import { useEffect, useState, type DragEvent } from 'react';
import { ChordsView } from '@/features/chords/ChordsView';
import { AddSongDialog } from '@/features/library/AddSong';
import { Sidebar } from '@/features/library/Sidebar';
import { Welcome } from '@/features/library/Welcome';
import { PlayerDock } from '@/features/player/PlayerDock';
import { SettingsDialog } from '@/features/settings/SettingsDialog';
import { SoundPanel } from '@/features/sound/SoundPanel';
import { TabPage } from '@/features/tab/TabPage';
import { startApp, useApp } from '@/store';
import { IconButton } from '@/ui/controls';
import { Header } from './Header';
import { useShortcuts } from './useShortcuts';

const hasFiles = (event: DragEvent) => event.dataTransfer.types.includes('Files');

export function App() {
  const song = useApp((s) => s.song);
  const ready = useApp((s) => s.ready);
  const view = useApp((s) => s.view);
  const panelOpen = useApp((s) => s.panelOpen);
  const [dialog, setDialog] = useState<'add' | 'settings' | null>(null);
  const [dragging, setDragging] = useState(false);
  useEffect(startApp, []);
  useShortcuts();

  return (
    <div
      className="grid h-full min-w-[880px] grid-cols-[244px_minmax(0,1fr)]"
      onDragOver={(event) => {
        if (!hasFiles(event)) return;
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(event) => {
        // Moving between children also fires this; only react to leaving the window.
        if (!event.relatedTarget) setDragging(false);
      }}
      onDrop={(event) => {
        if (!hasFiles(event)) return;
        event.preventDefault();
        setDragging(false);
        void useApp.getState().importFiles([...event.dataTransfer.files]);
      }}
    >
      <Sidebar onAdd={() => setDialog('add')} onSettings={() => setDialog('settings')} />
      <div className="flex min-h-0 min-w-0 flex-col">
        {song && !dragging ? (
          <>
            <Header />
            <div className="flex min-h-0 flex-1">
              {view === 'tab' ? <TabPage /> : <ChordsView />}
              {panelOpen && <SoundPanel />}
            </div>
            <PlayerDock key={song.id} />
          </>
        ) : (
          ready && <Welcome dragging={dragging} />
        )}
      </div>
      {dialog === 'add' && <AddSongDialog onClose={() => setDialog(null)} />}
      {dialog === 'settings' && <SettingsDialog onClose={() => setDialog(null)} />}
      <Notices />
    </div>
  );
}

function Notices() {
  const notices = useApp((s) => s.notices);
  const dismiss = useApp((s) => s.dismiss);
  return (
    <div role="status" className="fixed top-4 left-1/2 z-10 flex -translate-x-1/2 flex-col items-center gap-2">
      {notices.map(({ id, text, tone }) => (
        <div
          key={id}
          className="flex max-w-[520px] items-center gap-2 rounded-[18px] bg-card py-1.5 pr-1.5 pl-4 shadow-(--shadow-float)"
        >
          <span className={tone === 'error' ? 'text-alert' : ''}>{text}</span>
          <IconButton label="Dismiss" onClick={() => dismiss(id)}>
            <X size={14} />
          </IconButton>
        </div>
      ))}
    </div>
  );
}
