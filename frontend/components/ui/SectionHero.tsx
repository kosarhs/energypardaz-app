import { ReactNode } from "react";
import { cn } from "@/lib/cn";

/**
 * Decorative header block for section headers / the login hero area, per
 * the design brief. Layers bg2.png (the flowing abstract line graphic,
 * frontend/public/branding/bg2.png) at low opacity over a primary→accent
 * gradient - if that file is ever missing, the gradient alone still
 * looks fully intentional on its own.
 */
export function SectionHero({
  title,
  description,
  actions,
  className,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "relative overflow-hidden rounded-3xl bg-gradient-to-l from-primary-700 via-primary-600 to-accent-500 px-8 py-10 text-white shadow-card",
        className
      )}
    >
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[url('/branding/bg2.png')] bg-cover bg-center opacity-20 mix-blend-soft-light"
      />
      <div className="relative z-10 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-heading-1 text-white">{title}</h2>
          {description && <p className="mt-2 max-w-xl text-body text-white/85">{description}</p>}
        </div>
        {actions && <div className="flex shrink-0 items-center gap-3">{actions}</div>}
      </div>
    </div>
  );
}
