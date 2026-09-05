"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Search, UserCircle } from "lucide-react";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge, type BadgeVariant } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import {
  type AdminCustomerSummary,
  ApiError,
  getAdminCustomers,
} from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { AdminPermission } from "@/lib/roles";
import { useAdminGuard } from "@/lib/useAdminGuard";

export default function AdminCustomersPage() {
  const { me, loading: guardLoading, error: guardError } = useAdminGuard(AdminPermission.customers);

  const [customers, setCustomers] = useState<AdminCustomerSummary[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  useEffect(() => {
    if (!me) return;
    const token = getAccessToken();
    if (!token) return;

    let cancelled = false;
    setLoading(true);

    getAdminCustomers(token, { search: search || undefined })
      .then((res) => {
        if (cancelled) return;
        setCustomers(res);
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
  }, [me, search]);

  if (guardLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  if (guardError || !me) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-danger">{guardError ?? "خطای نامشخص."}</p>
      </main>
    );
  }

  return (
    <AdminShell me={me} breadcrumb={<span>پرونده مشتریان</span>}>
      <div className="flex flex-col gap-6">
        <div className="flex flex-col gap-2">
          <h1 className="text-heading-2 text-ink-900">پرونده مشتریان</h1>
          <p className="text-body-sm text-ink-500">
            {me.role === "dept_admin"
              ? "مشتریان اختصاص‌داده‌شده به دپارتمان شما"
              : "تمام مشتریان سامانه"}
          </p>
        </div>

        {/* Search */}
        <div className="relative max-w-sm">
          <Search className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-ink-300" size={16} />
          <input
            type="search"
            placeholder="جست‌وجو در نام، شماره، شرکت..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="h-11 w-full rounded-xl border border-border bg-surface px-4 pr-10 text-body-sm text-ink-900 outline-none placeholder:text-ink-300 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
          />
        </div>

        <Card className="overflow-hidden p-0">
          {loading ? (
            <div className="flex items-center justify-center p-10">
              <p className="text-body-sm text-ink-500">در حال بارگذاری...</p>
            </div>
          ) : error ? (
            <div className="p-6">
              <p className="text-body-sm text-danger">{error}</p>
            </div>
          ) : !customers || customers.length === 0 ? (
            <div className="flex flex-col items-center gap-3 p-10 text-center">
              <UserCircle size={40} className="text-ink-300" />
              <p className="text-body text-ink-500">
                {search ? "مشتری‌ای با این مشخصات یافت نشد." : "هنوز مشتری‌ای به این دپارتمان اختصاص داده نشده است."}
              </p>
            </div>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">مشتری</th>
                  <th className="px-6 py-3 font-medium">شماره تماس</th>
                  <th className="px-6 py-3 font-medium hidden md:table-cell">شرکت</th>
                  <th className="px-6 py-3 font-medium hidden lg:table-cell">تاریخ عضویت</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                  <th className="px-6 py-3 font-medium">مشاهده</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {customers.map((c) => (
                  <tr key={c.id} className="hover:bg-background/50 transition-colors">
                    <td className="px-6 py-4">
                      <p className="text-body-sm font-medium text-ink-900">
                        {c.full_name || c.username || c.phone_number}
                      </p>
                      {c.full_name && c.username && (
                        <p className="text-caption text-ink-500">@{c.username}</p>
                      )}
                    </td>
                    <td className="px-6 py-4 text-body-sm text-ink-700" dir="ltr">
                      {c.phone_number}
                    </td>
                    <td className="px-6 py-4 text-body-sm text-ink-500 hidden md:table-cell">
                      {c.company_name ?? "—"}
                    </td>
                    <td className="px-6 py-4 text-body-sm text-ink-500 hidden lg:table-cell">
                      {formatDate(c.created_at)}
                    </td>
                    <td className="px-6 py-4">
                      <Badge variant={c.is_active ? "success" : "danger"}>
                        {c.is_active ? "فعال" : "غیرفعال"}
                      </Badge>
                    </td>
                    <td className="px-6 py-4">
                      <Link href={`/admin/customers/${c.id}`}>
                        <Button type="button" variant="outline" size="sm">
                          پرونده
                        </Button>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </AdminShell>
  );
}
