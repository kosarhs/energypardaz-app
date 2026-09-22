"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import {
  ArrowLeftRight,
  BarChart3,
  Building2,
  ChevronLeft,
  Clock,
  SlidersHorizontal,
  Ticket as TicketIcon,
  TrendingUp,
  Users,
  ShoppingCart,
  Wallet,
} from "lucide-react";

import { AdminShell } from "@/components/layout/AdminShell";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { KpiCard } from "@/components/ui/KpiCard";
import {
  type AdminTicket,
  type AdminUser,
  ApiError,
  getAdminTickets,
  getAdminUsers,
  getSalesReport,
  getWalletWithdrawals,
  type SalesReport,
} from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatNumber, formatToman } from "@/lib/format";
import { AdminPermission, ROLE_HOME_LABEL } from "@/lib/roles";
import { useAdminGuard } from "@/lib/useAdminGuard";

interface QuickLink {
  href: string;
  label: string;
  description: string;
  icon: ReactNode;
}

const ALL_QUICK_LINKS: (QuickLink & { permission: keyof typeof AdminPermission })[] = [
  { href: "/admin/tickets", label: "درخواست‌های پشتیبانی", description: "مشاهده و مدیریت تیکت‌ها", icon: <TicketIcon size={20} />, permission: "tickets" },
  { href: "/admin/users", label: "کاربران", description: "مدیریت حساب‌های کاربری", icon: <Users size={20} />, permission: "users" },
  { href: "/admin/departments", label: "بخش‌ها", description: "مدیریت بخش‌های سازمانی", icon: <Building2 size={20} />, permission: "departments" },
  { href: "/admin/finance", label: "مالی", description: "تراکنش‌ها و برداشت‌های کیف پول", icon: <Wallet size={20} />, permission: "finance" },
  { href: "/admin/orders", label: "خریدهای کاربران", description: "مشاهده خریدهای نقدی و اعتباری کاربران", icon: <ShoppingCart size={20} />, permission: "orders" },
  { href: "/admin/pricing", label: "قیمت‌گذاری", description: "ویرایش نرخ‌های مصرف", icon: <SlidersHorizontal size={20} />, permission: "pricing" },
  { href: "/admin/reports", label: "گزارش‌ها", description: "گزارش فروش و پشتیبانی", icon: <BarChart3 size={20} />, permission: "reports" },
];

/**
 * `/admin`'s aggregate dashboard - replaces what used to be a bare
 * redirect to `/admin/users`. Every staff role lands here after login/OTP
 * (spec §10's staff branch); the KPIs and quick-links below adapt to
 * whatever that role can actually see, since `support_agent`/`dept_admin`
 * only ever get a department-scoped slice of the ticket data, and revenue
 * (`getSalesReport`)/user-count/withdrawals are `super_admin`-only.
 */
export default function AdminDashboardPage() {
  const { me, loading: guardLoading, error: guardError } = useAdminGuard(AdminPermission.dashboard);

  const [tickets, setTickets] = useState<AdminTicket[] | null>(null);
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [sales, setSales] = useState<SalesReport | null>(null);
  const [pendingWithdrawals, setPendingWithdrawals] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!me) return;
    const token = getAccessToken();
    if (!token) return;

    let cancelled = false;
    const isSuperAdmin = me.role === "super_admin";

    Promise.all([
      // Already correctly department-scoped server-side for
      // support_agent/dept_admin - see admin/router.py's `list_all_tickets`.
      getAdminTickets(token),
      isSuperAdmin ? getAdminUsers(token) : Promise.resolve(null),
      isSuperAdmin ? getSalesReport(token) : Promise.resolve(null),
      isSuperAdmin ? getWalletWithdrawals(token, "pending") : Promise.resolve(null),
    ])
      .then(([ticketsRes, usersRes, salesRes, withdrawalsRes]) => {
        if (cancelled) return;
        setTickets(ticketsRes);
        setUsers(usersRes);
        setSales(salesRes);
        setPendingWithdrawals(withdrawalsRes ? withdrawalsRes.length : null);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [me]);

  if (guardLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  if (guardError || !me) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4">
        <p className="text-body text-danger">{guardError ?? "خطای نامشخص."}</p>
        <Button variant="outline" onClick={() => window.location.reload()}>
          تلاش دوباره
        </Button>
      </main>
    );
  }

  const closedCount = tickets?.filter((t) => t.status === "closed").length ?? 0;
  const totalCount = tickets?.length ?? 0;
  const openCount = totalCount - closedCount;
  const now = Date.now();
  const overdueCount =
    tickets?.filter((t) => t.status !== "closed" && t.sla_due_at !== null && new Date(t.sla_due_at).getTime() < now)
      .length ?? 0;

  const availableLinks = ALL_QUICK_LINKS.filter((link) => AdminPermission[link.permission](me.role));

  return (
    <AdminShell me={me} breadcrumb={<span>داشبورد مدیریت</span>}>
      <div className="flex flex-col gap-6">
        <Card>
          <CardHeader
            title={`خوش آمدید، ${me.full_name || me.username || me.phone_number}`}
            description={`${ROLE_HOME_LABEL[me.role]} - نمای کلی وضعیت فعلی سیستم بر اساس دسترسی نقش شما.`}
          />
        </Card>

        {error && (
          <Card>
            <p className="text-body-sm text-danger">{error}</p>
          </Card>
        )}

        {loading ? (
          <Card>
            <p className="text-body-sm text-ink-500">در حال بارگذاری آمار...</p>
          </Card>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard icon={<TicketIcon size={20} />} label="درخواست‌های باز" value={formatNumber(openCount)} />
            <KpiCard icon={<Clock size={20} />} label="دارای تاخیر (SLA)" value={formatNumber(overdueCount)} />
            <KpiCard icon={<TicketIcon size={20} />} label="کل درخواست‌ها" value={formatNumber(totalCount)} />
            {me.role === "super_admin" ? (
              <>
                <KpiCard icon={<Users size={20} />} label="تعداد کاربران" value={formatNumber(users?.length ?? 0)} />
                <KpiCard icon={<TrendingUp size={20} />} label="درآمد کل" value={formatToman(sales?.total_revenue ?? "0")} />
                <KpiCard icon={<ArrowLeftRight size={20} />} label="سفارش‌های پرداخت‌شده" value={formatNumber(sales?.paid_order_count ?? 0)} />
                <KpiCard icon={<Wallet size={20} />} label="برداشت‌های در انتظار تایید" value={formatNumber(pendingWithdrawals ?? 0)} />
              </>
            ) : (
              <KpiCard icon={<TicketIcon size={20} />} label="بسته‌شده" value={formatNumber(closedCount)} />
            )}
          </div>
        )}

        <Card>
          <CardHeader title="دسترسی سریع" description="بخش‌هایی از پنل مدیریت که با نقش شما در دسترس است." />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {availableLinks.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className="flex items-center gap-3 rounded-xl border border-border p-4 transition-colors hover:border-primary-400 hover:bg-primary-light"
              >
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary-light text-primary-dark">
                  {link.icon}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-body-sm font-semibold text-ink-900">{link.label}</p>
                  <p className="truncate text-caption text-ink-500">{link.description}</p>
                </div>
                <ChevronLeft size={16} className="shrink-0 text-ink-300" />
              </Link>
            ))}
          </div>
        </Card>
      </div>
    </AdminShell>
  );
}
