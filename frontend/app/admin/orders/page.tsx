"use client";

import { useEffect, useState } from "react";
import { ShoppingCart } from "lucide-react";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/Badge";
import { Card, CardHeader } from "@/components/ui/Card";
import { getAdminOrders, AdminOrder } from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { formatDateTime, formatToman } from "@/lib/format";
import { useAdminGuard } from "@/lib/useAdminGuard";
import { toPersianMessage } from "@/lib/errors";

export default function AdminOrdersPage() {
const { me, loading: guardLoading, error: guardError } = useAdminGuard(
  (role) => role === "super_admin"
);
  const [orders, setOrders] = useState<AdminOrder[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {

    const load = async () => {
      try {
        setLoading(true);
        setError(null);

        const token = getAccessToken();
        if (!token) throw new Error("نشست کاربر پیدا نشد.");

        const data = await getAdminOrders(token);
        setOrders(data);
      } catch (err) {
        setError(toPersianMessage(err instanceof Error ? err.message : null));
      } finally {
        setLoading(false);
      }
    };

    load();
  }, []);

if (guardLoading || !me) return null;
  return (
    
<AdminShell
  me={me!}
  breadcrumb={<span>خریدهای کاربران</span>}
>
  <div className="space-y-6" dir="rtl">
    <div>
      <div className="flex items-center gap-3">
        <ShoppingCart size={24} />
        <h1 className="text-2xl font-bold">خریدهای کاربران</h1>
      </div>
      <p className="mt-2 text-sm text-muted-foreground">
        مشاهده خریدهای نقدی و اعتباری کاربران
      </p>
    </div>
```


        <Card>
          <CardHeader
  title={`لیست خریدها (${orders.length})`}
/>

          
            {loading && (
              <div className="py-10 text-center text-muted-foreground">
                در حال دریافت اطلاعات...
              </div>
            )}

            {!loading && error && (
              <div className="py-10 text-center text-red-600">
                {error}
              </div>
            )}

            {!loading && !error && orders.length === 0 && (
              <div className="py-10 text-center text-muted-foreground">
                هنوز خریدی ثبت نشده است.
              </div>
            )}

            {!loading && !error && orders.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-right">
                      <th className="p-3">مشتری</th>
                      <th className="p-3">نوع خرید</th>
                      <th className="p-3">قبض</th>
                      <th className="p-3">مصرف</th>
                      <th className="p-3">مبلغ</th>
                      <th className="p-3">وضعیت</th>
                      <th className="p-3">تاریخ</th>
                    </tr>
                  </thead>

                  <tbody>
                    {orders.map((order) => (
                      <tr key={order.id} className="border-b">
                        <td className="p-3">
                          <div className="font-medium">
                            {order.company_name ||
                              order.full_name ||
                              "بدون نام"}
                          </div>
                          <div className="text-xs text-muted-foreground">
                            {order.phone_number}
                          </div>
                        </td>

                        <td className="p-3">
                          <Badge>
                            {order.purchase_type === "credit"
                              ? "اعتباری"
                              : "نقدی"}
                          </Badge>
                        </td>

                        <td className="p-3">
                          <div>{order.bill_label || "—"}</div>
                          <div className="text-xs text-muted-foreground">
                            {order.subscription_id || "—"}
                          </div>
                        </td>

                        <td className="p-3">
                          <div>کم‌باری: {order.off_peak_kwh}</div>
                          <div>میان‌باری: {order.mid_peak_kwh}</div>
                          <div>اوج‌بار: {order.peak_kwh}</div>
                          <div>سبز: {order.green_kwh}</div>
                          <div>پیوسته: {order.uninterruptible_kwh}</div>
                        </td>

                        <td className="p-3 whitespace-nowrap">
                          {formatToman(order.total_price)}
                        </td>

                        <td className="p-3">
                          <Badge>{order.status}</Badge>
                        </td>

                        <td className="p-3 whitespace-nowrap">
                          {formatDateTime(order.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          
        </Card>
      </div>
    </AdminShell>
  );
}