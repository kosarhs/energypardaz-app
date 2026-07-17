import { ReactNode } from "react";
import { Navbar } from "./Navbar";
import { Sidebar, type SidebarNavItem } from "./Sidebar";

export function AppShell({
  navItems,
  breadcrumb,
  actions,
  sidebarFooter,
  children,
}: {
  navItems: SidebarNavItem[];
  breadcrumb?: ReactNode;
  actions?: ReactNode;
  sidebarFooter?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="flex min-h-screen">
      <Sidebar items={navItems} footer={sidebarFooter} />
      <div className="flex flex-1 flex-col">
        <Navbar breadcrumb={breadcrumb} actions={actions} />
        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
