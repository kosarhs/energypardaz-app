"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { LogOut, PiggyBank, Receipt, Ticket as TicketIcon, TrendingUp, Wallet as WalletIcon } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Badge, type BadgeVariant } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { KpiCard } from "@/components/ui/KpiCard";
import {
  ApiError,
  type ConsumptionHistoryPoint,
  type CreditAccount,
  type DashboardSummary,
  fetchFinalInvoiceExcelBlob,
  fetchInvoiceProformaExcelBlob,
  getConsumptionHistory,
  getCreditAccount,
  getDashboardSummary,
  getInvoices,
  getMe,
  getPaymentHistory,
  getTransactions,
  type Invoice,
  logout as apiLogout,
  type Me,
  type PaymentHistoryPoint,
  type PaymentTransaction,
} from "@/lib/api";
import { clearTokens, getAccessToken, getRefreshToken } from "@/lib/auth-storage";
import { formatDate, formatDateTime, formatMonthShort, formatNumber, formatToman } from "@/lib/format";
import { mainNavItems } from "@/lib/navigation";
import { redirectStaffAwayFromCustomerPage } from "@/lib/roles";

const TRANSACTION_TYPE_LABEL: Record<string, string> = {
  wallet_topup: "واریز کیف پول",
  order_payment: "خرید برق",
};

const STATUS_BADGE: Record<string, BadgeVariant> = {
  success: "success",
  pending: "warning",
  failed: "danger",
  open: "warning",
  closed: "success",
  cancelled: "danger",
};

const TRANSACTION_STATUS_LABEL: Record<string, string> = {
  success: "موفق",
  pending: "در انتظار",
  failed: "ناموفق",
};

const INVOICE_STATUS_LABEL: Record<string, string> = {
  open: "باز",
  closed: "بسته",
  cancelled: "لغو شده",
};

const INVOICE_TYPE_LABEL: Record<string, string> = {
  proforma: "پیش‌فاکتور",
  final: "فاکتور نهایی",
};

const CONSUMPTION_SERIES_LABEL: Record<string, string> = {
  off_peak: "کم‌مصرف",
  mid_peak: "میان‌مصرف",
  peak: "پرمصرف",
};

const CHART_COLORS = {
  offPeak: "#3B9CF0",
  midPeak: "#A480F5",
  peak: "#7C3AED",
  grid: "#E7E3F5",
  axis: "#78708F",
};

interface DashboardData {
  me: Me;
  summary: DashboardSummary;
  consumption: ConsumptionHistoryPoint[];
  payments: PaymentHistoryPoint[];
  transactions: PaymentTransaction[];
  invoices: Invoice[];
  credit: CreditAccount;
}

export default function DashboardPage() {
  const router = useRouter();
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [downloadingInvoiceId, setDownloadingInvoiceId] = useState<string | null>(null);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let cancelled = false;

    async function load() {
      try {
        const [me, summary, consumption, payments, transactions, invoices, credit] = await Promise.all([
          getMe(token as string),
          getDashboardSummary(token as string),
          getConsumptionHistory(token as string, 6),
          getPaymentHistory(token as string, 6),
          getTransactions(token as string),
          getInvoices(token as string),
    getCreditAccount(token as string),
        ]);
        if (cancelled) return;
        if (redirectStaffAwayFromCustomerPage(me.role, router)) return;
        setData({ me, summary, consumption, payments, transactions, invoices, credit });
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearTokens();
          router.replace("/login");
          return;
        }
        setError("در دریافت اطلاعات داشبورد خطایی رخ داد. لطفاً صفحه را دوباره بار کنید.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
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

  async function handleDownloadInvoice(invoice: Invoice) {
    const token = getAccessToken();
    if (!token) return;

    setDownloadingInvoiceId(invoice.id);

    try {
      const blob =
        invoice.type === "final"
          ? await fetchFinalInvoiceExcelBlob(token, invoice.id)
          : await fetchInvoiceProformaExcelBlob(token, invoice.id);

      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download =
        invoice.type === "final"
          ? `final-invoice-${invoice.number}.xlsx`
          : `proforma-${invoice.number}.xlsx`;

      document.body.appendChild(link);
      link.click();
      link.remove();

      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setError("دانلود فاکتور با خطا مواجه شد.");
    } finally {
      setDownloadingInvoiceId(null);
    }
  }
  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری داشبورد...</p>
      </main>
    );
  }

  if (error || !data) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4">
        <p className="text-body text-danger">{error ?? "خطای نامشخص."}</p>
        <Button variant="outline" onClick={() => window.location.reload()}>
          تلاش دوباره
        </Button>
      </main>
    );
  }

  const { me, summary, consumption, payments, transactions, invoices } = data;
  const recentTransactions = transactions.slice(0, 5);
  const mostRecentInvoice = invoices[0] ?? null;

  const consumptionChartData = consumption.map((p) => ({
    label: formatMonthShort(p.period),
    off_peak: Number(p.off_peak_kwh),
    mid_peak: Number(p.mid_peak_kwh),
    peak: Number(p.peak_kwh),
  }));

  const paymentChartData = payments.map((p) => ({
    label: formatMonthShort(p.period),
    amount: Number(p.total_amount),
  }));

  return (
    <AppShell
      navItems={mainNavItems}
      breadcrumb={<span>داشبورد</span>}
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
        {!me.has_password && (
          <div className="rounded-2xl bg-primary-light p-4 text-body-sm text-primary-dark">
            هنوز نام کاربری و رمز عبور تنظیم نکرده‌اید.{" "}
            <a href="/set-password" className="font-semibold underline">
              همین حالا تنظیم کنید
            </a>{" "}
            تا دفعات بعد بدون کد تایید وارد شوید.
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard icon={<PiggyBank size={20} />} label="صرفه‌جویی این ماه" value={formatToman(summary.monthly_savings)} />
          <KpiCard icon={<TrendingUp size={20} />} label="صرفه‌جویی کل" value={formatToman(summary.cumulative_savings)} />
          <KpiCard icon={<WalletIcon size={20} />} label="موجودی کیف پول" value={formatToman(summary.wallet_balance)} />
          <KpiCard icon={<TicketIcon size={20} />} label="تیکت‌های باز" value={formatNumber(summary.open_ticket_count)} />
        </div>

        <Card className="mt-6">
          <CardHeader title="اعتبار من" description="وضعیت اعتبار و بدهی‌های شما" />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div><p className="text-body-sm text-ink-500">سقف اعتبار</p><p className="mt-1 font-semibold text-ink-900">{formatToman(data.credit.credit_limit)}</p></div>
            <div><p className="text-body-sm text-ink-500">اعتبار باقی‌مانده</p><p className="mt-1 font-semibold text-primary-dark">{formatToman(data.credit.credit_remaining)}</p></div>
            <div><p className="text-body-sm text-ink-500">اعتبار مصرف‌شده</p><p className="mt-1 font-semibold text-ink-900">{formatToman(data.credit.credit_used)}</p></div>
            <div><p className="text-body-sm text-ink-500">وضعیت درخواست</p><p className="mt-1 font-semibold text-ink-900">{data.credit.latest_request_status==="pending_review"?"در حال بررسی":data.credit.latest_request_status||"ثبت نشده"}</p></div>
            <div><p className="text-body-sm text-ink-500">بدهی جاری</p><p className="mt-1 font-semibold text-ink-900">{formatToman(data.credit.current_debt)}</p></div>
            <div><p className="text-body-sm text-ink-500">بدهی معوق</p><p className="mt-1 font-semibold text-red-600">{formatToman(data.credit.overdue_debt)}</p></div>
          </div>
        </Card>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader title="روند مصرف" description="مصرف کم‌مصرف، میان‌مصرف و پرمصرف در ۶ ماه اخیر (کیلووات‌ساعت)" />
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={consumptionChartData}>
                  <CartesianGrid vertical={false} stroke={CHART_COLORS.grid} />
                  <XAxis
                    dataKey="label"
                    tick={{ fill: CHART_COLORS.axis, fontSize: 12 }}
                    axisLine={{ stroke: CHART_COLORS.grid }}
                    tickLine={false}
                  />
                  <YAxis tick={{ fill: CHART_COLORS.axis, fontSize: 12 }} axisLine={false} tickLine={false} width={36} />
                  <Tooltip
                    formatter={(value, name) => [
                      `${formatNumber(Number(value ?? 0))} kWh`,
                      CONSUMPTION_SERIES_LABEL[String(name)] ?? String(name),
                    ]}
                    contentStyle={{ borderRadius: 12, border: `1px solid ${CHART_COLORS.grid}`, fontFamily: "IRANSans" }}
                  />
                  <Bar dataKey="off_peak" stackId="kwh" fill={CHART_COLORS.offPeak} name="off_peak" />
                  <Bar dataKey="mid_peak" stackId="kwh" fill={CHART_COLORS.midPeak} name="mid_peak" />
                  <Bar dataKey="peak" stackId="kwh" fill={CHART_COLORS.peak} radius={[6, 6, 0, 0]} name="peak" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="mt-3 flex items-center justify-center gap-4 text-caption text-ink-500">
              <LegendDot color={CHART_COLORS.offPeak} label="کم‌مصرف" />
              <LegendDot color={CHART_COLORS.midPeak} label="میان‌مصرف" />
              <LegendDot color={CHART_COLORS.peak} label="پرمصرف" />
            </div>
          </Card>

          <Card>
            <CardHeader title="روند پرداخت‌ها" description="مجموع پرداخت‌های موفق در ۶ ماه اخیر (تومان)" />
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={paymentChartData}>
                  <CartesianGrid vertical={false} stroke={CHART_COLORS.grid} />
                  <XAxis
                    dataKey="label"
                    tick={{ fill: CHART_COLORS.axis, fontSize: 12 }}
                    axisLine={{ stroke: CHART_COLORS.grid }}
                    tickLine={false}
                  />
                  <YAxis
                    tick={{ fill: CHART_COLORS.axis, fontSize: 12 }}
                    axisLine={false}
                    tickLine={false}
                    width={50}
                    tickFormatter={(v: number) => formatNumber(v)}
                  />
                  <Tooltip
                    formatter={(value) => [formatToman(Number(value ?? 0)), "پرداخت"]}
                    contentStyle={{ borderRadius: 12, border: `1px solid ${CHART_COLORS.grid}`, fontFamily: "IRANSans" }}
                  />
                  <Line type="monotone" dataKey="amount" stroke={CHART_COLORS.peak} strokeWidth={2.5} dot={{ r: 4, fill: CHART_COLORS.peak }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <Card className="overflow-hidden p-0 lg:col-span-2">
            <div className="p-6 pb-4">
              <CardHeader title="۵ تراکنش اخیر" className="mb-0" />
            </div>
            {recentTransactions.length === 0 ? (
              <p className="px-6 pb-6 text-body-sm text-ink-500">هنوز تراکنشی ثبت نشده است.</p>
            ) : (
              <table className="w-full text-right">
                <thead className="border-b border-border bg-background">
                  <tr className="text-caption text-ink-500">
                    <th className="px-6 py-3 font-medium">نوع</th>
                    <th className="px-6 py-3 font-medium">مبلغ</th>
                    <th className="px-6 py-3 font-medium">وضعیت</th>
                    <th className="px-6 py-3 font-medium">تاریخ</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {recentTransactions.map((txn) => (
                    <tr key={txn.id}>
                      <td className="px-6 py-4 text-body-sm font-medium text-ink-900">
                        {TRANSACTION_TYPE_LABEL[txn.related_type] ?? txn.related_type}
                      </td>
                      <td className="px-6 py-4 text-body-sm text-ink-700">{formatToman(txn.amount)}</td>
                      <td className="px-6 py-4">
                        <Badge variant={STATUS_BADGE[txn.status] ?? "neutral"}>
                          {TRANSACTION_STATUS_LABEL[txn.status] ?? txn.status}
                        </Badge>
                      </td>
                      <td className="px-6 py-4 text-body-sm text-ink-500">{formatDateTime(txn.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>

          <Card className="flex flex-col gap-4">
            <CardHeader title="آخرین فاکتور" className="mb-0" />
            {mostRecentInvoice ? (
              <>
                <div className="flex items-center gap-3">
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary-light text-primary-dark">
                    <Receipt size={20} />
                  </span>
                  <div>
                    <p className="text-body font-semibold text-ink-900">{mostRecentInvoice.number}</p>
                    <p className="text-caption text-ink-500">{INVOICE_TYPE_LABEL[mostRecentInvoice.type]}</p>
                  </div>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-heading-3 text-ink-900">{formatToman(mostRecentInvoice.amount)}</span>
                  <Badge variant={STATUS_BADGE[mostRecentInvoice.status] ?? "neutral"}>
                    {INVOICE_STATUS_LABEL[mostRecentInvoice.status] ?? mostRecentInvoice.status}
                  </Badge>
                </div>
                <p className="text-caption text-ink-500">صادر شده در {formatDate(mostRecentInvoice.created_at)}</p>
                <Button
                  variant="outline"
                  size="sm"
                  className="w-full"
                  disabled={downloadingInvoiceId === mostRecentInvoice.id}
                  onClick={() => handleDownloadInvoice(mostRecentInvoice)}
                >
                  {downloadingInvoiceId === mostRecentInvoice.id ? "در حال دانلود..." : "دانلود فاکتور"}
                </Button>
              </>
            ) : (
              <p className="text-body-sm text-ink-500">هنوز فاکتوری صادر نشده است.</p>
            )}
          </Card>
        </div>
      </div>
    </AppShell>
  );
}

function LegendDot({ color, label }: { color: string; label: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: color }} />
      {label}
    </span>
  );
}
