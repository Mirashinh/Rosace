import type { AlphaTabApi, Settings } from '@coderline/alphatab';
import { useEffect, useMemo, useRef, useState } from 'react';
import type { ChordEvent, StrumAnalysis, WrittenTab } from '@/api/types';
import { toAlphaTex } from '@/music/alphatex';
import type { Spot } from '@/music/corrections';
import { strokesOnTab } from '@/music/strokes';
import { useApp } from '@/store';
import type { BarBox, Place, Strings } from './score';

type Tools = typeof import('./score');

interface Drawing {
  tools: Tools;
  api: AlphaTabApi;
  settings: Settings;
}

/** Where everything is drawn, in pixels from the top left of the music. */
export interface Layout {
  places: Place[];
  boxes: BarBox[];
  strings: Strings | null;
}

/** Draws a tab with alphaTab in `host`, and tells where everything is. */
export function useTabDrawing(tab: WrittenTab, chords: ChordEvent[], strums: StrumAnalysis | null) {
  const zoom = useApp((s) => s.tabZoom);
  const title = useApp((s) => s.song?.title ?? '');
  const artist = useApp((s) => s.song?.artist ?? null);
  const strokes = useMemo(() => strokesOnTab(tab, strums?.strokes ?? []), [tab, strums]);
  const host = useRef<HTMLDivElement>(null);
  const shown = useRef<{ score: ReturnType<Tools['readScore']>; tab: WrittenTab } | null>(null);
  const [drawing, setDrawing] = useState<Drawing | null>(null);
  const [layout, setLayout] = useState<Layout | null>(null);

  useEffect(() => {
    let api: AlphaTabApi | undefined;
    let gone = false;
    void import('./score').then((tools) => {
      if (gone || !host.current) return;
      const settings = tools.makeSettings();
      settings.display.scale = useApp.getState().tabZoom;
      api = tools.createView(host.current, settings);
      const made = { tools, api, settings };
      api.postRenderFinished.on(() => {
        const now = shown.current;
        if (now && !gone) setLayout(tools.readLayout(made.api, now.score, now.tab));
      });
      api.error.on((error) =>
        useApp.getState().notify(`The tab can’t be drawn: ${error.message}`, 'error'),
      );
      setDrawing(made);
    });
    return () => {
      gone = true;
      api?.destroy();
    };
  }, []);

  useEffect(() => {
    if (!drawing) return;
    const { tools, api, settings } = drawing;
    const tex = toAlphaTex(tab, chords, { title, artist }, { on: strokes, as: 'arrows' });
    const score = tools.readScore(tex, tab, settings);
    shown.current = { score, tab };
    // After an edit the old layout serves until the new one is there, so nothing flickers.
    setLayout((old) => (old?.boxes.length === tab.bars.length ? old : null));
    api.renderScore(score, [0]);
  }, [drawing, tab, chords, strokes, title, artist]);

  useEffect(() => {
    if (!drawing || drawing.settings.display.scale === zoom) return;
    drawing.settings.display.scale = zoom;
    drawing.api.updateSettings();
    drawing.api.render();
  }, [drawing, zoom]);

  const saveGuitarPro = () => {
    if (!drawing) return;
    const { tools, settings } = drawing;
    const tex = toAlphaTex(tab, chords, { title, artist }, { on: strokes, as: 'pick strokes' });
    const score = tools.readScore(tex, tab, settings);
    const url = URL.createObjectURL(new Blob([tools.toGuitarPro(score, settings)]));
    const link = document.createElement('a');
    link.href = url;
    link.download = `${title.replace(/[\\/:*?"<>|]/g, '-') || 'tab'}.gp`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return { host, layout, saveGuitarPro };
}

/** The bar at a point, with some room above and below. */
export function barAt(layout: Layout, x: number, y: number): number | null {
  const bar = layout.boxes.findIndex(
    (b) => b && x >= b.x && x <= b.x + b.width && y >= b.y - 20 && y <= b.y + b.height + 20,
  );
  return bar < 0 ? null : bar;
}

/** Where a place on the tab is drawn. */
export function pixelsOf(layout: Layout, tab: WrittenTab, { bar, tick, string }: Spot) {
  const box = layout.boxes[bar];
  if (!box || !layout.strings) return null;
  const columns = layout.places.filter((place) => place.bar === bar);
  const i = columns.findLastIndex((place) => place.tick <= tick);
  const from = columns[i];
  if (!from) return null;
  const to = columns[i + 1] ?? { tick: tab.bars[bar]!.beats * 24, x: box.x + box.width };
  const part = (tick - from.tick) / Math.max(to.tick - from.tick, 1);
  const { top, gap } = layout.strings;
  return { x: from.x + part * (to.x - from.x), y: top[bar]! + (string - 1) * gap, gap };
}
