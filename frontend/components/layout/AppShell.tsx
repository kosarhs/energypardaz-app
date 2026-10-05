import { ReactNode } from "react";
import { NotificationBell } from "@/components/notifications/NotificationBell";
import { ProfileCompletionGuard } from "@/components/auth/ProfileCompletionGuard";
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
  const content = (
    <div className="flex min-h-screen">
      <Sidebar items={navItems} footer={sidebarFooter} variant={variant} />
      <div className="flex flex-1 flex-col">
        <Navbar
          breadcrumb={breadcrumb}
          actions={
            <>
              {variant === "customer" && <NotificationBell />}
              {actions}
            </>
          }
        />
        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  );

  if (variant === "staff") {
    return content;
  }

  return <ProfileCompletionGuard>{content}</ProfileCompletionGuard>;
}