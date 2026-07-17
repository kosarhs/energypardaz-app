"use client";

import { useEffect, useState } from "react";
import { FileSpreadsheet, FileText, RotateCcw } from "lucide-react";

import { AdminShell } from "@/components/layout/AdminShell";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { KpiCard } from "@/components/ui/KpiCard";
import { Tabs } from "@/components/ui/Tabs";
import {
  ApiError,
  fetchReportExportBlob,
  getSalesReport,
  getSupportReport,
  type SalesReport,
  type SupportReport,
} from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDate, formatNumber, formatToman } from "@/lib/format";
import { AdminPermission } from "@/lib/roles";
import { useAdminGuard } from "@/lib/useAdminGuard";

type ReportTab = "sales" | "support";

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export default function AdminReportsPage() {
  const { me, loading: guardLoading, error: guardError } = useAdminGuard(AdminPermission.reports);

  // `dept_admin` never gets the sales report (§8/§10 - revenue is
  // finance-only) - default straight to the one tab they can actually
  // load, so they don't land on a tab that immediately 403s.
  const [tab, setTab] = useState<ReportTab>("sales");
  const canViewSales = me?.role === "super_admin";
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [salesReport, setSalesReport] = useState<SalesReport | null>(null);
  const [supportReport, setSupportReport] = useState<SupportReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  useEffect(() => {
    if (me && !canViewSales) setTab("support");
  }, [me, canViewSales]);

  useEffect(() => {
    if (!me) return;
    if (tab === "sales" && !canViewSales) return; // about to be switched to "support" by the effect above
    const token = getAccessToken();
    if (!token) return;

    let cancelled = false;
    setLoading(true);
    setError(null);
    const filters = { date_from: dateFrom || undefined, date_to: dateTo || undefined };

    const request = tab === "sales" ? getSalesReport(token, filters) : getSupportReport(token, filters);
    request
      .then((res) => {
        if (cancelled) return;
        if (tab === "sales") setSalesReport(res as SalesReport);
        else setSupportReport(res as SupportReport);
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
  }, [me, tab, dateFrom, dateTo, canViewSales]);

  function resetFilters() {
    setDateFrom("");
    setDateTo("");
  }

  async function handleExport(format: "xlsx" | "pdf") {
    const token = getAccessToken();
    if (!token) return;

    setExportError(null);
    setExporting(format);
    try {
      const blob = await fetchReportExportBlob(token, tab, format, {
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      });
      triggerDownload(blob, `${tab === "sales" ? "sales_report" : "support_report"}.${format}`);
    } catch (err) {
      setExportError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setExporting(null);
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

  const hasActiveFilters = !!dateFrom || !!dateTo;
  const period = tab === "sales" ? salesReport?.period : supportReport?.period;

  return (
    <AdminShell me={me} breadcrumb={<span>گزارش‌ها</span>}>
      <div className="flex flex-col gap-6">
        <Card className="flex flex-col gap-4">
          <Tabs
            items={[
              ...(canViewSales ? [{ id: "sales", label: "گزارش فروش" }] : []),
              { id: "support", label: "گزارش پشتیبانی" },
            ]}
            value={tab}
            onChange={(id) => setTab(id as ReportTab)}
            className="max-w-sm"
          />

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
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
            <div className="flex items-end gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={exporting !== null}
                onClick={() => handleExport("xlsx")}
                className="w-full gap-1.5"
              >
                <FileSpreadsheet size={16} />
                {exporting === "xlsx" ? "..." : "خروجی Excel"}
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={exporting !== null}
                onClick={() => handleExport("pdf")}
                className="w-full gap-1.5"
              >
                <FileText size={16} />
                {exporting === "pdf" ? "..." : "خروجی PDF"}
              </Button>
            </div>
          </div>
          {exportError && <p className="text-body-sm text-danger">{exportError}</p>}
          {period && (
            <p className="text-caption text-ink-500">
              بازه گزارش: {period.date_from ? formatDate(period.date_from) : "ابتدای داده‌ها"} تا{" "}
              {period.date_to ? formatDate(period.date_to) : "اکنون"}
            </p>
          )}
        </Card>

        {error && (
          <Card>
            <p className="text-body-sm text-danger">{error}</p>
          </Card>
        )}

        {loading ? (
          <Card>
            <p className="text-body-sm text-ink-500">در حال بارگذاری گزارش...</p>
          </Card>
        ) : tab === "sales" && salesReport ? (
          <SalesReportView report={salesReport} />
        ) : tab === "support" && supportReport ? (
          <SupportReportView report={supportReport} />
        ) : null}
      </div>
    </AdminShell>
  );
}

function SalesReportView({ report }: { report: SalesReport }) {
  return (
    <>
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard label="سفارش‌های پرداخت‌شده" value={formatNumber(report.paid_order_count)} />
        <KpiCard label="درآمد کل" value={formatToman(report.total_revenue)} />
        <KpiCard label="میانگین ارزش سفارش" value={formatToman(report.average_order_value)} />
        <KpiCard label="مصرف کل" value={`${formatNumber(report.consumption.total_kwh)} kWh`} />
      </div>

      <Card className="overflow-hidden p-0">
        <div className="p-6 pb-4">
          <CardHeader title="تفکیک مصرف بر اساس بازه زمانی" className="mb-0" />
        </div>
        <table className="w-full text-right">
          <thead className="border-b border-border bg-background">
            <tr className="text-caption text-ink-500">
              <th className="px-6 py-3 font-medium">بازه مصرف</th>
              <th className="px-6 py-3 font-medium">مقدار (kWh)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            <tr>
              <td className="px-6 py-4 text-body-sm font-medium text-ink-900">کم‌مصرف (Off-Peak)</td>
              <td className="px-6 py-4 text-body-sm text-ink-700">{formatNumber(report.consumption.off_peak_kwh)}</td>
            </tr>
            <tr>
              <td className="px-6 py-4 text-body-sm font-medium text-ink-900">میان‌مصرف (Mid-Peak)</td>
              <td className="px-6 py-4 text-body-sm text-ink-700">{formatNumber(report.consumption.mid_peak_kwh)}</td>
            </tr>
            <tr>
              <td className="px-6 py-4 text-body-sm font-medium text-ink-900">پرمصرف (Peak)</td>
              <td className="px-6 py-4 text-body-sm text-ink-700">{formatNumber(report.consumption.peak_kwh)}</td>
            </tr>
          </tbody>
        </table>
      </Card>
    </>
  );
}

function SupportReportView({ report }: { report: SupportReport }) {
  return (
    <>
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-5">
        <KpiCard label="کل درخواست‌ها" value={formatNumber(report.total_tickets)} />
        <KpiCard label="باز" value={formatNumber(report.open_tickets)} />
        <KpiCard label="بسته‌شده" value={formatNumber(report.closed_tickets)} />
        <KpiCard label="دارای تاخیر (SLA)" value={formatNumber(report.overdue_tickets)} />
        <KpiCard
          label="میانگین زمان پاسخ‌گویی"
          value={report.average_resolution_hours !== null ? `${formatNumber(Math.round(report.average_resolution_hours))} ساعت` : "—"}
        />
      </div>

      <Card className="overflow-hidden p-0">
        <div className="p-6 pb-4">
          <CardHeader title="تفکیک درخواست‌ها بر اساس بخش" className="mb-0" />
        </div>
        {report.by_department.length === 0 ? (
          <p className="px-6 pb-6 text-body-sm text-ink-500">داده‌ای برای این بازه یافت نشد.</p>
        ) : (
          <table className="w-full text-right">
            <thead className="border-b border-border bg-background">
              <tr className="text-caption text-ink-500">
                <th className="px-6 py-3 font-medium">بخش</th>
                <th className="px-6 py-3 font-medium">تعداد درخواست</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {report.by_department.map((row) => (
                <tr key={row.department_id ?? "none"}>
                  <td className="px-6 py-4 text-body-sm font-medium text-ink-900">{row.department_name}</td>
                  <td className="px-6 py-4 text-body-sm text-ink-700">{formatNumber(row.ticket_count)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </>
  );
}
