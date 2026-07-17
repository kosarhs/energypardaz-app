"use client";

import { type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { LogOut, ShieldCheck } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/Button";
import { type Me, logout as apiLogout } from "@/lib/api";
import { ROLE_LABEL } from "@/lib/adminLabels";
import { clearTokens, getRefreshToken } from "@/lib/auth-storage";
import { adminNavItems } from "@/lib/navigation";

/** Shared shell for every `/admin/*` page - same sidebar, same admin-identity footer (with role badge), same logout. */
export function AdminShell({
  me,
  breadcrumb,
  actions,
  children,
}: {
  me: Me;
  breadcrumb: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const router = useRouter();
  const visibleNavItems = adminNavItems.filter((item) => item.permission(me.role));

  async function handleLogout() {
    const refreshToken = getRefreshToken();
    if (refreshToken) {
      try {
        await apiLogout(refreshToken);
      } catch {
        // Logout should never appear to get stuck, even if this call fails.
      }
    }
    clearTokens();
    router.push("/login");
  }

  return (
    <AppShell
      navItems={visibleNavItems}
      variant="staff"
      breadcrumb={
        <div className="flex items-center gap-2">
          <ShieldCheck size={16} className="text-primary" />
          <span>پنل مدیریت</span>
          <span className="text-ink-300">/</span>
          {breadcrumb}
        </div>
      }
      actions={actions}
      sidebarFooter={
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-3 rounded-xl bg-primary-light p-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary text-body-sm font-bold text-white">
              {(me.full_name || me.username || me.phone_number).slice(0, 1)}
            </span>
            <div className="min-w-0 text-body-sm">
              <p className="truncate font-semibold text-ink-900">{me.full_name || me.username || me.phone_number}</p>
              <p className="truncate text-caption text-primary-dark">{ROLE_LABEL[me.role]}</p>
            </div>
          </div>
          <Button variant="ghost" size="sm" className="justify-start gap-2" onClick={handleLogout}>
            <LogOut size={16} />
            خروج از حساب
          </Button>
        </div>
      }
    >
      {children}
    </AppShell>
  );
}
