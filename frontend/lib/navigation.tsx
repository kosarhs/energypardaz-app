import { ArrowLeftRight, FileText, LayoutDashboard, LifeBuoy, Receipt, Wallet, Zap } from "lucide-react";
import type { SidebarNavItem } from "@/components/layout/Sidebar";

/** Shared across every authenticated page's `<AppShell navItems={...} />`, so the sidebar is identical everywhere. */
export const mainNavItems: SidebarNavItem[] = [
  { label: "داشبورد", href: "/dashboard", icon: <LayoutDashboard size={18} /> },
  { label: "قبض‌های من", href: "/bills", icon: <FileText size={18} /> },
  { label: "خرید برق", href: "/purchase", icon: <Zap size={18} /> },
  { label: "کیف پول", href: "/wallet", icon: <Wallet size={18} /> },
  { label: "فاکتورها", href: "/invoices", icon: <Receipt size={18} /> },
  { label: "تراکنش‌ها", href: "/transactions", icon: <ArrowLeftRight size={18} /> },
  { label: "پشتیبانی", href: "/support", icon: <LifeBuoy size={18} /> },
];
