import { token } from '@/ui/useScheme';
import type { LoopRange } from '@/audio/engine';
import { formatTime } from '@/music/time';
import type { BeatEvent, Measure } from '@/api/types';

export const RULER = 22;
export const WAVE = 56;
export const HEIGHT = RULER + WAVE + 8;

export interface View {
  width: number;
  scroll: number; // pixels
  scale: number; // pixels per second
  duration: number;
}

export interface Scene {
  beats: BeatEvent[];
  measures: Measure[];
  /** Pairs of lowest and highest sample, evenly over the song. */
  peaks: Int8Array | null;
  loop: LoopRange | null;
  looping: boolean;
  position: number;
}

const COLORS = ['card', 'raised', 'line', 'ink', 'muted', 'faint', 'rose', 'rose-fill', 'on-rose', 'wave'] as const;
export type Palette = Record<(typeof COLORS)[number], string>;

export const readPalette = () =>
  Object.fromEntries(COLORS.map((name) => [name, token(name)])) as Palette;

const FONT = "-apple-system, 'SF Pro Text', system-ui, sans-serif";

export function drawTimeline(
  ctx: CanvasRenderingContext2D,
  view: View,
  scene: Scene,
  colors: Palette,
) {
  const { width, scroll, scale, duration } = view;
  const x = (time: number) => time * scale - scroll;
  const from = scroll / scale;
  const to = (scroll + width) / scale;
  const waveTop = RULER;
  const waveBottom = waveTop + WAVE;
  ctx.clearRect(0, 0, width, HEIGHT);

  drawLoop(ctx, scene, x, waveBottom, colors);
  drawWave(ctx, scene, view, colors);
  if (scene.measures.length) drawBars(ctx, scene, view, x, from, to, colors);
  else drawSeconds(ctx, x, from, Math.min(to, duration), scale, colors);

  if (scale * duration > width + 1) {
    const total = scale * duration;
    ctx.fillStyle = colors.line;
    ctx.fillRect((scroll / total) * width, HEIGHT - 3, (width / total) * width, 3);
  }

  const head = Math.round(x(scene.position));
  ctx.fillStyle = colors['rose-fill'];
  ctx.fillRect(head - 0.5, RULER - 6, 1.5, waveBottom - RULER + 6);
  ctx.beginPath();
  ctx.moveTo(head - 5, RULER - 13);
  ctx.lineTo(head + 5.5, RULER - 13);
  ctx.lineTo(head + 0.25, RULER - 4);
  ctx.fill();
}

type X = (time: number) => number;

function drawLoop(ctx: CanvasRenderingContext2D, scene: Scene, x: X, bottom: number, c: Palette) {
  if (!scene.loop) return;
  const a = x(scene.loop.start);
  const b = x(scene.loop.end);
  const color = scene.looping ? c['rose-fill'] : c.faint;
  ctx.fillStyle = color;
  ctx.globalAlpha = scene.looping ? 0.15 : 0.08;
  ctx.fillRect(a, 0, b - a, bottom);
  ctx.globalAlpha = 1;
  ctx.fillRect(a, 0, b - a, 2);
  ctx.fillRect(a - 1, 0, 2, bottom);
  ctx.fillRect(b - 1, 0, 2, bottom);
  for (const edge of [a, b]) {
    // Grab handles at mid-height of the waveform
    ctx.beginPath();
    ctx.roundRect(edge - 3, bottom - WAVE / 2 - 11, 6, 22, 2);
    ctx.fill();
    ctx.fillStyle = c['on-rose'];
    ctx.fillRect(edge - 0.5, bottom - WAVE / 2 - 5, 1, 10);
    ctx.fillStyle = color;
  }
}

function drawBars(
  ctx: CanvasRenderingContext2D,
  { beats, measures }: Scene,
  view: View,
  x: X,
  from: number,
  to: number,
  c: Palette,
) {
  const waveTop = RULER;
  const barWidth = ((view.duration || 1) * view.scale) / measures.length;
  // Label every bar, or every 2nd, 4th, 8th... when they would collide.
  let every = 1;
  while (barWidth * every < 30) every *= 2;

  if (barWidth > 40) {
    ctx.fillStyle = c.ink;
    ctx.globalAlpha = 0.09;
    for (const beat of beats) {
      if (beat.time < from || beat.time > to || beat.position === 1) continue;
      ctx.fillRect(Math.round(x(beat.time)), waveTop, 1, WAVE);
    }
    ctx.globalAlpha = 1;
  }
  ctx.font = `11px ${FONT}`;
  ctx.textBaseline = 'middle';
  ctx.textAlign = 'left';
  for (const measure of measures) {
    if (measure.start > to || measure.end < from || measure.number === 0) continue;
    const left = Math.round(x(measure.start));
    const labelled = (measure.number - 1) % every === 0;
    if (barWidth > 6 || labelled) {
      ctx.fillStyle = c.ink;
      ctx.globalAlpha = labelled ? 0.14 : 0.06;
      ctx.fillRect(left, waveTop, 1, WAVE);
      ctx.globalAlpha = 1;
    }
    if (labelled) {
      ctx.fillStyle = c.line;
      ctx.fillRect(left, 7, 1, RULER - 9);
      ctx.fillStyle = c.muted;
      ctx.fillText(String(measure.number), left + 5, 12);
    }
  }
}

const STEPS = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300];

function drawSeconds(
  ctx: CanvasRenderingContext2D,
  x: X,
  from: number,
  to: number,
  scale: number,
  c: Palette,
) {
  const step = STEPS.find((s) => s * scale >= 64) ?? 600;
  ctx.font = `11px ${FONT}`;
  ctx.textBaseline = 'middle';
  ctx.textAlign = 'left';
  for (let i = Math.floor(from / step); i * step <= to; i++) {
    const left = Math.round(x(i * step));
    ctx.fillStyle = c.line;
    ctx.fillRect(left, 7, 1, RULER - 9);
    ctx.fillStyle = c.faint;
    ctx.fillText(formatTime(i * step, step < 1 ? 1 : 0), left + 5, 12);
  }
}

const BAR = 3.5; // pixels from one line of the waveform to the next

/** What was played is rose, what is to come is pale. */
function drawWave(ctx: CanvasRenderingContext2D, { peaks, position }: Scene, view: View, c: Palette) {
  if (!peaks) return;
  const { width, scroll, scale, duration } = view;
  const perPixel = peaks.length / 2 / (duration * scale);
  const middle = RULER + WAVE / 2;
  const head = position * scale;
  // Lines belong to the song, not to the window, so they do not shimmer while it scrolls.
  for (let i = Math.floor(scroll / BAR); i * BAR < scroll + width; i++) {
    const [from, to] = [Math.floor(i * BAR * perPixel), Math.ceil((i + 1) * BAR * perPixel)];
    let loudest = 0;
    for (let at = from * 2; at < Math.min(to * 2, peaks.length); at++)
      loudest = Math.max(loudest, Math.abs(peaks[at]!));
    if (from * 2 >= peaks.length) break;
    const height = Math.max((loudest / 127) * (WAVE - 6), 2);
    ctx.fillStyle = i * BAR < head ? c['rose-fill'] : c.wave;
    ctx.beginPath();
    ctx.roundRect(i * BAR - scroll, middle - height / 2, 2, height, 1);
    ctx.fill();
  }
}
