"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowRight, LogOut, Send } from "lucide-react";

import { AppShell } from "@/components/layout/AppShell";
import { Badge, type BadgeVariant } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import {
  addTicketMessage,
  ApiError,
  getMe,
  getTicket,
  logout as apiLogout,
  type Me,
  type TicketDetail,
} from "@/lib/api";
import { clearTokens, getAccessToken, getRefreshToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { mainNavItems } from "@/lib/navigation";
import { isStaffRole } from "@/lib/roles";
const STATUS_LABEL: Record<TicketDetail["status"], string> = {
  open: "باز",
  in_review: "در حال بررسی",
  assigned: "ارجاع‌شده",
  closed: "بسته‌شده",
};

const STATUS_BADGE: Record<TicketDetail["status"], BadgeVariant> = {
  open: "warning",
  in_review: "primary",
  assigned: "primary",
  closed: "neutral",
};

const PRIORITY_LABEL: Record<TicketDetail["priority"], string> = {
  normal: "عادی",
  urgent: "فوری",
};

const CATEGORY_LABEL: Record<string, string> = {
  billing: "قبض و صورت‌حساب",
  wallet: "کیف پول و پرداخت",
  technical: "مشکل فنی",
  general: "سوال عمومی",
  other: "سایر",
};

export default function SupportTicketPage() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const ticketId = params.id;

  const [me, setMe] = useState<Me | null>(null);
  const [ticket, setTicket] = useState<TicketDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [reply, setReply] = useState("");
  const [replyError, setReplyError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const threadEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    let redirecting = false;
    Promise.all([getMe(token), getTicket(token, ticketId)])
      .then(([meRes, ticketRes]) => {
        if (cancelled) return;
        setMe(meRes);
        setTicket(ticketRes);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          redirecting = true;
          clearTokens();
          router.replace("/login");
          return;
        }
        if (err instanceof ApiError && err.status === 404) {
          setError("این درخواست پشتیبانی یافت نشد.");
          return;
        }
        setError("در دریافت اطلاعات درخواست خطایی رخ داد. لطفاً صفحه را دوباره بار کنید.");
      })
      .finally(() => {
        if (!cancelled && !redirecting) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [router, ticketId]);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [ticket?.messages.length]);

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

  async function handleReply(e: FormEvent) {
    e.preventDefault();
    setReplyError(null);

    if (!reply.trim()) {
      setReplyError("متن پاسخ را وارد کنید.");
      return;
    }

    const token = getAccessToken();
    if (!token || !ticket) return;

    setSending(true);
    try {
      const newMessage = await addTicketMessage(token, ticket.id, reply.trim());
      setTicket((prev) => (prev ? { ...prev, messages: [...prev.messages, newMessage] } : prev));
      setReply("");
    } catch (err) {
      setReplyError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setSending(false);
    }
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  if (error || !me || !ticket) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4">
        <p className="text-body text-danger">{error ?? "خطای نامشخص."}</p>
        <Button variant="outline" onClick={() => router.push("/support")}>
          بازگشت به لیست درخواست‌ها
        </Button>
      </main>
    );
  }

  const isClosed = ticket.status === "closed";

  return (
    <AppShell
      navItems={mainNavItems}
      breadcrumb={
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => router.push("/support")}
            className="flex items-center gap-1 text-ink-500 transition-colors hover:text-ink-900"
          >
            <ArrowRight size={16} />
            پشتیبانی
          </button>
          <span className="text-ink-300">/</span>
          <span className="text-ink-900">{ticket.subject}</span>
        </div>
      }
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
            title={ticket.subject}
            description={`ثبت‌شده در ${formatDateTime(ticket.created_at)}`}
            action={<Badge variant={STATUS_BADGE[ticket.status]}>{STATUS_LABEL[ticket.status]}</Badge>}
          />
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="neutral">{CATEGORY_LABEL[ticket.category] ?? ticket.category}</Badge>
            <Badge variant={ticket.priority === "urgent" ? "danger" : "neutral"}>{PRIORITY_LABEL[ticket.priority]}</Badge>
            {ticket.closed_at && (
              <span className="text-caption text-ink-500">بسته‌شده در {formatDateTime(ticket.closed_at)}</span>
            )}
          </div>
        </Card>

        <Card className="flex flex-col gap-4">
          <CardHeader title="گفتگو" />
          <div className="flex flex-col gap-4">
            {ticket.messages.map((msg) => {
              // `isUser` drives alignment and bubble colour only — not the label.
              // customer messages (sender_type="user") sit on the right with the
              // primary-colour bubble regardless of who is viewing the thread.
              const isUser = msg.sender_type === "user";

              // Sender label depends on BOTH the message's sender_type AND the
              // current viewer's role:
              //
              //  Viewer = customer:
              //    "user" message  → «شما»  (their own message)
              //    "agent" message → «کارشناس پشتیبانی»
              //
              //  Viewer = staff (support_agent / dept_admin / super_admin):
              //    "user" message  → customer's display name (from ticket.user_display_name)
              //    "agent" message → «شما»  (staff wrote this reply)
              //
              // Agent identities are never shown to customers.
              const viewerIsStaff = isStaffRole(me.role);
              const senderLabel = viewerIsStaff
                ? (msg.sender_type === "agent" ? "شما" : ticket.user_display_name)
                : (msg.sender_type === "user" ? "شما" : "کارشناس پشتیبانی");

              return (
                <div key={msg.id} className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
                  <div
                    className={`flex max-w-[80%] flex-col gap-1 rounded-2xl px-4 py-3 ${
                      isUser ? "bg-primary text-white" : "bg-background text-ink-900"
                    }`}
                  >
                    <p className="text-caption font-semibold opacity-80">{senderLabel}</p>
                    <p className="whitespace-pre-wrap text-body-sm">{msg.message}</p>
                    <p className={`text-caption ${isUser ? "text-white/70" : "text-ink-500"}`}>
                      {formatDateTime(msg.created_at)}
                    </p>
                  </div>
                </div>
              );
            })}
            <div ref={threadEndRef} />
          </div>
        </Card>

        <Card className="flex flex-col gap-3">
          {isClosed ? (
            <p className="text-body-sm text-ink-500">این درخواست بسته شده است و امکان ارسال پاسخ جدید وجود ندارد.</p>
          ) : (
            <form onSubmit={handleReply} className="flex flex-col gap-3">
              <label className="text-body-sm font-medium text-ink-700">ارسال پاسخ</label>
              <textarea
                value={reply}
                onChange={(e) => setReply(e.target.value)}
                rows={3}
                placeholder="پاسخ خود را بنویسید..."
                className="rounded-xl border border-border bg-surface px-4 py-3 text-body text-ink-900 placeholder:text-ink-300 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              />
              {replyError && <p className="text-body-sm text-danger">{replyError}</p>}
              <div>
                <Button type="submit" disabled={sending} className="gap-2">
                  <Send size={16} />
                  {sending ? "در حال ارسال..." : "ارسال پاسخ"}
                </Button>
              </div>
            </form>
          )}
        </Card>
      </div>
    </AppShell>
  );
}
