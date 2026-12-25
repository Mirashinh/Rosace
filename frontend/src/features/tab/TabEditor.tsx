import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Minus, Plus, Redo2, Trash2, Undo2 } from 'lucide-react';
import { useEffect, useRef } from 'react';
import {
  changeString,
  changeTime,
  highestFret,
  neighbour,
  noteAt,
  pitchAt,
  removeNote,
  setFret,
  type Edited,
  type Spot,
} from '../../lib/corrections';
import { pitchName } from '../../lib/alphatex';
import { Button, IconButton } from '../../lib/ui';
import { useApp } from '../../services/store';
import type { TabAnalysis } from '../../types/music';

const SAME_NUMBER = 900; // ms between the digits of one fret

interface Props {
  tab: TabAnalysis;
  spot: Spot | null;
  onSelect: (spot: Spot | null) => void;
  onClose: () => void;
}

/** What can be done with the selected place, with buttons and with the keyboard. */
export function TabEditor({ tab, spot, onSelect, onClose }: Props) {
  const undoable = useApp((s) => s.undoable.length > 0);
  const redoable = useApp((s) => s.redoable.length > 0);
  const { correct, undo, redo } = useApp.getState();
  const typed = useRef({ fret: 0, at: -Infinity, where: '' });

  /** Decided on the tab as it is when earlier edits are saved. */
  const edit = (how: (tab: TabAnalysis, spot: Spot) => Edited, join = false) => {
    if (!spot) return;
    void correct((now) => {
      const edited = how(now, spot);
      if (edited) onSelect(edited.spot);
      return edited?.corrections ?? null;
    }, join);
  };
  const type = (digit: number) => {
    if (!spot) return;
    const where = `${spot.bar}.${spot.tick}.${spot.string}`;
    const before = typed.current;
    const both = before.fret * 10 + digit;
    const second =
      before.where === where && performance.now() - before.at < SAME_NUMBER && both <= highestFret(tab);
    const fret = second ? both : digit;
    typed.current = { fret, at: performance.now(), where };
    edit((now, at) => setFret(now, at, fret), second);
  };
  const string = (up: boolean) => {
    const next = spot && spot.string + (up ? -1 : 1);
    if (spot && next && next >= 1 && next <= 6) onSelect({ ...spot, string: next });
  };
  const step = (later: boolean) => spot && onSelect(neighbour(tab, spot, later) ?? spot);
  const semitone = (by: number) =>
    edit((now, at) => {
      const there = noteAt(now, at);
      return there && setFret(now, at, there.fret + by);
    });

  const keys = (event: KeyboardEvent) => {
    const target = event.target as HTMLElement;
    if (target.matches('input, textarea') || document.querySelector('dialog[open]')) return;
    const { key, altKey, shiftKey } = event;
    const command = event.metaKey || event.ctrlKey;
    let action: (() => unknown) | null | undefined;
    if (command) action = key.toLowerCase() === 'z' ? (shiftKey ? redo : undo) : null;
    else if (key === 'Escape') action = () => (spot ? onSelect(null) : onClose());
    else if (!spot) return;
    else if (/^\d$/.test(key)) action = () => type(Number(key));
    else if (key === 'Backspace' || key === 'Delete') action = () => edit(removeNote);
    else if (key === 'ArrowUp' || key === 'ArrowDown') {
      const up = key === 'ArrowUp';
      action = () => (altKey ? edit((now, at) => changeString(now, at, up)) : string(up));
    } else if (key === 'ArrowLeft' || key === 'ArrowRight') {
      const later = key === 'ArrowRight';
      action = () => (altKey ? edit((now, at) => changeTime(now, at, later)) : step(later));
    }
    if (!action) return;
    // Before the shortcuts of the app, which use some of the same keys.
    event.preventDefault();
    event.stopImmediatePropagation();
    action();
  };
  useEffect(() => {
    window.addEventListener('keydown', keys, { capture: true });
    return () => window.removeEventListener('keydown', keys, { capture: true });
  });

  const note = spot && noteAt(tab, spot);
  return (
    <div className="flex min-w-0 items-center gap-3">
      <p className="truncate">
        {!spot ? (
          'Click a note, or a free place on a string, and type its fret'
        ) : (
          <>
            Bar {tab.bars[spot.bar]?.number}, string {spot.string}
            {note ? (
              <>
                : <span className="text-ink">fret {note.fret}</span> (
                {pitchName(pitchAt(tab, note.string, note.fret))})
              </>
            ) : (
              ': type a fret to add a note'
            )}
          </>
        )}
      </p>
      <div className="flex shrink-0 items-center gap-0.5">
        <IconButton label="One fret lower" disabled={!note || note.fret === 0} onClick={() => semitone(-1)}>
          <Minus size={14} />
        </IconButton>
        <IconButton
          label="One fret higher"
          disabled={!note || note.fret >= highestFret(tab)}
          onClick={() => semitone(1)}
        >
          <Plus size={14} />
        </IconButton>
        <IconButton
          label="Same pitch on a higher string"
          shortcut="⌥↑"
          disabled={!note}
          onClick={() => edit((now, at) => changeString(now, at, true))}
        >
          <ArrowUp size={14} />
        </IconButton>
        <IconButton
          label="Same pitch on a lower string"
          shortcut="⌥↓"
          disabled={!note}
          onClick={() => edit((now, at) => changeString(now, at, false))}
        >
          <ArrowDown size={14} />
        </IconButton>
        <IconButton
          label="Earlier"
          shortcut="⌥←"
          disabled={!note}
          onClick={() => edit((now, at) => changeTime(now, at, false))}
        >
          <ArrowLeft size={14} />
        </IconButton>
        <IconButton
          label="Later"
          shortcut="⌥→"
          disabled={!note}
          onClick={() => edit((now, at) => changeTime(now, at, true))}
        >
          <ArrowRight size={14} />
        </IconButton>
        <IconButton label="Remove this note" shortcut="⌫" disabled={!note} onClick={() => edit(removeNote)}>
          <Trash2 size={14} />
        </IconButton>
        <span aria-hidden className="mx-1.5 h-4 w-px bg-line" />
        <IconButton label="Undo" shortcut="⌘Z" disabled={!undoable} onClick={() => void undo()}>
          <Undo2 size={14} />
        </IconButton>
        <IconButton label="Redo" shortcut="⇧⌘Z" disabled={!redoable} onClick={() => void redo()}>
          <Redo2 size={14} />
        </IconButton>
      </div>
      {tab.corrections.length > 0 && (
        <Button
          className="h-6 shrink-0 px-2 text-[12px]"
          title="Back to what the models heard. Undo brings your corrections back."
          onClick={() => void correct(() => [])}
        >
          Remove all {tab.corrections.length}
        </Button>
      )}
    </div>
  );
}
