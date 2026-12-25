import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react';

interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  label: string;
  shortcut?: string;
  active?: boolean;
}

export function IconButton({ label, shortcut, active, className = '', ...props }: IconButtonProps) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-pressed={active}
      title={shortcut ? `${label} (${shortcut})` : label}
      className={`grid size-7 shrink-0 place-items-center rounded-control transition-colors disabled:opacity-35 ${
        active ? 'bg-brass-dim text-brass' : 'text-muted enabled:hover:bg-raised enabled:hover:text-ink'
      } ${className}`}
      {...props}
    />
  );
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  tone?: 'primary' | 'quiet' | 'danger';
}

const TONES = {
  primary: 'bg-brass text-night enabled:hover:bg-[#e6b75c] font-semibold',
  quiet: 'bg-raised text-ink enabled:hover:bg-hover',
  danger: 'bg-[#7d3526] text-ink enabled:hover:bg-[#94402f] font-semibold',
};

export function Button({ tone = 'quiet', className = '', ...props }: ButtonProps) {
  return (
    <button
      type="button"
      className={`inline-flex h-8 items-center justify-center gap-1.5 rounded-control px-3 text-[13px] whitespace-nowrap transition-colors disabled:opacity-45 ${TONES[tone]} ${className}`}
      {...props}
    />
  );
}

interface FaderProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'onChange' | 'value'> {
  value: number;
  onChange: (value: number) => void;
}

export function Fader({ value, onChange, className = '', ...props }: FaderProps) {
  const min = Number(props.min ?? 0);
  const max = Number(props.max ?? 1);
  return (
    <input
      type="range"
      step={0.01}
      min={min}
      max={max}
      value={value}
      onChange={(event) => onChange(Number(event.target.value))}
      className={`fader ${className}`}
      style={{ '--fill': `${((value - min) / (max - min)) * 100}%` } as React.CSSProperties}
      {...props}
    />
  );
}

export function Meter({ value }: { value: number | null }) {
  return (
    <div className="h-[3px] overflow-hidden rounded-full bg-line">
      <div
        className={`h-full rounded-full bg-brass transition-[width] duration-200 ${value === null ? 'w-1/4 animate-pulse' : ''}`}
        style={value === null ? undefined : { width: `${value * 100}%` }}
      />
    </div>
  );
}

export function SectionTitle({ children }: { children: ReactNode }) {
  return <h2 className="text-[12px] font-semibold text-muted">{children}</h2>;
}

/** One choice out of a few, side by side. */
export function Segments<T extends string>(props: {
  options: { id: T; label: string; hint: string }[];
  value: T;
  onChange: (id: T) => void;
}) {
  return (
    <div className="flex rounded-control bg-surface p-0.5">
      {props.options.map(({ id, label, hint }) => (
        <button
          key={id}
          type="button"
          role="radio"
          aria-checked={props.value === id}
          title={hint}
          onClick={() => props.onChange(id)}
          className={`h-6 rounded-[4px] px-2.5 whitespace-nowrap transition-colors ${
            props.value === id ? 'bg-hover text-ink' : 'hover:text-ink'
          }`}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
