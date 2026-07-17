"use client";

import Image from "next/image";
import { useState } from "react";
import { cn } from "@/lib/cn";

/**
 * Renders the real logo from frontend/public/branding/logo.png. Falls
 * back to a plain initials mark instead of a broken-image icon if that
 * file is ever missing/renamed (kept defensive rather than assuming the
 * asset is always there).
 */
export function Logo({ className, showWordmark = true }: { className?: string; showWordmark?: boolean }) {
  const [logoFailed, setLogoFailed] = useState(false);

  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <span className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary-light">
        {!logoFailed && (
          <Image
            src="/branding/logo.png"
            alt="انرژی‌پرداز"
            fill
            sizes="36px"
            className="object-contain p-1.5"
            onError={() => setLogoFailed(true)}
          />
        )}
        {logoFailed && <span className="text-body-sm font-bold text-primary-dark">اپ</span>}
      </span>
      {showWordmark && <span className="text-heading-3 text-ink-900">انرژی‌پرداز</span>}
    </div>
  );
}
