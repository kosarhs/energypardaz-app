"use client";

import { cn } from "@/lib/cn";

export interface SwitchProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
  label?: string;
}

/**
 * Simple on/off toggle, styled to match the rest of the design system
 * (primary color when on). Uses `justify-start`/`justify-end` (not a
 * manual `translate-x`) to move the knob, since flexbox's `justify-*` is
 * logical (start/end) and mirrors correctly under the app's `dir="rtl"`
 * root layout automatically - a physical `translate-x` would not.
 */
export function Switch({ checked, onChange, disabled, label }: SwitchProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cn(
        "flex h-6 w-11 shrink-0 items-center rounded-full p-0.5 transition-colors duration-200",
        checked ? "justify-end bg-primary" : "justify-start bg-ink-300/40",
        "disabled:cursor-not-allowed disabled:opacity-50"
      )}
    >
      <span className="h-5 w-5 rounded-full bg-white shadow-card transition-transform duration-200" />
    </button>
  );
}
