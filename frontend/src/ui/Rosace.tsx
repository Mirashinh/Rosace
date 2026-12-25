const PETALS = 12;

/** The app's mark. With `progress` its petals fill up; `waiting` lights them in turn. */
export function Rosace(props: { size: number; progress?: number | null; waiting?: boolean }) {
  const { size, progress = 1, waiting = false } = props;
  const lit = Math.round((progress ?? 0) * PETALS);
  return (
    <svg width={size} height={size} viewBox="-50 -50 100 100" aria-hidden className="text-rose">
      <circle r={48} fill="none" stroke="currentColor" strokeWidth={1.5} opacity={0.35} />
      {Array.from({ length: PETALS }, (_, i) => (
        <path
          key={i}
          d="M0 -19C6.500 -26 6.500 -37 0 -44C-6.500 -37 -6.500 -26 0 -19Z"
          transform={`rotate(${(i * 360) / PETALS})`}
          fill="currentColor"
          className={waiting ? 'petal-waiting' : 'transition-opacity duration-300'}
          style={waiting ? { animationDelay: `${(i * 1.8) / PETALS}s` } : { opacity: i < lit ? 1 : 0.18 }}
        />
      ))}
      <circle r={13} fill="none" stroke="currentColor" strokeWidth={3} />
    </svg>
  );
}
