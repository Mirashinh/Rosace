import type { Note } from '../audio/engine';
import type { TabAnalysis } from '../types/music';

/** What the written tab sounds like. A tied note is one longer note. */
export function tabNotes(tab: TabAnalysis): Note[] {
  const notes: Note[] = [];
  const last = new Map<number, Note>(); // string -> the note on it
  for (const bar of tab.bars) {
    bar.content.forEach((column, i) => {
      const end = bar.content[i + 1]?.start ?? bar.end;
      for (const { string, fret, tied } of column.notes) {
        const pitch = tab.tuning[string - 1]! + tab.capo + fret;
        const held = last.get(string);
        if (tied && held?.pitch === pitch) {
          held.duration = end - held.time;
          continue;
        }
        const note = { time: column.start, duration: end - column.start, pitch };
        last.set(string, note);
        notes.push(note);
      }
    });
  }
  return notes;
}
