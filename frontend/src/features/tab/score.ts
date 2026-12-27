import * as alphaTab from '@coderline/alphatab';
import bravura from '@coderline/alphatab/font/Bravura.woff2?url';
import { token } from '@/ui/useScheme';
import { columnTicks } from '@/music/corrections';
import type { WrittenTab } from '@/api/types';

/** The only file that knows alphaTab, besides the view that hosts it. Loaded when a tab is shown. */
type Score = alphaTab.model.Score;

/** A colour token as alphaTab wants it. */
function color(name: string, alpha = 255): alphaTab.model.Color {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(token(name).slice(i, i + 2), 16));
  return new alphaTab.model.Color(r!, g!, b!, alpha);
}

export function makeSettings(): alphaTab.Settings {
  const settings = new alphaTab.Settings();
  settings.core.useWorkers = false; // one guitar part renders in a fraction of a second
  settings.core.enableLazyLoading = false;
  settings.core.includeNoteBounds = true; // to know where the strings are drawn
  settings.core.smuflFontSources = new Map([[alphaTab.FontFileFormat.Woff2, bravura]]);
  settings.player.playerMode = alphaTab.PlayerMode.Disabled; // our engine plays the recording
  settings.display.layoutMode = alphaTab.LayoutMode.Page;
  settings.display.staveProfile = alphaTab.StaveProfile.Tab;
  settings.display.padding = [8, 16, 8, 24];
  settings.notation.rhythmMode = alphaTab.TabRhythmMode.ShowWithBars;
  for (const element of [
    alphaTab.NotationElement.ScoreTitle,
    alphaTab.NotationElement.ScoreArtist,
    alphaTab.NotationElement.GuitarTuning,
    alphaTab.NotationElement.TrackNames,
    alphaTab.NotationElement.ChordDiagrams,
    alphaTab.NotationElement.EffectCapo, // said above the tab
    alphaTab.NotationElement.EffectTempo,
    alphaTab.NotationElement.EffectDynamics,
    alphaTab.NotationElement.BarNumber, // drawn by us, to match the chord grid
  ]) {
    settings.notation.elements.set(element, false);
  }
  const look = settings.display.resources;
  // alphaTab's name is drawn in this colour too, and its licence asks that it stays visible.
  look.staffLineColor = color('faint', 190);
  look.barSeparatorColor = color('faint');
  look.barNumberColor = color('faint');
  look.mainGlyphColor = color('ink');
  look.secondaryGlyphColor = color('faint');
  look.scoreInfoColor = color('ink');
  const chord = alphaTab.model.Font.withFamilyList(['-apple-system', 'sans-serif'], 13);
  chord.weight = alphaTab.model.FontWeight.Bold;
  look.elementFonts.set(alphaTab.NotationElement.EffectChordNames, chord);
  return settings;
}

export function readScore(tex: string, tab: WrittenTab, settings: alphaTab.Settings): Score {
  const importer = new alphaTab.importer.AlphaTexImporter();
  importer.initFromString(tex, settings);
  const score = importer.readScore();
  const bars = score.tracks[0]!.staves[0]!.bars;
  const [corrected, reviewed, unsure] = [color('corrected'), color('reviewed'), color('faint')];
  tab.bars.forEach((bar, i) =>
    bar.content.forEach((column, j) => {
      const beat = bars[i]?.voices[0]!.beats[j];
      for (const note of beat?.notes ?? []) {
        // alphaTab counts strings from the low E.
        const ours = column.notes.find((n) => n.string === 7 - note.string);
        const shade =
          ours?.correction != null
            ? corrected
            : ours?.review
              ? reviewed
              : ours?.sure === false
                ? unsure
                : null;
        if (!shade) continue;
        note.style = new alphaTab.model.NoteStyle();
        note.style.colors.set(alphaTab.model.NoteSubElement.GuitarTabFretNumber, shade);
      }
    }),
  );
  return score;
}

export function createView(host: HTMLElement, settings: alphaTab.Settings): alphaTab.AlphaTabApi {
  return new alphaTab.AlphaTabApi(host, settings);
}

export function toGuitarPro(score: Score, settings: alphaTab.Settings): Uint8Array<ArrayBuffer> {
  return new Uint8Array(new alphaTab.exporter.Gp7Exporter().export(score, settings));
}

/** Where a column of the tab is drawn, in pixels from the top left of the music. */
export interface Place {
  start: number;
  bar: number;
  tick: number;
  x: number;
}

export interface BarBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** How the strings of every bar are drawn: string s is at `top + (s - 1) * gap`. */
export interface Strings {
  gap: number;
  top: number[];
}

/** Called after drawing: the places of all columns, and the box of every bar. */
export function readLayout(api: alphaTab.AlphaTabApi, score: Score, tab: WrittenTab) {
  const lookup = api.boundsLookup;
  const bars = score.tracks[0]!.staves[0]!.bars;
  const places: Place[] = [];
  const boxes: BarBox[] = [];
  const heads: { bar: number; string: number; y: number }[] = [];
  tab.bars.forEach((bar, i) => {
    const box = lookup?.findMasterBarByIndex(i)?.visualBounds;
    if (!box) return;
    boxes[i] = { x: box.x, y: box.y, width: box.w, height: box.h };
    const ticks = columnTicks(bar);
    bar.content.forEach((column, j) => {
      const beat = bars[i]?.voices[0]!.beats[j];
      const bounds = beat && lookup?.findBeat(beat);
      if (!bounds) return;
      places.push({ start: column.start, bar: i, tick: ticks[j]!, x: bounds.onNotesX });
      for (const { note, noteHeadBounds: head } of bounds.notes ?? [])
        heads.push({ bar: i, string: 7 - note.string, y: head.y + head.h / 2 });
    });
  });
  return { places, boxes, strings: findStrings(boxes, heads) };
}

/** alphaTab tells where notes are, not where strings are. Two notes of a chord give the distance. */
function findStrings(
  boxes: BarBox[],
  heads: { bar: number; string: number; y: number }[],
): Strings | null {
  const gaps = heads.flatMap((a, i) => {
    const b = heads[i + 1];
    return b && b.bar === a.bar && b.string !== a.string ? [(b.y - a.y) / (b.string - a.string)] : [];
  });
  if (!gaps.length) return null;
  const gap = median(gaps);
  // Bars on one line share their strings. A line without notes looks like the others.
  const lines = new Map<number, number[]>();
  for (const { bar, string, y } of heads) {
    const line = boxes[bar]!.y;
    lines.set(line, [...(lines.get(line) ?? []), y - (string - 1) * gap - line]);
  }
  const usual = median([...lines.values()].flat());
  const top = boxes.map(({ y }) => y + (lines.has(y) ? median(lines.get(y)!) : usual));
  return { gap, top };
}

const median = (values: number[]) => values.sort((a, b) => a - b)[values.length >> 1]!;
