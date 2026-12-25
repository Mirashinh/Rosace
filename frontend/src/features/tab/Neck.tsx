import { useState } from 'react';
import type { TabAnalysis } from '@/api/types';
import { highestFret, noteAt, pitchAt, type Spot } from '@/music/corrections';

const SHOWN = 15; // frets; nearly everything is played below
const [NUT, FRET, STRING, TOP] = [46, 48, 19, 14];
const DOTS = [3, 5, 7, 9, 15];
const NAMES = ['e', 'B', 'G', 'D', 'A', 'E'];

interface Props {
  tab: TabAnalysis;
  spot: Spot;
  /** Somebody puts a finger here. */
  onPress: (string: number, fret: number) => void;
}

/**
 * The neck at the selected moment. Filled dots are written; rings are other places for the same
 * pitch. Pointing at a string is how a guitarist thinks of a note, so it is how one is written.
 */
export function Neck({ tab, spot, onPress }: Props) {
  const [over, setOver] = useState<[number, number] | null>(null);
  const frets = Math.min(SHOWN, highestFret(tab));
  const x = (fret: number) => (fret === 0 ? NUT - 17 : NUT + (fret - 0.5) * FRET);
  const y = (string: number) => TOP + (string - 1) * STRING;
  const width = NUT + frets * FRET + 8;
  const strings = [1, 2, 3, 4, 5, 6];
  const written = strings.map((string) => noteAt(tab, { ...spot, string })?.fret ?? null);
  const selected = written[spot.string - 1] ?? null;
  const pitch = selected === null ? null : pitchAt(tab, spot.string, selected);

  return (
    <svg
      viewBox={`0 0 ${width} ${TOP + 5 * STRING + 30}`}
      role="group"
      aria-label="Neck of the guitar"
      className="mx-auto block w-full max-w-[860px]"
      onPointerLeave={() => setOver(null)}
    >
      {DOTS.filter((fret) => fret <= frets).map((fret) => (
        <circle key={fret} cx={x(fret)} cy={y(3.5)} r={4.5} className="fill-hover" />
      ))}
      {frets >= 12 &&
        [2.5, 4.5].map((at) => <circle key={at} cx={x(12)} cy={y(at)} r={4.5} className="fill-hover" />)}
      {Array.from({ length: frets + 1 }, (_, i) => (
        <line
          key={i}
          x1={NUT + i * FRET}
          x2={NUT + i * FRET}
          y1={y(1)}
          y2={y(6)}
          className={i ? 'stroke-line' : 'stroke-muted'}
          strokeWidth={i ? 1.5 : 4}
          strokeLinecap="round"
        />
      ))}
      {strings.map((string) => (
        <g key={string}>
          <line
            x1={NUT}
            x2={width}
            y1={y(string)}
            y2={y(string)}
            className={string === spot.string ? 'stroke-rose' : 'stroke-faint'}
            strokeWidth={0.7 + string * 0.22}
          />
          <text x={8} y={y(string) + 3.5} fontSize={10} className="fill-faint" textAnchor="middle">
            {NAMES[string - 1]}
          </text>
        </g>
      ))}
      {Array.from({ length: frets }, (_, i) => i + 1)
        .filter((fret) => fret === 12 || DOTS.includes(fret))
        .map((fret) => (
          <text
            key={fret}
            x={x(fret)}
            y={y(6) + 22}
            fontSize={10}
            textAnchor="middle"
            className="fill-faint"
          >
            {fret}
          </text>
        ))}
      {strings.flatMap((string) =>
        Array.from({ length: frets + 1 }, (_, fret) => {
          const here = written[string - 1] === fret;
          const same = pitch !== null && !here && pitchAt(tab, string, fret) === pitch;
          const hovered = over?.[0] === string && over[1] === fret;
          return (
            <g
              key={`${string}.${fret}`}
              role="button"
              aria-label={`String ${string}, ${fret ? `fret ${fret}` : 'open'}${here ? ', written' : ''}`}
              className="cursor-pointer"
              onPointerEnter={() => setOver([string, fret])}
              onClick={() => onPress(string, fret)}
            >
              <rect
                x={fret ? NUT + (fret - 1) * FRET : 16}
                y={y(string) - STRING / 2}
                width={fret ? FRET : NUT - 16}
                height={STRING}
                fill="transparent"
              />
              {here && (
                <>
                  <circle
                    cx={x(fret)}
                    cy={y(string)}
                    r={8.5}
                    className={string === spot.string ? 'fill-rose-fill' : 'fill-muted'}
                  />
                  <text
                    x={x(fret)}
                    y={y(string) + 3.6}
                    fontSize={10}
                    fontWeight={600}
                    textAnchor="middle"
                    className={string === spot.string ? 'fill-on-rose' : 'fill-card'}
                  >
                    {fret}
                  </text>
                </>
              )}
              {!here && (same || hovered) && (
                <circle
                  cx={x(fret)}
                  cy={y(string)}
                  r={7.5}
                  className={`stroke-rose ${hovered ? 'fill-rose-soft' : 'fill-card'}`}
                  strokeWidth={1.5}
                  strokeDasharray={same ? undefined : '2 2'}
                />
              )}
            </g>
          );
        }),
      )}
    </svg>
  );
}
