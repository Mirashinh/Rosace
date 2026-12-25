import { ChevronDown } from 'lucide-react';
import type { ButtonHTMLAttributes, CSSProperties, InputHTMLAttributes, ReactNode } from 'react';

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
      className={`grid size-8 shrink-0 place-items-center rounded-full transition-colors disabled:opacity-30 ${
        active ? 'bg-rose-soft text-rose' : 'text-muted enabled:hover:bg-raised enabled:hover:text-ink'
      } ${className}`}
      {...props}
    />
  );
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  tone?: 'primary' | 'quiet' | 'danger';
  size?: 'normal' | 'small' | 'large';
}

const TONES = {
  primary: 'bg-rose-fill text-on-rose enabled:hover:bg-rose-deep',
  quiet: 'bg-raised text-ink enabled:hover:bg-hover',
  danger: 'bg-alert text-white enabled:hover:brightness-110 dark:text-canvas',
};
const SIZES = {
  small: 'h-7 px-3 text-[12px]',
  normal: 'h-9 px-4 text-[13px]',
  large: 'h-11 px-6 text-[15px]',
};

export function Button({ tone = 'quiet', size = 'normal', className = '', ...props }: ButtonProps) {
  return (
    <button
      type="button"
      className={`inline-flex shrink-0 items-center justify-center gap-1.5 rounded-full font-medium whitespace-nowrap transition-colors disabled:opacity-40 ${SIZES[size]} ${TONES[tone]} ${className}`}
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
      style={{ '--fill': `${((value - min) / (max - min)) * 100}%` } as CSSProperties}
      {...props}
    />
  );
}

export function Meter({ value }: { value: number | null }) {
  return (
    <div className="h-1 overflow-hidden rounded-full bg-hover">
      <div
        className={`h-full rounded-full bg-rose-fill transition-[width] duration-200 ${value === null ? 'w-1/4 animate-pulse' : ''}`}
        style={value === null ? undefined : { width: `${value * 100}%` }}
      />
    </div>
  );
}

export interface Option<T> {
  value: T;
  label: string;
  hint?: string;
}

/** One choice out of a few, side by side. `wide` fills the width it gets. */
export function Segments<T>(props: {
  label: string;
  options: Option<T>[];
  value: T | null;
  onChange: (value: T) => void;
  wide?: boolean;
  large?: boolean;
}) {
  return (
    <div
      role="radiogroup"
      aria-label={props.label}
      className={`rounded-full bg-raised p-[3px] text-muted ${props.wide ? 'grid auto-cols-fr grid-flow-col' : 'inline-flex'}`}
    >
      {props.options.map(({ value, label, hint }) => {
        const chosen = props.value === value;
        return (
          <button
            key={label}
            type="button"
            role="radio"
            aria-checked={chosen}
            title={hint}
            onClick={() => props.onChange(value)}
            className={`rounded-full font-medium whitespace-nowrap transition-colors ${
              props.large ? 'h-8 px-6 text-[14px]' : 'h-6 px-3 text-[12px]'
            } ${chosen ? 'bg-card text-ink shadow-(--shadow-knob) dark:bg-hover' : 'hover:text-ink'}`}
          >
            {label}
          </button>
        );
      })}
    </div>
  );
}

export function Select(props: {
  label: string;
  hint?: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
  disabled?: boolean;
  className?: string;
}) {
  return (
    <div className={`relative min-w-0 ${props.className ?? ''}`}>
      <select
        aria-label={props.label}
        title={props.hint}
        value={props.value}
        disabled={props.disabled}
        onChange={(event) => props.onChange(event.target.value)}
        className="h-8 w-full appearance-none rounded-control bg-raised pr-7 pl-3 text-[13px] text-ellipsis text-ink transition-colors enabled:hover:bg-hover disabled:opacity-50"
      >
        {props.options.map(({ value, label }) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
      <ChevronDown
        size={14}
        aria-hidden
        className="pointer-events-none absolute top-1/2 right-2.5 -translate-y-1/2 text-muted"
      />
    </div>
  );
}

export function Switch(props: {
  label: string;
  hint?: string;
  on: boolean;
  disabled?: boolean;
  onChange: (on: boolean) => void;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-label={props.label}
      aria-checked={props.on}
      title={props.hint}
      disabled={props.disabled}
      onClick={() => props.onChange(!props.on)}
      className={`h-[22px] w-[38px] shrink-0 rounded-full p-[2px] transition-colors disabled:opacity-40 ${props.on ? 'bg-rose-fill' : 'bg-hover'}`}
    >
      <span
        className={`block size-[18px] rounded-full bg-white shadow-(--shadow-knob) transition-transform ${props.on ? 'translate-x-4' : ''}`}
      />
    </button>
  );
}

export function SectionTitle({ children }: { children: ReactNode }) {
  return <h2 className="text-[12px] font-semibold text-faint">{children}</h2>;
}
