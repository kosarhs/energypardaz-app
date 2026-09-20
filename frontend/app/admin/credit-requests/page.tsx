"use client";

import { useEffect, useState } from "react";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/Badge";
import { Card, CardHeader } from "@/components/ui/Card";
import { ApiError, approveAdminCreditRequest, getAdminCreditRequests, rejectAdminCreditRequest, type CreditRequest } from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { formatDateTime, formatToman } from "@/lib/format";
import { useAdminGuard } from "@/lib/useAdminGuard";
import { AdminPermission } from "@/lib/roles";
import { toPersianMessage } from "@/lib/errors";

export default function AdminCreditRequestsPage() {
  const { me, loading: guardLoading, error: guardError } = useAdminGuard(AdminPermission.creditRequests);
  const [requests, setRequests] = useState<CreditRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!me) return;
    const token = getAccessToken();
    if (!token) return;

    getAdminCreditRequests(token)
      .then(setRequests)
      .catch((err) => {
        setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
      })
      .finally(() => setLoading(false));
  }, [me]);

  const refreshRequests = () => { const token=getAccessToken(); if(!token)return; getAdminCreditRequests(token).then(setRequests).catch((err)=>setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null))); };

  const handleApprove = async (requestId:string) => { const token=getAccessToken(); if(!token)return; const creditLimit=window.prompt('مبلغ سقف اعتبار را به تومان وارد کنید:'); if(!creditLimit)return; const repaymentDays=window.prompt('مهلت بازپرداخت را به روز وارد کنید:','30'); if(!repaymentDays)return; const days=Number(repaymentDays); if(!Number.isInteger(days)||days<=0){window.alert('تعداد روز بازپرداخت معتبر نیست.');return;} try { setError(null); await approveAdminCreditRequest(token,requestId,{credit_limit:creditLimit.trim(),repayment_days:days}); refreshRequests(); } catch(err) { setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null)); } };

  const handleReject = async (requestId:string) => { const token=getAccessToken(); if(!token)return; if(!window.confirm('آیا از رد این درخواست اعتبار مطمئن هستید؟'))return; const note=window.prompt('دلیل رد (اختیاری):'); try { setError(null); await rejectAdminCreditRequest(token,requestId,note?.trim()||null); refreshRequests(); } catch(err) { setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null)); } };

  if (guardLoading) {
    return <main className="flex min-h-screen items-center justify-center"><p>در حال بارگذاری...</p></main>;
  }

  if (guardError || !me) {
    return <main className="flex min-h-screen items-center justify-center"><p className="text-danger">{guardError ?? "خطای نامشخص."}</p></main>;
  }

  return (
    <AdminShell me={me} breadcrumb={<span>درخواستهای اعتباری</span>}>
      <Card>
        <CardHeader
          title="درخواستهای خرید اعتباری"
          description="درخواستهای ثبتشده توسط مشتریان برای بررسی و هماهنگی"
        />

        {error && <p className="px-6 pb-4 text-body-sm text-danger">{error}</p>}

        {loading ? (
          <p className="px-6 pb-6 text-body-sm text-ink-500">در حال بارگذاری...</p>
        ) : requests.length === 0 ? (
          <p className="px-6 pb-6 text-body-sm text-ink-500">درخواستی ثبت نشده است.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-4 py-3 font-medium">شرکت</th>
                  <th className="px-4 py-3 font-medium">تماس</th>
                  <th className="px-4 py-3 font-medium">مصرف</th>
                  <th className="px-4 py-3 font-medium">بازه</th>
                  <th className="px-4 py-3 font-medium">مبلغ</th>
                  <th className="px-4 py-3 font-medium">وضعیت</th>
                  <th className="px-4 py-3 font-medium">تاریخ ثبت</th><th className="px-4 py-3 font-medium">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {requests.map((request) => (
                  <tr key={request.id}>
                    <td className="px-4 py-4 text-body-sm font-medium text-ink-900">
                      {request.company_name || request.full_name || "—"}
                    </td>
                    <td className="px-4 py-4 text-body-sm text-ink-700">{request.phone_number}</td>
                    <td className="px-4 py-4 text-body-sm text-ink-700">
                      اوج: {request.peak_kwh} / میانباری: {request.mid_peak_kwh} / کمباری: {request.off_peak_kwh}
                    </td>
                    <td className="px-4 py-4 text-body-sm text-ink-700">
                      {request.period_start} تا {request.period_end}
                    </td>
                    <td className="px-4 py-4 text-body-sm text-ink-700">{formatToman(request.total_price)}</td>
                    <td className="px-4 py-4">
                      <Badge>{request.status === "pending_review" ? "در انتظار بررسی" : request.status}</Badge>
                    </td>
                    <td className="px-4 py-4 text-body-sm text-ink-700">{formatDateTime(request.created_at)}</td><td className="px-4 py-4">{request.status==="pending_review"?<div className="flex gap-2"><button type="button" onClick={()=>handleApprove(request.id)} className="rounded-lg bg-success px-3 py-2 text-body-sm font-medium text-white">تأیید</button><button type="button" onClick={()=>handleReject(request.id)} className="rounded-lg bg-danger px-3 py-2 text-body-sm font-medium text-white">رد</button></div>:<span className="text-body-sm text-ink-500">انجام شده</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </AdminShell>
  );
}
