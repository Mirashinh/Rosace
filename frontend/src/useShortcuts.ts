import { useEffect } from 'react';
import { RATE_STEP } from './features/transport/Transport';
import { engine, useApp } from './services/store';

export function useShortcuts() {
  useEffect(() => {
    let volumeBeforeMute = 0.8;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey || event.defaultPrevented) return;
      const target = event.target as HTMLElement;
      if (target.matches('input:not([type=range]), textarea') || document.querySelector('dialog[open]'))
        return;
      const app = useApp.getState();
      if (engine.state.status !== 'ready') return;
      const actions: Record<string, () => void> = {
        ' ': app.togglePlay,
        ArrowLeft: app.previousBar,
        ArrowRight: app.nextBar,
        '-': () => app.setRate(app.rate - RATE_STEP),
        '=': () => app.setRate(app.rate + RATE_STEP),
        '+': () => app.setRate(app.rate + RATE_STEP),
        '0': () => app.setRate(1),
        l: app.toggleLoop,
        k: app.toggleMetronome,
        t: app.toggleHearTab,
        v: () => {
          if (app.song?.has_video) app.setVideoSize(app.videoSize === 'large' ? 'small' : 'large');
        },
        '[': () => app.setLoopEdge('start'),
        ']': () => app.setLoopEdge('end'),
        m: () => {
          if (app.volume) volumeBeforeMute = app.volume;
          app.setVolume(app.volume ? 0 : volumeBeforeMute);
        },
      };
      // Arrow keys belong to a focused fader.
      if (target.matches('input[type=range]') && event.key.startsWith('Arrow')) return;
      const action = actions[event.key.length === 1 ? event.key.toLowerCase() : event.key];
      if (!action) return;
      event.preventDefault(); // stops Space from also pressing the focused button
      if (!event.repeat || event.key !== ' ') action();
    };
    // Buttons act on key-up for Space, so that needs suppressing as well.
    const onKeyUp = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (event.key === ' ' && target.matches('button') && !document.querySelector('dialog[open]')) {
        event.preventDefault();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
    };
  }, []);
}
