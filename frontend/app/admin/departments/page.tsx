"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Check, Pencil, Plus, X } from "lucide-react";

import { AdminShell } from "@/components/layout/AdminShell";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { ApiError, createDepartment, type Department, getDepartments, updateDepartment } from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDate } from "@/lib/format";
import { AdminPermission } from "@/lib/roles";
import { useAdminGuard } from "@/lib/useAdminGuard";

export default function AdminDepartmentsPage() {
  const { me, loading: guardLoading, error: guardError } = useAdminGuard(AdminPermission.departments);

  const [departments, setDepartments] = useState<Department[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [newName, setNewName] = useState("");
  const [addError, setAddError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [editError, setEditError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!me) return;
    const token = getAccessToken();
    if (!token) return;

    getDepartments(token)
      .then(setDepartments)
      .catch((err) => {
        setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
      })
      .finally(() => setLoading(false));
  }, [me]);

  async function handleAdd(e: FormEvent) {
    e.preventDefault();
    setAddError(null);

    if (!newName.trim()) {
      setAddError("نام بخش را وارد کنید.");
      return;
    }

    const token = getAccessToken();
    if (!token) return;

    setAdding(true);
    try {
      const dept = await createDepartment(token, newName.trim());
      setDepartments((prev) => [...(prev ?? []), dept].sort((a, b) => a.name.localeCompare(b.name)));
      setNewName("");
    } catch (err) {
      setAddError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setAdding(false);
    }
  }

  function startEdit(dept: Department) {
    setEditingId(dept.id);
    setEditName(dept.name);
    setEditError(null);
  }

  function cancelEdit() {
    setEditingId(null);
    setEditName("");
    setEditError(null);
  }

  async function saveEdit(deptId: string) {
    setEditError(null);
    if (!editName.trim()) {
      setEditError("نام بخش را وارد کنید.");
      return;
    }

    const token = getAccessToken();
    if (!token) return;

    setSaving(true);
    try {
      const updated = await updateDepartment(token, deptId, editName.trim());
      setDepartments((prev) => (prev ?? []).map((d) => (d.id === deptId ? updated : d)));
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
    <AdminShell me={me} breadcrumb={<span>بخش‌ها</span>}>
      <div className="flex flex-col gap-6">
        <Card>
          <CardHeader title="افزودن بخش جدید" description="بخش‌ها برای ارجاع درخواست‌های پشتیبانی و انتساب کارشناسان استفاده می‌شوند." />
          <form onSubmit={handleAdd} className="flex items-end gap-3">
            <Input
              label="نام بخش"
              placeholder="مثلاً: مالی و صورت‌حساب"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="flex-1"
            />
            <Button type="submit" disabled={adding} className="gap-2">
              <Plus size={16} />
              {adding ? "در حال افزودن..." : "افزودن بخش"}
            </Button>
          </form>
          {addError && <p className="mt-2 text-body-sm text-danger">{addError}</p>}
        </Card>

        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <CardHeader title={`لیست بخش‌ها (${departments?.length ?? 0})`} className="mb-0" />
          </div>
          {error && <p className="px-6 pb-4 text-body-sm text-danger">{error}</p>}
          {loading ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">در حال بارگذاری...</p>
          ) : !departments || departments.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">هنوز بخشی ثبت نشده است.</p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">نام بخش</th>
                  <th className="px-6 py-3 font-medium">تاریخ ایجاد</th>
                  <th className="px-6 py-3 font-medium">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {departments.map((dept) => {
                  const isEditing = editingId === dept.id;
                  return (
                    <tr key={dept.id}>
                      {isEditing ? (
                        <>
                          <td className="px-6 py-3">
                            <Input value={editName} onChange={(e) => setEditName(e.target.value)} autoFocus />
                            {editError && <p className="mt-1 text-caption text-danger">{editError}</p>}
                          </td>
                          <td className="px-6 py-3 text-body-sm text-ink-500">{formatDate(dept.created_at)}</td>
                          <td className="px-6 py-3">
                            <div className="flex items-center gap-2">
                              <Button type="button" size="sm" disabled={saving} onClick={() => saveEdit(dept.id)} className="gap-1">
                                <Check size={14} />
                                ذخیره
                              </Button>
                              <Button type="button" variant="ghost" size="sm" onClick={cancelEdit} className="gap-1">
                                <X size={14} />
                                انصراف
                              </Button>
                            </div>
                          </td>
                        </>
                      ) : (
                        <>
                          <td className="px-6 py-4 text-body-sm font-medium text-ink-900">{dept.name}</td>
                          <td className="px-6 py-4 text-body-sm text-ink-500">{formatDate(dept.created_at)}</td>
                          <td className="px-6 py-4">
                            <Button type="button" variant="outline" size="sm" onClick={() => startEdit(dept)} className="gap-1">
                              <Pencil size={14} />
                              ویرایش
                            </Button>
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
    </AdminShell>
  );
}
