import { ChevronRight } from 'lucide-react';
import type { ReactNode } from 'react';
import { useApp } from '@/store';
import { Dialog } from '@/ui/Dialog';
import { Account } from '../review/Account';
import { PhoneAccess } from './PhoneAccess';

const SHORTCUTS: [string, string][] = [
  ['Space', 'Play or pause'],
  ['← →', 'Previous or next bar'],
  ['− =', 'Slower or faster'],
  ['0', 'Normal speed'],
  ['L', 'Loop on or off'],
  ['[ ]', 'Start or end the loop here'],
  ['M', 'Mute the song'],
  ['K', 'Metronome'],
  ['V', 'Larger or smaller video'],
  ['T', 'Play the written tab with the song'],
  ['E', 'Edit the tab'],
  ['Drag', 'Across bars or the waveform: loop that part'],
  ['⌘ scroll', 'Zoom the waveform'],
];

const EDITING: [string, string][] = [
  ['0–9', 'Write a fret'],
  ['Arrows', 'Go to another string or moment'],
  ['⌥ arrows', 'Move the note: other string, earlier or later'],
  ['⌫', 'Remove the note'],
  ['⌘C ⌘V', 'Copy a bar and paste it over another'],
  ['⌘Z ⇧⌘Z', 'Undo and redo'],
];

export function SettingsDialog({ onClose }: { onClose: () => void }) {
  const health = useApp((s) => s.health);
  return (
    <Dialog title="Settings" onClose={onClose} className="w-[500px]">
      {health && !health.ffmpeg && (
        <p role="alert" className="mb-4 rounded-control bg-rose-mist p-3 text-alert">
          FFmpeg is missing, so songs can’t be added. Install it with: brew install ffmpeg
        </p>
      )}
      <div className="flex flex-col divide-y divide-line">
        <Section title="Shortcuts" open>
          <Keys list={SHORTCUTS} />
        </Section>
        <Section title="Editing a tab">
          <Keys list={EDITING} />
        </Section>
        <Section title="iPhone">
          <PhoneAccess />
        </Section>
        <Section title="ChatGPT, for the optional review of a tab">
          <Account />
        </Section>
        <Section title="Models on this Mac">
          <ul className="flex flex-col gap-3.5">
            {health?.models.map((model) => (
              <li key={model.id}>
                <div className="flex justify-between gap-4">
                  <span className="font-medium">{model.name}</span>
                  <span className="text-[12px] whitespace-nowrap text-faint">
                    {model.installed ? 'Ready' : `${Math.ceil(model.size_bytes / 1e6)} MB, on first use`}
                  </span>
                </div>
                <p className="text-[12px] leading-snug text-muted">{model.description}</p>
                <p className="text-[12px] text-faint">Licence: {model.weights_license}</p>
              </li>
            ))}
          </ul>
        </Section>
      </div>
      <p className="pt-4 text-center text-[12px] text-faint">
        Rosace {health?.version}. Your songs stay on this Mac, and on the iPhones you connect.
      </p>
    </Dialog>
  );
}

function Section({ title, open, children }: { title: string; open?: boolean; children: ReactNode }) {
  return (
    <details open={open} className="group">
      <summary className="flex h-11 items-center justify-between font-medium">
        {title}
        <ChevronRight size={15} className="text-faint transition-transform group-open:rotate-90" />
      </summary>
      <div className="pb-4">{children}</div>
    </details>
  );
}

function Keys({ list }: { list: [string, string][] }) {
  return (
    <dl className="grid grid-cols-[88px_1fr] gap-y-2">
      {list.map(([keys, action]) => (
        <div key={keys} className="contents">
          <dt className="font-medium text-rose">{keys}</dt>
          <dd className="text-muted">{action}</dd>
        </div>
      ))}
    </dl>
  );
}
