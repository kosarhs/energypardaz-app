"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ArrowDownToLine, ArrowUpFromLine, Check, LogOut, Wallet as WalletIcon, X } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Badge, type BadgeVariant } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import {
  ApiError,
  depositToWallet,
  getMe,
  getWallet,
  getWalletTransactions,
  logout as apiLogout,
  type Me,
  mockWalletCallback,
  type Wallet,
  type WalletTransaction,
  withdrawFromWallet,
} from "@/lib/api";
import { clearTokens, getAccessToken, getRefreshToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDateTime, formatToman } from "@/lib/format";
import { mainNavItems } from "@/lib/navigation";
import { redirectStaffAwayFromCustomerPage } from "@/lib/roles";

const STATUS_LABEL: Record<WalletTransaction["status"], string> = {
  pending: "در انتظار تایید",
  success: "موفق",
  failed: "ناموفق",
};

const STATUS_BADGE: Record<WalletTransaction["status"], BadgeVariant> = {
  pending: "warning",
  success: "success",
  failed: "danger",
};

const TYPE_LABEL: Record<WalletTransaction["type"], string> = {
  deposit: "واریز",
  withdraw: "برداشت",
};

type ActiveForm = "deposit" | "withdraw" | null;

export default function WalletPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const [transactions, setTransactions] = useState<WalletTransaction[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeForm, setActiveForm] = useState<ActiveForm>(null);
  const [amount, setAmount] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [infoMessage, setInfoMessage] = useState<string | null>(null);
  const [redirecting, setRedirecting] = useState<string | null>(null);
  const [resolvingId, setResolvingId] = useState<string | null>(null);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    Promise.all([getMe(token), getWallet(token), getWalletTransactions(token)])
      .then(([meRes, walletRes, txnsRes]) => {
        if (cancelled) return;
        if (redirectStaffAwayFromCustomerPage(meRes.role, router)) return;
        setMe(meRes);
        setWallet(walletRes);
        setTransactions(txnsRes);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearTokens();
          router.replace("/login");
          return;
        }
        setError("در دریافت اطلاعات کیف پول خطایی رخ داد. لطفاً صفحه را دوباره بار کنید.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [router]);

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

  function openForm(form: ActiveForm) {
    setActiveForm(form);
    setAmount("");
    setFormError(null);
    setInfoMessage(null);
  }

  function closeForm() {
    setActiveForm(null);
    setFormError(null);
  }

  async function handleSubmitAmount(e: FormEvent) {
    e.preventDefault();
    setFormError(null);

    const value = Number(amount);
    if (!amount || value <= 0) {
      setFormError("مبلغ باید بزرگ‌تر از صفر باشد.");
      return;
    }

    const token = getAccessToken();
    if (!token) return;

    setSubmitting(true);
    try {
      if (activeForm === "deposit") {
        const { transaction, redirect_url } = await depositToWallet(token, amount);
        setTransactions((prev) => [transaction, ...(prev ?? [])]);
        setActiveForm(null);
        setRedirecting(redirect_url);
        setTimeout(() => {
          window.location.href = redirect_url;
        }, 1500);
      } else if (activeForm === "withdraw") {
        const { transaction, message } = await withdrawFromWallet(token, amount);
        setTransactions((prev) => [transaction, ...(prev ?? [])]);
        const updatedWallet = await getWallet(token);
        setWallet(updatedWallet);
        setInfoMessage(message === "Withdrawal request created and is pending confirmation." ? "درخواست برداشت ثبت شد و در انتظار تایید است." : message);
        setActiveForm(null);
      }
    } catch (err) {
      setFormError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleMockResolve(txn: WalletTransaction, status: "success" | "failed") {
    const token = getAccessToken();
    if (!token) return;
    setResolvingId(txn.id);
    try {
      const result = await mockWalletCallback(token, txn.id, status);
      setTransactions((prev) => (prev ?? []).map((t) => (t.id === txn.id ? result.transaction : t)));
      setWallet(result.wallet);
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setResolvingId(null);
    }
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  if (error || !me || !wallet || !transactions) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4">
        <p className="text-body text-danger">{error ?? "خطای نامشخص."}</p>
        <Button variant="outline" onClick={() => window.location.reload()}>
          تلاش دوباره
        </Button>
      </main>
    );
  }

  return (
    <AppShell
      navItems={mainNavItems}
      breadcrumb={<span>کیف پول</span>}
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
        {redirecting && (
          <div className="rounded-2xl bg-primary-light p-4 text-body-sm text-primary-dark">
            درخواست واریز شما ثبت شد. در حال انتقال به درگاه پرداخت (آزمایشی)... چون درگاه واقعی هنوز متصل نشده، این
            آدرس یک آدرس آزمایشی و غیرواقعی است.
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card className="flex flex-col gap-5">
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary-light text-primary-dark">
                <WalletIcon size={20} />
              </span>
              <div>
                <p className="text-body font-semibold text-ink-900">موجودی کیف پول</p>
                <p className="text-caption text-ink-500">آخرین بروزرسانی: {formatDateTime(wallet.updated_at)}</p>
              </div>
            </div>
            <span className="text-display text-ink-900">{formatToman(wallet.balance)}</span>
            <div className="flex items-center gap-3">
              <Button className="flex-1 gap-2" onClick={() => openForm("deposit")}>
                <ArrowDownToLine size={16} />
                واریز
              </Button>
              <Button variant="outline" className="flex-1 gap-2" onClick={() => openForm("withdraw")}>
                <ArrowUpFromLine size={16} />
                برداشت
              </Button>
            </div>
            {infoMessage && <p className="text-body-sm text-success">{infoMessage}</p>}
          </Card>

          <Card className="flex flex-col gap-4">
            <CardHeader
              title={activeForm === "withdraw" ? "برداشت از کیف پول" : "واریز به کیف پول"}
              description={
                activeForm === "withdraw"
                  ? "مبلغ درخواستی از موجودی شما کسر و درخواست شما ثبت می‌شود."
                  : "پس از ثبت، به درگاه پرداخت (آزمایشی) منتقل می‌شوید."
              }
            />
            {activeForm ? (
              <form onSubmit={handleSubmitAmount} className="flex flex-col gap-4">
                <Input
                  label="مبلغ (تومان)"
                  type="number"
                  min={1}
                  step="1"
                  inputMode="decimal"
                  autoFocus
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                />
                {formError && <p className="text-body-sm text-danger">{formError}</p>}
                <div className="flex items-center gap-2">
                  <Button type="submit" disabled={submitting} className="gap-2">
                    {submitting ? "در حال ثبت..." : activeForm === "withdraw" ? "ثبت درخواست برداشت" : "پرداخت و واریز"}
                  </Button>
                  <Button type="button" variant="ghost" onClick={closeForm}>
                    انصراف
                  </Button>
                </div>
              </form>
            ) : (
              <p className="text-body-sm text-ink-500">
                برای واریز یا برداشت، یکی از دکمه‌های کنار موجودی را انتخاب کنید.
              </p>
            )}
          </Card>
        </div>

        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <CardHeader title="تاریخچه تراکنش‌های کیف پول" className="mb-0" />
          </div>
          {transactions.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">هنوز تراکنشی ثبت نشده است.</p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">نوع</th>
                  <th className="px-6 py-3 font-medium">مبلغ</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                  <th className="px-6 py-3 font-medium">مرجع درگاه</th>
                  <th className="px-6 py-3 font-medium">تاریخ</th>
                  <th className="px-6 py-3 font-medium">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {transactions.map((txn) => (
                  <tr key={txn.id}>
                    <td className="px-6 py-4 text-body-sm font-medium text-ink-900">{TYPE_LABEL[txn.type]}</td>
                    <td className="px-6 py-4 text-body-sm text-ink-700">{formatToman(txn.amount)}</td>
                    <td className="px-6 py-4">
                      <Badge variant={STATUS_BADGE[txn.status]}>{STATUS_LABEL[txn.status]}</Badge>
                    </td>
                    <td className="px-6 py-4 text-body-sm text-ink-500">{txn.gateway_ref ?? "—"}</td>
                    <td className="px-6 py-4 text-body-sm text-ink-500">{formatDateTime(txn.created_at)}</td>
                    <td className="px-6 py-4">
                      {txn.status === "pending" ? (
                        <div className="flex items-center gap-2">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={resolvingId === txn.id}
                            onClick={() => handleMockResolve(txn, "success")}
                            className="gap-1 text-success hover:border-success hover:bg-success/10"
                          >
                            <Check size={14} />
                            تایید (آزمایشی)
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={resolvingId === txn.id}
                            onClick={() => handleMockResolve(txn, "failed")}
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
      </div>
    </AppShell>
  );
}
