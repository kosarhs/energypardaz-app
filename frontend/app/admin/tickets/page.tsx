"use client";

import { Fragment, useEffect, useState } from "react";
import Link from "next/link";
import { Check, MessageSquare, Pencil, RotateCcw, X } from "lucide-react";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import {
  type AdminTicket,
  ApiError,
  type Department,
  getAdminTickets,
  getDepartments,
  type TicketPriority,
  type TicketStatus,
  updateAdminTicket,
} from "@/lib/api";
import { TICKET_PRIORITY_LABEL, TICKET_STATUS_BADGE, TICKET_STATUS_LABEL } from "@/lib/adminLabels";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { AdminPermission } from "@/lib/roles";
import { useAdminGuard } from "@/lib/useAdminGuard";

const STATUS_OPTIONS: TicketStatus[] = ["open", "in_review", "assigned", "closed"];

interface EditState {
  status: TicketStatus;
  priority: TicketPriority;
  department_id: string;
}

export default function AdminTicketsPage() {
  const { me, loading: guardLoading, error: guardError } = useAdminGuard(AdminPermission.tickets);

  const [tickets, setTickets] = useState<AdminTicket[] | null>(null);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [statusFilter, setStatusFilter] = useState<TicketStatus | "">("");
  const [departmentFilter, setDepartmentFilter] = useState("");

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
      getAdminTickets(token, {
        status: statusFilter || undefined,
        department_id: departmentFilter || undefined,
      }),
      departments.length > 0 ? Promise.resolve(departments) : getDepartments(token),
    ])
      .then(([ticketsRes, deptsRes]) => {
        if (cancelled) return;
        setTickets(ticketsRes);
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
  }, [me, statusFilter, departmentFilter]);

  function departmentName(id: string | null): string {
    if (!id) return "بدون بخش";
    return departments.find((d) => d.id === id)?.name ?? "—";
  }

  function resetFilters() {
    setStatusFilter("");
    setDepartmentFilter("");
  }

  function startEdit(ticket: AdminTicket) {
    setEditingId(ticket.id);
    setEditError(null);
    setEditState({
      status: ticket.status,
      priority: ticket.priority,
      department_id: ticket.department_id ?? "",
    });
  }

  function cancelEdit() {
    setEditingId(null);
    setEditState(null);
    setEditError(null);
  }

  async function saveEdit(ticket: AdminTicket) {
    if (!editState) return;
    setEditError(null);

    if (ticket.status === "closed" && editState.department_id !== (ticket.department_id ?? "")) {
      setEditError("امکان ارجاع مجدد درخواست بسته‌شده وجود ندارد.");
      return;
    }

    const token = getAccessToken();
    if (!token) return;

    setSaving(true);
    try {
      const updated = await updateAdminTicket(token, ticket.id, {
        // `status` is only sent when the admin actually touched it - if they
        // only changed the department, omitting it lets the backend apply its
        // own "assigning a department auto-moves an open ticket to assigned"
        // rule instead of us re-sending the stale pre-edit status.
        ...(editState.status !== ticket.status ? { status: editState.status } : {}),
        priority: editState.priority,
        ...(editState.department_id ? { department_id: editState.department_id } : {}),
      });
      setTickets((prev) => (prev ?? []).map((t) => (t.id === ticket.id ? updated : t)));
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

  const hasActiveFilters = !!statusFilter || !!departmentFilter;
  // §10: only dept_admin/super_admin "manage" tickets - support_agent is
  // view-only here (replies still go through /support/[id], same as any
  // other staff role). The backend already 403s a support_agent's PATCH,
  // this just keeps the button from ever appearing in the first place.
  const canManageTickets = me.role === "dept_admin" || me.role === "super_admin";
  // The department filter is a no-op server-side for anyone but
  // super_admin (GET /admin/tickets forces dept_admin/support_agent to
  // their own department, ignoring this query param) - hiding it avoids
  // implying a choice that wouldn't actually change anything.
  const showDepartmentFilter = me.role === "super_admin";

  return (
    <AdminShell me={me} breadcrumb={<span>درخواست‌های پشتیبانی</span>}>
      <div className="flex flex-col gap-6">
        <Card className="flex flex-col gap-4">
          <CardHeader
            title="فیلترها"
            description={
              showDepartmentFilter
                ? "درخواست‌های پشتیبانی همه کاربران را بر اساس وضعیت یا بخش فیلتر کنید."
                : "درخواست‌های پشتیبانی بخش شما را بر اساس وضعیت فیلتر کنید."
            }
          />
          <div className={`grid grid-cols-1 gap-4 ${showDepartmentFilter ? "sm:grid-cols-4" : "sm:grid-cols-3"}`}>
            <div className="flex flex-col gap-1.5">
              <label className="text-body-sm font-medium text-ink-700">وضعیت</label>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as TicketStatus | "")}
                className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              >
                <option value="">همه وضعیت‌ها</option>
                {STATUS_OPTIONS.map((s) => (
                  <option key={s} value={s}>
                    {TICKET_STATUS_LABEL[s]}
                  </option>
                ))}
              </select>
            </div>
            {showDepartmentFilter && (
              <div className="flex flex-col gap-1.5">
                <label className="text-body-sm font-medium text-ink-700">بخش</label>
                <select
                  value={departmentFilter}
                  onChange={(e) => setDepartmentFilter(e.target.value)}
                  className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
                >
                  <option value="">همه بخش‌ها</option>
                  {departments.map((dept) => (
                    <option key={dept.id} value={dept.id}>
                      {dept.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div className="flex items-end">
              <Button type="button" variant="outline" disabled={!hasActiveFilters} onClick={resetFilters} className="w-full gap-2">
                <RotateCcw size={16} />
                پاک کردن فیلترها
              </Button>
            </div>
          </div>
        </Card>

        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <CardHeader title={`درخواست‌ها (${tickets?.length ?? 0})`} className="mb-0" />
          </div>
          {error && <p className="px-6 pb-4 text-body-sm text-danger">{error}</p>}
          {loading ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">در حال بارگذاری...</p>
          ) : !tickets || tickets.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">درخواستی با این فیلترها یافت نشد.</p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">عنوان</th>
                  <th className="px-6 py-3 font-medium">دسته‌بندی</th>
                  <th className="px-6 py-3 font-medium">اولویت</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                  <th className="px-6 py-3 font-medium">بخش</th>
                  <th className="px-6 py-3 font-medium">آخرین بروزرسانی</th>
                  <th className="px-6 py-3 font-medium">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {tickets.map((ticket) => {
                  const isEditing = editingId === ticket.id;
                  return (
                    <Fragment key={ticket.id}>
                      <tr>
                        <td className="px-6 py-4 text-body-sm font-medium text-ink-900">{ticket.subject}</td>
                        <td className="px-6 py-4 text-body-sm text-ink-700">{ticket.category}</td>
                        <td className="px-6 py-4">
                          <Badge variant={ticket.priority === "urgent" ? "danger" : "neutral"}>
                            {TICKET_PRIORITY_LABEL[ticket.priority]}
                          </Badge>
                        </td>
                        <td className="px-6 py-4">
                          <Badge variant={TICKET_STATUS_BADGE[ticket.status]}>{TICKET_STATUS_LABEL[ticket.status]}</Badge>
                        </td>
                        <td className="px-6 py-4 text-body-sm text-ink-500">{departmentName(ticket.department_id)}</td>
                        <td className="px-6 py-4 text-body-sm text-ink-500">{formatDateTime(ticket.updated_at)}</td>
                        <td className="px-6 py-4">
                          <div className="flex items-center gap-2">
                            <Link href={`/support/${ticket.id}`} target="_blank">
                              <Button type="button" variant="outline" size="sm" className="gap-1" aria-label="مشاهده گفتگو">
                                <MessageSquare size={14} />
                              </Button>
                            </Link>
                            {canManageTickets && (
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                onClick={() => (isEditing ? cancelEdit() : startEdit(ticket))}
                                className="gap-1"
                              >
                                {isEditing ? <X size={14} /> : <Pencil size={14} />}
                                {isEditing ? "بستن" : "ویرایش"}
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                      {isEditing && editState && (
                        <tr className="bg-primary-light/30">
                          <td colSpan={7} className="px-6 py-5">
                            <div className="flex flex-col gap-4">
                              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                                <div className="flex flex-col gap-1.5">
                                  <label className="text-body-sm font-medium text-ink-700">وضعیت</label>
                                  <select
                                    value={editState.status}
                                    onChange={(e) => setEditState({ ...editState, status: e.target.value as TicketStatus })}
                                    className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
                                  >
                                    {STATUS_OPTIONS.map((s) => (
                                      <option key={s} value={s}>
                                        {TICKET_STATUS_LABEL[s]}
                                      </option>
                                    ))}
                                  </select>
                                </div>
                                <div className="flex flex-col gap-1.5">
                                  <label className="text-body-sm font-medium text-ink-700">اولویت</label>
                                  <select
                                    value={editState.priority}
                                    onChange={(e) => setEditState({ ...editState, priority: e.target.value as TicketPriority })}
                                    className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
                                  >
                                    <option value="normal">عادی</option>
                                    <option value="urgent">فوری</option>
                                  </select>
                                </div>
                                <div className="flex flex-col gap-1.5">
                                  <label className="text-body-sm font-medium text-ink-700">بخش</label>
                                  <select
                                    value={editState.department_id}
                                    disabled={ticket.status === "closed"}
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
                              </div>

                              {editError && <p className="text-body-sm text-danger">{editError}</p>}

                              <div className="flex items-center gap-2">
                                <Button type="button" disabled={saving} onClick={() => saveEdit(ticket)} className="gap-1.5">
                                  <Check size={14} />
                                  {saving ? "در حال ذخیره..." : "ذخیره تغییرات"}
                                </Button>
                                <Button type="button" variant="ghost" onClick={cancelEdit} className="gap-1.5">
                                  <X size={14} />
                                  انصراف
                                </Button>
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
