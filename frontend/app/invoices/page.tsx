"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Download, LogOut, Plus } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Badge, type BadgeVariant } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Tabs } from "@/components/ui/Tabs";
import {
  ApiError,
  createProformaInvoice,
  fetchInvoiceProformaExcelBlob,
  fetchFinalInvoiceExcelBlob,
  getInvoices,
  getMe,
  getOrders,
  type Invoice,
  logout as apiLogout,
  type Me,
  type Order,
} from "@/lib/api";
import { clearTokens, getAccessToken, getRefreshToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDate, formatDateTime, formatToman } from "@/lib/format";
import { mainNavItems } from "@/lib/navigation";
import { redirectStaffAwayFromCustomerPage } from "@/lib/roles";

const STATUS_LABEL: Record<Invoice["status"], string> = {
  open: "باز",
  closed: "بسته‌شده",
  cancelled: "لغو‌شده",
};

const STATUS_BADGE: Record<Invoice["status"], BadgeVariant> = {
  open: "warning",
  closed: "success",
  cancelled: "danger",
};

const TYPE_LABEL: Record<Invoice["type"], string> = {
  proforma: "پیش‌فاکتور",
  final: "فاکتور نهایی",
};

type ProformaSource = "order" | "amount";

export default function InvoicesPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [invoices, setInvoices] = useState<Invoice[] | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<"open" | "closed">("open");

  const [showForm, setShowForm] = useState(false);
  const [source, setSource] = useState<ProformaSource>("order");
  const [selectedOrderId, setSelectedOrderId] = useState("");
  const [manualAmount, setManualAmount] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [downloadingId, setDownloadingId] = useState<string | null>(null);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    Promise.all([getMe(token), getInvoices(token), getOrders(token)])
      .then(([meRes, invoicesRes, ordersRes]) => {
        if (cancelled) return;
        if (redirectStaffAwayFromCustomerPage(meRes.role, router)) return;
        setMe(meRes);
        setInvoices(invoicesRes);
        setOrders(ordersRes);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearTokens();
          router.replace("/login");
          return;
        }
        setError("در دریافت لیست فاکتورها خطایی رخ داد. لطفاً صفحه را دوباره بار کنید.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [router]);

  const openInvoices = useMemo(() => (invoices ?? []).filter((inv) => inv.status === "open"), [invoices]);
  const closedInvoices = useMemo(() => (invoices ?? []).filter((inv) => inv.status !== "open"), [invoices]);
  const visibleInvoices = activeTab === "open" ? openInvoices : closedInvoices;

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

  function openForm() {
    setShowForm(true);
    setSource(orders.length > 0 ? "order" : "amount");
    setSelectedOrderId(orders[0]?.id ?? "");
    setManualAmount("");
    setFormError(null);
  }

  async function handleCreateProforma(e: FormEvent) {
    e.preventDefault();
    setFormError(null);

    if (source === "order" && !selectedOrderId) {
      setFormError("یک سفارش را انتخاب کنید.");
      return;
    }
    if (source === "amount" && (!manualAmount || Number(manualAmount) <= 0)) {
      setFormError("مبلغ باید بزرگ‌تر از صفر باشد.");
      return;
    }

    const token = getAccessToken();
    if (!token) return;

    setSubmitting(true);
    try {
      const invoice = await createProformaInvoice(
        token,
        source === "order" ? { order_id: selectedOrderId } : { amount: manualAmount }
      );
      setInvoices((prev) => [invoice, ...(prev ?? [])]);
      setActiveTab("open");
      setShowForm(false);
    } catch (err) {
      setFormError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setSubmitting(false);
    }
  }

async function handleDownload(invoice: Invoice) {
  const token = getAccessToken();
  if (!token) return;

  setDownloadingId(invoice.id);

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
    setError("دانلود فاکتور با خطا مواجه شد. ممکن است اطلاعات قالب پیش‌فاکتور موجود نباشد.");
  } finally {
    setDownloadingId(null);
  }
}

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  if (error || !me || !invoices) {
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
      breadcrumb={<span>فاکتورها</span>}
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
          <CardHeader
            title="فاکتورهای من"
            description="برای یکی از سفارش‌های پرداخت‌شده یا با مبلغ دلخواه، پیش‌فاکتور بگیرید."
            action={
              !showForm && (
                <Button className="gap-2" onClick={openForm}>
                  <Plus size={16} />
                  درخواست پیش‌فاکتور
                </Button>
              )
            }
          />
          {showForm && (
            <form onSubmit={handleCreateProforma} className="flex flex-col gap-4 border-t border-border pt-4">
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant={source === "order" ? "primary" : "outline"}
                  onClick={() => setSource("order")}
                  disabled={orders.length === 0}
                >
                  بر اساس سفارش
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={source === "amount" ? "primary" : "outline"}
                  onClick={() => setSource("amount")}
                >
                  مبلغ دلخواه
                </Button>
              </div>

              {source === "order" ? (
                orders.length === 0 ? (
                  <p className="text-body-sm text-ink-500">
                    هنوز سفارشی ثبت نکرده‌اید. از صفحه «خرید برق» یک سفارش ثبت کنید یا مبلغ دلخواه را وارد کنید.
                  </p>
                ) : (
                  <div className="flex flex-col gap-1.5">
                    <label className="text-body-sm font-medium text-ink-700">انتخاب سفارش</label>
                    <select
                      value={selectedOrderId}
                      onChange={(e) => setSelectedOrderId(e.target.value)}
                      className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
                    >
                      {orders.map((order) => (
                        <option key={order.id} value={order.id}>
                          سفارش {order.id.slice(0, 8)} — {formatToman(order.total_price)} (
                          {formatDate(order.created_at)})
                        </option>
                      ))}
                    </select>
                  </div>
                )
              ) : (
                <Input
                  label="مبلغ (تومان)"
                  type="number"
                  min={1}
                  step="1"
                  inputMode="decimal"
                  value={manualAmount}
                  onChange={(e) => setManualAmount(e.target.value)}
                />
              )}

              {formError && <p className="text-body-sm text-danger">{formError}</p>}

              <div className="flex items-center gap-2">
                <Button type="submit" disabled={submitting}>
                  {submitting ? "در حال ثبت..." : "ثبت درخواست"}
                </Button>
                <Button type="button" variant="ghost" onClick={() => setShowForm(false)}>
                  انصراف
                </Button>
              </div>
            </form>
          )}
        </Card>

        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <Tabs
              items={[
                { id: "open", label: `باز (${openInvoices.length})` },
                { id: "closed", label: `بسته/بایگانی (${closedInvoices.length})` },
              ]}
              value={activeTab}
              onChange={(id) => setActiveTab(id as "open" | "closed")}
              className="max-w-sm"
            />
          </div>
          {visibleInvoices.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">
              {activeTab === "open" ? "فاکتور بازی وجود ندارد." : "فاکتور بسته/بایگانی‌شده‌ای وجود ندارد."}
            </p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">شماره فاکتور</th>
                  <th className="px-6 py-3 font-medium">نوع</th>
                  <th className="px-6 py-3 font-medium">مبلغ</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                  <th className="px-6 py-3 font-medium">اعتبار تا</th>
                  <th className="px-6 py-3 font-medium">تاریخ صدور</th>
                  <th className="px-6 py-3 font-medium">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {visibleInvoices.map((invoice) => (
                  <tr key={invoice.id}>
                    <td className="px-6 py-4 text-body-sm font-medium text-ink-900">{invoice.number}</td>
                    <td className="px-6 py-4 text-body-sm text-ink-700">{TYPE_LABEL[invoice.type]}</td>
                    <td className="px-6 py-4 text-body-sm text-ink-700">{formatToman(invoice.amount)}</td>
                    <td className="px-6 py-4">
                      <Badge variant={STATUS_BADGE[invoice.status]}>{STATUS_LABEL[invoice.status]}</Badge>
                    </td>
                    <td className="px-6 py-4 text-body-sm text-ink-500">
                      {invoice.valid_until ? formatDate(invoice.valid_until) : "—"}
                    </td>
                    <td className="px-6 py-4 text-body-sm text-ink-500">{formatDateTime(invoice.created_at)}</td>
                    <td className="px-6 py-4">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={downloadingId === invoice.id}
                        onClick={() => handleDownload(invoice)}
                        className="gap-1.5"
                      >
                        <Download size={14} />
                        {downloadingId === invoice.id
  ? "در حال دانلود..."
  : invoice.type === "final"
    ? "دانلود فاکتور رسمی"
    : "دانلود PDF"}
                      </Button>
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