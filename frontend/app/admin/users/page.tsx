"use client";

import { Fragment, useEffect, useState, type FormEvent } from "react";
import { Check, KeyRound, Pencil, RotateCcw, Search, X } from "lucide-react";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import {
  type AdminUser,
  ApiError,
  type Department,
  getAdminUsers,
  getDepartments,
  updateAdminUser,
  type UserRole,
} from "@/lib/api";
import { DEPARTMENT_ASSIGNABLE_ROLES, ROLE_LABEL } from "@/lib/adminLabels";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { AdminPermission } from "@/lib/roles";
import { useAdminGuard } from "@/lib/useAdminGuard";

const ROLE_OPTIONS: UserRole[] = ["customer", "org_staff", "org_approver", "support_agent", "dept_admin", "super_admin"];

interface EditState {
  full_name: string;
  company_name: string;
  national_id_or_reg: string;
  role: UserRole;
  department_id: string;
  is_active: boolean;
  new_password: string;
}

export default function AdminUsersPage() {
  const { me, loading: guardLoading, error: guardError } = useAdminGuard(AdminPermission.users);

  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [roleFilter, setRoleFilter] = useState<UserRole | "">("");
  const [activeFilter, setActiveFilter] = useState<"" | "true" | "false">("");
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editState, setEditState] = useState<EditState | null>(null);
  const [editError, setEditError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!me) return;
    const token = getAccessToken();
    if (!token) return;

    let cancelled = false;
    setLoading(true);
    Promise.all([
      getAdminUsers(token, {
        role: roleFilter || undefined,
        is_active: activeFilter === "" ? undefined : activeFilter === "true",
        search: search || undefined,
      }),
      departments.length > 0 ? Promise.resolve(departments) : getDepartments(token),
    ])
      .then(([usersRes, deptsRes]) => {
        if (cancelled) return;
        setUsers(usersRes);
        setDepartments(deptsRes);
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [me, roleFilter, activeFilter, search]);

  function handleSearchSubmit(e: FormEvent) {
    e.preventDefault();
    setSearch(searchInput.trim());
  }

  function resetFilters() {
    setRoleFilter("");
    setActiveFilter("");
    setSearchInput("");
    setSearch("");
  }

  function departmentName(id: string | null): string {
    if (!id) return "—";
    return departments.find((d) => d.id === id)?.name ?? "—";
  }

  function startEdit(user: AdminUser) {
    setEditingId(user.id);
    setEditError(null);
    setEditState({
      full_name: user.full_name ?? "",
      company_name: user.company_name ?? "",
      national_id_or_reg: user.national_id_or_reg ?? "",
      role: user.role,
      department_id: user.department_id ?? "",
      is_active: user.is_active,
      new_password: "",
    });
  }

  function cancelEdit() {
    setEditingId(null);
    setEditState(null);
    setEditError(null);
  }

  async function saveEdit(userId: string) {
    if (!editState || !me) return;
    setEditError(null);

    const token = getAccessToken();
    if (!token) return;

    const original = (users ?? []).find((u) => u.id === userId);
    if (!original) return;

    const resultingRole = me.role === "super_admin" ? editState.role : original.role;
    if (editState.department_id && !DEPARTMENT_ASSIGNABLE_ROLES.includes(resultingRole)) {
      setEditError("بخش فقط برای کارشناسان پشتیبانی یا مدیران بخش قابل تنظیم است.");
      return;
    }
    if (editState.new_password && editState.new_password.length < 8) {
      setEditError("رمز عبور جدید باید حداقل ۸ کاراکتر باشد.");
      return;
    }

    setSaving(true);
    try {
      const updated = await updateAdminUser(token, userId, {
        full_name: editState.full_name.trim(),
        company_name: editState.company_name.trim() || undefined,
        national_id_or_reg: editState.national_id_or_reg.trim() || undefined,
        is_active: editState.is_active,
        ...(me.role === "super_admin" ? { role: editState.role } : {}),
        department_id: editState.department_id || null,
        ...(editState.new_password ? { new_password: editState.new_password } : {}),
      });
      setUsers((prev) => (prev ?? []).map((u) => (u.id === userId ? updated : u)));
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

  const hasActiveFilters = !!roleFilter || !!activeFilter || !!search;

  return (
    <AdminShell me={me} breadcrumb={<span>کاربران</span>}>
      <div className="flex flex-col gap-6">
        <Card className="flex flex-col gap-4">
          <CardHeader title="فیلترها" description="کاربران را بر اساس نقش، وضعیت یا نام/شماره جست‌وجو کنید." />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div className="flex flex-col gap-1.5">
              <label className="text-body-sm font-medium text-ink-700">نقش</label>
              <select
                value={roleFilter}
                onChange={(e) => setRoleFilter(e.target.value as UserRole | "")}
                className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              >
                <option value="">همه نقش‌ها</option>
                {ROLE_OPTIONS.map((role) => (
                  <option key={role} value={role}>
                    {ROLE_LABEL[role]}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-body-sm font-medium text-ink-700">وضعیت</label>
              <select
                value={activeFilter}
                onChange={(e) => setActiveFilter(e.target.value as "" | "true" | "false")}
                className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              >
                <option value="">همه</option>
                <option value="true">فعال</option>
                <option value="false">غیرفعال</option>
              </select>
            </div>
            <form onSubmit={handleSearchSubmit} className="flex flex-col gap-1.5 sm:col-span-2">
              <label className="text-body-sm font-medium text-ink-700">جست‌وجو</label>
              <div className="flex gap-2">
                <Input
                  placeholder="نام، نام کاربری یا شماره موبایل"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  className="flex-1"
                />
                <Button type="submit" variant="outline" className="gap-1.5 px-3">
                  <Search size={16} />
                </Button>
                {hasActiveFilters && (
                  <Button type="button" variant="ghost" className="gap-1.5 px-3" onClick={resetFilters}>
                    <RotateCcw size={16} />
                  </Button>
                )}
              </div>
            </form>
          </div>
        </Card>

        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <CardHeader title={`کاربران (${users?.length ?? 0})`} className="mb-0" />
          </div>
          {error && <p className="px-6 pb-4 text-body-sm text-danger">{error}</p>}
          {loading ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">در حال بارگذاری...</p>
          ) : !users || users.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">کاربری با این فیلترها یافت نشد.</p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">نام / شرکت</th>
                  <th className="px-6 py-3 font-medium">شماره موبایل</th>
                  <th className="px-6 py-3 font-medium">نام کاربری</th>
                  <th className="px-6 py-3 font-medium">نقش</th>
                  <th className="px-6 py-3 font-medium">بخش</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                  <th className="px-6 py-3 font-medium">تاریخ عضویت</th>
                  <th className="px-6 py-3 font-medium">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {users.map((user) => {
                  const isEditing = editingId === user.id;
                  return (
                    <Fragment key={user.id}>
                      <tr>
                        <td className="px-6 py-4 text-body-sm font-medium text-ink-900">
                          {user.full_name || "—"}
                          {user.company_name && (
                            <p className="text-caption font-normal text-ink-500">{user.company_name}</p>
                          )}
                        </td>
                        <td className="px-6 py-4 text-body-sm text-ink-700">{user.phone_number}</td>
                        <td className="px-6 py-4 text-body-sm text-ink-700">{user.username ?? "—"}</td>
                        <td className="px-6 py-4">
                          <Badge variant={user.role === "customer" ? "neutral" : "primary"}>
                            {ROLE_LABEL[user.role]}
                          </Badge>
                        </td>
                        <td className="px-6 py-4 text-body-sm text-ink-500">{departmentName(user.department_id)}</td>
                        <td className="px-6 py-4">
                          <Badge variant={user.is_active ? "success" : "danger"}>
                            {user.is_active ? "فعال" : "غیرفعال"}
                          </Badge>
                        </td>
                        <td className="px-6 py-4 text-body-sm text-ink-500">{formatDateTime(user.created_at)}</td>
                        <td className="px-6 py-4">
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => (isEditing ? cancelEdit() : startEdit(user))}
                            className="gap-1"
                          >
                            {isEditing ? <X size={14} /> : <Pencil size={14} />}
                            {isEditing ? "بستن" : "ویرایش"}
                          </Button>
                        </td>
                      </tr>
                      {isEditing && editState && (
                        <tr className="bg-primary-light/30">
                          <td colSpan={8} className="px-6 py-5">
                            <div className="flex flex-col gap-4">
                              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                                <Input
                                  label="نام کامل"
                                  value={editState.full_name}
                                  onChange={(e) => setEditState({ ...editState, full_name: e.target.value })}
                                />
                                <Input
                                  label="نام شرکت (اختیاری)"
                                  value={editState.company_name}
                                  onChange={(e) => setEditState({ ...editState, company_name: e.target.value })}
                                />
                                <Input
                                  label="کد ملی/ثبت (اختیاری)"
                                  value={editState.national_id_or_reg}
                                  onChange={(e) => setEditState({ ...editState, national_id_or_reg: e.target.value })}
                                />
                                <div className="flex flex-col gap-1.5">
                                  <label className="text-body-sm font-medium text-ink-700">نقش</label>
                                  <select
                                    value={editState.role}
                                    disabled={me.role !== "super_admin"}
                                    onChange={(e) => setEditState({ ...editState, role: e.target.value as UserRole })}
                                    className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100 disabled:cursor-not-allowed disabled:opacity-50"
                                  >
                                    {ROLE_OPTIONS.map((role) => (
                                      <option key={role} value={role}>
                                        {ROLE_LABEL[role]}
                                      </option>
                                    ))}
                                  </select>
                                  {me.role !== "super_admin" && (
                                    <span className="text-caption text-ink-500">فقط مدیر کل می‌تواند نقش را تغییر دهد.</span>
                                  )}
                                </div>
                              </div>

                              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                                <div className="flex flex-col gap-1.5">
                                  <label className="text-body-sm font-medium text-ink-700">بخش</label>
                                  <select
                                    value={editState.department_id}
                                    disabled={!DEPARTMENT_ASSIGNABLE_ROLES.includes(editState.role)}
                                    onChange={(e) => setEditState({ ...editState, department_id: e.target.value })}
                                    className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100 disabled:cursor-not-allowed disabled:opacity-50"
                                  >
                                    <option value="">بدون بخش</option>
                                    {departments.map((dept) => (
                                      <option key={dept.id} value={dept.id}>
                                        {dept.name}
                                      </option>
                                    ))}
                                  </select>
                                </div>
                                <div className="flex flex-col gap-1.5">
                                  <label className="text-body-sm font-medium text-ink-700">وضعیت حساب</label>
                                  <Button
                                    type="button"
                                    variant="outline"
                                    onClick={() => setEditState({ ...editState, is_active: !editState.is_active })}
                                    className={editState.is_active ? "text-success" : "text-danger"}
                                  >
                                    {editState.is_active ? "فعال" : "غیرفعال"}
                                  </Button>
                                </div>
                                <Input
                                  label="بازنشانی رمز عبور (اختیاری)"
                                  type="password"
                                  placeholder="رمز عبور جدید"
                                  value={editState.new_password}
                                  onChange={(e) => setEditState({ ...editState, new_password: e.target.value })}
                                  hint="حداقل ۸ کاراکتر - در صورت خالی بودن، رمز فعلی تغییر نمی‌کند."
                                />
                              </div>

                              {editError && <p className="text-body-sm text-danger">{editError}</p>}

                              <div className="flex items-center gap-2">
                                <Button type="button" disabled={saving} onClick={() => saveEdit(user.id)} className="gap-1.5">
                                  <Check size={14} />
                                  {saving ? "در حال ذخیره..." : "ذخیره تغییرات"}
                                </Button>
                                <Button type="button" variant="ghost" onClick={cancelEdit} className="gap-1.5">
                                  <X size={14} />
                                  انصراف
                                </Button>
                                {editState.new_password && (
                                  <span className="flex items-center gap-1 text-caption text-warning">
                                    <KeyRound size={14} />
                                    رمز عبور بازنشانی خواهد شد
                                  </span>
                                )}
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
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
