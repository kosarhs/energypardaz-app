"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, LogOut, Receipt, X, Zap } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Badge, type BadgeVariant } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { JalaliDatePicker } from "@/components/ui/JalaliDatePicker";
import {
  ApiError,
  type Bill,
  createCreditRequest,
  createOrder,
  getBills,
  getMe,
  getOrders,
  getPurchaseQuote,
  getPurchaseRates,
  fetchQuoteProformaExcelBlob,
  logout as apiLogout,
  type Me,
  cancelOrder,
  continueOrderPayment,
  type Order,
  payOrder,
  type PurchaseQuote,
} from "@/lib/api";
import { clearTokens, getAccessToken, getRefreshToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDateTime, formatNumber, formatToman } from "@/lib/format";
import { cn } from "@/lib/cn";
import { mainNavItems } from "@/lib/navigation";
import { redirectStaffAwayFromCustomerPage } from "@/lib/roles";
import { toJalaali, toGregorian } from "jalaali-js";

const STATUS_LABEL: Record<Order["status"], string> = {
    draft: "پیش‌نویس",
  pending_payment: "در انتظار پرداخت",
  paid: "پرداخت‌شده",
  failed: "ناموفق",
  cancelled: "لغوشده",
};


const STATUS_BADGE: Record<Order["status"], BadgeVariant> = {
  draft: "neutral",
  pending_payment: "warning",
  paid: "success",
  failed: "danger",
  cancelled: "danger",
};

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
function buildIsoDate(gy: number, gm: number, gd: number): string {
  return `${gy}-${String(gm).padStart(2, "0")}-${String(gd).padStart(2, "0")}`;
}

function jalaliMonthRange(offset: number): {
  start: string;
  end: string;
  label: string;
} {
  const now = new Date();
  const { jy, jm } = toJalaali(
    now.getFullYear(),
    now.getMonth() + 1,
    now.getDate()
  );

  let targetYear = jy;
  let targetMonth = jm + offset;

  if (targetMonth < 1) {
    targetMonth += 12;
    targetYear -= 1;
  }

  if (targetMonth > 12) {
    targetMonth -= 12;
    targetYear += 1;
  }

  const startGregorian = toGregorian(targetYear, targetMonth, 1);
  const endDay = targetMonth <= 6 ? 31 : targetMonth <= 11 ? 30 : 29;
  const endGregorian = toGregorian(targetYear, targetMonth, endDay);

  const monthNames = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
  ];

  return {
    start: buildIsoDate(startGregorian.gy, startGregorian.gm, startGregorian.gd),
    end: buildIsoDate(endGregorian.gy, endGregorian.gm, endGregorian.gd),
    label: `${monthNames[targetMonth - 1]} ${targetYear}`,
  };
}
function jalaliWeekRange(offset: number): {
  start: string;
  end: string;
  label: string;
} {
  const now = new Date();
  const { jy, jm, jd } = toJalaali(
    now.getFullYear(),
    now.getMonth() + 1,
    now.getDate()
  );

  const today = new Date(
    toGregorian(jy, jm, jd).gy,
    toGregorian(jy, jm, jd).gm - 1,
    toGregorian(jy, jm, jd).gd
  );

  const dayOfWeek = today.getDay();
  const daysFromSaturday = (dayOfWeek + 1) % 7;

  today.setDate(today.getDate() - daysFromSaturday + offset * 7);

  const startJ = toJalaali(
    today.getFullYear(),
    today.getMonth() + 1,
    today.getDate()
  );

  const end = new Date(today);
  end.setDate(end.getDate() + 6);

  const endJ = toJalaali(
    end.getFullYear(),
    end.getMonth() + 1,
    end.getDate()
  );

  const startG = toGregorian(startJ.jy, startJ.jm, startJ.jd);
  const endG = toGregorian(endJ.jy, endJ.jm, endJ.jd);

  return {
    start: buildIsoDate(startG.gy, startG.gm, startG.gd),
    end: buildIsoDate(endG.gy, endG.gm, endG.gd),
    label: `هفته از ${startJ.jd} ${[
      "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
      "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
    ][startJ.jm - 1]} ${startJ.jy}`,
  };
}
export default function PurchasePage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [bills, setBills] = useState<Bill[]>([]);
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedBillId, setSelectedBillId] = useState("");
const hasSelectedBill = bills.some(
  (bill) => String(bill.id) === selectedBillId
);
  const [offPeak, setOffPeak] = useState("");
  const [midPeak, setMidPeak] = useState("");
  const [peak, setPeak] = useState("");
  const [green, setGreen] = useState("");
  const [uninterruptible, setUninterruptible] = useState("");
  const [periodMode, setPeriodMode] = useState<"manual" | "monthly" | "weekly">("manual");
  const [greenEligibility, setGreenEligibility] = useState<number | null>(null);
  const [periodStart, setPeriodStart] = useState(firstOfMonthIso());
  const [periodEnd, setPeriodEnd] = useState(todayIso());

  const [quote, setQuote] = useState<PurchaseQuote | null>(null);
  const [purchaseType, setPurchaseType] = useState<"cash" | "credit">("cash");
  const [quoteLoading, setQuoteLoading] = useState(false);
  const [quoteError, setQuoteError] = useState<string | null>(null);
  const [proformaLoading, setProformaLoading] = useState(false);

  const [confirming, setConfirming] = useState(false);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [redirecting, setRedirecting] = useState<string | null>(null);
const [purchaseRates, setPurchaseRates] = useState<{
  off_peak: string;
  mid_peak: string;
  peak: string;
  green: string;
  uninterruptible: string;
  updated_at: string;
} | null>(null);
  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }
     getPurchaseRates(token).then(setPurchaseRates).catch(() => setPurchaseRates(null));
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
        setError("خطا در دریافت اطلاعات. لطفاً دوباره تلاش کنید.");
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
      green_kwh: green || "0",
        uninterruptible_kwh: uninterruptible || "0",
    }),
    [offPeak, midPeak, peak, green, uninterruptible]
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

    const off = Number(kwhValues.off_peak_kwh);
    const mid = Number(kwhValues.mid_peak_kwh);
    const pk = Number(kwhValues.peak_kwh);
    const gr = Number(kwhValues.green_kwh);
    const un = Number(kwhValues.uninterruptible_kwh);
    if (off + mid + pk > 1000 && gr <= 0) {
  setGreenEligibility((off + mid + pk - 1000) * 0.04);
}
    if ((off <= 0 && mid <= 0 && pk <= 0 && gr <= 0 && un <= 0) || off < 0 || mid < 0 || pk < 0 || gr < 0 || un < 0) {
      setQuoteError("حداقل یکی از مقادیر مصرف را بیشتر از صفر وارد کنید.");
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

  async function handleQuoteProformaExcel() {
    if (!quote) return;
    const token = getAccessToken();
    if (!token) return;
    const selectedQuote = quote[purchaseType];
    setProformaLoading(true);
    try {
      const blob = await fetchQuoteProformaExcelBlob(token, { purchase_type: purchaseType, total_price: selectedQuote.total_price, pricing_breakdown: selectedQuote.pricing_breakdown });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "پیش‌فاکتور-خرید-برق.xlsx";
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setQuoteError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setProformaLoading(false);
    }
  }

  async function handleCashPurchase() {
    if (!quote) return;
    setConfirmError(null);
    if (periodEnd < periodStart) { setConfirmError("تاریخ پایان نمی‌تواند قبل از تاریخ شروع باشد."); return; }
    const token = getAccessToken();
    if (!token) return;
    setConfirming(true);
    try {
      const order = await createOrder(token, { bill_id: selectedBillId || null, purchase_type: "cash", ...kwhValues, period_start: periodStart, period_end: periodEnd });
      setOrders((prev) => [order, ...(prev ?? [])]);
      const { redirect_url } = await payOrder(token, order.id);
      setOrders((prev) => (prev ?? []).map((o) => (o.id === order.id ? { ...o, status: "pending_payment" } : o)));
      setRedirecting(redirect_url);
      setTimeout(() => { window.location.href = redirect_url; }, 1500);
    } catch (err) {
      setConfirmError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally { setConfirming(false); }
  }

  async function handleCreditRequest() {
    if (!quote) return;
    setConfirmError(null);
    if (periodEnd < periodStart) { setConfirmError("تاریخ پایان نمی‌تواند قبل از تاریخ شروع باشد."); return; }
    const token = getAccessToken();
    if (!token) return;
    setConfirming(true);
    try {
      await createCreditRequest(token, { off_peak_kwh: offPeak || "0", mid_peak_kwh: midPeak || "0", peak_kwh: peak || "0", green_kwh: green || "0", uninterruptible_kwh: uninterruptible || "0", period_start: new Date().toISOString().slice(0, 10), period_end: new Date().toISOString().slice(0, 10) });      setConfirmError(null);
      alert("درخواست خرید اعتباری با موفقیت ثبت شد. کارشناسان ما برای هماهنگی با شما تماس خواهند گرفت.");
    } catch (err) {
      setConfirmError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally { setConfirming(false); }
  }
  async function handleContinuePayment(order: Order) {
    const token = getAccessToken();
    if (!token) return;

    setError(null);
    setRedirecting(order.id);

    try {
      const { redirect_url } = await continueOrderPayment(token, order.id);
      window.location.href = redirect_url;
    } catch (err) {
      setRedirecting(null);
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    }
  }

  async function handleCancelOrder(order: Order) {
    const token = getAccessToken();
    if (!token) return;

    setError(null);
    setRedirecting(order.id);

    try {
      const updated = await cancelOrder(token, order.id);
      setOrders((prev) => (prev ?? []).map((o) => (o.id === order.id ? updated : o)));
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setRedirecting(null);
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
        <p className="text-body text-danger">{error ?? "خطا در دریافت اطلاعات."}</p>
        <Button variant="outline" onClick={() => window.location.reload()}>
          تلاش مجدد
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
    {greenEligibility !== null && (
  <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
    <div className="w-full max-w-md rounded-2xl border border-border bg-white p-6 shadow-xl">
      <div className="mb-5 flex items-start justify-between gap-4">
        <div>
          <div className="mb-1 text-lg font-semibold text-ink-900">
            اطلاع درباره برق سبز
          </div>
          <p className="text-body-sm text-ink-500">
            بر اساس میزان مصرف برق عادی شما
          </p>
        </div>

        <button
          type="button"
          onClick={() => setGreenEligibility(null)}
          className="rounded-lg p-2 text-ink-400 transition hover:bg-surface hover:text-ink-700"
          aria-label="بستن"
        >
          <X size={18} />
        </button>
      </div>

      <div className="rounded-xl bg-surface p-4">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
            <Zap size={22} />
          </div>

          <div>
            <p className="text-body-sm text-ink-500">
              مقدار برق سبز مشمول
            </p>
            <p className="text-xl font-bold text-ink-900">
              {formatNumber(greenEligibility)} کیلووات‌ساعت
            </p>
          </div>
        </div>
      </div>

      <p className="mt-4 text-body-sm leading-7 text-ink-600">
        با توجه به اینکه مصرف برق عادی شما بیشتر از ۱۰۰۰ کیلووات‌ساعت است،
        بخشی از مصرف شما طبق مقررات مشمول برق سبز می‌شود.
      </p>

      <Button
        type="button"
        className="mt-6 w-full"
        onClick={() => setGreenEligibility(null)}
      >
        متوجه شدم
      </Button>
    </div>
  </div>
)}

      <div className="flex flex-col gap-6">
      {purchaseRates && (
  <div className="mb-6 overflow-x-auto rounded-xl border border-border bg-white">
    <div className="flex min-w-max divide-x divide-border rtl:divide-x-reverse">
      {[
        ["off_peak", "کم‌باری"],
        ["mid_peak", "میان‌باری"],
        ["peak", "پرباری"],
        ["green", "برق سبز"],
        ["uninterruptible", "برق قطع‌نشو"],
      ].map(([key, label]) => (
        <div key={key} className="px-5 py-3 text-center">
          <div
            className={cn(
              "text-caption",
              ["off_peak", "mid_peak", "peak"].includes(key)
                ? "font-bold text-primary-700"
                : "text-ink-500"
            )}
          >
            {label}
          </div>

          <div
            className={cn(
              "mt-1 text-body font-semibold",
              ["off_peak", "mid_peak", "peak"].includes(key)
                ? "text-primary-700"
                : "text-ink-900"
            )}
          >
            {Number(
              purchaseRates[key as keyof typeof purchaseRates]
            ).toLocaleString("fa-IR")}{" "}
            تومان
          </div>

          <div className="text-caption text-ink-500">
            به ازای هر کیلووات‌ساعت
          </div>
        </div>
      ))}
    </div>

    <div className="border-t border-border px-5 py-2 text-right text-caption text-ink-500">
      آخرین به‌روزرسانی نرخ‌ها:{" "}
      {new Date(purchaseRates.updated_at).toLocaleDateString("fa-IR")}
    </div>
  </div>
)}
        {redirecting && (
          <div className="rounded-2xl bg-primary-light p-4 text-body-sm text-primary-dark">
           سفارش شما ثبت شد. در حال انتقال به درگاه پرداخت (آزمایشی)... چون درگاه واقعی هنوز متصل نشده، این آدرس یک آدرس آزمایشی و غیرواقعی است.
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card className="flex flex-col gap-4">
            <CardHeader
              title="خرید برق"
              description="مقادیر مصرف برق و بازه زمانی را وارد کنید و قیمت را دریافت کنید."
            />
            <form onSubmit={handleGetQuote} className="flex flex-col gap-4">
              <div className="flex flex-col gap-1.5">
                <label className="text-body-sm font-medium text-ink-700">شناسه قبض (اختیاری)</label>
                <select
                  value={selectedBillId}
                  onChange={(e) => { setSelectedBillId(e.target.value); clearQuote(); }}
                  className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
                >
                  <option value="">خرید برق (خرید برق)</option>
                  {bills.map((bill) => (
                    <option key={bill.id} value={bill.id}>
                      {bill.label} ({bill.subscription_id})
                    </option>
                  ))}
                </select>
                {bills.length === 0 && (
                  <p className="text-caption text-ink-500">
                   هنوز هیچ قبضی ثبت نشده است. برای ثبت قبض به صفحه قبض‌ها بروید.
                  </p>
                )}
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
               <Input label="کم‌باری (kWh)" type="number" min={0} step="0.001" inputMode="decimal" value={offPeak} disabled={!hasSelectedBill} onChange={(e) => {
  setOffPeak(e.target.value);
  clearQuote();
}} />

<Input label="میان‌باری (kWh)" type="number" min={0} step="0.001" inputMode="decimal" value={midPeak} disabled={!hasSelectedBill} onChange={(e) => {
  setMidPeak(e.target.value);
  clearQuote();
}} />

<Input label="اوج‌باری (kWh)" type="number" min={0} step="0.001" inputMode="decimal" value={peak} disabled={!hasSelectedBill} onChange={(e) => {
  setPeak(e.target.value);
  clearQuote();
}} />
               <Input label="برق سبز (kWh)" type="number" min={0} step="0.001" inputMode="decimal" value={green} disabled={!hasSelectedBill} onChange={(e) => { setGreen(e.target.value); clearQuote(); }} />
               <Input
  label="برق قطع‌نشو (kWh)"
  type="number"
  min={0}
  step="0.001"
  inputMode="decimal"
  value={uninterruptible} disabled={!hasSelectedBill}
  onChange={(e) => {
    const value = e.target.value;
    setUninterruptible(value);

    clearQuote();
  }}
/>
             </div>
             <div className="flex flex-col gap-3">
  <span className="text-body-sm font-medium text-ink-700">
    انتخاب بازه مصرف
  </span>

  <div className="grid grid-cols-3 gap-2">
    <button
      type="button"
      onClick={() => setPeriodMode("manual")}
      className={cn(
        "h-10 rounded-xl border text-body-sm font-medium transition-colors",
        periodMode === "manual"
          ? "border-primary-500 bg-primary-light text-primary-dark"
          : "border-border bg-surface text-ink-700 hover:bg-surface-muted"
      )}
    >
      دستی
    </button>

    <button
      type="button"
      onClick={() => setPeriodMode("monthly")}
      className={cn(
        "h-10 rounded-xl border text-body-sm font-medium transition-colors",
        periodMode === "monthly"
          ? "border-primary-500 bg-primary-light text-primary-dark"
          : "border-border bg-surface text-ink-700 hover:bg-surface-muted",
        
      )}
    >
      ماهانه
    </button>

    <button
      type="button"
      onClick={() => setPeriodMode("weekly")}
      className={cn(
        "h-10 rounded-xl border text-body-sm font-medium transition-colors",
        periodMode === "weekly"
          ? "border-primary-500 bg-primary-light text-primary-dark"
          : "border-border bg-surface text-ink-700 hover:bg-surface-muted",
        
      )}
    >
      هفتگی
    </button>
  </div>

  {periodMode === "monthly" && (
    <div className="grid grid-cols-3 gap-2">
      {[-1, 0, 1].map((offset) => {
        const option = jalaliMonthRange(offset);

        return (
          <button
            key={offset}
            type="button"
            onClick={() => {
              setPeriodStart(option.start);
              setPeriodEnd(option.end);
              clearQuote();
            }}
            className={cn(
              "min-h-10 rounded-xl border px-2 text-body-sm transition-colors",
              periodStart === option.start && periodEnd === option.end
                ? "border-primary-500 bg-primary-light font-medium text-primary-dark"
                : "border-border bg-surface text-ink-700 hover:bg-surface-muted"
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  )}

  {periodMode === "weekly" && (
    <div className="grid grid-cols-2 gap-2">
      {[0, 1].map((offset) => {
        const option = jalaliWeekRange(offset);

        return (
          <button
            key={offset}
            type="button"
            onClick={() => {
              setPeriodStart(option.start);
              setPeriodEnd(option.end);
              clearQuote();
            }}
            className={cn(
              "min-h-10 rounded-xl border px-2 text-body-sm transition-colors",
              periodStart === option.start && periodEnd === option.end
                ? "border-primary-500 bg-primary-light font-medium text-primary-dark"
                : "border-border bg-surface text-ink-700 hover:bg-surface-muted"
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  )}
</div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <JalaliDatePicker
                  label="تاریخ شروع"
                  value={periodStart}
                  onChange={setPeriodStart}
                />
                <JalaliDatePicker
                  label="تاریخ پایان"
                  value={periodEnd}
                  onChange={setPeriodEnd}
                />
              </div>

              {quoteError && <p className="text-body-sm text-danger">{quoteError}</p>}

              <Button type="submit" variant="outline" disabled={!hasSelectedBill || quoteLoading} className="gap-2">
                <Zap size={16} />
                {quoteLoading ? "در حال دریافت قیمت..." : "دریافت قیمت"}
              </Button>
            </form>
          </Card>

          <Card className="flex flex-col gap-4">
            <CardHeader title="دریافت قیمت" description="پس از دریافت قیمت، مبلغ قابل پرداخت و جزئیات وضعیت سفارش نمایش داده می‌شود." />
            {quote ? (
  <>
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {(["cash", "credit"] as const).map((type) => {
        const selectedQuote = quote[type];
        const isSelected = purchaseType === type;

        return (
          <label
            key={type}
            className={isSelected ? "cursor-pointer rounded-xl border p-4 transition border-primary bg-primary/5 ring-1 ring-primary" : "cursor-pointer rounded-xl border p-4 transition border-border hover:border-primary/50"}
          >
            <div className="flex items-start gap-3">
              <input
                type="radio"
                name="purchaseType"
                value={type}
                checked={isSelected}
                onChange={() => setPurchaseType(type)}
                className="mt-1"
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-3">
                  <span className="text-body font-semibold text-ink-900">
                    {type === "cash" ? "خرید برق" : "تلاش مجدد"}
                  </span>
                  {type === "credit" && (
                    <span className="text-caption text-ink-500">نیازمند درخواست </span>
                  )}
                </div>

                <div className="mt-4 flex flex-col gap-2">
                 <BreakdownRow label="کم‌باری" item={selectedQuote.pricing_breakdown.off_peak} />
                 <BreakdownRow label="میان‌باری" item={selectedQuote.pricing_breakdown.mid_peak} />
                 <BreakdownRow label="اوج‌باری" item={selectedQuote.pricing_breakdown.peak} />
                 <BreakdownRow label="برق سبز" item={selectedQuote.pricing_breakdown.green} />
                 <BreakdownRow label="برق قطع‌نشدنی" item={selectedQuote.pricing_breakdown.uninterruptible} />
                 </div>

                <div className="mt-4 flex items-center justify-between border-t border-border pt-4">
                  <span className="text-body-sm font-medium text-ink-700">
                   مبلغ قابل پرداخت
                  </span>
                  <span className="text-heading-2 text-primary-dark">
                    {formatToman(selectedQuote.total_price)}
                  </span>
                </div>
              </div>
            </div>
          </label>
        );
      })}
    </div>

    <Button onClick={handleQuoteProformaExcel} disabled={proformaLoading || confirming || !!redirecting} variant="outline" className="w-full">
      {proformaLoading ? "در حال آماده‌سازی پیش‌فاکتور..." : "دانلود پیش‌فاکتور Excel"}
    </Button>
    {confirmError && <p className="text-body-sm text-danger">{confirmError}</p>}    <div className="grid gap-3 sm:grid-cols-2">
      <Button onClick={handleCashPurchase} disabled={confirming || !!redirecting} className="w-full">
        {confirming && purchaseType === "cash" ? "در حال انتقال..." : "پرداخت نقدی"}
      </Button>
      <Button onClick={handleCreditRequest} disabled={confirming || !!redirecting} variant="outline" className="w-full">
        {confirming && purchaseType === "credit" ? "در حال ثبت درخواست..." : "درخواست خرید اعتباری"}
      </Button>
    </div>
  </>
) : (
              <p className="text-body-sm text-ink-500">
               برای مشاهده قیمت، مقادیر مصرف را وارد کرده و روی «دریافت قیمت» بزنید.
              </p>
            )}
          </Card>
        </div>

        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <CardHeader title="سفارش‌های اخیر" className="mb-0" />
          </div>
          {orders.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">تاریخچه سفارش‌ها. </p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">مصرف (kWh)</th>
                  <th className="px-6 py-3 font-medium">مبلغ</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                  <th className="px-6 py-3 font-medium">تاریخ</th>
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
                        {order.status === "pending_payment" ? (
  <div className="flex items-center gap-2">
    <Button
      type="button"
      size="sm"
      variant="outline"
      disabled={redirecting === order.id}
      onClick={() => handleContinuePayment(order)}
      className="gap-1"
    >
      <ArrowLeft size={14} />
     تلاش مجدد
    </Button>

    <Button
      type="button"
      size="sm"
      variant="outline"
      disabled={redirecting === order.id}
      onClick={() => handleCancelOrder(order)}
      className="gap-1 text-danger hover:border-danger hover:bg-danger/10"
    >
      <X size={14} />
     لغو
    </Button>
  </div>
) : (
                          <span className="text-caption text-ink-300">—</span>
                        )}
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
        {label} ({formatNumber(item.kwh)} kWh أ— {formatNumber(item.rate)} تومان)
      </span>
      <span className="font-medium text-ink-900">{formatToman(item.subtotal)}</span>
    </div>
  );
}
