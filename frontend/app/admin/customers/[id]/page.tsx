"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowRight,
  PiggyBank,
  Ticket as TicketIcon,
  TrendingUp,
  Wallet as WalletIcon,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge, type BadgeVariant } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { KpiCard } from "@/components/ui/KpiCard";
import { Tabs } from "@/components/ui/Tabs";
import {
  type AdminCustomerProfile,
  type AdminCustomerCredit,
  type AdminTicket,
  type Bill,
  type ConsumptionHistoryPoint,
  type CustomerOverview,
  type Department,
  type Invoice,
  type Order,
  type PaymentTransaction,
  type Wallet,
  type WalletTransaction,
  ApiError,
  getAdminCustomer,
  getAdminCustomerCredit,
  getAdminCustomerBills,
  getAdminCustomerConsumption,
  getAdminCustomerInvoices,
  getAdminCustomerOrders,
  getAdminCustomerOverview,
  getAdminCustomerTickets,
  getAdminCustomerTransactions,
  getAdminCustomerWallet,
  getAdminCustomerWalletTransactions,
  updateAdminCustomerCredit,
  getDepartments,
  updateAdminUser,
} from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDate, formatDateTime, formatMonthShort, formatNumber, formatToman } from "@/lib/format";
import { AdminPermission } from "@/lib/roles";
import { useAdminGuard } from "@/lib/useAdminGuard";

const TABS = [
  { id: "profile", label: "\u067e\u0631\u0648\u0641\u0627\u06cc\u0644" },
  { id: "consumption", label: "\u0645\u0635\u0631\u0641 \u0628\u0631\u0642" },
  { id: "orders", label: "\u062e\u0631\u06cc\u062f\u0647\u0627" },
  { id: "wallet", label: "\u06a9\u06cc\u0641 \u067e\u0648\u0644" },
  { id: "transactions", label: "\u062a\u0631\u0627\u06a9\u0646\u0634\u200c\u0647\u0627" },
  { id: "invoices", label: "\u0641\u0627\u06a9\u062a\u0648\u0631\u0647\u0627" },
  { id: "bills", label: "\u0642\u0628\u0636\u200c\u0647\u0627" },
  { id: "tickets", label: "\u062a\u06cc\u06a9\u062a\u200c\u0647\u0627" },
  { id: "credit", label: "\u0627\u0639\u062a\u0628\u0627\u0631" },
];

const ORDER_STATUS_LABEL: Record<Order["status"], string> = {
  draft: "پیش‌نویس",
  pending_payment: "در انتظار پرداخت",
  paid: "پرداخت‌شده",
  failed: "ناموفق",
  cancelled: "لغو‌شده",
};
const ORDER_STATUS_BADGE: Record<Order["status"], BadgeVariant> = {
  draft: "neutral", pending_payment: "warning", paid: "success", failed: "danger", cancelled: "danger",
};
const TICKET_STATUS_LABEL: Record<string, string> = {
  open: "باز", in_review: "بررسی", assigned: "ارجاع", closed: "بسته",
};
const TICKET_STATUS_BADGE: Record<string, BadgeVariant> = {
  open: "warning", in_review: "primary", assigned: "primary", closed: "neutral",
};
const TRANSACTION_STATUS_LABEL: Record<string, string> = { success: "موفق", pending: "در انتظار", failed: "ناموفق" };
const TRANSACTION_STATUS_BADGE: Record<string, BadgeVariant> = { success: "success", pending: "warning", failed: "danger" };
const WALLET_TYPE_LABEL: Record<string, string> = { deposit: "واریز", withdraw: "برداشت" };
const WALLET_STATUS_BADGE: Record<string, BadgeVariant> = { success: "success", pending: "warning", failed: "danger" };
const INVOICE_TYPE_LABEL: Record<string, string> = { proforma: "پیش‌فاکتور", final: "فاکتور نهایی" };
const INVOICE_STATUS_BADGE: Record<string, BadgeVariant> = { open: "warning", closed: "success", cancelled: "danger" };

function EmptyState({ msg }: { msg: string }) {
  return <p className="py-8 text-center text-body-sm text-ink-500">{msg}</p>;
}
function LoadingState() {
  return <p className="py-8 text-center text-body-sm text-ink-500">در حال بارگذاری...</p>;
}
function ErrorState({ msg, onRetry }: { msg: string; onRetry?: () => void }) {
  return (
    <div className="flex flex-col items-center gap-3 py-8">
      <p className="text-body-sm text-danger">{msg}</p>
      {onRetry && <Button variant="outline" size="sm" onClick={onRetry}>تلاش مجدد</Button>}
    </div>
  );
}

export default function CustomerDetailPage() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const customerId = params.id;

  const { me, loading: guardLoading, error: guardError } = useAdminGuard(AdminPermission.customers);

  const [profile, setProfile] = useState<AdminCustomerProfile | null>(null);
  const [overview, setOverview] = useState<CustomerOverview | null>(null);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [initLoading, setInitLoading] = useState(true);
  const [initError, setInitError] = useState<string | null>(null);

  // Department assignment (super_admin only)
  const [assigningDept, setAssigningDept] = useState(false);
  const [selectedDeptId, setSelectedDeptId] = useState<string>("");
  const [assignLoading, setAssignLoading] = useState(false);
  const [assignError, setAssignError] = useState<string | null>(null);
  const [assignSuccess, setAssignSuccess] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState("profile");
  const [loadedTabs, setLoadedTabs] = useState<Set<string>>(new Set());

  // Tab data states
  const [consumption, setConsumption] = useState<ConsumptionHistoryPoint[] | null>(null);
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const [walletTxns, setWalletTxns] = useState<WalletTransaction[] | null>(null);
  const [transactions, setTransactions] = useState<PaymentTransaction[] | null>(null);
  const [invoices, setInvoices] = useState<Invoice[] | null>(null);
  const [bills, setBills] = useState<Bill[] | null>(null);
  const [tickets, setTickets] = useState<AdminTicket[] | null>(null);
  const [credit, setCredit] = useState<AdminCustomerCredit | null>(null);
  const [creditLimitInput, setCreditLimitInput] = useState('');
  const [repaymentDaysInput, setRepaymentDaysInput] = useState('30');
  const [creditEditLoading, setCreditEditLoading] = useState(false);
  const [creditEditError, setCreditEditError] = useState<string | null>(null);
  const [creditEditSuccess, setCreditEditSuccess] = useState<string | null>(null);
  const [tabLoading, setTabLoading] = useState(false);
  const [tabError, setTabError] = useState<string | null>(null);

  // Initial load: profile + overview
  useEffect(() => {
    if (!me || !customerId) return;
    const token = getAccessToken();
    if (!token) return;

    let cancelled = false;
    Promise.all([
      getAdminCustomer(token, customerId),
      getAdminCustomerOverview(token, customerId),
      getDepartments(token),
    ])
      .then(([p, o, depts]) => {
        if (cancelled) return;
        setProfile(p);
        setOverview(o);
        setDepartments(depts);
        setSelectedDeptId(p.department_id ?? "");
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 404) {
          setInitError("مشتری یافت نشد.");
        } else if (err instanceof ApiError && err.status === 401) {
          router.replace("/login");
        } else {
          setInitError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
        }
      })
      .finally(() => { if (!cancelled) setInitLoading(false); });

    return () => { cancelled = true; };
  }, [me, customerId, router]);

  // Lazy-load tab data when tab becomes active for the first time
  useEffect(() => {
    if (!me || !customerId || loadedTabs.has(activeTab) || activeTab === "profile") return;
    const token = getAccessToken();
    if (!token) return;

    setTabLoading(true);
    setTabError(null);

    const loaders: Record<string, Promise<unknown>> = {
      consumption: getAdminCustomerConsumption(token, customerId, 6),
      orders:       getAdminCustomerOrders(token, customerId),
      wallet:       Promise.all([
        getAdminCustomerWallet(token, customerId),
        getAdminCustomerWalletTransactions(token, customerId),
      ]),
      transactions: getAdminCustomerTransactions(token, customerId),
      invoices:     getAdminCustomerInvoices(token, customerId),
      bills:        getAdminCustomerBills(token, customerId),
      tickets:      getAdminCustomerTickets(token, customerId),
      credit:       getAdminCustomerCredit(token, customerId),
    };

    if (!loaders[activeTab]) return;

    let cancelled = false;
    loaders[activeTab]
      .then((data) => {
        if (cancelled) return;
        if (activeTab === "consumption") setConsumption(data as ConsumptionHistoryPoint[]);
        else if (activeTab === "orders")       setOrders(data as Order[]);
        else if (activeTab === "wallet") {
          const [w, wt] = data as [Wallet, WalletTransaction[]];
          setWallet(w); setWalletTxns(wt);
        }
        else if (activeTab === "transactions") setTransactions(data as PaymentTransaction[]);
        else if (activeTab === "invoices")     setInvoices(data as Invoice[]);
        else if (activeTab === "bills")        setBills(data as Bill[]);
        else if (activeTab === "tickets")      setTickets(data as AdminTicket[]);
        else if (activeTab === "credit") { const c = data as AdminCustomerCredit; setCredit(c); setCreditLimitInput(String(c.credit_limit)); setRepaymentDaysInput(String(c.repayment_days)); }
        setLoadedTabs((prev) => new Set(prev).add(activeTab));
      })
      .catch((err) => {
        if (cancelled) return;
        setTabError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
      })
      .finally(() => { if (!cancelled) setTabLoading(false); });

    return () => { cancelled = true; };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, me, customerId]);

  async function handleCreditUpdate() {
    const token = getAccessToken();
    if (!token || !credit || !credit.has_account) return;
    setCreditEditLoading(true);
    setCreditEditError(null);
    setCreditEditSuccess(null);
    try {
      const updated = await updateAdminCustomerCredit(token, customerId, {
        credit_limit: creditLimitInput,
        repayment_days: Number(repaymentDaysInput),
      });
      setCredit(updated);
      setCreditLimitInput(String(updated.credit_limit));
      setRepaymentDaysInput(String(updated.repayment_days));
      setCreditEditSuccess("\u0627\u0637\u0644\u0627\u0639\u0627\u062a \u0627\u0639\u062a\u0628\u0627\u0631 \u0628\u0627 \u0645\u0648\u0641\u0642\u06cc\u062a \u0628\u0647\u200c\u0631\u0648\u0632\u0631\u0633\u0627\u0646\u06cc \u0634\u062f.");
      setTimeout(() => setCreditEditSuccess(null), 4000);
    } catch (err) {
      setCreditEditError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setCreditEditLoading(false);
    }
  }
  if (guardLoading || initLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }
  if (guardError || !me) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-danger">{guardError ?? "خطای دسترسی."}</p>
      </main>
    );
  }
  if (initError || !profile) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4">
        <p className="text-body text-danger">{initError ?? "خطای نامشخص."}</p>
        <Button variant="outline" onClick={() => router.push("/admin/customers")}>
          بازگشت به مشتریان
        </Button>
      </main>
    );
  }

  const customerName = profile.full_name || profile.username || profile.phone_number;

  // Map department id → name for display
  const deptNameMap: Record<string, string> = Object.fromEntries(
    departments.map((d) => [d.id, d.name])
  );
  const deptName = (id: string | null | undefined) =>
    id ? (deptNameMap[id] ?? id.slice(0, 8) + "…") : "ارجاع نشده";

  // Department assignment handler (super_admin only, uses existing PATCH /admin/users/{id})
  async function handleAssignDepartment() {
    const token = getAccessToken();
    if (!token || !profile) return;
    setAssignLoading(true);
    setAssignError(null);
    setAssignSuccess(null);
    try {
      const updated = await updateAdminUser(token, profile.id, {
        department_id: selectedDeptId || null,
      });
      setProfile((prev) => prev ? { ...prev, department_id: updated.department_id } : prev);
      setAssigningDept(false);
      setAssignSuccess(
        selectedDeptId
          ? `مشتری به دپارتمان «${deptNameMap[selectedDeptId] ?? selectedDeptId}» اختصاص داده شد.`
          : "اختصاص دپارتمان برای مشتری حذف شد."
      );
      setTimeout(() => setAssignSuccess(null), 4000);
    } catch (err) {
      setAssignError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setAssignLoading(false);
    }
  }

  const consumptionChartData = (consumption ?? []).map((pt) => ({
    period: formatMonthShort(pt.period),
    "کم‌مصرف": Number(pt.off_peak_kwh),
    "میان‌مصرف": Number(pt.mid_peak_kwh),
    "پرمصرف": Number(pt.peak_kwh),
  }));

  return (
    <AdminShell
      me={me}
      breadcrumb={
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => router.push("/admin/customers")}
            className="flex items-center gap-1 text-ink-500 transition-colors hover:text-ink-900"
          >
            <ArrowRight size={16} />
            پرونده مشتریان
          </button>
          <span className="text-ink-300">/</span>
          <span className="text-ink-900">{customerName}</span>
        </div>
      }
    >
      <div className="flex flex-col gap-6">

        {/* Header */}
        <Card>
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
            <div className="flex flex-col gap-1">
              <h1 className="text-heading-2 text-ink-900">{customerName}</h1>
              {profile.company_name && (
                <p className="text-body text-ink-500">{profile.company_name}</p>
              )}
              <p className="text-body-sm text-ink-500" dir="ltr">{profile.phone_number}</p>
              <p className="text-caption text-ink-500">
                دپارتمان مشتری: <span className="font-medium text-ink-700">{deptName(profile.department_id)}</span>
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Badge variant={profile.is_active ? "success" : "danger"}>
                {profile.is_active ? "حساب فعال" : "حساب غیرفعال"}
              </Badge>
              <Badge variant="neutral">مشتری</Badge>
            </div>
          </div>
          <p className="mt-3 text-caption text-ink-500">
            عضویت از {formatDate(profile.created_at)}
          </p>
          {assignSuccess && (
            <p className="mt-2 text-body-sm text-success">{assignSuccess}</p>
          )}
        </Card>

        {/* KPI Overview */}
        {overview && (
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <KpiCard icon={<WalletIcon size={20} />} label="موجودی کیف پول" value={formatToman(overview.wallet_balance)} />
            <KpiCard icon={<TicketIcon size={20} />} label="تیکت‌های باز" value={formatNumber(overview.open_ticket_count)} />
            <KpiCard icon={<PiggyBank size={20} />} label="صرفه‌جویی این ماه" value={formatToman(overview.monthly_savings)} />
            <KpiCard icon={<TrendingUp size={20} />} label="صرفه‌جویی کل" value={formatToman(overview.cumulative_savings)} />
          </div>
        )}

        {/* Tabs */}
        <Tabs items={TABS} value={activeTab} onChange={setActiveTab} />

        {/* Tab content */}
        <Card className="min-h-[200px]">
          {tabLoading && <LoadingState />}
          {!tabLoading && tabError && <ErrorState msg={tabError} />}

          {/* Profile */}
          {activeTab === "profile" && (
            <div className="flex flex-col gap-6">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {[
                  ["نام و نام خانوادگی", profile.full_name ?? "—"],
                  ["نام کاربری", profile.username ? `@${profile.username}` : "—"],
                  ["شماره تماس", profile.phone_number],
                  ["نام شرکت", profile.company_name ?? "—"],
                  ["کد ملی / شناسه ثبت", profile.national_id_or_reg ?? "—"],
                  ["دپارتمان مشتری", deptName(profile.department_id)],
                  ["تاریخ ثبت‌نام", formatDate(profile.created_at)],
                  ["آخرین به‌روزرسانی", formatDateTime(profile.updated_at)],
                ].map(([label, value]) => (
                  <div key={label} className="flex flex-col gap-1">
                    <span className="text-caption text-ink-500">{label}</span>
                    <span className="text-body-sm text-ink-900">{value}</span>
                  </div>
                ))}
              </div>

              {/* Department assignment — super_admin only */}
              {me.role === "super_admin" && (
                <div className="border-t border-border pt-4">
                  <p className="mb-3 text-body-sm font-medium text-ink-700">اختصاص دپارتمان</p>
                  {!assigningDept ? (
                    <div className="flex items-center gap-3">
                      <span className="text-body-sm text-ink-700">
                        {deptName(profile.department_id)}
                      </span>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => { setAssigningDept(true); setAssignError(null); }}
                      >
                        تغییر دپارتمان
                      </Button>
                    </div>
                  ) : (
                    <div className="flex flex-col gap-3">
                      <select
                        value={selectedDeptId}
                        onChange={(e) => setSelectedDeptId(e.target.value)}
                        className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
                        disabled={assignLoading}
                      >
                        <option value="">بدون دپارتمان</option>
                        {departments.map((d) => (
                          <option key={d.id} value={d.id}>{d.name}</option>
                        ))}
                      </select>
                      {assignError && <p className="text-body-sm text-danger">{assignError}</p>}
                      <div className="flex gap-2">
                        <Button
                          type="button"
                          size="sm"
                          disabled={assignLoading}
                          onClick={handleAssignDepartment}
                        >
                          {assignLoading ? "در حال ذخیره..." : "ذخیره"}
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          disabled={assignLoading}
                          onClick={() => { setAssigningDept(false); setSelectedDeptId(profile.department_id ?? ""); }}
                        >
                          انصراف
                        </Button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Consumption */}
          {activeTab === "consumption" && !tabLoading && !tabError && (
            consumption && consumption.length > 0 ? (
              <div className="flex flex-col gap-4">
                <CardHeader title="روند مصرف برق (۶ ماه اخیر)" className="mb-0" />
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={consumptionChartData} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E7E3F5" />
                    <XAxis dataKey="period" tick={{ fontSize: 11, fill: "#78708F" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#78708F" }} tickFormatter={(v) => formatNumber(v)} />
                    <Tooltip formatter={(v) => [`${formatNumber(Number(v ?? 0))} kWh`]} />
                    <Bar dataKey="کم‌مصرف" fill="#3B9CF0" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="میان‌مصرف" fill="#A480F5" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="پرمصرف" fill="#7C3AED" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : <EmptyState msg="داده مصرفی برای این مشتری ثبت نشده است." />
          )}

          {/* Orders */}
          {activeTab === "orders" && !tabLoading && !tabError && (
            orders && orders.length > 0 ? (
              <div className="overflow-x-auto -m-6">
                <table className="w-full text-right">
                  <thead className="border-b border-border bg-background">
                    <tr className="text-caption text-ink-500">
                      <th className="px-6 py-3 font-medium">دوره</th>
                      <th className="px-6 py-3 font-medium">مصرف (kWh)</th>
                      <th className="px-6 py-3 font-medium">مبلغ</th>
                      <th className="px-6 py-3 font-medium">وضعیت</th>
                      <th className="px-6 py-3 font-medium">تاریخ</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {orders.map((o) => (
                      <tr key={o.id}>
                        <td className="px-6 py-3 text-body-sm text-ink-700">
                          {formatDate(o.period_start)} — {formatDate(o.period_end)}
                        </td>
                        <td className="px-6 py-3 text-body-sm text-ink-700">
                          {formatNumber(Number(o.off_peak_kwh) + Number(o.mid_peak_kwh) + Number(o.peak_kwh))}
                        </td>
                        <td className="px-6 py-3 text-body-sm font-medium text-ink-900">
                          {formatToman(o.total_price)}
                        </td>
                        <td className="px-6 py-3">
                          <Badge variant={ORDER_STATUS_BADGE[o.status]}>{ORDER_STATUS_LABEL[o.status]}</Badge>
                        </td>
                        <td className="px-6 py-3 text-body-sm text-ink-500">{formatDateTime(o.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <EmptyState msg="هنوز خریدی برای این مشتری ثبت نشده است." />
          )}

          {/* Wallet */}
          {activeTab === "wallet" && !tabLoading && !tabError && (
            <div className="flex flex-col gap-6">
              {wallet && (
                <div className="flex items-center gap-4 rounded-xl bg-primary-light p-4">
                  <WalletIcon size={24} className="text-primary-dark" />
                  <div>
                    <p className="text-caption text-ink-500">موجودی فعلی</p>
                    <p className="text-heading-2 text-ink-900">{formatToman(wallet.balance)}</p>
                  </div>
                </div>
              )}
              {walletTxns && walletTxns.length > 0 ? (
                <div className="overflow-x-auto -mx-6">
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
                      {walletTxns.map((t) => (
                        <tr key={t.id}>
                          <td className="px-6 py-3 text-body-sm text-ink-700">{WALLET_TYPE_LABEL[t.type] ?? t.type}</td>
                          <td className="px-6 py-3 text-body-sm font-medium text-ink-900">{formatToman(t.amount)}</td>
                          <td className="px-6 py-3">
                            <Badge variant={WALLET_STATUS_BADGE[t.status] ?? "neutral"}>{t.status}</Badge>
                          </td>
                          <td className="px-6 py-3 text-body-sm text-ink-500">{formatDateTime(t.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <EmptyState msg="تراکنشی در کیف پول ثبت نشده است." />}
            </div>
          )}

          {/* Transactions */}
          {activeTab === "transactions" && !tabLoading && !tabError && (
            transactions && transactions.length > 0 ? (
              <div className="overflow-x-auto -m-6">
                <table className="w-full text-right">
                  <thead className="border-b border-border bg-background">
                    <tr className="text-caption text-ink-500">
                      <th className="px-6 py-3 font-medium">نوع</th>
                      <th className="px-6 py-3 font-medium">مبلغ</th>
                      <th className="px-6 py-3 font-medium">درگاه</th>
                      <th className="px-6 py-3 font-medium">وضعیت</th>
                      <th className="px-6 py-3 font-medium">تاریخ</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {transactions.map((t) => (
                      <tr key={t.id}>
                        <td className="px-6 py-3 text-body-sm text-ink-700">
                          {t.related_type === "wallet_topup" ? "واریز کیف پول" : "خرید برق"}
                        </td>
                        <td className="px-6 py-3 text-body-sm font-medium text-ink-900">{formatToman(t.amount)}</td>
                        <td className="px-6 py-3 text-body-sm text-ink-500">{t.gateway}</td>
                        <td className="px-6 py-3">
                          <Badge variant={TRANSACTION_STATUS_BADGE[t.status] ?? "neutral"}>
                            {TRANSACTION_STATUS_LABEL[t.status] ?? t.status}
                          </Badge>
                        </td>
                        <td className="px-6 py-3 text-body-sm text-ink-500">{formatDateTime(t.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <EmptyState msg="تراکنشی برای این مشتری ثبت نشده است." />
          )}

          {/* Invoices */}
          {activeTab === "invoices" && !tabLoading && !tabError && (
            invoices && invoices.length > 0 ? (
              <div className="overflow-x-auto -m-6">
                <table className="w-full text-right">
                  <thead className="border-b border-border bg-background">
                    <tr className="text-caption text-ink-500">
                      <th className="px-6 py-3 font-medium">شماره</th>
                      <th className="px-6 py-3 font-medium">نوع</th>
                      <th className="px-6 py-3 font-medium">مبلغ</th>
                      <th className="px-6 py-3 font-medium">وضعیت</th>
                      <th className="px-6 py-3 font-medium hidden sm:table-cell">اعتبار تا</th>
                      <th className="px-6 py-3 font-medium">تاریخ</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {invoices.map((inv) => (
                      <tr key={inv.id}>
                        <td className="px-6 py-3 text-body-sm font-mono text-ink-700">{inv.number}</td>
                        <td className="px-6 py-3 text-body-sm text-ink-700">
                          {INVOICE_TYPE_LABEL[inv.type] ?? inv.type}
                        </td>
                        <td className="px-6 py-3 text-body-sm font-medium text-ink-900">{formatToman(inv.amount)}</td>
                        <td className="px-6 py-3">
                          <Badge variant={INVOICE_STATUS_BADGE[inv.status] ?? "neutral"}>{inv.status}</Badge>
                        </td>
                        <td className="px-6 py-3 text-body-sm text-ink-500 hidden sm:table-cell">
                          {inv.valid_until ? formatDate(inv.valid_until) : "—"}
                        </td>
                        <td className="px-6 py-3 text-body-sm text-ink-500">{formatDateTime(inv.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <EmptyState msg="فاکتوری برای این مشتری ثبت نشده است." />
          )}

          {/* Bills */}
          {activeTab === "bills" && !tabLoading && !tabError && (
            bills && bills.length > 0 ? (
              <div className="overflow-x-auto -m-6">
                <table className="w-full text-right">
                  <thead className="border-b border-border bg-background">
                    <tr className="text-caption text-ink-500">
                      <th className="px-6 py-3 font-medium">عنوان</th>
                      <th className="px-6 py-3 font-medium">شناسه اشتراک</th>
                      <th className="px-6 py-3 font-medium hidden sm:table-cell">شماره کنتور</th>
                      <th className="px-6 py-3 font-medium">وضعیت</th>
                      <th className="px-6 py-3 font-medium">تاریخ ثبت</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {bills.map((b) => (
                      <tr key={b.id}>
                        <td className="px-6 py-3 text-body-sm font-medium text-ink-900">{b.label}</td>
                        <td className="px-6 py-3 text-body-sm text-ink-700 font-mono">{b.subscription_id}</td>
                        <td className="px-6 py-3 text-body-sm text-ink-500 hidden sm:table-cell">
                          {b.meter_number ?? "—"}
                        </td>
                        <td className="px-6 py-3">
                          <Badge variant={b.is_active ? "success" : "neutral"}>
                            {b.is_active ? "فعال" : "غیرفعال"}
                          </Badge>
                        </td>
                        <td className="px-6 py-3 text-body-sm text-ink-500">{formatDate(b.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <EmptyState msg="قبضی برای این مشتری ثبت نشده است." />
          )}

          {/* Credit */}
          {activeTab === "credit" && !tabLoading && !tabError && (
            credit ? (
              <div className="flex flex-col gap-6">
                {credit.has_account && (
                  <Card>
                    <CardHeader title="ویرایش اعتبار مشتری" />
                    <div className="grid grid-cols-1 gap-4 p-4 pt-0 sm:grid-cols-2">
                      <label className="flex flex-col gap-2 text-sm">
                        <span>سقف اعتبار (تومان)</span>
                        <input type="number" min="1" value={creditLimitInput} onChange={(e) => setCreditLimitInput(e.target.value)} className="rounded-lg border border-border bg-background px-3 py-2" />
                      </label>
                      <label className="flex flex-col gap-2 text-sm">
                        <span>مدت بازپرداخت (روز)</span>
                        <input type="number" min="1" max="3650" value={repaymentDaysInput} onChange={(e) => setRepaymentDaysInput(e.target.value)} className="rounded-lg border border-border bg-background px-3 py-2" />
                      </label>
                      {creditEditError && <p className="text-sm text-danger sm:col-span-2">{creditEditError}</p>}
                      {creditEditSuccess && <p className="text-sm text-success sm:col-span-2">{creditEditSuccess}</p>}
                      <div className="sm:col-span-2">
                        <Button disabled={creditEditLoading} onClick={handleCreditUpdate}>
                          {creditEditLoading ? "در حال ذخیره..." : "ذخیره تغییرات"}
                        </Button>
                      </div>
                    </div>
                  </Card>
                )}
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <KpiCard icon={<WalletIcon size={20} />} label="سقف اعتبار" value={formatToman(credit.credit_limit)} />
                  <KpiCard icon={<TrendingUp size={20} />} label="اعتبار مصرف‌شده" value={formatToman(credit.credit_used)} />
                  <KpiCard icon={<PiggyBank size={20} />} label="اعتبار باقی‌مانده" value={formatToman(credit.credit_remaining)} />
                  <KpiCard icon={<WalletIcon size={20} />} label="بدهی جاری" value={formatToman(credit.current_debt)} />
                </div>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <Card>
                    <CardHeader title="وضعیت حساب اعتباری" />
                    <div className="grid grid-cols-2 gap-4 p-4 pt-0">
                      <div><span className="text-caption text-ink-500">حساب اعتبار</span><p className="text-body-sm text-ink-900">{credit.has_account ? "فعال" : "ندارد"}</p></div>
                      <div><span className="text-caption text-ink-500">شناسه حساب</span><p className="text-body-sm font-mono text-ink-900">{credit.credit_account_id ?? "—"}</p></div>
                      <div><span className="text-caption text-ink-500">بدهی معوق</span><p className="text-body-sm text-danger">{formatToman(credit.overdue_debt)}</p></div>
                      <div><span className="text-caption text-ink-500">سررسید بعدی</span><p className="text-body-sm text-ink-900">{credit.next_due_date ? formatDate(credit.next_due_date) : "—"}</p></div>
                    </div>
                  </Card>
                </div>
                <div>
                  <CardHeader title="درخواست‌های اعتبار" />
                  {credit.requests.length > 0 ? (
                    <div className="overflow-x-auto">
                      <table className="w-full text-right">
                        <thead className="border-b border-border bg-background"><tr className="text-caption text-ink-500">
                          <th className="px-4 py-3 font-medium">دوره</th><th className="px-4 py-3 font-medium">مبلغ</th><th className="px-4 py-3 font-medium">وضعیت</th><th className="px-4 py-3 font-medium">تاریخ</th>
                        </tr></thead>
                        <tbody className="divide-y divide-border">{credit.requests.map((r) => (
                          <tr key={r.id}><td className="px-4 py-3 text-body-sm text-ink-700">{formatDate(r.period_start)} تا {formatDate(r.period_end)}</td><td className="px-4 py-3 text-body-sm font-medium">{formatToman(r.total_price)}</td><td className="px-4 py-3"><Badge>{r.status}</Badge></td><td className="px-4 py-3 text-body-sm text-ink-500">{formatDateTime(r.created_at)}</td></tr>
                        ))}</tbody>
                      </table>
                    </div>
                  ) : <EmptyState msg="درخواست اعتباری برای این مشتری ثبت نشده است." />}
                </div>
                <div>
                  <CardHeader title="بدهی‌ها" />
                  {credit.debts.length > 0 ? (
                    <div className="overflow-x-auto">
                      <table className="w-full text-right">
                        <thead className="border-b border-border bg-background"><tr className="text-caption text-ink-500">
                          <th className="px-4 py-3 font-medium">مبلغ</th><th className="px-4 py-3 font-medium">تاریخ خرید</th><th className="px-4 py-3 font-medium">سررسید</th><th className="px-4 py-3 font-medium">وضعیت</th><th className="px-4 py-3 font-medium">تاخیر</th>
                        </tr></thead>
                        <tbody className="divide-y divide-border">{credit.debts.map((d) => (
                          <tr key={d.id}><td className="px-4 py-3 text-body-sm font-medium">{formatToman(d.amount)}</td><td className="px-4 py-3 text-body-sm text-ink-500">{formatDate(d.purchase_date)}</td><td className="px-4 py-3 text-body-sm text-ink-500">{formatDate(d.due_date)}</td><td className="px-4 py-3"><Badge>{d.status}</Badge></td><td className="px-4 py-3 text-body-sm text-ink-700">{formatNumber(d.delay_days)} روز</td></tr>
                        ))}</tbody>
                      </table>
                    </div>
                  ) : <EmptyState msg="بدهی‌ای برای این مشتری ثبت نشده است." />}
                </div>
              </div>
            ) : <EmptyState msg="اطلاعات اعتبار مشتری در دسترس نیست." />
          )}

          {/* Tickets */}
          {activeTab === "tickets" && !tabLoading && !tabError && (
            tickets && tickets.length > 0 ? (
              <div className="overflow-x-auto -m-6">
                <table className="w-full text-right">
                  <thead className="border-b border-border bg-background">
                    <tr className="text-caption text-ink-500">
                      <th className="px-6 py-3 font-medium">موضوع</th>
                      <th className="px-6 py-3 font-medium">وضعیت</th>
                      <th className="px-6 py-3 font-medium hidden sm:table-cell">اولویت</th>
                      <th className="px-6 py-3 font-medium hidden lg:table-cell">دپارتمان تیکت</th>
                      <th className="px-6 py-3 font-medium">تاریخ</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {tickets.map((t) => (
                      <tr key={t.id}>
                        <td className="px-6 py-3 text-body-sm font-medium text-ink-900">{t.subject}</td>
                        <td className="px-6 py-3">
                          <Badge variant={TICKET_STATUS_BADGE[t.status] ?? "neutral"}>
                            {TICKET_STATUS_LABEL[t.status] ?? t.status}
                          </Badge>
                        </td>
                        <td className="px-6 py-3 hidden sm:table-cell">
                          <Badge variant={t.priority === "urgent" ? "danger" : "neutral"}>
                            {t.priority === "urgent" ? "فوری" : "عادی"}
                          </Badge>
                        </td>
                        <td className="px-6 py-3 text-caption text-ink-500 hidden lg:table-cell">
                          {deptName(t.department_id)}
                        </td>
                        <td className="px-6 py-3 text-body-sm text-ink-500">{formatDateTime(t.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <EmptyState msg="تیکتی برای این مشتری در دپارتمان شما ثبت نشده است." />
          )}
        </Card>
      </div>
    </AdminShell>
  );
}
