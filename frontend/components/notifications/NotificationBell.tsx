"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Bell, Settings } from "lucide-react";

import { NotificationCard } from "@/components/notifications/NotificationCard";
import { ApiError, getNotifications, markNotificationRead, type NotificationItem } from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { formatDateTime } from "@/lib/format";
import { categoryOf, describeNotification } from "@/lib/notificationLabels";

// Marks currently-unread notifications as read shortly after the dropdown
// opens - spec: "also trigger automatically when the user opens/views a
// notification in the dropdown." Not instant, so a quick open/close click
// doesn't silently clear a badge the user never actually read.
const AUTO_READ_DELAY_MS = 1500;

// Keeps the unread badge reasonably fresh even while the dropdown stays closed.
const POLL_INTERVAL_MS = 30000;

export function NotificationBell() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<NotificationItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const autoReadTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const refresh = useCallback(() => {
    const token = getAccessToken();
    if (!token) return;
    getNotifications(token)
      .then((res) => setItems(res))
      .catch((err) => {
        setError(err instanceof ApiError ? "دریافت اعلان‌ها با خطا مواجه شد." : "دریافت اعلان‌ها با خطا مواجه شد.");
      });
  }, []);

  useEffect(() => {
    refresh();
    const interval = setInterval(refresh, POLL_INTERVAL_MS);
    return () => clearInterval(interval);
  }, [refresh]);

  // Close on outside click.
  useEffect(() => {
    if (!open) return;
    function handleClick(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, [open]);

  const markRead = useCallback((notificationId: string) => {
    const token = getAccessToken();
    if (!token) return;
    setItems((prev) =>
      (prev ?? []).map((n) =>
        n.id === notificationId ? { ...n, is_read: true, read_at: n.read_at ?? new Date().toISOString() } : n
      )
    );
    markNotificationRead(token, notificationId).catch(() => {
      // Marking as read failing silently is fine - worst case it's still shown as unread next refresh.
    });
  }, []);

  function handleOpenChange(next: boolean) {
    setOpen(next);
    if (autoReadTimer.current) {
      clearTimeout(autoReadTimer.current);
      autoReadTimer.current = null;
    }
    if (next) {
      refresh();
      autoReadTimer.current = setTimeout(() => {
        setItems((current) => {
          (current ?? []).filter((n) => !n.is_read).forEach((n) => markRead(n.id));
          return current;
        });
      }, AUTO_READ_DELAY_MS);
    }
  }

  function handleCtaClick(notification: NotificationItem, ctaLink: string) {
    markRead(notification.id);
    setOpen(false);
    router.push(ctaLink);
  }

  const unreadCount = (items ?? []).filter((n) => !n.is_read).length;

  return (
    <div className="relative" ref={containerRef}>
      <button
        type="button"
        onClick={() => handleOpenChange(!open)}
        aria-label="اعلان‌ها"
        className="relative flex h-11 w-11 items-center justify-center rounded-xl text-ink-500 transition-colors hover:bg-primary-light hover:text-primary-dark"
      >
        <Bell size={20} />
        {unreadCount > 0 && (
          <span className="absolute -left-0.5 -top-0.5 flex h-5 min-w-[20px] items-center justify-center rounded-full bg-danger px-1 text-[10px] font-bold leading-none text-white">
            {unreadCount > 9 ? "۹+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute left-0 top-full z-50 mt-2 flex max-h-[32rem] w-96 flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-card-hover">
          <div className="flex items-center justify-between border-b border-border px-4 py-3">
            <p className="text-body-sm font-semibold text-ink-900">اعلان‌ها</p>
            {unreadCount > 0 && <span className="text-caption text-ink-500">{unreadCount} اعلان خوانده‌نشده</span>}
          </div>

          <div className="flex-1 overflow-y-auto">
            {error ? (
              <p className="p-4 text-body-sm text-danger">{error}</p>
            ) : items === null ? (
              <p className="p-4 text-body-sm text-ink-500">در حال بارگذاری...</p>
            ) : items.length === 0 ? (
              <p className="p-4 text-body-sm text-ink-500">اعلانی برای نمایش وجود ندارد.</p>
            ) : (
              <ul className="divide-y divide-border">
                {items.map((notification) => {
                  const { title, body } = describeNotification(notification);
                  return (
                    <li key={notification.id} className={!notification.is_read ? "bg-primary-light/30 p-3" : "p-3"}>
                      <NotificationCard
                        category={categoryOf(notification)}
                        title={title}
                        body={body}
                        imageUrl={notification.campaign?.image_url}
                        ctaLabel={notification.campaign?.cta_label}
                        ctaLink={notification.campaign?.cta_link}
                        expired={notification.campaign?.is_expired ?? false}
                        timestamp={formatDateTime(notification.created_at)}
                        unread={!notification.is_read}
                        onCtaClick={(link) => handleCtaClick(notification, link)}
                        onRowClick={() => markRead(notification.id)}
                      />
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <Link
            href="/notification-settings"
            onClick={() => setOpen(false)}
            className="flex items-center gap-2 border-t border-border px-4 py-3 text-body-sm font-medium text-primary transition-colors hover:bg-primary-light/50"
          >
            <Settings size={16} />
            تنظیمات اعلان‌ها
          </Link>
        </div>
      )}
    </div>
  );
}
