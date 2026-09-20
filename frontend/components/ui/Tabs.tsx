"use client";

import { cn } from "@/lib/cn";

export interface TabItem {
  id: string;
  label: string;
}

export function Tabs({
  items,
  value,
  onChange,
  className,
}: {
  items: TabItem[];
  value: string;
  onChange: (id: string) => void;
  className?: string;
}) {
  return (
    <div role="tablist" className={cn("flex flex-wrap gap-1 rounded-xl bg-primary-light/50 p-1", className)}>
      {items.map((item) => {
        const active = value === item.id;
        return (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(item.id)}
            className={cn(
              "flex-1 rounded-lg px-4 py-2 text-body-sm font-medium transition-colors duration-150 min-w-[110px]",
              active ? "bg-primary text-white shadow-card" : "text-ink-700 hover:text-primary-dark"
            )}
          >
            {item.label}
          </button>
        );
      })}
    </div>
  );
}
