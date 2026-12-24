import type { Voicing } from '../../lib/chords';

const FRETS = 5;

export function ChordDiagram({ voicing, size = 84 }: { voicing: Voicing; size?: number }) {
  const fretted = voicing.filter((f) => f > 0);
  const highest = Math.max(...fretted);
  // Show the nut whenever the shape fits in the first frets.
  const base = highest <= FRETS ? 1 : Math.min(...fretted);
  const [left, top, dx, dy] = [16, 16, 11, 13];
  const x = (string: number) => left + string * dx;
  const y = (fret: number) => top + (fret - base + 0.5) * dy;
  return (
    <svg
      width={size}
      height={size * (88 / 84)}
      viewBox="0 0 84 88"
      role="img"
      aria-label={`Frets ${voicing.map((f) => (f < 0 ? 'x' : f)).join(' ')}`}
    >
      {Array.from({ length: FRETS + 1 }, (_, i) => (
        <line
          key={i}
          x1={x(0) - 0.5}
          x2={x(5) + 0.5}
          y1={top + i * dy}
          y2={top + i * dy}
          stroke={i === 0 && base === 1 ? 'var(--color-ink)' : 'var(--color-faint)'}
          strokeWidth={i === 0 && base === 1 ? 2.5 : 0.8}
        />
      ))}
      {voicing.map((fret, string) => (
        <g key={string}>
          <line
            x1={x(string)}
            x2={x(string)}
            y1={top}
            y2={top + FRETS * dy}
            stroke="var(--color-faint)"
            strokeWidth={1.3 - string * 0.1}
          />
          {fret > 0 ? (
            <circle cx={x(string)} cy={y(fret)} r={4.3} fill="var(--color-ink)" />
          ) : (
            <text
              x={x(string)}
              y={top - 5}
              textAnchor="middle"
              fontSize={9}
              fill="var(--color-muted)"
              fontFamily="var(--font-sans)"
            >
              {fret < 0 ? '×' : '○'}
            </text>
          )}
        </g>
      ))}
      {base > 1 && (
        <text
          x={x(0) - 6}
          y={y(base) + 3}
          textAnchor="end"
          fontSize={9}
          fill="var(--color-muted)"
          fontFamily="var(--font-mono)"
        >
          {base}
        </text>
      )}
    </svg>
  );
}
