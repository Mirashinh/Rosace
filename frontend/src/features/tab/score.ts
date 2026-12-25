import * as alphaTab from '@coderline/alphatab';
import bravura from '@coderline/alphatab/font/Bravura.woff2?url';
import type { TabAnalysis } from '../../types/music';

/** The only file that knows alphaTab, besides the view that hosts it. Loaded when a tab is shown. */
type Score = alphaTab.model.Score;

const color = (r: number, g: number, b: number, a = 255) => new alphaTab.model.Color(r, g, b, a);
const INK = color(239, 232, 220);
const UNSURE = color(143, 133, 120);
const REVIEWED = color(130, 196, 188); // --color-reviewed

export function makeSettings(): alphaTab.Settings {
  const settings = new alphaTab.Settings();
  settings.core.useWorkers = false; // one guitar part renders in a fraction of a second
  settings.core.enableLazyLoading = false;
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
  look.staffLineColor = color(74, 67, 61);
  look.barSeparatorColor = color(110, 101, 92);
  look.barNumberColor = color(143, 133, 120);
  look.mainGlyphColor = INK;
  look.secondaryGlyphColor = UNSURE;
  look.scoreInfoColor = INK;
  const chord = alphaTab.model.Font.withFamilyList(['Instrument Sans Variable', 'sans-serif'], 13);
  chord.weight = alphaTab.model.FontWeight.Bold;
  look.elementFonts.set(alphaTab.NotationElement.EffectChordNames, chord);
  return settings;
}

export function readScore(tex: string, tab: TabAnalysis, settings: alphaTab.Settings): Score {
  const importer = new alphaTab.importer.AlphaTexImporter();
  importer.initFromString(tex, settings);
  const score = importer.readScore();
  const bars = score.tracks[0]!.staves[0]!.bars;
  tab.bars.forEach((bar, i) =>
    bar.content.forEach((column, j) => {
      const beat = bars[i]?.voices[0]!.beats[j];
      for (const note of beat?.notes ?? []) {
        // alphaTab counts strings from the low E.
        const ours = column.notes.find((n) => n.string === 7 - note.string);
        const shade = ours?.review ? REVIEWED : ours?.sure === false ? UNSURE : null;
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
  x: number;
}

export interface BarBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** Called after drawing: the places of all columns, and the box of every bar. */
export function readLayout(api: alphaTab.AlphaTabApi, score: Score, tab: TabAnalysis) {
  const lookup = api.boundsLookup;
  const bars = score.tracks[0]!.staves[0]!.bars;
  const places: Place[] = [];
  const boxes: BarBox[] = [];
  tab.bars.forEach((bar, i) => {
    const box = lookup?.findMasterBarByIndex(i)?.visualBounds;
    if (!box) return;
    boxes[i] = { x: box.x, y: box.y, width: box.w, height: box.h };
    bar.content.forEach((column, j) => {
      const beat = bars[i]?.voices[0]!.beats[j];
      const bounds = beat && lookup?.findBeat(beat);
      if (bounds) places.push({ start: column.start, bar: i, x: bounds.onNotesX });
    });
  });
  return { places, boxes };
}
