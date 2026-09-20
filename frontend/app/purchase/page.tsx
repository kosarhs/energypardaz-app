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
import { mainNavItems } from "@/lib/navigation";
import { redirectStaffAwayFromCustomerPage } from "@/lib/roles";

const STATUS_LABEL: Record<Order["status"], string> = {
  draft: "ظ¾غŒط´â€Œظ†ظˆغŒط³",
  pending_payment: "ط¯ط± ط§ظ†طھط¸ط§ط± ظ¾ط±ط¯ط§ط®طھ",
  paid: "ظ¾ط±ط¯ط§ط®طھâ€Œط´ط¯ظ‡",
  failed: "ظ†ط§ظ…ظˆظپظ‚",
  cancelled: "ظ„ط؛ظˆط´ط¯ظ‡",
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
  const [green, setGreen] = useState("");
  const [uninterruptible, setUninterruptible] = useState("");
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
        setError("ط®ط·ط§ ط¯ط± ط¯ط±غŒط§ظپطھ ط§ط·ظ„ط§ط¹ط§طھ. ظ„ط·ظپط§ظ‹ ط¯ظˆط¨ط§ط±ظ‡ طھظ„ط§ط´ ع©ظ†غŒط¯.");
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
    if ((off <= 0 && mid <= 0 && pk <= 0 && gr <= 0 && un <= 0) || off < 0 || mid < 0 || pk < 0 || gr < 0 || un < 0) {
      setQuoteError("ط­ط¯ط§ظ‚ظ„ غŒع©غŒ ط§ط² ظ…ظ‚ط§ط¯غŒط± ظ…طµط±ظپ ط±ط§ ط¨غŒط´طھط± ط§ط² طµظپط± ظˆط§ط±ط¯ ع©ظ†غŒط¯.");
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
      a.download = "ظ¾غŒط´â€Œظپط§ع©طھظˆط±-ط®ط±غŒط¯-ط¨ط±ظ‚.xlsx";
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
    if (periodEnd < periodStart) { setConfirmError("طھط§ط±غŒط® ظ¾ط§غŒط§ظ† ظ†ظ…غŒâ€Œطھظˆط§ظ†ط¯ ظ‚ط¨ظ„ ط§ط² طھط§ط±غŒط® ط´ط±ظˆط¹ ط¨ط§ط´ط¯."); return; }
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
    if (periodEnd < periodStart) { setConfirmError("طھط§ط±غŒط® ظ¾ط§غŒط§ظ† ظ†ظ…غŒâ€Œطھظˆط§ظ†ط¯ ظ‚ط¨ظ„ ط§ط² طھط§ط±غŒط® ط´ط±ظˆط¹ ط¨ط§ط´ط¯."); return; }
    const token = getAccessToken();
    if (!token) return;
    setConfirming(true);
    try {
      await createCreditRequest(token, { off_peak_kwh: "0", mid_peak_kwh: "0", peak_kwh: "0", green_kwh: "0", uninterruptible_kwh: "0", period_start: new Date().toISOString().slice(0, 10), period_end: new Date().toISOString().slice(0, 10) });
      setConfirmError(null);
      alert("ط¯ط±ط®ظˆط§ط³طھ ط®ط±غŒط¯ ط§ط¹طھط¨ط§ط±غŒ ط¨ط§ ظ…ظˆظپظ‚غŒطھ ط«ط¨طھ ط´ط¯. ع©ط§ط±ط´ظ†ط§ط³ط§ظ† ظ…ط§ ط¨ط±ط§غŒ ظ‡ظ…ط§ظ‡ظ†ع¯غŒ ط¨ط§ ط´ظ…ط§ طھظ…ط§ط³ ط®ظˆط§ظ‡ظ†ط¯ ع¯ط±ظپطھ.");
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
        <p className="text-body text-ink-500">ط¯ط± ط­ط§ظ„ ط¨ط§ط±ع¯ط°ط§ط±غŒ...</p>
      </main>
    );
  }

  if (error || !me || !orders) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4">
        <p className="text-body text-danger">{error ?? "ط®ط·ط§ ط¯ط± ط¯ط±غŒط§ظپطھ ط§ط·ظ„ط§ط¹ط§طھ."}</p>
        <Button variant="outline" onClick={() => window.location.reload()}>
          طھظ„ط§ط´ ظ…ط¬ط¯ط¯
        </Button>
      </main>
    );
  }

  return (
    <AppShell
      navItems={mainNavItems}
      breadcrumb={<span>ط®ط±غŒط¯ ط¨ط±ظ‚</span>}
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
            ط®ط±ظˆط¬ ط§ط² ط­ط³ط§ط¨
          </Button>
        </div>
      }
    >
      <div className="flex flex-col gap-6">
        {redirecting && (
          <div className="rounded-2xl bg-primary-light p-4 text-body-sm text-primary-dark">
            ط³ظپط§ط±ط´ ط´ظ…ط§ ط«ط¨طھ ط´ط¯. ط¯ط± ط­ط§ظ„ ط§ظ†طھظ‚ط§ظ„ ط¨ظ‡ ط¯ط±ع¯ط§ظ‡ ظ¾ط±ط¯ط§ط®طھ (ط¢ط²ظ…ط§غŒط´غŒ)... ع†ظˆظ† ط¯ط±ع¯ط§ظ‡ ظˆط§ظ‚ط¹غŒ ظ‡ظ†ظˆط² ظ…طھطµظ„ ظ†ط´ط¯ظ‡طŒ ط§غŒظ† ط¢ط¯ط±ط³
            غŒع© ط¢ط¯ط±ط³ ط¢ط²ظ…ط§غŒط´غŒ ظˆ ط؛غŒط±ظˆط§ظ‚ط¹غŒ ط§ط³طھ.
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card className="flex flex-col gap-4">
            <CardHeader
              title="ط®ط±غŒط¯ ط¨ط±ظ‚"
              description="ظ…ظ‚ط§ط¯غŒط± ظ…طµط±ظپ ط¨ط±ظ‚ ظˆ ط¨ط§ط²ظ‡ ط²ظ…ط§ظ†غŒ ط±ط§ ظˆط§ط±ط¯ ع©ظ†غŒط¯ ظˆ ظ‚غŒظ…طھ ط±ط§ ط¯ط±غŒط§ظپطھ ع©ظ†غŒط¯."
            />
            <form onSubmit={handleGetQuote} className="flex flex-col gap-4">
              <div className="flex flex-col gap-1.5">
                <label className="text-body-sm font-medium text-ink-700">ط´ظ†ط§ط³ظ‡ ظ‚ط¨ط¶ (ط§ط®طھغŒط§ط±غŒ)</label>
                <select
                  value={selectedBillId}
                  onChange={(e) => setSelectedBillId(e.target.value)}
                  className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
                >
                  <option value="">ط®ط±غŒط¯ ط¨ط±ظ‚ (ط®ط±غŒط¯ ط¨ط±ظ‚)</option>
                  {bills.map((bill) => (
                    <option key={bill.id} value={bill.id}>
                      {bill.label} ({bill.subscription_id})
                    </option>
                  ))}
                </select>
                {bills.length === 0 && (
                  <p className="text-caption text-ink-500">
                    ظ‡ظ†ظˆط² ظ‡غŒع† ظ‚ط¨ط¶غŒ ط«ط¨طھ ظ†ط´ط¯ظ‡ ط§ط³طھ. ط¨ط±ط§غŒ ط«ط¨طھ ظ‚ط¨ط¶ ط¨ظ‡ طµظپط­ظ‡ ظ‚ط¨ط¶â€Œظ‡ط§ ط¨ط±ظˆغŒط¯.
                  </p>
                )}
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <Input label="ع©ظ…â€Œط¨ط§ط±غŒ (kWh)" type="number" min={0} step="0.001" inputMode="decimal" value={offPeak} onChange={(e) => { setOffPeak(e.target.value); clearQuote(); }} />
                <Input label="ظ…غŒط§ظ†â€Œط¨ط§ط±غŒ (kWh)" type="number" min={0} step="0.001" inputMode="decimal" value={midPeak} onChange={(e) => { setMidPeak(e.target.value); clearQuote(); }} />
                <Input label="ط§ظˆط¬â€Œط¨ط§ط±غŒ (kWh)" type="number" min={0} step="0.001" inputMode="decimal" value={peak} onChange={(e) => { setPeak(e.target.value); clearQuote(); }} />
                <Input label="ط¨ط±ظ‚ ط³ط¨ط² (kWh)" type="number" min={0} step="0.001" inputMode="decimal" value={green} onChange={(e) => { setGreen(e.target.value); clearQuote(); }} />
                <Input label="ط¨ط±ظ‚ ظ‚ط·ط¹â€Œظ†ط´ط¯ظ†غŒ (kWh)" type="number" min={0} step="0.001" inputMode="decimal" value={uninterruptible} onChange={(e) => { setUninterruptible(e.target.value); clearQuote(); }} />
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <JalaliDatePicker
                  label="طھط§ط±غŒط® ط´ط±ظˆط¹"
                  value={periodStart}
                  onChange={setPeriodStart}
                />
                <JalaliDatePicker
                  label="طھط§ط±غŒط® ط´ط±ظˆط¹"
                  value={periodEnd}
                  onChange={setPeriodEnd}
                />
              </div>

              {quoteError && <p className="text-body-sm text-danger">{quoteError}</p>}

              <Button type="submit" variant="outline" disabled={quoteLoading} className="gap-2">
                <Zap size={16} />
                {quoteLoading ? "ط¯ط± ط­ط§ظ„ ط¯ط±غŒط§ظپطھ ظ‚غŒظ…طھ..." : "ط¯ط±غŒط§ظپطھ ظ‚غŒظ…طھ"}
              </Button>
            </form>
          </Card>

          <Card className="flex flex-col gap-4">
            <CardHeader title="ط¯ط±غŒط§ظپطھ ظ‚غŒظ…طھ" description="ظ¾ط³ ط§ط² ط¯ط±غŒط§ظپطھ ظ‚غŒظ…طھطŒ ظ…ط¨ظ„ط؛ ظ‚ط§ط¨ظ„ ظ¾ط±ط¯ط§ط®طھ ظˆ ط¬ط²ط¦غŒط§طھ ظˆط¶ط¹غŒطھ ط³ظپط§ط±ط´ ظ†ظ…ط§غŒط´ ط¯ط§ط¯ظ‡ ظ…غŒâ€Œط´ظˆط¯." />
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
                    {type === "cash" ? "ط®ط±غŒط¯ ط¨ط±ظ‚" : "طھظ„ط§ط´ ظ…ط¬ط¯ط¯"}
                  </span>
                  {type === "credit" && (
                    <span className="text-caption text-ink-500">ظ†غŒط§ط²ظ…ظ†ط¯ ط¯ط±ط®ظˆط§ط³طھ</span>
                  )}
                </div>

                <div className="mt-4 flex flex-col gap-2">
                  <BreakdownRow label="ع©ظ…â€Œط¨ط§ط±غŒ" item={selectedQuote.pricing_breakdown.off_peak} />
                  <BreakdownRow label="ظ…غŒط§ظ†â€Œط¨ط§ط±غŒ" item={selectedQuote.pricing_breakdown.mid_peak} />
                  <BreakdownRow label="ط§ظˆط¬â€Œط¨ط§ط±غŒ" item={selectedQuote.pricing_breakdown.peak} />
                  <BreakdownRow label="ط¨ط±ظ‚ ط³ط¨ط²" item={selectedQuote.pricing_breakdown.green} />
                  <BreakdownRow label="ط¨ط±ظ‚ ظ‚ط·ط¹â€Œظ†ط´ط¯ظ†غŒ" item={selectedQuote.pricing_breakdown.uninterruptible} />
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-border pt-4">
                  <span className="text-body-sm font-medium text-ink-700">
                    ظ…ط¨ظ„ط؛ ظ‚ط§ط¨ظ„ ظ¾ط±ط¯ط§ط®طھ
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
      {proformaLoading ? "ط¯ط± ط­ط§ظ„ ط¢ظ…ط§ط¯ظ‡â€Œط³ط§ط²غŒ ظ¾غŒط´â€Œظپط§ع©طھظˆط±..." : "ط¯ط§ظ†ظ„ظˆط¯ ظ¾غŒط´â€Œظپط§ع©طھظˆط± Excel"}
    </Button>
    {confirmError && <p className="text-body-sm text-danger">{confirmError}</p>}    <div className="grid gap-3 sm:grid-cols-2">
      <Button onClick={handleCashPurchase} disabled={confirming || !!redirecting} className="w-full">
        {confirming && purchaseType === "cash" ? "ط¯ط± ط­ط§ظ„ ط§ظ†طھظ‚ط§ظ„..." : "ظ¾ط±ط¯ط§ط®طھ ظ†ظ‚ط¯غŒ"}
      </Button>
      <Button onClick={handleCreditRequest} disabled={confirming || !!redirecting} variant="outline" className="w-full">
        {confirming && purchaseType === "credit" ? "ط¯ط± ط­ط§ظ„ ط«ط¨طھ ط¯ط±ط®ظˆط§ط³طھ..." : "ط¯ط±ط®ظˆط§ط³طھ ط®ط±غŒط¯ ط§ط¹طھط¨ط§ط±غŒ"}
      </Button>
    </div>
  </>
) : (
              <p className="text-body-sm text-ink-500">
                ط¨ط±ط§غŒ ظ…ط´ط§ظ‡ط¯ظ‡ ظ‚غŒظ…طھطŒ ظ…ظ‚ط§ط¯غŒط± ظ…طµط±ظپ ط±ط§ ظˆط§ط±ط¯ ع©ط±ط¯ظ‡ ظˆ ط±ظˆغŒ آ«ط¯ط±غŒط§ظپطھ ظ‚غŒظ…طھآ» ط¨ط²ظ†غŒط¯.
              </p>
            )}
          </Card>
        </div>

        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <CardHeader title="ط³ظپط§ط±ط´â€Œظ‡ط§غŒ ط§ط®غŒط±" className="mb-0" />
          </div>
          {orders.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">طھط§ط±غŒط®ع†ظ‡ ط³ظپط§ط±ط´â€Œظ‡ط§.</p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">ظ…طµط±ظپ (kWh)</th>
                  <th className="px-6 py-3 font-medium">ظ…ط¨ظ„ط؛</th>
                  <th className="px-6 py-3 font-medium">ظ…ط¨ظ„ط؛</th>
                  <th className="px-6 py-3 font-medium">ظˆط¶ط¹غŒطھ</th>
                  <th className="px-6 py-3 font-medium">ع©ظ…â€Œط¨ط§ط±غŒ</th>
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
      طھظ„ط§ط´ ظ…ط¬ط¯ط¯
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
      ظ„ط؛ظˆ
    </Button>
  </div>
) : (
                          <span className="text-caption text-ink-300">â€”</span>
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
        {label} ({formatNumber(item.kwh)} kWh أ— {formatNumber(item.rate)} طھظˆظ…ط§ظ†)
      </span>
      <span className="font-medium text-ink-900">{formatToman(item.subtotal)}</span>
    </div>
  );
}
























