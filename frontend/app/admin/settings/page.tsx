"use client";

import { useEffect, useState } from "react";

import { AdminShell } from "@/components/layout/AdminShell";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { ApiError, getSystemSettings, type SystemSettings } from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { AdminPermission } from "@/lib/roles";
import { useAdminGuard } from "@/lib/useAdminGuard";

const MODE_LABEL: Record<string, string> = {
  config_driven: "مبتنی بر پیکربندی (pricing_config)",
  mock: "شبیه‌سازی‌شده (Mock)",
};

function SettingRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between border-b border-border py-3 last:border-b-0">
      <span className="text-body-sm text-ink-500">{label}</span>
      <span className="text-body-sm font-semibold text-ink-900">{value}</span>
    </div>
  );
}

export default function AdminSettingsPage() {
  const { me, loading: guardLoading, error: guardError } = useAdminGuard(AdminPermission.settings);

  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!me) return;
    const token = getAccessToken();
    if (!token) return;

    let cancelled = false;
    getSystemSettings(token)
      .then((res) => {
        if (cancelled) return;
        setSettings(res);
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
  }, [me]);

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

  return (
    <AdminShell me={me} breadcrumb={<span>تنظیمات سیستم</span>}>
      <div className="flex flex-col gap-6">
        {error && (
          <Card>
            <p className="text-body-sm text-danger">{error}</p>
          </Card>
        )}

        {loading || !settings ? (
          <Card>
            <p className="text-body-sm text-ink-500">در حال بارگذاری تنظیمات...</p>
          </Card>
        ) : (
          <>
            <Card>
              <CardHeader
                title="پیکربندی فعلی سیستم"
                description="این مقادیر از متغیرهای محیطی سرور خوانده می‌شوند و صرفاً نمایشی هستند - برای تغییر آن‌ها نیاز به بازپیکربندی سرور است."
              />
              <div className="flex flex-col">
                <SettingRow label="نام پلتفرم" value={settings.app_name} />
                <SettingRow label="محیط اجرا" value={settings.environment} />
                <SettingRow label="درگاه پرداخت فعال" value={settings.payment_gateway} />
                <SettingRow label="سامانه ارسال پیامک فعال" value={settings.sms_provider} />
                <SettingRow label="مدت اعتبار پیش‌فاکتور" value={`${settings.proforma_validity_days} روز`} />
              </div>
            </Card>

            <Card>
              <CardHeader
                title="حالت موتورهای محاسباتی"
                description="نحوه عملکرد موتور قیمت‌گذاری، استخراج قبض و بهینه‌ساز مصرف."
              />
              <div className="flex flex-col">
                <SettingRow
                  label="موتور قیمت‌گذاری"
                  value={MODE_LABEL[settings.price_engine_mode] ?? settings.price_engine_mode}
                />
                <SettingRow
                  label="استخراج اطلاعات قبض"
                  value={MODE_LABEL[settings.bill_extraction_mode] ?? settings.bill_extraction_mode}
                />
                <SettingRow
                  label="بهینه‌ساز مصرف"
                  value={MODE_LABEL[settings.optimizer_mode] ?? settings.optimizer_mode}
                />
              </div>
            </Card>

            <Card>
              <p className="text-body-sm text-ink-500">
                برای تغییر نرخ‌های مصرف برق (کم‌مصرف/میان‌مصرف/پرمصرف) به بخش{" "}
                <a href="/admin/pricing" className="font-semibold text-primary hover:text-primary-dark">
                  قیمت‌گذاری
                </a>{" "}
                مراجعه کنید.
              </p>
            </Card>
          </>
        )}
      </div>
    </AdminShell>
  );
}
