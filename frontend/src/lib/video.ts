/**
 * Keeps a silent <video> with the audio engine.
 *
 * The recording's clock is the only authority: the picture follows it and never
 * the other way round, so the sound stays clean at any speed.
 */
export interface VideoState {
  time: number;
  rate: number;
  /** A jump is still in progress, so `time` says where it will be, not what is shown. */
  seeking: boolean;
}

export interface Correction {
  /** Jump here. Undefined when a gentle speed change is enough. */
  seek?: number;
  rate: number;
}

/** Below this, in seconds, the eye sees picture and sound as one. */
const CLOSE = 0.015;
/** Beyond this, jump: after a seek, a loop, or a hidden tab. */
const FAR = 0.25;
/** Catch up or wait by at most this share of the speed, which is not noticeable. */
const NUDGE = 0.15;
/** A paused picture only needs the right frame. */
const PAUSED = 0.01;

export function follow(
  position: number,
  moving: boolean,
  rate: number,
  video: VideoState,
): Correction {
  if (video.seeking) return { rate: video.rate };
  const behind = position - video.time;
  if (!moving) return Math.abs(behind) > PAUSED ? { seek: position, rate } : { rate };
  if (Math.abs(behind) > FAR) return { seek: position, rate };
  if (Math.abs(behind) < CLOSE) return { rate };
  const nudge = Math.max(-NUDGE, Math.min(NUDGE, behind * 2));
  return { rate: rate * (1 + nudge) };
}
