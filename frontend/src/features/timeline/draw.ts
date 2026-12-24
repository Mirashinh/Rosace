import type { LoopRange } from '../../audio/engine';
import { chordName } from '../../lib/chords';
import { formatTime, indexAt } from '../../lib/time';
import type { BeatEvent, ChordEvent, Measure } from '../../types/music';

export const RULER = 24;
export const CHORDS = 28;
export const WAVE = 92;
export const HEIGHT = RULER + CHORDS + WAVE + 6;

export interface View {
  width: number;
  scroll: number; // pixels
  scale: number; // pixels per second
  duration: number;
}

export interface Scene {
  beats: BeatEvent[];
  measures: Measure[];
  chords: ChordEvent[];
  loop: LoopRange | null;
  looping: boolean;
  position: number;
}

export interface Palette {
  night: string;
  surface: string;
  raised: string;
  line: string;
  ink: string;
  muted: string;
  faint: string;
  brass: string;
}

export function readPalette(): Palette {
  const css = getComputedStyle(document.documentElement);
  const color = (name: string) => css.getPropertyValue(`--color-${name}`).trim();
  return {
    night: color('night'),
    surface: color('surface'),
    raised: color('raised'),
    line: color('line'),
    ink: color('ink'),
    muted: color('muted'),
    faint: color('faint'),
    brass: color('brass'),
  };
}

const SANS = "'Instrument Sans Variable', sans-serif";
const MONO = "'IBM Plex Mono', monospace";

/** Everything except the waveform, which WaveSurfer renders underneath. */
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
  const waveTop = RULER + CHORDS;
  const waveBottom = waveTop + WAVE;
  ctx.clearRect(0, 0, width, HEIGHT);

  drawLoop(ctx, scene, x, waveBottom, colors);
  if (scene.measures.length) drawBars(ctx, scene, view, x, from, to, colors);
  else drawSeconds(ctx, x, from, Math.min(to, duration), scale, colors);
  drawChords(ctx, scene, x, from, to, width, colors);

  if (scale * duration > width + 1) {
    const total = scale * duration;
    ctx.fillStyle = colors.line;
    ctx.fillRect((scroll / total) * width, HEIGHT - 3, (width / total) * width, 3);
  }

  const head = Math.round(x(scene.position));
  ctx.fillStyle = colors.brass;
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
  const color = scene.looping ? c.brass : c.faint;
  ctx.fillStyle = color;
  ctx.globalAlpha = scene.looping ? 0.15 : 0.08;
  ctx.fillRect(a, 0, b - a, bottom);
  ctx.globalAlpha = 1;
  ctx.fillRect(a, 0, b - a, 2);
  ctx.fillRect(a - 1, 0, 2, bottom);
  ctx.fillRect(b - 1, 0, 2, bottom);
  for (const [edge, side] of [[a, 1], [b, -1]] as const) {
    // Grab handles at mid-height of the waveform
    ctx.beginPath();
    ctx.roundRect(edge - 3, bottom - WAVE / 2 - 11, 6, 22, 2);
    ctx.fill();
    ctx.fillStyle = c.night;
    ctx.fillRect(edge - 0.5 + side * 0, bottom - WAVE / 2 - 5, 1, 10);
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
  const waveTop = RULER + CHORDS;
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
  ctx.font = `11px ${MONO}`;
  ctx.textBaseline = 'middle';
  ctx.textAlign = 'left';
  for (const measure of measures) {
    if (measure.start > to || measure.end < from || measure.number === 0) continue;
    const left = Math.round(x(measure.start));
    const labelled = (measure.number - 1) % every === 0;
    if (barWidth > 6 || labelled) {
      ctx.fillStyle = c.ink;
      ctx.globalAlpha = labelled ? 0.24 : 0.12;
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
  ctx.font = `11px ${MONO}`;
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

function drawChords(
  ctx: CanvasRenderingContext2D,
  { chords, position }: Scene,
  x: X,
  from: number,
  to: number,
  width: number,
  c: Palette,
) {
  if (chords.length === 0) return;
  const starts = chords.map((chord) => chord.start);
  const active = indexAt(starts, position);
  ctx.textBaseline = 'middle';
  ctx.textAlign = 'left';
  for (let i = Math.max(indexAt(starts, from), 0); i < chords.length; i++) {
    const chord = chords[i]!;
    if (chord.start > to) break;
    const left = x(chord.start);
    const right = x(chord.end);
    const isActive = i === active && position < chord.end;
    const silent = chord.root === null;
    if (!silent || isActive) {
      ctx.fillStyle = isActive ? c.brass : c.raised;
      ctx.beginPath();
      ctx.roundRect(left + 0.5, RULER + 2, Math.max(right - left - 1.5, 1), CHORDS - 6, 3);
      ctx.fill();
    }
    const name = chordName(chord).full;
    ctx.font = `600 12px ${SANS}`;
    // Keep the name of a long chord visible while its start is off screen.
    const textLeft = Math.max(left, 0) + 7;
    if (textLeft + ctx.measureText(name).width + 5 <= Math.min(right, width + 40)) {
      ctx.fillStyle = isActive ? c.night : silent ? c.faint : c.ink;
      ctx.fillText(name, textLeft, RULER + CHORDS / 2);
    }
  }
}
