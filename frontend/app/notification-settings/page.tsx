"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Bell, LogOut, ShieldCheck, Tag } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Switch } from "@/components/ui/Switch";
import { ApiError, getMe, logout as apiLogout, type Me, updateNotificationPreferences } from "@/lib/api";
import { clearTokens, getAccessToken, getRefreshToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { mainNavItems } from "@/lib/navigation";
import { redirectStaffAwayFromCustomerPage } from "@/lib/roles";

export default function NotificationSettingsPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    getMe(token)
      .then((meRes) => {
        if (cancelled) return;
        if (redirectStaffAwayFromCustomerPage(meRes.role, router)) return;
        setMe(meRes);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearTokens();
          router.replace("/login");
          return;
        }
        setError("در دریافت اطلاعات حساب کاربری خطایی رخ داد. لطفاً صفحه را دوباره بار کنید.");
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

  async function handleToggle(next: boolean) {
    const token = getAccessToken();
    if (!token || !me) return;
    setSaving(true);
    setSavedMessage(null);
    setError(null);
    // Optimistic update - it's just a preference toggle, and the request almost never fails.
    setMe({ ...me, marketing_opt_in: next });
    try {
      const updated = await updateNotificationPreferences(token, next);
      setMe(updated);
      setSavedMessage(next ? "دریافت اعلان‌های تشویقی فعال شد." : "دریافت اعلان‌های تشویقی غیرفعال شد.");
    } catch (err) {
      setMe({ ...me, marketing_opt_in: !next });
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  if (error && !me) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4">
        <p className="text-body text-danger">{error}</p>
        <Button variant="outline" onClick={() => window.location.reload()}>
          تلاش دوباره
        </Button>
      </main>
    );
  }

  if (!me) return null;

  return (
    <AppShell
      navItems={mainNavItems}
      breadcrumb={<span>تنظیمات اعلان‌ها</span>}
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
      <div className="flex max-w-2xl flex-col gap-6">
        {error && (
          <Card>
            <p className="text-body-sm text-danger">{error}</p>
          </Card>
        )}
        {savedMessage && (
          <div className="rounded-2xl bg-primary-light p-4 text-body-sm text-primary-dark">{savedMessage}</div>
        )}

        <Card>
          <CardHeader
            title="تنظیمات اعلان‌ها"
            description="مشخص کنید که چه نوع اعلان‌هایی از انرژی‌پرداز دریافت می‌کنید."
          />

          <div className="flex flex-col divide-y divide-border">
            <div className="flex items-center justify-between gap-4 py-4">
              <div className="flex items-start gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-warning/10 text-warning">
                  <Tag size={18} />
                </span>
                <div>
                  <p className="text-body-sm font-semibold text-ink-900">دریافت اعلان‌های تشویقی</p>
                  <p className="mt-1 text-caption text-ink-500">
                    شامل تخفیف‌ها، بسته‌های قیمتی جدید و پیشنهادهای ویژه. در هر زمان می‌توانید این گزینه را خاموش کنید.
                  </p>
                </div>
              </div>
              <Switch
                checked={me.marketing_opt_in}
                onChange={handleToggle}
                disabled={saving}
                label="دریافت اعلان‌های تشویقی"
              />
            </div>

            <div className="flex items-center justify-between gap-4 py-4 opacity-70">
              <div className="flex items-start gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary-light text-primary-dark">
                  <ShieldCheck size={18} />
                </span>
                <div>
                  <p className="text-body-sm font-semibold text-ink-900">اعلان‌های امنیتی و تراکنشی</p>
                  <p className="mt-1 text-caption text-ink-500">
                    مانند کد ورود، تایید پرداخت و تغییر وضعیت درخواست پشتیبانی. این اعلان‌ها برای امنیت حساب شما همیشه
                    فعال هستند و امکان غیرفعال کردن ندارند.
                  </p>
                </div>
              </div>
              <Switch checked disabled onChange={() => {}} label="اعلان‌های امنیتی و تراکنشی (همیشه فعال)" />
            </div>

            <div className="flex items-center justify-between gap-4 py-4 opacity-70">
              <div className="flex items-start gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
                  <Bell size={18} />
                </span>
                <div>
                  <p className="text-body-sm font-semibold text-ink-900">اطلاعیه‌های مهم</p>
                  <p className="mt-1 text-caption text-ink-500">
                    تغییرات مهم در سرویس یا سیاست‌های پلتفرم. این اعلان‌ها نیز همیشه برای همه کاربران ارسال می‌شوند.
                  </p>
                </div>
              </div>
              <Switch checked disabled onChange={() => {}} label="اطلاعیه‌های مهم (همیشه فعال)" />
            </div>
          </div>
        </Card>
      </div>
    </AppShell>
  );
}
