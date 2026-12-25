import { Download, Ear, Minus, Pencil, Plus } from 'lucide-react';
import type { OriginalTab, TabAnalysis } from '@/api/types';
import { describeSetup } from '@/music/tunings';
import { useApp } from '@/store';
import { Button, IconButton } from '@/ui/controls';

const ZOOMS = [0.7, 0.8, 0.9, 1, 1.15, 1.3, 1.5];

interface Props {
  original?: OriginalTab;
  generated?: TabAnalysis;
  editing: boolean;
  onEdit: () => void;
  onSave: () => void;
}

export function TabToolbar({ original, generated, editing, onEdit, onSave }: Props) {
  const zoom = useApp((s) => s.tabZoom);
  const hearTab = useApp((s) => s.hearTab);
  const { setTabZoom, toggleHearTab } = useApp.getState();
  const step = (by: number) => {
    const at = ZOOMS.reduce((best, z, i) => (Math.abs(z - zoom) < Math.abs(ZOOMS[best]! - zoom) ? i : best), 0);
    setTabZoom(ZOOMS[Math.min(Math.max(at + by, 0), ZOOMS.length - 1)]!);
  };
  return (
    <div className="flex h-10 shrink-0 items-center gap-1 px-6 text-[12px]">
      <div className="mr-auto flex min-w-0 items-center gap-3 text-muted">
        {original && <Source original={original} />}
        {generated && <About tab={generated} />}
      </div>
      <IconButton label="Play the written tab" shortcut="T" active={hearTab} onClick={toggleHearTab}>
        <Ear size={16} />
      </IconButton>
      <IconButton label="Smaller" disabled={zoom <= ZOOMS[0]!} onClick={() => step(-1)}>
        <Minus size={16} />
      </IconButton>
      <IconButton label="Larger" disabled={zoom >= ZOOMS.at(-1)!} onClick={() => step(1)}>
        <Plus size={16} />
      </IconButton>
      <IconButton label="Save for Guitar Pro" onClick={onSave}>
        <Download size={16} />
      </IconButton>
      {generated && !editing && (
        <Button size="small" className="ml-1.5" title="Correct notes (E)" onClick={onEdit}>
          <Pencil size={13} /> Edit
        </Button>
      )}
    </div>
  );
}

function Source({ original: { source, clip, tab } }: { original: OriginalTab }) {
  return (
    <p className="truncate" title={`${clip}, licensed CC BY 4.0`}>
      <span className="font-medium text-ink">Original tab</span> from {source}, recorded string by string
      {tab.left_out > 0 && `. ${tab.left_out} notes are too fast to write`}
    </p>
  );
}

function About({ tab }: { tab: TabAnalysis }) {
  const { setCorrected, correct } = useApp.getState();
  const setup = describeSetup(tab.tuning_name, tab.capo);
  const about = setup ? setup[0]!.toUpperCase() + setup.slice(1) : 'A first draft by the computer';
  const count = tab.corrections.length;
  const pale = tab.reading !== 'reviewed' && tab.second !== null && tab.sure < tab.notes;
  return (
    <>
      <p className="truncate" title={`${tab.notes} notes${tab.left_out ? `, ${tab.left_out} that no hand can play here left out` : ''}`}>
        {about}
        {pale && '. Pale notes are less certain'}
        {tab.reading === 'reviewed' && (
          <>
            . <span className="text-reviewed">Green</span>: AI review
          </>
        )}
      </p>
      {count > 0 && (
        <span className="flex shrink-0 items-center gap-1">
          <button
            type="button"
            aria-pressed={tab.corrected}
            title={tab.corrected ? 'Show what the computer wrote' : 'Show your changes again'}
            onClick={() => void setCorrected(!tab.corrected)}
            className={`rounded-full px-2.5 py-1 font-medium ${tab.corrected ? 'bg-raised text-corrected' : 'text-faint line-through'}`}
          >
            {count} {count === 1 ? 'change' : 'changes'}
          </button>
          {tab.corrected && (
            <button
              type="button"
              title="Back to what the computer wrote. Undo brings your changes back."
              onClick={() => void correct(() => [])}
              className="rounded-full px-2 py-1 text-faint hover:bg-raised hover:text-ink"
            >
              Reset
            </button>
          )}
        </span>
      )}
    </>
  );
}
