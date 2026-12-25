import { ArrowLeft, ArrowRight, ClipboardPaste, Copy, Redo2, Trash2, Undo2 } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import type { TabAnalysis } from '@/api/types';
import { pitchName } from '@/music/alphatex';
import {
  changeString,
  changeTime,
  copyBar,
  highestFret,
  moveToString,
  neighbour,
  noteAt,
  pasteBar,
  pitchAt,
  removeNote,
  setFret,
  type CopiedBar,
  type Edited,
  type Spot,
} from '@/music/corrections';
import { engine, useApp } from '@/store';
import { Button, IconButton } from '@/ui/controls';
import { Neck } from './Neck';

const SAME_NUMBER = 900; // ms between the digits of one fret

interface Props {
  tab: TabAnalysis;
  spot: Spot | null;
  onSelect: (spot: Spot | null) => void;
  onClose: () => void;
}

/** Everything that can be done with the selected place: on the neck, with buttons, with keys. */
export function TabEditor({ tab, spot, onSelect, onClose }: Props) {
  const undoable = useApp((s) => s.undoable.length > 0);
  const redoable = useApp((s) => s.redoable.length > 0);
  const { correct, undo, redo } = useApp.getState();
  const [copied, setCopied] = useState<CopiedBar | null>(null);
  const typed = useRef({ fret: 0, at: -Infinity, where: '' });

  /** Decided on the tab as it is when earlier edits are saved. You hear what you wrote. */
  const edit = (how: (tab: TabAnalysis, spot: Spot) => Edited, join = false) => {
    if (!spot) return;
    void correct((now) => {
      const edited = how(now, spot);
      if (edited) onSelect(edited.spot);
      return edited?.corrections ?? null;
    }, join);
  };
  const write = (at: Spot, fret: number, join = false) => {
    if (fret > highestFret(tab)) return;
    if (!engine.state.playing) engine.pluck(pitchAt(tab, at.string, fret));
    edit((now) => setFret(now, at, fret), join);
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
    write(spot, fret, second);
  };
  /** A finger on the neck: take the note away, play the same pitch here, or write a new one. */
  const press = (string: number, fret: number) => {
    if (!spot) return;
    const at = { ...spot, string };
    const selected = noteAt(tab, spot);
    if (noteAt(tab, at)?.fret === fret) {
      edit((now) => removeNote(now, at));
    } else if (
      selected &&
      !noteAt(tab, at) &&
      pitchAt(tab, string, fret) === pitchAt(tab, selected.string, selected.fret)
    ) {
      edit((now, from) => moveToString(now, from, string));
    } else {
      onSelect(at);
      write(at, fret);
    }
  };
  const paste = () => {
    if (copied && spot) void correct((now) => pasteBar(now, spot.bar, copied));
  };
  const step = (up: boolean | null, later?: boolean) => {
    if (!spot) return;
    if (up === null) onSelect(neighbour(tab, spot, later!) ?? spot);
    else onSelect({ ...spot, string: Math.min(Math.max(spot.string + (up ? -1 : 1), 1), 6) });
  };

  const keys = (event: KeyboardEvent) => {
    const target = event.target as HTMLElement;
    if (target.matches('input, textarea, select') || document.querySelector('dialog[open]')) return;
    const { key, altKey, shiftKey } = event;
    const commands: Record<string, () => unknown> = {
      z: shiftKey ? redo : undo,
      c: () => spot && setCopied(copyBar(tab, spot.bar)),
      v: paste,
    };
    let action: (() => unknown) | undefined;
    if (event.metaKey || event.ctrlKey) action = commands[key.toLowerCase()];
    else if (key === 'Escape') action = () => (spot ? onSelect(null) : onClose());
    else if (!spot) return;
    else if (/^\d$/.test(key)) action = () => type(Number(key));
    else if (key === 'Backspace' || key === 'Delete') action = () => edit(removeNote);
    else if (key === 'ArrowUp' || key === 'ArrowDown') {
      const up = key === 'ArrowUp';
      action = () => (altKey ? edit((now, at) => changeString(now, at, up)) : step(up));
    } else if (key === 'ArrowLeft' || key === 'ArrowRight') {
      const later = key === 'ArrowRight';
      action = () => (altKey ? edit((now, at) => changeTime(now, at, later)) : step(null, later));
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
    <section
      aria-label="Edit the tab"
      className="mx-6 mb-3 shrink-0 rounded-card bg-card px-4 pt-2.5 pb-1 shadow-(--shadow-float)"
    >
      <div className="flex h-9 items-center gap-0.5">
        <p className="mr-auto truncate pl-1 text-muted">
          {spot ? (
            <>
              Bar {tab.bars[spot.bar]?.number}, string {spot.string}
              {note && (
                <span className="font-medium text-ink">
                  {' '}
                  · fret {note.fret}, {pitchName(pitchAt(tab, note.string, note.fret))}
                </span>
              )}
            </>
          ) : (
            'Click a place in the tab, then the fret on the neck. Drag a note to move it.'
          )}
        </p>
        <IconButton label="Earlier" shortcut="⌥←" disabled={!note} onClick={() => edit((now, at) => changeTime(now, at, false))}>
          <ArrowLeft size={16} />
        </IconButton>
        <IconButton label="Later" shortcut="⌥→" disabled={!note} onClick={() => edit((now, at) => changeTime(now, at, true))}>
          <ArrowRight size={16} />
        </IconButton>
        <IconButton label="Remove this note" shortcut="⌫" disabled={!note} onClick={() => edit(removeNote)}>
          <Trash2 size={16} />
        </IconButton>
        <span aria-hidden className="mx-1.5 h-4 w-px bg-line" />
        <IconButton label="Copy this bar" shortcut="⌘C" disabled={!spot} onClick={() => spot && setCopied(copyBar(tab, spot.bar))}>
          <Copy size={15} />
        </IconButton>
        <IconButton label="Paste over this bar" shortcut="⌘V" disabled={!spot || !copied} onClick={paste}>
          <ClipboardPaste size={16} />
        </IconButton>
        <span aria-hidden className="mx-1.5 h-4 w-px bg-line" />
        <IconButton label="Undo" shortcut="⌘Z" disabled={!undoable} onClick={() => void undo()}>
          <Undo2 size={16} />
        </IconButton>
        <IconButton label="Redo" shortcut="⇧⌘Z" disabled={!redoable} onClick={() => void redo()}>
          <Redo2 size={16} />
        </IconButton>
        <Button tone="primary" size="small" className="ml-2" onClick={onClose}>
          Done
        </Button>
      </div>
      {spot && <Neck tab={tab} spot={spot} onPress={press} />}
    </section>
  );
}
