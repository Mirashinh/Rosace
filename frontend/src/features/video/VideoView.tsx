import { Maximize2, Minimize2, X } from 'lucide-react';
import { useRef, useState } from 'react';
import { useFrame } from '../../audio/usePosition';
import { IconButton } from '../../lib/ui';
import { follow } from '../../lib/video';
import { api } from '../../services/api';
import { useApp } from '../../services/store';
import type { Song } from '../../types/music';

/** The picture of the recording, silent, driven by the audio engine's clock. */
export function VideoView({ song }: { song: Song }) {
  const large = useApp((s) => s.videoSize === 'large');
  const { setVideoSize, togglePlay } = useApp.getState();
  const element = useRef<HTMLVideoElement>(null);
  /** Where playback stood before Play was heard; null once the sound is moving. */
  const waiting = useRef<number | null>(0);
  const [failed, setFailed] = useState(false);

  useFrame((position) => {
    const video = element.current;
    if (!video || video.readyState === 0) return;
    const { audio, rate } = useApp.getState();
    if (audio.status !== 'ready') return;
    // Play is pressed a moment before it is heard. The picture waits for the sound.
    if (!audio.playing) waiting.current = position;
    else if (waiting.current !== null && position !== waiting.current) waiting.current = null;
    const moving = waiting.current === null && position < video.duration;

    const { currentTime: time, playbackRate, seeking } = video;
    const next = follow(position, moving, rate, { time, rate: playbackRate, seeking });
    if (next.seek !== undefined) video.currentTime = Math.min(next.seek, video.duration);
    if (Math.abs(next.rate - playbackRate) > 0.002) video.playbackRate = next.rate;
    // play() fails harmlessly when a pause follows at once.
    if (moving && video.paused) void video.play().catch(() => undefined);
    if (!moving && !video.paused) video.pause();
  });

  return (
    <div className="group relative flex h-full items-center justify-center bg-black">
      {failed ? (
        <p className="max-w-[398px] px-8 py-16 text-center text-muted">
          The picture can’t be shown. The sound and the chords still work.
        </p>
      ) : (
        <video
          ref={element}
          src={api.videoUrl(song.id)}
          muted
          playsInline
          preload="auto"
          disablePictureInPicture
          aria-label={`Video of ${song.title}`}
          onClick={togglePlay}
          onError={() => setFailed(true)}
          className={`aspect-video w-full object-contain ${large ? 'max-h-[min(52vh,480px)]' : 'max-h-[224px]'}`}
        />
      )}
      <div className="absolute top-1.5 right-1.5 flex gap-1 rounded-control bg-night/80 opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100">
        <IconButton
          label={large ? 'Smaller video' : 'Larger video'}
          shortcut="V"
          onClick={() => setVideoSize(large ? 'small' : 'large')}
        >
          {large ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
        </IconButton>
        <IconButton label="Hide video" onClick={() => setVideoSize('hidden')}>
          <X size={14} />
        </IconButton>
      </div>
    </div>
  );
}
