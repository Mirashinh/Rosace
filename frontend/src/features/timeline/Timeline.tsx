import { ZoomIn, ZoomOut } from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type PointerEvent } from 'react';
import WaveSurfer from 'wavesurfer.js';
import type { LoopRange } from '../../audio/engine';
import { useFrame } from '../../audio/usePosition';
import { makeLoop, snapToBeat } from '../../lib/time';
import { IconButton } from '../../lib/ui';
import { engine, useApp } from '../../services/store';
import type { BeatEvent, ChordEvent, Measure } from '../../types/music';
import {
  CHORDS,
  drawTimeline,
  HEIGHT,
  readPalette,
  RULER,
  WAVE,
  type Palette,
  type View,
} from './draw';

const MAX_SCALE = 400; // pixels per second
const EDGE = 7; // pixels around a loop edge that grab it
const NONE: never[] = [];

type Drag =
  | { mode: 'scrub' }
  | { mode: 'select'; from: number; x: number; moved: boolean }
  | { mode: 'edge'; fixed: number };

/**
 * WaveSurfer draws the waveform and nothing else: it is never given audio and
 * never owns time. Markers, chords, loop and playhead are drawn on one canvas
 * above it, from the same frame clock as the rest of the app.
 */
export function Timeline() {
  const song = useApp((s) => s.song)!;
  const peaks = useApp((s) => s.peaks);
  const beats = useApp((s) => s.beats?.beats ?? (NONE as BeatEvent[]));
  const measures = useApp((s) => s.beats?.measures ?? (NONE as Measure[]));
  const chords = useApp((s) => s.chords?.chords ?? (NONE as ChordEvent[]));
  const loop = useApp((s) => s.loop);
  const looping = useApp((s) => s.looping);
  const { seek, setLoop } = useApp.getState();
  const duration = song.duration;

  const box = useRef<HTMLDivElement>(null);
  const waveBox = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const wave = useRef<WaveSurfer | null>(null);
  const palette = useRef<Palette | null>(null);
  const view = useRef<View>({ width: 1, scroll: 0, scale: 1, duration });
  const drag = useRef<Drag | null>(null);
  const [draft, setDraft] = useState<LoopRange | null>(null);
  const [zoomed, setZoomed] = useState(false);
  const lastDrawn = useRef('');
  const userScrolledAt = useRef(0);

  const channels = useMemo(() => {
    if (!peaks) return null;
    const count = peaks.length / 2;
    const low = new Float32Array(count);
    const high = new Float32Array(count);
    for (let i = 0; i < count; i++) {
      low[i] = peaks[i * 2]! / 127;
      high[i] = peaks[i * 2 + 1]! / 127;
    }
    return [high, low];
  }, [peaks]);

  const setView = (scale: number, scroll: number) => {
    const { width } = view.current;
    const fit = width / duration;
    const next = Math.min(Math.max(scale, fit), Math.max(MAX_SCALE, fit));
    const maxScroll = Math.max(next * duration - width, 0);
    const changed = next !== view.current.scale;
    view.current = { width, duration, scale: next, scroll: Math.min(Math.max(scroll, 0), maxScroll) };
    if (changed) wave.current?.zoom(next);
    wave.current?.setScroll(view.current.scroll);
    setZoomed(next > fit * 1.001);
    lastDrawn.current = '';
  };

  const zoomBy = (factor: number, anchor?: number) => {
    const { scale, scroll, width } = view.current;
    const head = engine.position() * scale - scroll;
    const at = anchor ?? (head >= 0 && head <= width ? head : width / 2);
    const time = (scroll + at) / scale;
    const fit = width / duration;
    const next = Math.min(Math.max(scale * factor, fit), Math.max(MAX_SCALE, fit));
    setView(next, time * next - at);
  };

  useEffect(() => {
    if (!channels || !waveBox.current) return;
    const css = getComputedStyle(document.documentElement);
    const instance = WaveSurfer.create({
      container: waveBox.current,
      height: WAVE,
      peaks: channels,
      duration,
      waveColor: css.getPropertyValue('--color-wave').trim(),
      progressColor: css.getPropertyValue('--color-wave').trim(),
      cursorWidth: 0,
      interact: false,
      autoScroll: false,
      autoCenter: false,
      hideScrollbar: true,
      minPxPerSec: view.current.scale,
    });
    wave.current = instance;
    const align = () => instance.setScroll(view.current.scroll);
    instance.on('redrawcomplete', align);
    return () => {
      wave.current = null;
      instance.destroy();
    };
  }, [channels, duration]);

  useEffect(() => {
    palette.current = readPalette();
    void document.fonts.ready.then(() => (lastDrawn.current = ''));
    const element = box.current!;
    const resize = () => {
      const width = element.clientWidth;
      const wasFit = view.current.scale <= (view.current.width / duration) * 1.001;
      view.current = { ...view.current, width, duration };
      const ratio = window.devicePixelRatio || 1;
      canvas.current!.width = Math.round(width * ratio);
      canvas.current!.height = Math.round(HEIGHT * ratio);
      setView(wasFit ? 0 : view.current.scale, view.current.scroll);
    };
    view.current = { width: element.clientWidth, scroll: 0, scale: 0, duration };
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(element);

    // Attached by hand: React's wheel listeners cannot call preventDefault.
    const wheel = (event: WheelEvent) => {
      event.preventDefault();
      if (event.ctrlKey || event.metaKey) {
        const anchor = event.clientX - element.getBoundingClientRect().left;
        zoomBy(Math.exp(-event.deltaY * 0.01), anchor);
        return;
      }
      userScrolledAt.current = performance.now();
      const delta = Math.abs(event.deltaX) > Math.abs(event.deltaY) ? event.deltaX : event.deltaY;
      setView(view.current.scale, view.current.scroll + delta);
    };
    element.addEventListener('wheel', wheel, { passive: false });
    return () => {
      observer.disconnect();
      element.removeEventListener('wheel', wheel);
    };
    // The view helpers only read refs, so they never go stale.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [duration]);

  useFrame((position) => {
    const context = canvas.current?.getContext('2d');
    if (!context || !palette.current) return;
    follow(position);
    const { scroll, scale, width } = view.current;
    const shown = draft ?? loop;
    const key = [position.toFixed(4), scroll, scale, width, shown?.start, shown?.end, looping].join();
    if (key === lastDrawn.current) return;
    lastDrawn.current = key;
    const ratio = window.devicePixelRatio || 1;
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    drawTimeline(
      context,
      view.current,
      { beats, measures, chords, loop: shown, looping: looping || draft !== null, position },
      palette.current,
    );
  });
  useEffect(() => {
    lastDrawn.current = '';
  }, [beats, measures, chords]);

  /** Turn the page when the playhead leaves the view, unless you just scrolled away. */
  const follow = (position: number) => {
    if (!engine.state.playing || drag.current) return;
    if (performance.now() - userScrolledAt.current < 2500) return;
    const { scroll, scale, width } = view.current;
    const x = position * scale - scroll;
    if (x < 0 || x > width * 0.92) setView(scale, position * scale - width * 0.12);
  };

  const locate = (event: PointerEvent) => {
    const bounds = box.current!.getBoundingClientRect();
    const x = event.clientX - bounds.left;
    const { scroll, scale } = view.current;
    const time = Math.min(Math.max((x + scroll) / scale, 0), duration);
    return { x, y: event.clientY - bounds.top, time };
  };
  const snap = (time: number, event: PointerEvent) =>
    event.altKey ? time : snapToBeat(time, beats);
  const edgeAt = (x: number): 'start' | 'end' | null => {
    if (!loop) return null;
    const { scroll, scale } = view.current;
    const start = Math.abs(loop.start * scale - scroll - x);
    const end = Math.abs(loop.end * scale - scroll - x);
    if (Math.min(start, end) > EDGE) return null;
    return start < end ? 'start' : 'end';
  };

  const down = (event: PointerEvent<HTMLDivElement>) => {
    if (event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    const { x, y, time } = locate(event);
    const edge = y > RULER ? edgeAt(x) : null;
    if (y <= RULER) {
      drag.current = { mode: 'scrub' };
      seek(time);
    } else if (edge && loop) {
      drag.current = { mode: 'edge', fixed: edge === 'start' ? loop.end : loop.start };
    } else {
      drag.current = { mode: 'select', from: time, x, moved: false };
    }
  };

  const move = (event: PointerEvent<HTMLDivElement>) => {
    const { x, y, time } = locate(event);
    const state = drag.current;
    if (!state) {
      event.currentTarget.style.cursor = y > RULER && edgeAt(x) ? 'ew-resize' : 'default';
      return;
    }
    if (state.mode === 'scrub') seek(time);
    else if (state.mode === 'edge') setDraft(makeLoop(state.fixed, snap(time, event), duration));
    else {
      state.moved ||= Math.abs(x - state.x) > 4;
      if (state.moved)
        setDraft(makeLoop(snap(state.from, event), snap(time, event), duration));
    }
  };

  const up = (event: PointerEvent<HTMLDivElement>) => {
    const state = drag.current;
    drag.current = null;
    setDraft(null);
    if (!state || state.mode === 'scrub') return;
    const { time } = locate(event);
    if (state.mode === 'select' && !state.moved) {
      seek(time);
      return;
    }
    if (!draft) return;
    setLoop(draft);
    const position = engine.position();
    if (state.mode === 'select' && (position < draft.start || position >= draft.end)) {
      seek(draft.start);
    }
  };

  return (
    <section aria-label="Timeline" className="relative shrink-0 border-b border-line bg-surface">
      <div
        ref={box}
        className="relative touch-none"
        style={{ height: HEIGHT }}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={() => {
          drag.current = null;
          setDraft(null);
        }}
      >
        <div
          ref={waveBox}
          className="pointer-events-none absolute inset-x-0 isolate"
          style={{ top: RULER + CHORDS, height: WAVE }}
        />
        <canvas
          ref={canvas}
          aria-hidden
          className="pointer-events-none absolute inset-0 h-full w-full"
        />
      </div>
      <div className="absolute right-2 bottom-3 flex rounded-control bg-surface/85">
        <IconButton label="Zoom out" disabled={!zoomed} onClick={() => zoomBy(1 / 1.6)}>
          <ZoomOut size={15} />
        </IconButton>
        <IconButton label="Zoom in" shortcut="⌘ scroll" onClick={() => zoomBy(1.6)}>
          <ZoomIn size={15} />
        </IconButton>
      </div>
    </section>
  );
}
