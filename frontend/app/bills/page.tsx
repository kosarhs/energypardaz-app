"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Check, LogOut, Pencil, Plus, Trash2, X } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import {
  ApiError,
  type Bill,
  createBill,
  deleteBill,
  getBills,
  getMe,
  logout as apiLogout,
  type Me,
  updateBill,
} from "@/lib/api";
import { clearTokens, getAccessToken, getRefreshToken } from "@/lib/auth-storage";
import { formatDate } from "@/lib/format";
import { mainNavItems } from "@/lib/navigation";
import { redirectStaffAwayFromCustomerPage } from "@/lib/roles";
import { toPersianMessage } from "@/lib/errors";

interface EditState {
  label: string;
  subscription_id: string;
  meter_number: string;
  is_active: boolean;
}

export default function BillsPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [bills, setBills] = useState<Bill[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [label, setLabel] = useState("");
  const [subscriptionId, setSubscriptionId] = useState("");
  const [meterNumber, setMeterNumber] = useState("");
  const [addError, setAddError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editState, setEditState] = useState<EditState | null>(null);
  const [editError, setEditError] = useState<string | null>(null);
  const [savingEdit, setSavingEdit] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    Promise.all([getMe(token), getBills(token)])
      .then(([meRes, billsRes]) => {
        if (cancelled) return;
        if (redirectStaffAwayFromCustomerPage(meRes.role, router)) return;
        setMe(meRes);
        setBills(billsRes);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearTokens();
          router.replace("/login");
          return;
        }
        setError("در دریافت لیست قبض‌ها خطایی رخ داد. لطفاً صفحه را دوباره بار کنید.");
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

  async function handleAddBill(e: FormEvent) {
    e.preventDefault();
    setAddError(null);

    if (!label.trim() || !subscriptionId.trim()) {
      setAddError("عنوان و شناسه اشتراک را وارد کنید.");
      return;
    }

    const token = getAccessToken();
    if (!token) return;

    setAdding(true);
    try {
      const bill = await createBill(token, {
label: label.trim(),
        subscription_id: subscriptionId.trim(),
      });
      setBills((prev) => [bill, ...(prev ?? [])]);
      setLabel("");
      setSubscriptionId("");
      setMeterNumber("");
    } catch (err) {
      setAddError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setAdding(false);
    }
  }

  function startEdit(bill: Bill) {
    setEditingId(bill.id);
    setEditError(null);
    setEditState({
      label: bill.label,
      subscription_id: bill.subscription_id,
      meter_number: bill.meter_number ?? "",
      is_active: bill.is_active,
    });
  }

  function cancelEdit() {
    setEditingId(null);
    setEditState(null);
    setEditError(null);
  }

  async function saveEdit(billId: string) {
    if (!editState) return;
    setEditError(null);

    if (!editState.label.trim() || !editState.subscription_id.trim()) {
      setEditError("عنوان و شناسه اشتراک را وارد کنید.");
      return;
    }

    const token = getAccessToken();
    if (!token) return;

    setSavingEdit(true);
    try {
      const updated = await updateBill(token, billId, {
        label: editState.label.trim(),
        subscription_id: editState.subscription_id.trim(),
        meter_number: editState.meter_number.trim() || null,
        is_active: editState.is_active,
      });
      setBills((prev) => (prev ?? []).map((b) => (b.id === billId ? updated : b)));
      cancelEdit();
    } catch (err) {
      setEditError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleDelete(bill: Bill) {
    if (!window.confirm(`آیا از حذف قبض «${bill.label}» مطمئن هستید؟`)) return;

    const token = getAccessToken();
    if (!token) return;

    setDeletingId(bill.id);
    try {
      await deleteBill(token, bill.id);
      setBills((prev) => (prev ?? []).filter((b) => b.id !== bill.id));
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setDeletingId(null);
    }
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  if (error || !me || !bills) {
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
      breadcrumb={<span>قبض‌های من</span>}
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
        <Card>
          <CardHeader title="افزودن قبض جدید" description="هر اشتراک/کنتور برق را با یک نام دلخواه ذخیره کنید." />
          <form onSubmit={handleAddBill} className="flex flex-col gap-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Input
  label="عنوان قبض"
  placeholder="مثلاً کارخانه اصفهان"
  value={label}
  onChange={(e) => setLabel(e.target.value)}
/>
  <Input
    label="شناسه قبض"
    placeholder="شناسه قبض ۱۳ رقمی"
    value={subscriptionId}
    onChange={(e) => setSubscriptionId(e.target.value)}
  />
</div>
            {addError && <p className="text-body-sm text-danger">{addError}</p>}
            <div>
              <Button type="submit" disabled={adding} className="gap-2">
                <Plus size={16} />
                {adding ? "در حال افزودن..." : "افزودن قبض"}
              </Button>
            </div>
          </form>
        </Card>

        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <CardHeader title="لیست قبض‌ها" className="mb-0" />
          </div>
          {bills.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">هنوز قبضی ثبت نکرده‌اید. از فرم بالا شروع کنید.</p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">عنوان</th>
                  <th className="px-6 py-3 font-medium">شناسه اشتراک</th>
                  <th className="px-6 py-3 font-medium">نام مشترک</th>
                  <th className="px-6 py-3 font-medium">قدرت قراردادی</th>
                  <th className="px-6 py-3 font-medium">تعرفه</th>
                  <th className="px-6 py-3 font-medium">مالک شبکه</th>
                  <th className="px-6 py-3 font-medium">شماره کنتور</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                  <th className="px-6 py-3 font-medium">تاریخ ثبت</th>
                  <th className="px-6 py-3 font-medium">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {bills.map((bill) => {
                  const isEditing = editingId === bill.id;
                  return (
                    <tr key={bill.id}>
                      {isEditing && editState ? (
                        <>
                          <td className="px-6 py-3">
                            <Input
                              value={editState.label}
                              onChange={(e) => setEditState({ ...editState, label: e.target.value })}
                            />
                          </td>
                          <td className="px-6 py-3">
                            <Input
                              value={editState.subscription_id}
                              onChange={(e) => setEditState({ ...editState, subscription_id: e.target.value })}
                            />
                          </td>
                          <td className="px-6 py-3">
                            <Input
                              value={editState.meter_number}
                              onChange={(e) => setEditState({ ...editState, meter_number: e.target.value })}
                            />
                          </td>
                          <td className="px-6 py-3">
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              onClick={() => setEditState({ ...editState, is_active: !editState.is_active })}
                            >
                              {editState.is_active ? "فعال" : "غیرفعال"}
                            </Button>
                          </td>
                          <td className="px-6 py-3 text-body-sm text-ink-500">{formatDate(bill.created_at)}</td>
                          <td className="px-6 py-3">
                            <div className="flex items-center gap-2">
                              <Button
                                type="button"
                                size="sm"
                                disabled={savingEdit}
                                onClick={() => saveEdit(bill.id)}
                                className="gap-1"
                              >
                                <Check size={14} />
                                ذخیره
                              </Button>
                              <Button type="button" variant="ghost" size="sm" onClick={cancelEdit} className="gap-1">
                                <X size={14} />
                                انصراف
                              </Button>
                            </div>
                            {editError && <p className="mt-1 text-caption text-danger">{editError}</p>}
                          </td>
                        </>
                      ) : (
                        <>
                          <td className="px-6 py-4 text-body-sm font-medium text-ink-900">{bill.label}</td>
                          <td className="px-6 py-4 text-body-sm text-ink-700">{bill.subscription_id}</td>
                          <td className="px-6 py-4 text-body-sm text-ink-700">{bill.reference?.customer_name ?? "—"}</td>
                          <td className="px-6 py-4 text-body-sm text-ink-700">{bill.reference?.contractual_power ?? "—"}</td>
                          <td className="px-6 py-4 text-body-sm text-ink-700">{bill.reference?.tariff ?? "—"}</td>
                          <td className="px-6 py-4 text-body-sm text-ink-700">{bill.reference?.grid_owner ?? "—"}</td>
                          <td className="px-6 py-4 text-body-sm text-ink-700">{bill.meter_number ?? "—"}</td>
                          <td className="px-6 py-4">
                            <Badge variant={bill.is_active ? "success" : "neutral"}>
                              {bill.is_active ? "فعال" : "غیرفعال"}
                            </Badge>
                          </td>
                          <td className="px-6 py-4 text-body-sm text-ink-500">{formatDate(bill.created_at)}</td>
                          <td className="px-6 py-4">
                            <div className="flex items-center gap-2">
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                onClick={() => startEdit(bill)}
                                aria-label="ویرایش"
                              >
                                <Pencil size={14} />
                              </Button>
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                disabled={deletingId === bill.id}
                                onClick={() => handleDelete(bill)}
                                aria-label="حذف"
                                className="text-danger hover:border-danger hover:bg-danger/10"
                              >
                                <Trash2 size={14} />
                              </Button>
                            </div>
                          </td>
                        </>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </AppShell>
  );
}
