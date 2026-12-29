import type { ReactNode } from 'react';

interface SliderRowProps {
  label: string;
  hint?: string;
  value: number;
  min: number;
  max: number;
  step: number;
  format: (v: number) => string;
  onChange: (v: number) => void;
  disabled?: boolean;
}

export function SliderRow({ label, hint, value, min, max, step, format, onChange, disabled }: SliderRowProps) {
  return (
    <label className={`slider-row ${disabled ? 'is-disabled' : ''}`}>
      <span className="slider-row__head">
        <span className="slider-row__label">{label}</span>
        <span className="slider-row__value">{format(value)}</span>
      </span>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(Number(e.target.value))}
        aria-label={label}
      />
      {hint && <span className="slider-row__hint">{hint}</span>}
    </label>
  );
}

interface SegmentedProps<T extends string | number> {
  label?: string;
  options: { value: T; label: string }[];
  value: T;
  onChange: (v: T) => void;
  disabled?: boolean;
}

export function Segmented<T extends string | number>({ label, options, value, onChange, disabled }: SegmentedProps<T>) {
  return (
    <div className={`segmented-wrap ${disabled ? 'is-disabled' : ''}`}>
      {label && <span className="slider-row__label">{label}</span>}
      <div className="segmented" role="group" aria-label={label}>
        {options.map((opt) => (
          <button
            key={String(opt.value)}
            type="button"
            className={`segmented__btn ${opt.value === value ? 'is-active' : ''}`}
            aria-pressed={opt.value === value}
            disabled={disabled}
            onClick={() => onChange(opt.value)}
          >
            {opt.label}
          </button>
        ))}
      </div>
    </div>
  );
}

export function SectionTitle({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="section-title">
      <h3>{children}</h3>
      {right && <div className="section-title__right">{right}</div>}
    </div>
  );
}
