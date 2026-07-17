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
  /**
   * "staff" renders a visibly different (dark) shell instead of the
   * customer app's light one - the user's explicit ask for the two apps to
   * look distinct at a glance, not just route differently. Used only by
   * `AdminShell`; every customer page keeps the default "customer" look.
   */
  variant?: "customer" | "staff";
}

/** Collapsible sidebar menu. Sits on the right edge of the app shell automatically, since flex row layout follows `dir="rtl"` from the root layout. */
export function Sidebar({ items, footer, variant = "customer" }: SidebarProps) {
  const [collapsed, setCollapsed] = useState(false);
  const pathname = usePathname();
  const isStaff = variant === "staff";

  return (
    <aside
      className={cn(
        "flex h-screen flex-col justify-between border-l transition-[width] duration-300",
        isStaff ? "border-ink-900/40 bg-ink-900" : "border-border bg-surface",
        collapsed ? "w-20" : "w-72"
      )}
    >
      <div>
        <div className="flex items-center justify-between px-4 py-6">
          {!collapsed && (
            <div className="flex flex-col gap-1">
              <Logo showWordmark={!isStaff} />
              {isStaff && (
                <div className="flex items-center gap-2">
                  <span className="text-heading-3 text-white">انرژی‌پرداز</span>
                  <span className="inline-flex items-center rounded-full bg-primary-400/25 px-2 py-0.5 text-caption font-semibold text-primary-300">
                    پنل کارکنان
                  </span>
                </div>
              )}
            </div>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "باز کردن منو" : "بستن منو"}
            className={cn(
              "flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-colors",
              isStaff ? "text-ink-300 hover:bg-white/10 hover:text-white" : "text-ink-500 hover:bg-primary-light hover:text-primary-dark",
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
                    : isStaff
                      ? "text-ink-300 hover:bg-white/10 hover:text-white"
                      : "text-ink-700 hover:bg-primary-light hover:text-primary-dark"
                )}
              >
                <span className="shrink-0 [&>svg]:h-[18px] [&>svg]:w-[18px]">{item.icon}</span>
                {!collapsed && <span className="flex-1 text-right">{item.label}</span>}
                {!collapsed && item.badge !== undefined && (
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-caption font-semibold",
                      active ? "bg-white/20 text-white" : isStaff ? "bg-white/10 text-white" : "bg-primary-light text-primary-dark"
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

      {footer && !collapsed && (
        <div className={cn("border-t p-4", isStaff ? "border-white/10" : "border-border")}>{footer}</div>
      )}
    </aside>
  );
}
