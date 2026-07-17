import { InputHTMLAttributes, forwardRef, useId } from "react";
import { cn } from "@/lib/cn";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  hint?: string;
  error?: string;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ className, label, hint, error, id, ...props }, ref) => {
    const generatedId = useId();
    const inputId = id ?? generatedId;

    return (
      <div className="flex flex-col gap-1.5">
        {label && (
          <label htmlFor={inputId} className="text-body-sm font-medium text-ink-700">
            {label}
          </label>
        )}
        <input
          id={inputId}
          ref={ref}
          className={cn(
            "h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 placeholder:text-ink-300",
            "outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100",
            error && "border-danger focus:border-danger focus:ring-danger/20",
            className
          )}
          aria-invalid={!!error}
          {...props}
        />
        {error ? (
          <span className="text-caption text-danger">{error}</span>
        ) : hint ? (
          <span className="text-caption text-ink-500">{hint}</span>
        ) : null}
      </div>
    );
  }
);
Input.displayName = "Input";
