"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Bell, Megaphone, Receipt, Settings, Tag } from "lucide-react";

import { Button } from "@/components/ui/Button";
import { ApiError, getNotifications, markNotificationRead, type NotificationItem } from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { cn } from "@/lib/cn";
import { formatDateTime } from "@/lib/format";
import { CATEGORY_ACCENT_CLASSES, categoryOf, describeNotification } from "@/lib/notificationLabels";

const CATEGORY_ICON = {
  transactional: <Receipt size={16} />,
  promotional: <Tag size={16} />,
  announcement: <Megaphone size={16} />,
} as const;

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
                {items.map((notification) => (
                  <NotificationRow
                    key={notification.id}
                    notification={notification}
                    onMarkRead={() => markRead(notification.id)}
                    onCtaClick={(link) => handleCtaClick(notification, link)}
                  />
                ))}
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

function NotificationRow({
  notification,
  onMarkRead,
  onCtaClick,
}: {
  notification: NotificationItem;
  onMarkRead: () => void;
  onCtaClick: (link: string) => void;
}) {
  const category = categoryOf(notification);
  const { title, body } = describeNotification(notification);
  const campaign = notification.campaign;
  const isRich = !!(campaign?.image_url && campaign?.cta_label && campaign?.cta_link);
  const expired = campaign?.is_expired ?? false;

  return (
    <li className={cn("p-3", !notification.is_read && "bg-primary-light/30")}>
      {isRich ? (
        <div className={cn("overflow-hidden rounded-xl border border-border", expired && "opacity-60")}>
          {/* eslint-disable-next-line @next/next/no-img-element -- external, admin-provided campaign banner URLs; next/image's domain allowlist doesn't fit this use case. */}
          <img
            src={campaign!.image_url!}
            alt=""
            className="h-28 w-full object-cover"
            onError={(e) => {
              e.currentTarget.style.display = "none";
            }}
          />
          <div className="flex flex-col gap-2 p-3">
            <div className="flex items-center gap-2">
              <CategoryBadge category={category} />
              {!notification.is_read && <span className="h-2 w-2 shrink-0 rounded-full bg-primary" />}
            </div>
            <p className="text-body-sm font-semibold text-ink-900">{title}</p>
            {body && <p className="text-caption text-ink-500">{body}</p>}
            <Button
              size="sm"
              disabled={expired}
              onClick={() => onCtaClick(campaign!.cta_link!)}
              className="mt-1 w-full justify-center"
            >
              {campaign!.cta_label}
            </Button>
            {expired && <p className="text-caption text-danger">این پیشنهاد منقضی شده است.</p>}
            <p className="text-caption text-ink-300">{formatDateTime(notification.created_at)}</p>
          </div>
        </div>
      ) : (
        <button type="button" onClick={onMarkRead} className="flex w-full items-start gap-3 text-right">
          <CategoryBadge category={category} iconOnly />
          <div className="min-w-0 flex-1">
            <p className="truncate text-body-sm font-medium text-ink-900">{title}</p>
            {body && <p className="mt-0.5 line-clamp-2 text-caption text-ink-500">{body}</p>}
            <p className="mt-1 text-caption text-ink-300">{formatDateTime(notification.created_at)}</p>
          </div>
          {!notification.is_read && <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-primary" />}
        </button>
      )}
    </li>
  );
}

function CategoryBadge({
  category,
  iconOnly = false,
}: {
  category: keyof typeof CATEGORY_ICON;
  iconOnly?: boolean;
}) {
  if (iconOnly) {
    return (
      <span
        className={cn(
          "flex h-9 w-9 shrink-0 items-center justify-center rounded-full",
          CATEGORY_ACCENT_CLASSES[category]
        )}
      >
        {CATEGORY_ICON[category]}
      </span>
    );
  }
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-caption font-semibold",
        CATEGORY_ACCENT_CLASSES[category]
      )}
    >
      {CATEGORY_ICON[category]}
    </span>
  );
}
