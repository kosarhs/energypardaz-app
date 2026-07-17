import {
  ArrowLeftRight,
  BarChart3,
  Building2,
  FileText,
  LayoutDashboard,
  LifeBuoy,
  Receipt,
  SlidersHorizontal,
  Ticket,
  Users,
  Wallet,
  Zap,
} from "lucide-react";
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

/** Shared across every `<AdminShell />` page (`/admin/*`) - only rendered for `dept_admin`/`super_admin` users. */
export const adminNavItems: SidebarNavItem[] = [
  { label: "کاربران", href: "/admin/users", icon: <Users size={18} /> },
  { label: "بخش‌ها", href: "/admin/departments", icon: <Building2 size={18} /> },
  { label: "درخواست‌های پشتیبانی", href: "/admin/tickets", icon: <Ticket size={18} /> },
  { label: "مالی", href: "/admin/finance", icon: <Wallet size={18} /> },
  { label: "قیمت‌گذاری", href: "/admin/pricing", icon: <SlidersHorizontal size={18} /> },
  { label: "گزارش‌ها", href: "/admin/reports", icon: <BarChart3 size={18} /> },
];
