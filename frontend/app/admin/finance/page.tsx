"use client";

import { useEffect, useState } from "react";
import { Check, RotateCcw, X } from "lucide-react";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import {
  type AdminTransaction,
  type AdminUser,
  type AdminWalletWithdrawal,
  approveWithdrawal,
  ApiError,
  getAdminTransactions,
  getAdminUsers,
  getWalletWithdrawals,
  type PaymentTransactionStatus,
  rejectWithdrawal,
  type WalletTransactionStatus,
} from "@/lib/api";
import { RELATED_TYPE_LABEL, TRANSACTION_STATUS_BADGE, TRANSACTION_STATUS_LABEL } from "@/lib/adminLabels";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDateTime, formatToman } from "@/lib/format";
import { AdminPermission } from "@/lib/roles";
import { useAdminGuard } from "@/lib/useAdminGuard";

const WITHDRAWAL_STATUS_OPTIONS: { value: WalletTransactionStatus | ""; label: string }[] = [
  { value: "pending", label: "در انتظار تایید" },
  { value: "success", label: "تایید شده" },
  { value: "failed", label: "رد شده" },
  { value: "", label: "همه" },
];

export default function AdminFinancePage() {
  const { me, loading: guardLoading, error: guardError } = useAdminGuard(AdminPermission.finance);

  const [users, setUsers] = useState<AdminUser[]>([]);

  const [withdrawals, setWithdrawals] = useState<AdminWalletWithdrawal[] | null>(null);
  const [withdrawalStatus, setWithdrawalStatus] = useState<WalletTransactionStatus | "">("pending");
  const [withdrawalsLoading, setWithdrawalsLoading] = useState(true);
  const [withdrawalsError, setWithdrawalsError] = useState<string | null>(null);
  const [resolvingId, setResolvingId] = useState<string | null>(null);
  const [resolveError, setResolveError] = useState<string | null>(null);

  const [transactions, setTransactions] = useState<AdminTransaction[] | null>(null);
  const [transactionsLoading, setTransactionsLoading] = useState(true);
  const [transactionsError, setTransactionsError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<PaymentTransactionStatus | "">("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  useEffect(() => {
    if (!me) return;
    const token = getAccessToken();
    if (!token) return;
    getAdminUsers(token).then(setUsers).catch(() => undefined);
  }, [me]);

  useEffect(() => {
    if (!me) return;
    const token = getAccessToken();
    if (!token) return;

    let cancelled = false;
    setWithdrawalsLoading(true);
    getWalletWithdrawals(token, withdrawalStatus || undefined)
      .then((res) => {
        if (cancelled) return;
        setWithdrawals(res);
      })
      .catch((err) => {
        if (cancelled) return;
        setWithdrawalsError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
      })
      .finally(() => {
        if (!cancelled) setWithdrawalsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [me, withdrawalStatus]);

  useEffect(() => {
    if (!me) return;
    const token = getAccessToken();
    if (!token) return;

    let cancelled = false;
    setTransactionsLoading(true);
    getAdminTransactions(token, {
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
        setTransactionsError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
      })
      .finally(() => {
        if (!cancelled) setTransactionsLoading(false);
      });

    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [me, statusFilter, dateFrom, dateTo]);

  function userLabel(userId: string): string {
    const user = users.find((u) => u.id === userId);
    if (!user) return userId.slice(0, 8);
    return user.full_name || user.username || user.phone_number;
  }

  function resetTransactionFilters() {
    setStatusFilter("");
    setDateFrom("");
    setDateTo("");
  }

  async function handleResolve(withdrawal: AdminWalletWithdrawal, action: "approve" | "reject") {
    const token = getAccessToken();
    if (!token) return;

    setResolveError(null);
    setResolvingId(withdrawal.id);
    try {
      const updated =
        action === "approve"
          ? await approveWithdrawal(token, withdrawal.id)
          : await rejectWithdrawal(token, withdrawal.id);

      setWithdrawals((prev) => {
        const list = prev ?? [];
        if (withdrawalStatus && updated.status !== withdrawalStatus) {
          return list.filter((w) => w.id !== withdrawal.id);
        }
        return list.map((w) => (w.id === withdrawal.id ? updated : w));
      });
    } catch (err) {
      setResolveError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setResolvingId(null);
    }
  }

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

  const hasActiveFilters = !!statusFilter || !!dateFrom || !!dateTo;

  return (
    <AdminShell me={me} breadcrumb={<span>مالی</span>}>
      <div className="flex flex-col gap-6">
        <Card className="flex flex-col gap-4">
          <CardHeader
            title="درخواست‌های برداشت از کیف پول"
            description="برداشت‌های در انتظار تایید را بررسی و تایید یا رد کنید."
            action={
              <select
                value={withdrawalStatus}
                onChange={(e) => setWithdrawalStatus(e.target.value as WalletTransactionStatus | "")}
                className="h-11 rounded-xl border border-border bg-surface px-4 text-body-sm text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              >
                {WITHDRAWAL_STATUS_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            }
          />
          {resolveError && <p className="text-body-sm text-danger">{resolveError}</p>}
          {withdrawalsError && <p className="text-body-sm text-danger">{withdrawalsError}</p>}
          {withdrawalsLoading ? (
            <p className="text-body-sm text-ink-500">در حال بارگذاری...</p>
          ) : !withdrawals || withdrawals.length === 0 ? (
            <p className="text-body-sm text-ink-500">درخواستی با این وضعیت یافت نشد.</p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-4 py-3 font-medium">کاربر</th>
                  <th className="px-4 py-3 font-medium">مبلغ</th>
                  <th className="px-4 py-3 font-medium">وضعیت</th>
                  <th className="px-4 py-3 font-medium">تاریخ</th>
                  <th className="px-4 py-3 font-medium">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {withdrawals.map((w) => (
                  <tr key={w.id}>
                    <td className="px-4 py-4 text-body-sm font-medium text-ink-900">{userLabel(w.user_id)}</td>
                    <td className="px-4 py-4 text-body-sm text-ink-700">{formatToman(w.amount)}</td>
                    <td className="px-4 py-4">
                      <Badge variant={TRANSACTION_STATUS_BADGE[w.status]}>{TRANSACTION_STATUS_LABEL[w.status]}</Badge>
                    </td>
                    <td className="px-4 py-4 text-body-sm text-ink-500">{formatDateTime(w.created_at)}</td>
                    <td className="px-4 py-4">
                      {w.status === "pending" ? (
                        <div className="flex items-center gap-2">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={resolvingId === w.id}
                            onClick={() => handleResolve(w, "approve")}
                            className="gap-1 text-success hover:border-success hover:bg-success/10"
                          >
                            <Check size={14} />
                            تایید
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={resolvingId === w.id}
                            onClick={() => handleResolve(w, "reject")}
                            className="gap-1 text-danger hover:border-danger hover:bg-danger/10"
                          >
                            <X size={14} />
                            رد کردن
                          </Button>
                        </div>
                      ) : (
                        <span className="text-caption text-ink-300">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>

        <Card className="flex flex-col gap-4">
          <CardHeader title="فیلترها" description="همه تراکنش‌های پرداخت کاربران را بر اساس وضعیت و بازه تاریخ فیلتر کنید." />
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
                onClick={resetTransactionFilters}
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
            <CardHeader title={`تراکنش‌های پرداخت (${transactions?.length ?? 0})`} className="mb-0" />
          </div>
          {transactionsError && <p className="px-6 pb-4 text-body-sm text-danger">{transactionsError}</p>}
          {transactionsLoading ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">در حال بارگذاری...</p>
          ) : !transactions || transactions.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">تراکنشی با این فیلترها یافت نشد.</p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">کاربر</th>
                  <th className="px-6 py-3 font-medium">نوع</th>
                  <th className="px-6 py-3 font-medium">مبلغ</th>
                  <th className="px-6 py-3 font-medium">درگاه</th>
                  <th className="px-6 py-3 font-medium">مرجع</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                  <th className="px-6 py-3 font-medium">تاریخ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {transactions.map((txn) => (
                  <tr key={txn.id}>
                    <td className="px-6 py-4 text-body-sm font-medium text-ink-900">{userLabel(txn.user_id)}</td>
                    <td className="px-6 py-4 text-body-sm text-ink-700">{RELATED_TYPE_LABEL[txn.related_type]}</td>
                    <td className="px-6 py-4 text-body-sm text-ink-700">{formatToman(txn.amount)}</td>
                    <td className="px-6 py-4 text-body-sm text-ink-700">{txn.gateway}</td>
                    <td className="px-6 py-4 text-body-sm text-ink-500">{txn.gateway_ref}</td>
                    <td className="px-6 py-4">
                      <Badge variant={TRANSACTION_STATUS_BADGE[txn.status]}>{TRANSACTION_STATUS_LABEL[txn.status]}</Badge>
                    </td>
                    <td className="px-6 py-4 text-body-sm text-ink-500">{formatDateTime(txn.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </AdminShell>
  );
}
