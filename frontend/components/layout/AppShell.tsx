import { ReactNode } from "react";
import { NotificationBell } from "@/components/notifications/NotificationBell";
import { Navbar } from "./Navbar";
import { Sidebar, type SidebarNavItem } from "./Sidebar";

export function AppShell({
  navItems,
  breadcrumb,
  actions,
  sidebarFooter,
  variant = "customer",
  children,
}: {
  navItems: SidebarNavItem[];
  breadcrumb?: ReactNode;
  actions?: ReactNode;
  sidebarFooter?: ReactNode;
  /** "staff" gives the shell a visibly different (dark sidebar) look - see `Sidebar`'s `variant` prop. Only `AdminShell` sets this. */
  variant?: "customer" | "staff";
  children: ReactNode;
}) {
  return (
    <div className="flex min-h-screen">
      <Sidebar items={navItems} footer={sidebarFooter} variant={variant} />
      <div className="flex flex-1 flex-col">
        <Navbar
          breadcrumb={breadcrumb}
          actions={
            <>
              {/* Only the customer-facing shell gets the bell - staff/admin has no "own notifications" concept yet. */}
              {variant === "customer" && <NotificationBell />}
              {actions}
            </>
          }
        />
        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
