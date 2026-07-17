"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { LogOut, RotateCcw } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Badge, type BadgeVariant } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import {
  ApiError,
  getMe,
  getTransactions,
  logout as apiLogout,
  type Me,
  type PaymentTransaction,
  type PaymentTransactionStatus,
} from "@/lib/api";
import { clearTokens, getAccessToken, getRefreshToken } from "@/lib/auth-storage";
import { formatDateTime, formatToman } from "@/lib/format";
import { mainNavItems } from "@/lib/navigation";
import { redirectStaffAwayFromCustomerPage } from "@/lib/roles";

const STATUS_LABEL: Record<PaymentTransactionStatus, string> = {
  pending: "در انتظار",
  success: "موفق",
  failed: "ناموفق",
};

const STATUS_BADGE: Record<PaymentTransactionStatus, BadgeVariant> = {
  pending: "warning",
  success: "success",
  failed: "danger",
};

const RELATED_TYPE_LABEL: Record<PaymentTransaction["related_type"], string> = {
  wallet_topup: "شارژ کیف پول",
  order_payment: "پرداخت سفارش",
};

export default function TransactionsPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [transactions, setTransactions] = useState<PaymentTransaction[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filterLoading, setFilterLoading] = useState(false);

  const [statusFilter, setStatusFilter] = useState<PaymentTransactionStatus | "">("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    getMe(token)
      .then((meRes) => {
        if (cancelled) return;
        if (redirectStaffAwayFromCustomerPage(meRes.role, router)) return;
        setMe(meRes);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearTokens();
          router.replace("/login");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [router]);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) return;

    let cancelled = false;
    setFilterLoading(true);
    getTransactions(token, {
      status: statusFilter || undefined,
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
    })
      .then((res) => {
        if (cancelled) return;
        setTransactions(res);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearTokens();
          router.replace("/login");
          return;
        }
        setError("در دریافت تراکنش‌ها خطایی رخ داد. لطفاً صفحه را دوباره بار کنید.");
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
          setFilterLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter, dateFrom, dateTo]);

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

  function resetFilters() {
    setStatusFilter("");
    setDateFrom("");
    setDateTo("");
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  if (error || !me || !transactions) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4">
        <p className="text-body text-danger">{error ?? "خطای نامشخص."}</p>
        <Button variant="outline" onClick={() => window.location.reload()}>
          تلاش دوباره
        </Button>
      </main>
    );
  }

  const hasActiveFilters = !!statusFilter || !!dateFrom || !!dateTo;

  return (
    <AppShell
      navItems={mainNavItems}
      breadcrumb={<span>تراکنش‌ها</span>}
      sidebarFooter={
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-3 rounded-xl bg-primary-light p-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary text-body-sm font-bold text-white">
              {(me.full_name || me.username || me.phone_number).slice(0, 1)}
            </span>
            <div className="min-w-0 text-body-sm">
              <p className="truncate font-semibold text-ink-900">{me.full_name || me.username || me.phone_number}</p>
              <p className="truncate text-caption text-ink-500">{me.phone_number}</p>
            </div>
          </div>
          <Button variant="ghost" size="sm" className="justify-start gap-2" onClick={handleLogout}>
            <LogOut size={16} />
            خروج از حساب
          </Button>
        </div>
      }
    >
      <div className="flex flex-col gap-6">
        <Card className="flex flex-col gap-4">
          <CardHeader title="فیلترها" description="تراکنش‌ها را بر اساس بازه تاریخ و وضعیت فیلتر کنید." />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div className="flex flex-col gap-1.5">
              <label className="text-body-sm font-medium text-ink-700">وضعیت</label>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as PaymentTransactionStatus | "")}
                className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              >
                <option value="">همه وضعیت‌ها</option>
                <option value="pending">در انتظار</option>
                <option value="success">موفق</option>
                <option value="failed">ناموفق</option>
              </select>
            </div>
            <Input label="از تاریخ" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
            <Input label="تا تاریخ" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
            <div className="flex items-end">
              <Button
                type="button"
                variant="outline"
                disabled={!hasActiveFilters}
                onClick={resetFilters}
                className="w-full gap-2"
              >
                <RotateCcw size={16} />
                پاک کردن فیلترها
              </Button>
            </div>
          </div>
        </Card>

        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <CardHeader title={`تراکنش‌های پرداخت (${transactions.length})`} className="mb-0" />
          </div>
          {filterLoading ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">در حال بارگذاری...</p>
          ) : transactions.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">تراکنشی با این فیلترها یافت نشد.</p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">نوع</th>
                  <th className="px-6 py-3 font-medium">مبلغ</th>
                  <th className="px-6 py-3 font-medium">درگاه</th>
                  <th className="px-6 py-3 font-medium">مرجع درگاه</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                  <th className="px-6 py-3 font-medium">تاریخ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {transactions.map((txn) => (
                  <tr key={txn.id}>
                    <td className="px-6 py-4 text-body-sm font-medium text-ink-900">
                      {RELATED_TYPE_LABEL[txn.related_type]}
                    </td>
                    <td className="px-6 py-4 text-body-sm text-ink-700">{formatToman(txn.amount)}</td>
                    <td className="px-6 py-4 text-body-sm text-ink-700">{txn.gateway}</td>
                    <td className="px-6 py-4 text-body-sm text-ink-500">{txn.gateway_ref}</td>
                    <td className="px-6 py-4">
                      <Badge variant={STATUS_BADGE[txn.status]}>{STATUS_LABEL[txn.status]}</Badge>
                    </td>
                    <td className="px-6 py-4 text-body-sm text-ink-500">{formatDateTime(txn.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </AppShell>
  );
}
