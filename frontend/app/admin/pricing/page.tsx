"use client";

import { useEffect, useState } from "react";
import { Check, Pencil, X } from "lucide-react";

import { AdminShell } from "@/components/layout/AdminShell";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { ApiError, getPricingConfig, type PricingConfigItem, updatePricingConfig } from "@/lib/api";
import { PRICING_KEY_LABEL } from "@/lib/adminLabels";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDateTime, formatToman } from "@/lib/format";
import { AdminPermission } from "@/lib/roles";
import { useAdminGuard } from "@/lib/useAdminGuard";

function rateOf(value: Record<string, unknown>): number | null {
  const rate = value.rate;
  return typeof rate === "number" ? rate : typeof rate === "string" && rate.trim() ? Number(rate) : null;
}

export default function AdminPricingPage() {
  const { me, loading: guardLoading, error: guardError } = useAdminGuard(AdminPermission.pricing);

  const [items, setItems] = useState<PricingConfigItem[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [editRate, setEditRate] = useState("");
  const [editError, setEditError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!me) return;
    const token = getAccessToken();
    if (!token) return;

    getPricingConfig(token)
      .then(setItems)
      .catch((err) => {
        setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
      })
      .finally(() => setLoading(false));
  }, [me]);

  function startEdit(item: PricingConfigItem) {
    setEditingKey(item.key);
    setEditError(null);
    const rate = rateOf(item.value);
    setEditRate(rate !== null ? String(rate) : "");
  }

  function cancelEdit() {
    setEditingKey(null);
    setEditRate("");
    setEditError(null);
  }

  async function saveEdit(item: PricingConfigItem) {
    setEditError(null);

    const rate = Number(editRate);
    if (!editRate.trim() || Number.isNaN(rate) || rate <= 0) {
      setEditError("مقدار نرخ باید عددی بزرگ‌تر از صفر باشد.");
      return;
    }

    const token = getAccessToken();
    if (!token) return;

    setSaving(true);
    try {
      const updated = await updatePricingConfig(token, { [item.key]: { ...item.value, rate } });
      setItems((prev) => (prev ?? []).map((i) => updated.find((u) => u.key === i.key) ?? i));
      cancelEdit();
    } catch (err) {
      setEditError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setSaving(false);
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

  return (
    <AdminShell me={me} breadcrumb={<span>قیمت‌گذاری</span>}>
      <div className="flex flex-col gap-6">
        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <CardHeader
              title="نرخ‌های زمان‌بندی مصرف (تومان بر کیلووات‌ساعت)"
              description="این نرخ‌ها مستقیماً در محاسبه قیمت خرید برق استفاده می‌شوند - تغییر آن‌ها بدون نیاز به تغییر کد اعمال می‌شود."
              className="mb-0"
            />
          </div>
          {error && <p className="px-6 pb-4 text-body-sm text-danger">{error}</p>}
          {loading ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">در حال بارگذاری...</p>
          ) : !items || items.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">هیچ پیکربندی قیمتی یافت نشد.</p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">عنوان</th>
                  <th className="px-6 py-3 font-medium">مقدار فعلی</th>
                  <th className="px-6 py-3 font-medium">آخرین بروزرسانی</th>
                  <th className="px-6 py-3 font-medium">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {items.map((item) => {
                  const isEditing = editingKey === item.key;
                  const rate = rateOf(item.value);
                  return (
                    <tr key={item.key}>
                      <td className="px-6 py-4 text-body-sm font-medium text-ink-900">
                        {PRICING_KEY_LABEL[item.key] ?? item.key}
                        <p className="text-caption font-normal text-ink-500">{item.key}</p>
                      </td>
                      <td className="px-6 py-4">
                        {isEditing ? (
                          <div className="flex flex-col gap-1">
                            <Input
                              type="number"
                              min={1}
                              step="1"
                              inputMode="decimal"
                              autoFocus
                              value={editRate}
                              onChange={(e) => setEditRate(e.target.value)}
                              className="w-40"
                            />
                            {editError && <p className="text-caption text-danger">{editError}</p>}
                          </div>
                        ) : (
                          <span className="text-body-sm text-ink-700">
                            {rate !== null ? formatToman(rate) : "—"}
                          </span>
                        )}
                      </td>
                      <td className="px-6 py-4 text-body-sm text-ink-500">{formatDateTime(item.updated_at)}</td>
                      <td className="px-6 py-4">
                        {isEditing ? (
                          <div className="flex items-center gap-2">
                            <Button type="button" size="sm" disabled={saving} onClick={() => saveEdit(item)} className="gap-1">
                              <Check size={14} />
                              ذخیره
                            </Button>
                            <Button type="button" variant="ghost" size="sm" onClick={cancelEdit} className="gap-1">
                              <X size={14} />
                              انصراف
                            </Button>
                          </div>
                        ) : (
                          <Button type="button" variant="outline" size="sm" onClick={() => startEdit(item)} className="gap-1">
                            <Pencil size={14} />
                            ویرایش
                          </Button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </AdminShell>
  );
}
