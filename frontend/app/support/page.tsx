"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { LogOut, MessageCircleQuestion, Plus } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Badge, type BadgeVariant } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import {
  ApiError,
  createTicket,
  getMe,
  getTickets,
  logout as apiLogout,
  type Me,
  type Ticket,
  type TicketPriority,
} from "@/lib/api";
import { clearTokens, getAccessToken, getRefreshToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { mainNavItems } from "@/lib/navigation";
import { redirectStaffAwayFromCustomerPage } from "@/lib/roles";

const STATUS_LABEL: Record<Ticket["status"], string> = {
  open: "باز",
  in_review: "در حال بررسی",
  assigned: "ارجاع‌شده",
  closed: "بسته‌شده",
};

const STATUS_BADGE: Record<Ticket["status"], BadgeVariant> = {
  open: "warning",
  in_review: "primary",
  assigned: "primary",
  closed: "neutral",
};

const PRIORITY_LABEL: Record<TicketPriority, string> = {
  normal: "عادی",
  urgent: "فوری",
};

const CATEGORY_OPTIONS = [
  { value: "billing", label: "قبض و صورت‌حساب" },
  { value: "wallet", label: "کیف پول و پرداخت" },
  { value: "technical", label: "مشکل فنی" },
  { value: "general", label: "سوال عمومی" },
  { value: "other", label: "سایر" },
];

export default function SupportPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [tickets, setTickets] = useState<Ticket[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showForm, setShowForm] = useState(false);
  const [subject, setSubject] = useState("");
  const [category, setCategory] = useState(CATEGORY_OPTIONS[0].value);
  const [priority, setPriority] = useState<TicketPriority>("normal");
  const [message, setMessage] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    Promise.all([getMe(token), getTickets(token)])
      .then(([meRes, ticketsRes]) => {
        if (cancelled) return;
        if (redirectStaffAwayFromCustomerPage(meRes.role, router)) return;
        setMe(meRes);
        setTickets(ticketsRes);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearTokens();
          router.replace("/login");
          return;
        }
        setError("در دریافت لیست درخواست‌های پشتیبانی خطایی رخ داد. لطفاً صفحه را دوباره بار کنید.");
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

  function openForm() {
    setShowForm(true);
    setSubject("");
    setCategory(CATEGORY_OPTIONS[0].value);
    setPriority("normal");
    setMessage("");
    setFormError(null);
  }

  async function handleCreateTicket(e: FormEvent) {
    e.preventDefault();
    setFormError(null);

    if (!subject.trim() || !message.trim()) {
      setFormError("عنوان و متن پیام را وارد کنید.");
      return;
    }

    const token = getAccessToken();
    if (!token) return;

    setSubmitting(true);
    try {
      const ticket = await createTicket(token, {
        subject: subject.trim(),
        category,
        priority,
        message: message.trim(),
      });
      setTickets((prev) => [ticket, ...(prev ?? [])]);
      setShowForm(false);
      router.push(`/support/${ticket.id}`);
    } catch (err) {
      setFormError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  if (error || !me || !tickets) {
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
      breadcrumb={<span>پشتیبانی</span>}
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
        <Card className="flex flex-col gap-4">
          <CardHeader
            title="درخواست‌های پشتیبانی من"
            description="برای سوالات یا مشکلات خود، یک درخواست جدید ثبت کنید."
            action={
              !showForm && (
                <Button className="gap-2" onClick={openForm}>
                  <Plus size={16} />
                  درخواست جدید
                </Button>
              )
            }
          />
          {showForm && (
            <form onSubmit={handleCreateTicket} className="flex flex-col gap-4 border-t border-border pt-4">
              <Input label="عنوان" placeholder="خلاصه‌ای از موضوع" value={subject} onChange={(e) => setSubject(e.target.value)} />

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="flex flex-col gap-1.5">
                  <label className="text-body-sm font-medium text-ink-700">دسته‌بندی</label>
                  <select
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
                  >
                    {CATEGORY_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="flex flex-col gap-1.5">
                  <label className="text-body-sm font-medium text-ink-700">اولویت</label>
                  <select
                    value={priority}
                    onChange={(e) => setPriority(e.target.value as TicketPriority)}
                    className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
                  >
                    <option value="normal">عادی</option>
                    <option value="urgent">فوری</option>
                  </select>
                </div>
              </div>

              <div className="flex flex-col gap-1.5">
                <label className="text-body-sm font-medium text-ink-700">متن پیام</label>
                <textarea
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  rows={4}
                  placeholder="مشکل یا سوال خود را به‌طور کامل توضیح دهید."
                  className="rounded-xl border border-border bg-surface px-4 py-3 text-body text-ink-900 placeholder:text-ink-300 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
                />
              </div>

              {formError && <p className="text-body-sm text-danger">{formError}</p>}

              <div className="flex items-center gap-2">
                <Button type="submit" disabled={submitting}>
                  {submitting ? "در حال ثبت..." : "ثبت درخواست"}
                </Button>
                <Button type="button" variant="ghost" onClick={() => setShowForm(false)}>
                  انصراف
                </Button>
              </div>
            </form>
          )}
        </Card>

        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <CardHeader title={`تاریخچه درخواست‌ها (${tickets.length})`} className="mb-0" />
          </div>
          {tickets.length === 0 ? (
            <div className="flex flex-col items-center gap-2 px-6 pb-10 pt-2 text-center">
              <MessageCircleQuestion size={32} className="text-ink-300" />
              <p className="text-body-sm text-ink-500">هنوز درخواستی ثبت نکرده‌اید.</p>
            </div>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">عنوان</th>
                  <th className="px-6 py-3 font-medium">دسته‌بندی</th>
                  <th className="px-6 py-3 font-medium">اولویت</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                  <th className="px-6 py-3 font-medium">آخرین بروزرسانی</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {tickets.map((ticket) => (
                  <tr
                    key={ticket.id}
                    className="cursor-pointer transition-colors hover:bg-primary-light/40"
                    onClick={() => router.push(`/support/${ticket.id}`)}
                  >
                    <td className="px-6 py-4 text-body-sm font-medium text-ink-900">{ticket.subject}</td>
                    <td className="px-6 py-4 text-body-sm text-ink-700">
                      {CATEGORY_OPTIONS.find((c) => c.value === ticket.category)?.label ?? ticket.category}
                    </td>
                    <td className="px-6 py-4">
                      <Badge variant={ticket.priority === "urgent" ? "danger" : "neutral"}>
                        {PRIORITY_LABEL[ticket.priority]}
                      </Badge>
                    </td>
                    <td className="px-6 py-4">
                      <Badge variant={STATUS_BADGE[ticket.status]}>{STATUS_LABEL[ticket.status]}</Badge>
                    </td>
                    <td className="px-6 py-4 text-body-sm text-ink-500">{formatDateTime(ticket.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </AppShell>
  );
}
