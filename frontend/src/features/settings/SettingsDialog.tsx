import { Dialog } from '@/ui/Dialog';
import { Button } from '@/ui/controls';
import { useApp } from '@/store';
import { Account } from '@/features/review/Account';

const SHORTCUTS: [string, string][] = [
  ['Space', 'Play or pause'],
  ['← →', 'Previous or next bar'],
  ['- =', 'Slower or faster'],
  ['0', 'Normal speed'],
  ['L', 'Loop on or off'],
  ['[ ]', 'Set loop start or end here'],
  ['M', 'Mute the recording'],
  ['K', 'Metronome on or off'],
  ['T', 'Hear the written tab; mute the recording with M to hear it alone'],
  ['E', 'Correct notes in the tab: arrows select, digits write a fret, ⌫ removes'],
  ['⌥ arrows', 'While correcting: other string with the same pitch, or earlier and later'],
  ['⌘Z ⇧⌘Z', 'Undo or redo a correction'],
  ['V', 'Larger or smaller video'],
  ['Drag', 'On the waveform or across bars: loop that part'],
  ['⌥ drag', 'Loop without snapping to beats'],
  ['⌘ scroll', 'Zoom the timeline'],
];

export function SettingsDialog({ onClose }: { onClose: () => void }) {
  const health = useApp((s) => s.health);
  return (
    <Dialog title="Settings and shortcuts" onClose={onClose} className="w-[480px]">
      <h3 className="pt-1 pb-2 text-[12px] font-semibold text-muted">Shortcuts</h3>
      <dl className="grid grid-cols-[84px_1fr] gap-y-1.5">
        {SHORTCUTS.map(([keys, action]) => (
          <div key={keys} className="contents">
            <dt className="tabular text-[12px] text-brass">{keys}</dt>
            <dd className="text-muted">{action}</dd>
          </div>
        ))}
      </dl>
      <h3 className="pt-6 pb-2 text-[12px] font-semibold text-muted">ChatGPT, for the AI review</h3>
      <Account />
      <h3 className="pt-6 pb-2 text-[12px] font-semibold text-muted">Models on this Mac</h3>
      <ul className="flex flex-col gap-3">
        {health?.models.map((model) => (
          <li key={model.id}>
            <div className="flex justify-between gap-4">
              <span className="font-medium">{model.name}</span>
              <span className="text-[12px] text-faint">
                {model.installed
                  ? 'Ready offline'
                  : `Downloads on first use, ${Math.ceil(model.size_bytes / 1e6)} MB`}
              </span>
            </div>
            <p className="text-[12px] leading-snug text-muted">{model.description}</p>
            <p className="text-[12px] text-faint">Licence: {model.weights_license}</p>
          </li>
        ))}
      </ul>
      {health && !health.ffmpeg && (
        <p className="pt-4 text-alert">
          FFmpeg is missing, so recordings can’t be imported. Install it with: brew install ffmpeg
        </p>
      )}
      <div className="flex justify-end pt-5">
        <Button autoFocus onClick={onClose}>
          Done
        </Button>
      </div>
    </Dialog>
  );
}
