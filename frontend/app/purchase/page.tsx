"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Check, LogOut, Receipt, X, Zap } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Badge, type BadgeVariant } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { JalaliDatePicker } from "@/components/ui/JalaliDatePicker";
import {
  ApiError,
  type Bill,
  createOrder,
  getBills,
  getMe,
  getOrders,
  getPurchaseQuote,
  logout as apiLogout,
  type Me,
  mockConfirmPayment,
  type Order,
  payOrder,
  continueOrderPayment,
  cancelOrder,
  createCreditRequest,
  type PurchaseQuote,
} from "@/lib/api";
import { clearTokens, getAccessToken, getRefreshToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDateTime, formatNumber, formatToman } from "@/lib/format";
import { mainNavItems } from "@/lib/navigation";
import { redirectStaffAwayFromCustomerPage } from "@/lib/roles";

const STATUS_LABEL: Record<Order["status"], string> = {
  draft: "پیش‌نویس",
  pending_payment: "در انتظار پرداخت",
  paid: "پرداخت‌شده",
  failed: "ناموفق",
  cancelled: "لغو‌شده",
};

const STATUS_BADGE: Record<Order["status"], BadgeVariant> = {
  draft: "neutral",
  pending_payment: "warning",
  paid: "success",
  failed: "danger",
  cancelled: "danger",
};

const SHOW_MOCK_PAYMENT_TOOLS = process.env.NODE_ENV !== "production";

/** Returns today's date as a Gregorian "YYYY-MM-DD" string using LOCAL time
 *  (not UTC) so users near a day boundary never see tomorrow's date. */
function todayIso(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

/** Returns the first day of the current month as a Gregorian "YYYY-MM-DD"
 *  string using LOCAL time. */
function firstOfMonthIso(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  return `${y}-${m}-01`;
}

export default function PurchasePage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [bills, setBills] = useState<Bill[]>([]);
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedBillId, setSelectedBillId] = useState("");
  const [offPeak, setOffPeak] = useState("");
  const [midPeak, setMidPeak] = useState("");
  const [peak, setPeak] = useState("");
  const [periodStart, setPeriodStart] = useState(firstOfMonthIso());
  const [periodEnd, setPeriodEnd] = useState(todayIso());

  const [quote, setQuote] = useState<PurchaseQuote | null>(null);
  const [quoteLoading, setQuoteLoading] = useState(false);
  const [quoteError, setQuoteError] = useState<string | null>(null);

  const [confirming, setConfirming] = useState(false);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [creditSuccess, setCreditSuccess] = useState<string | null>(null);
  const [purchaseType, setPurchaseType] = useState<"cash" | "credit">("cash");
  const [redirecting, setRedirecting] = useState<string | null>(null);
  const [resolvingOrderId, setResolvingOrderId] = useState<string | null>(null);
  const [orderActionError, setOrderActionError] = useState<{ id: string; message: string } | null>(null);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    Promise.all([getMe(token), getBills(token), getOrders(token)])
      .then(([meRes, billsRes, ordersRes]) => {
        if (cancelled) return;
        if (redirectStaffAwayFromCustomerPage(meRes.role, router)) return;
        setMe(meRes);
        setBills(billsRes.filter((b) => b.is_active));
        setOrders(ordersRes);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearTokens();
          router.replace("/login");
          return;
        }
        setError("در دریافت اطلاعات خطایی رخ داد. لطفاً صفحه را دوباره بار کنید.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [router]);

  const kwhValues = useMemo(
    () => ({
      off_peak_kwh: offPeak || "0",
      mid_peak_kwh: midPeak || "0",
      peak_kwh: peak || "0",
    }),
    [offPeak, midPeak, peak]
  );

  function clearQuote() {
    if (quote) setQuote(null);
  }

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

  async function handleGetQuote(e: FormEvent) {
    e.preventDefault();
    setQuoteError(null);
    setConfirmError(null);
    setCreditSuccess(null);

    const off = Number(kwhValues.off_peak_kwh);
    const mid = Number(kwhValues.mid_peak_kwh);
    const pk = Number(kwhValues.peak_kwh);
    if ((off <= 0 && mid <= 0 && pk <= 0) || off < 0 || mid < 0 || pk < 0) {
      setQuoteError("حداقل یکی از مقادیر مصرف باید بزرگ‌تر از صفر باشد.");
      return;
    }

    const token = getAccessToken();
    if (!token) return;

    setQuoteLoading(true);
    try {
      const result = await getPurchaseQuote(token, kwhValues);
      setQuote(result);
    } catch (err) {
      setQuoteError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setQuoteLoading(false);
    }
  }

  async function handleConfirmPurchase() {
    if (!quote) return;
    setConfirmError(null);
    setCreditSuccess(null);

    if (periodEnd < periodStart) {
      setConfirmError("تاریخ پایان نمی‌تواند قبل از تاریخ شروع باشد.");
      return;
    }

    const token = getAccessToken();
    if (!token) return;

    setConfirming(true);
    try {
      if (purchaseType === "credit") {
        await createCreditRequest(token, {
          off_peak_kwh: kwhValues.off_peak_kwh,
          mid_peak_kwh: kwhValues.mid_peak_kwh,
          peak_kwh: kwhValues.peak_kwh,
          period_start: periodStart,
          period_end: periodEnd,
        });
        setCreditSuccess("درخواست اعتبار ثبت شد و در انتظار بررسی است.");
        setOffPeak("");
        setMidPeak("");
        setPeak("");
        setQuote(null);
        setPurchaseType("cash");
        return;
      }

      const order = await createOrder(token, {
        bill_id: selectedBillId || null,
        ...kwhValues,
        period_start: periodStart,
        period_end: periodEnd,
      });
      setOrders((prev) => [order, ...(prev ?? [])]);

      const { redirect_url } = await payOrder(token, order.id);
      setOrders((prev) => (prev ?? []).map((o) => (o.id === order.id ? { ...o, status: "pending_payment" } : o)));

      setRedirecting(redirect_url);
      setTimeout(() => {
        window.location.href = redirect_url;
      }, 1500);
    } catch (err) {
      setConfirmError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setConfirming(false);
    }
  }

  async function handleContinuePayment(order: Order) {
    const token = getAccessToken();
    if (!token) return;
    setOrderActionError(null);
    setResolvingOrderId(order.id);
    try {
      const { redirect_url } =
        order.status === "pending_payment"
          ? await continueOrderPayment(token, order.id)
          : await payOrder(token, order.id);
      const refreshed = await getOrders(token);
      setOrders(refreshed);
      setRedirecting(redirect_url);
      window.location.href = redirect_url;
    } catch (err) {
      setOrderActionError({
        id: order.id,
        message: err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null),
      });
    } finally {
      setResolvingOrderId(null);
    }
  }

  async function handleCancelOrder(order: Order) {
    const token = getAccessToken();
    if (!token) return;
    setOrderActionError(null);
    setResolvingOrderId(order.id);
    try {
      await cancelOrder(token, order.id);
      const refreshed = await getOrders(token);
      setOrders(refreshed);
    } catch (err) {
      setOrderActionError({
        id: order.id,
        message: err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null),
      });
    } finally {
      setResolvingOrderId(null);
    }
  }

  async function handleMockResolve(order: Order, status: "paid" | "failed") {
    const token = getAccessToken();
    if (!token) return;
    setResolvingOrderId(order.id);
    try {
      const updated = await mockConfirmPayment(token, order.id, status);
      setOrders((prev) => (prev ?? []).map((o) => (o.id === order.id ? updated : o)));
    } catch (err) {
      setOrderActionError({
        id: order.id,
        message: err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null),
      });
    } finally {
      setResolvingOrderId(null);
    }
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  if (error || !me || !orders) {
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
      breadcrumb={<span>خرید برق</span>}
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
            سفارش شما ثبت شد. در حال انتقال به درگاه پرداخت (آزمایشی)... چون درگاه واقعی هنوز متصل نشده، این آدرس
            یک آدرس آزمایشی و غیرواقعی است.
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card className="flex flex-col gap-4">
            <CardHeader
              title="خرید سریع برق"
              description="مصرف خود را به تفکیک ساعات کم‌مصرف، میان‌مصرف و پرمصرف وارد کنید."
            />
            <form onSubmit={handleGetQuote} className="flex flex-col gap-4">
              <div className="flex flex-col gap-1.5">
                <label className="text-body-sm font-medium text-ink-700">قبض مرتبط (اختیاری)</label>
                <select
                  value={selectedBillId}
                  onChange={(e) => setSelectedBillId(e.target.value)}
                  className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
                >
                  <option value="">بدون قبض خاص (مصرف دستی)</option>
                  {bills.map((bill) => (
                    <option key={bill.id} value={bill.id}>
                      {bill.label} ({bill.subscription_id})
                    </option>
                  ))}
                </select>
                {bills.length === 0 && (
                  <p className="text-caption text-ink-500">
                    هنوز قبضی ثبت نکرده‌اید. برای ثبت قبض به صفحه «قبض‌های من» بروید.
                  </p>
                )}
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <Input
                  label="کم‌مصرف (kWh)"
                  type="number"
                  min={0}
                  step="0.001"
                  inputMode="decimal"
                  value={offPeak}
                  onChange={(e) => {
                    setOffPeak(e.target.value);
                    clearQuote();
                  }}
                />
                <Input
                  label="میان‌مصرف (kWh)"
                  type="number"
                  min={0}
                  step="0.001"
                  inputMode="decimal"
                  value={midPeak}
                  onChange={(e) => {
                    setMidPeak(e.target.value);
                    clearQuote();
                  }}
                />
                <Input
                  label="پرمصرف (kWh)"
                  type="number"
                  min={0}
                  step="0.001"
                  inputMode="decimal"
                  value={peak}
                  onChange={(e) => {
                    setPeak(e.target.value);
                    clearQuote();
                  }}
                />
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <JalaliDatePicker
                  label="از تاریخ"
                  value={periodStart}
                  onChange={setPeriodStart}
                />
                <JalaliDatePicker
                  label="تا تاریخ"
                  value={periodEnd}
                  onChange={setPeriodEnd}
                />
              </div>

              {quoteError && <p className="text-body-sm text-danger">{quoteError}</p>}

              <Button type="submit" variant="outline" disabled={quoteLoading} className="gap-2">
                <Zap size={16} />
                {quoteLoading ? "در حال محاسبه..." : "دریافت قیمت"}
              </Button>
            </form>
          </Card>

          <Card className="flex flex-col gap-4">
            <CardHeader title="جزئیات قیمت" description="پس از دریافت قیمت، ریز محاسبات اینجا نمایش داده می‌شود." />
            {quote ? (
              <>
                {(() => {
                  const cashQuote = quote.cash ?? {
                    total_price: quote.total_price,
                    pricing_breakdown: quote.pricing_breakdown,
                  };
                  const creditQuote = quote.credit;
                  const shown =
                    purchaseType === "credit" && creditQuote
                      ? creditQuote
                      : cashQuote;
                  return (
                    <>
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <button
                          type="button"
                          onClick={() => setPurchaseType("cash")}
                          className={`rounded-2xl border p-4 text-right transition-colors ${
                            purchaseType === "cash"
                              ? "border-primary-400 bg-primary-light ring-2 ring-primary-100"
                              : "border-border bg-surface"
                          }`}
                        >
                          <p className="text-body-sm font-semibold text-ink-900">خرید نقدی</p>
                          <p className="mt-2 text-heading-2 text-primary-dark">{formatToman(cashQuote.total_price)}</p>
                        </button>
                        <button
                          type="button"
                          onClick={() => setPurchaseType("credit")}
                          className={`rounded-2xl border p-4 text-right transition-colors ${
                            purchaseType === "credit"
                              ? "border-primary-400 bg-primary-light ring-2 ring-primary-100"
                              : "border-border bg-surface"
                          }`}
                        >
                          <p className="text-body-sm font-semibold text-ink-900">خرید اعتباری</p>
                          <p className="mt-2 text-heading-2 text-primary-dark">
                            {creditQuote ? formatToman(creditQuote.total_price) : "محاسبه هنگام ثبت"}
                          </p>
                        </button>
                      </div>
                      <div className="flex flex-col gap-2">
                        <BreakdownRow label="کم‌مصرف" item={shown.pricing_breakdown.off_peak} />
                        <BreakdownRow label="میان‌مصرف" item={shown.pricing_breakdown.mid_peak} />
                        <BreakdownRow label="پرمصرف" item={shown.pricing_breakdown.peak} />
                      </div>
                      <div className="flex items-center justify-between border-t border-border pt-4">
                        <span className="text-body font-semibold text-ink-900">مبلغ قابل پرداخت</span>
                        <span className="text-heading-2 text-primary-dark">
                          {purchaseType === "credit" && !creditQuote
                            ? "—"
                            : formatToman(shown.total_price)}
                        </span>
                      </div>
                    </>
                  );
                })()}

                {confirmError && <p className="text-body-sm text-danger">{confirmError}</p>}
                {creditSuccess && <p className="text-body-sm text-success">{creditSuccess}</p>}

                <Button
                  onClick={handleConfirmPurchase}
                  disabled={confirming || (purchaseType === "cash" && !!redirecting)}
                  className="w-full"
                >
                  {confirming
                    ? purchaseType === "credit"
                      ? "در حال ثبت درخواست..."
                      : "در حال ثبت سفارش..."
                    : purchaseType === "credit"
                      ? "ثبت درخواست اعتبار"
                      : "تأیید و ادامه خرید"}
                </Button>
              </>
            ) : (
              <>
                {creditSuccess && <p className="text-body-sm text-success">{creditSuccess}</p>}
                <p className="text-body-sm text-ink-500">
                  مقادیر مصرف را وارد کرده و روی «دریافت قیمت» بزنید تا جزئیات و مبلغ نهایی نمایش داده شود.
                </p>
              </>
            )}
          </Card>
        </div>

        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <CardHeader title="تاریخچه سفارش‌ها" className="mb-0" />
          </div>
          {orders.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">هنوز سفارشی ثبت نکرده‌اید.</p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">مصرف (kWh)</th>
                  <th className="px-6 py-3 font-medium">مبلغ</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                  <th className="px-6 py-3 font-medium">تاریخ ثبت</th>
                  <th className="px-6 py-3 font-medium">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {orders.map((order) => {
                  const totalKwh =
                    Number(order.off_peak_kwh) + Number(order.mid_peak_kwh) + Number(order.peak_kwh);
                  return (
                    <tr key={order.id}>
                      <td className="px-6 py-4 text-body-sm text-ink-700">{formatNumber(totalKwh)}</td>
                      <td className="px-6 py-4 text-body-sm font-medium text-ink-900">
                        {formatToman(order.total_price)}
                      </td>
                      <td className="px-6 py-4">
                        <Badge variant={STATUS_BADGE[order.status]}>{STATUS_LABEL[order.status]}</Badge>
                      </td>
                      <td className="px-6 py-4 text-body-sm text-ink-500">{formatDateTime(order.created_at)}</td>
                      <td className="px-6 py-4">
                        <div className="flex flex-col items-start gap-2">
                          {(order.status === "pending_payment" ||
                            order.status === "draft" ||
                            order.status === "failed") && (
                            <div className="flex flex-wrap items-center gap-2">
                              <Button
                                type="button"
                                size="sm"
                                disabled={resolvingOrderId === order.id || !!redirecting}
                                onClick={() => handleContinuePayment(order)}
                              >
                                ادامه پرداخت
                              </Button>
                              {order.status === "pending_payment" && (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  disabled={resolvingOrderId === order.id || !!redirecting}
                                  onClick={() => handleCancelOrder(order)}
                                  className="gap-1 text-danger hover:border-danger hover:bg-danger/10"
                                >
                                  <X size={14} />
                                  ثبت ناموفق و کنسل کردن عملیات
                                </Button>
                              )}
                            </div>
                          )}
                          {SHOW_MOCK_PAYMENT_TOOLS && order.status === "pending_payment" && (
                            <div className="flex flex-wrap items-center gap-2">
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                disabled={resolvingOrderId === order.id}
                                onClick={() => handleMockResolve(order, "paid")}
                                className="gap-1 text-success hover:border-success hover:bg-success/10"
                              >
                                <Check size={14} />
                                تایید پرداخت (آزمایشی)
                              </Button>
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                disabled={resolvingOrderId === order.id}
                                onClick={() => handleMockResolve(order, "failed")}
                                className="gap-1 text-danger hover:border-danger hover:bg-danger/10"
                              >
                                <X size={14} />
                                ثبت ناموفق
                              </Button>
                            </div>
                          )}
                          {(order.status === "paid" || order.status === "cancelled") && (
                            <span className="text-caption text-ink-300">—</span>
                          )}
                          {orderActionError?.id === order.id && (
                            <p className="text-caption text-danger">{orderActionError.message}</p>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </AppShell>
  );
}

function BreakdownRow({ label, item }: { label: string; item: { kwh: number; rate: number; subtotal: number } }) {
  if (item.kwh <= 0) return null;
  return (
    <div className="flex items-center justify-between text-body-sm">
      <span className="flex items-center gap-2 text-ink-700">
        <Receipt size={14} className="text-primary" />
        {label} ({formatNumber(item.kwh)} kWh × {formatNumber(item.rate)} ت)
      </span>
      <span className="font-medium text-ink-900">{formatToman(item.subtotal)}</span>
    </div>
  );
}
