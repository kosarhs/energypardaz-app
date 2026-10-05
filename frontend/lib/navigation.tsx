import {
  ArrowLeftRight,
  BarChart3,
  Building2,
  ClipboardList,
  FileText,
  ShoppingCart,
  LayoutDashboard,
  LifeBuoy,
  Megaphone,
  Receipt,
  Settings,
  SlidersHorizontal,
  Ticket,
  Users,
  Wallet,
  Zap,
} from "lucide-react";
import type { SidebarNavItem } from "@/components/layout/Sidebar";
import type { UserRole } from "@/lib/api";
import { AdminPermission } from "@/lib/roles";

/** Shared across every authenticated page's `<AppShell navItems={...} />`, so the sidebar is identical everywhere. */
export const mainNavItems: SidebarNavItem[] = [
  { label: "داشبورد", href: "/dashboard", icon: <LayoutDashboard size={18} /> },
  { label: "قبض‌های من", href: "/bills", icon: <FileText size={18} /> },
  { label: "خرید برق", href: "/purchase", icon: <Zap size={18} /> },
  { label: "کیف پول", href: "/wallet", icon: <Wallet size={18} /> },
  { label: "اعتبار من", href: "/credit", icon: <Wallet size={18} /> },
  { label: "فاکتورها", href: "/invoices", icon: <Receipt size={18} /> },
  { label: "تراکنش‌ها", href: "/transactions", icon: <ArrowLeftRight size={18} /> },
  { label: "پشتیبانی", href: "/support", icon: <LifeBuoy size={18} /> },
  { label: "حساب کاربری", href: "/profile", icon: <Settings size={18} /> },
];

/**
 * Shared across every `<AdminShell />` page (`/admin/*`) - rendered for any
 * staff role (`support_agent`/`dept_admin`/`super_admin`), but each item
 * carries the `AdminPermission` check that decides whether THIS particular
 * role sees it at all. `AdminShell` filters this list against the current
 * user's role before handing it to `<Sidebar>`, so e.g. a `support_agent`
 * never even sees "??????????????"/"????????"/... in the menu, not just gets blocked
 * from the page.
 */
export const adminNavItems: (SidebarNavItem & { permission: (role: UserRole) => boolean })[] = [
  { label: "داشبورد", href: "/admin", icon: <LayoutDashboard size={18} />, permission: AdminPermission.dashboard },
  { label: "پرونده مشتریان", href: "/admin/customers", icon: <ClipboardList size={18} />, permission: AdminPermission.customers },
  { label: "درخواست‌های اعتباری", href: "/admin/credit-requests", icon: <ClipboardList size={18} />, permission: AdminPermission.creditRequests },
  { label: "درخواست‌های پشتیبانی", href: "/admin/tickets", icon: <Ticket size={18} />, permission: AdminPermission.tickets },
  { label: "کاربران", href: "/admin/users", icon: <Users size={18} />, permission: AdminPermission.users },
  { label: "بخش‌ها", href: "/admin/departments", icon: <Building2 size={18} />, permission: AdminPermission.departments },
  { label: "خریدهای کاربران", href: "/admin/orders", icon: <ShoppingCart size={18} />, permission: AdminPermission.orders },
  { label: "مالی", href: "/admin/finance", icon: <Wallet size={18} />, permission: AdminPermission.finance },
  { label: "قیمت‌گذاری", href: "/admin/pricing", icon: <SlidersHorizontal size={18} />, permission: AdminPermission.pricing },
  { label: "گزارش‌ها", href: "/admin/reports", icon: <BarChart3 size={18} />, permission: AdminPermission.reports },
  {
    label: "کمپین‌های اطلاع‌رسانی",
    href: "/admin/notifications/campaigns",
    icon: <Megaphone size={18} />,
    permission: AdminPermission.notifications,
  },
  { label: "تنظیمات", href: "/admin/settings", icon: <Settings size={18} />, permission: AdminPermission.settings },
];


