"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Logo } from "@/components/ui/Logo";
import { cn } from "@/lib/cn";

export interface SidebarNavItem {
  label: string;
  href: string;
  // A rendered icon element (e.g. `<LayoutDashboard size={18} />`), not a
  // component reference - this crosses a Server -> Client Component
  // boundary (page.tsx is a server component, Sidebar is "use client"),
  // and only serializable values (including already-rendered elements)
  // can cross that boundary; a bare function reference cannot.
  icon: ReactNode;
  badge?: string | number;
}

export interface SidebarProps {
  items: SidebarNavItem[];
  footer?: ReactNode;
}

/** Collapsible sidebar menu. Sits on the right edge of the app shell automatically, since flex row layout follows `dir="rtl"` from the root layout. */
export function Sidebar({ items, footer }: SidebarProps) {
  const [collapsed, setCollapsed] = useState(false);
  const pathname = usePathname();

  return (
    <aside
      className={cn(
        "flex h-screen flex-col justify-between border-l border-border bg-surface transition-[width] duration-300",
        collapsed ? "w-20" : "w-72"
      )}
    >
      <div>
        <div className="flex items-center justify-between px-4 py-6">
          {!collapsed && <Logo />}
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "باز کردن منو" : "بستن منو"}
            className={cn(
              "flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-ink-500 transition-colors hover:bg-primary-light hover:text-primary-dark",
              collapsed && "mx-auto"
            )}
          >
            {collapsed ? <ChevronLeft size={18} /> : <ChevronRight size={18} />}
          </button>
        </div>

        <nav className="flex flex-col gap-1 px-3">
          {items.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                title={collapsed ? item.label : undefined}
                className={cn(
                  "flex items-center gap-3 rounded-xl px-3 py-2.5 text-body-sm font-medium transition-colors",
                  collapsed && "justify-center",
                  active
                    ? "bg-primary text-white shadow-card"
                    : "text-ink-700 hover:bg-primary-light hover:text-primary-dark"
                )}
              >
                <span className="shrink-0 [&>svg]:h-[18px] [&>svg]:w-[18px]">{item.icon}</span>
                {!collapsed && <span className="flex-1 text-right">{item.label}</span>}
                {!collapsed && item.badge !== undefined && (
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-caption font-semibold",
                      active ? "bg-white/20 text-white" : "bg-primary-light text-primary-dark"
                    )}
                  >
                    {item.badge}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
      </div>

      {footer && !collapsed && <div className="border-t border-border p-4">{footer}</div>}
    </aside>
  );
}
