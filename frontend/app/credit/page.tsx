"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Wallet, ArrowRight } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { ApiError, createCreditRequest, type CreditAccount, getCreditAccount, getMe } from "@/lib/api";
import { clearTokens, getAccessToken } from "@/lib/auth-storage";
import { formatDate, formatToman } from "@/lib/format";
import { mainNavItems } from "@/lib/navigation";
import { redirectStaffAwayFromCustomerPage } from "@/lib/roles";

export default function CreditPage() {
  const router = useRouter();
  const [credit, setCredit] = useState<CreditAccount | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);  const [requestOpen, setRequestOpen] = useState(false);
  const [requesting, setRequesting] = useState(false);
  const [requestError, setRequestError] = useState<string | null>(null);
  const [requestSuccess, setRequestSuccess] = useState<string | null>(null);
  async function handleCreditRequest() {
    const token = getAccessToken();
    if (!token) return;
    setRequestError(null);
    setRequestSuccess(null);
    if (credit?.latest_request_status === "pending_review") {
      setRequestError("یک درخواست اعتبار در حال بررسی دارید.");
      return;
    }
    setRequesting(true);
    try {
      await createCreditRequest(token, { off_peak_kwh: "0", mid_peak_kwh: "0", peak_kwh: "0", green_kwh: "0", uninterruptible_kwh: "0", period_start: new Date().toISOString().slice(0, 10), period_end: new Date().toISOString().slice(0, 10) });
      setRequestSuccess("درخواست اعتبار با موفقیت ثبت شد.");
      const account = await getCreditAccount(token);
      setCredit(account);
    } catch (err) {
      setRequestError(err instanceof ApiError ? err.message : "ثبت درخواست اعتبار ناموفق بود.");
    } finally {
      setRequesting(false);
    }
  }

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let cancelled = false;

    async function load() {
      try {
        const [me, account] = await Promise.all([
          getMe(token as string),
          getCreditAccount(token as string),
        ]);

        if (cancelled) return;
        if (redirectStaffAwayFromCustomerPage(me.role, router)) return;
        setCredit(account);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearTokens();
          router.replace("/login");
          return;
        }
        setError("در دریافت اطلاعات اعتبار خطایی رخ داد. لطفاً صفحه را دوباره بار کنید.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [router]);

  return (
    <AppShell navItems={mainNavItems}>
      <div className="flex flex-col gap-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-heading-lg font-bold text-ink-900">اعتبار من</h1>
            <p className="mt-1 text-body-sm text-ink-500">وضعیت اعتبار، بدهی و درخواست اعتباری شما</p>
          </div>
          <Button variant="secondary" onClick={() => router.push("/dashboard")}>
            <ArrowRight size={18} />
            بازگشت به داشبورد
          </Button>
        </div>

        {loading && (
          <Card>
            <p className="text-body-sm text-ink-500">در حال دریافت اطلاعات اعتبار...</p>
          </Card>
        )}

        {error && !loading && (
          <Card>
            <p className="text-body-sm text-red-600">{error}</p>
          </Card>
        )}

        {credit && !loading && (
          <>
            <Card>
              <CardHeader title="درخواست اعتبار" description="برای درخواست اعتبار جدید، میزان مصرف و بازه موردنظر را وارد کنید." />
              <div className="flex flex-col gap-4">
                {credit?.latest_request_status === "pending_review" && (
                  <p className="text-body-sm text-amber-700">درخواست اعتبار قبلی شما در حال بررسی است.</p>
                )}
                {requestSuccess && <p className="text-body-sm text-green-600">{requestSuccess}</p>}
                {requestError && <p className="text-body-sm text-red-600">{requestError}</p>}                  <Button
                    variant="primary"
                    onClick={handleCreditRequest}
                    disabled={requesting || credit?.latest_request_status === "pending_review"}
                  >
                    {requesting ? "در حال ثبت..." : "درخواست اعتبار"}
                  </Button>
              </div>
            </Card>
            <Card>
              <CardHeader title="خلاصه اعتبار" description="وضعیت فعلی اعتبار حساب شما" />
              <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
                <div>
                  <p className="text-body-sm text-ink-500">سقف اعتبار</p>
                  <p className="mt-1 text-heading-md font-bold text-ink-900">{formatToman(credit.credit_limit)}</p>
                </div>
                <div>
                  <p className="text-body-sm text-ink-500">اعتبار باقی‌مانده</p>
                  <p className="mt-1 text-heading-md font-bold text-primary-dark">{formatToman(credit.credit_remaining)}</p>
                </div>
                <div>
                  <p className="text-body-sm text-ink-500">اعتبار مصرف‌شده</p>
                  <p className="mt-1 text-heading-md font-bold text-ink-900">{formatToman(credit.credit_used)}</p>
                </div>
              </div>
            </Card>

            <Card>
              <CardHeader title="وضعیت بدهی" description="وضعیت بدهی‌های جاری و معوق حساب" />
              <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
                <div>
                  <p className="text-body-sm text-ink-500">بدهی جاری</p>
                  <p className="mt-1 text-heading-md font-bold text-ink-900">{formatToman(credit.current_debt)}</p>
                </div>
                <div>
                  <p className="text-body-sm text-ink-500">بدهی معوق</p>
                  <p className="mt-1 text-heading-md font-bold text-red-600">{formatToman(credit.overdue_debt)}</p>
                </div>
                <div>
                  <p className="text-body-sm text-ink-500">سررسید بعدی</p>
                  <p className="mt-1 text-heading-md font-bold text-ink-900">
                    {credit.next_due_date ? formatDate(credit.next_due_date) : "ثبت نشده"}
                  </p>
                </div>
              </div>
            </Card>

            <Card>
              <CardHeader title="درخواست اعتباری" description="آخرین وضعیت درخواست اعتبار شما" />
              <div className="flex items-center gap-3">
                <Wallet size={20} className="text-primary" />
                <p className="font-semibold text-ink-900">
                  {credit.latest_request_status === "pending_review"
                    ? "در حال بررسی"
                    : credit.latest_request_status || "درخواستی ثبت نشده"}
                </p>
              </div>
            </Card>
          </>
        )}
      </div>
    </AppShell>
  );
}