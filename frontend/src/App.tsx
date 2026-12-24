import { X } from 'lucide-react';
import { useEffect, useState, type DragEvent } from 'react';
import { Workspace } from './features/chords/Workspace';
import { ImportScreen } from './features/library/ImportScreen';
import { Sidebar } from './features/library/Sidebar';
import { SidePanel } from './features/panel/SidePanel';
import { SettingsDialog } from './features/SettingsDialog';
import { Timeline } from './features/timeline/Timeline';
import { Transport } from './features/transport/Transport';
import { IconButton } from './lib/ui';
import { useApp } from './services/store';
import { useShortcuts } from './useShortcuts';

export function App() {
  const song = useApp((s) => s.song);
  const ready = useApp((s) => s.ready);
  const panelOpen = useApp((s) => s.panelOpen);
  const [settings, setSettings] = useState(false);
  const [dragging, setDragging] = useState(false);
  useEffect(() => useApp.getState().start(), []);
  useShortcuts();

  const hasFiles = (event: DragEvent) => event.dataTransfer.types.includes('Files');

  return (
    <div
      className="grid h-full min-w-[960px] grid-cols-[224px_minmax(0,1fr)]"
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
      <Sidebar onSettings={() => setSettings(true)} />
      <div className="flex min-h-0 min-w-0 flex-col">
        {song && !dragging ? (
          <>
            <Transport />
            <Timeline key={song.id} />
            <div className="flex min-h-0 flex-1">
              <Workspace />
              {panelOpen && <SidePanel />}
            </div>
          </>
        ) : (
          ready && <ImportScreen dragging={dragging} />
        )}
      </div>
      {settings && <SettingsDialog onClose={() => setSettings(false)} />}
      <Notices />
    </div>
  );
}

function Notices() {
  const notices = useApp((s) => s.notices);
  const dismiss = useApp((s) => s.dismiss);
  return (
    <div role="status" className="fixed bottom-4 left-1/2 z-10 flex -translate-x-1/2 flex-col gap-2">
      {notices.map(({ id, text, tone }) => (
        <div
          key={id}
          className="flex max-w-[520px] items-center gap-2 rounded-control border border-line bg-raised py-1.5 pr-1.5 pl-3.5 shadow-[0_8px_24px_rgb(0_0_0/0.45)]"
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
