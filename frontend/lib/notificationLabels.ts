import type { CampaignCategory, NotificationItem } from "@/lib/api";
import { formatToman } from "@/lib/format";

/** Persian label per broadcast category - shown as a small accent chip on rich cards, and used to pick the bell dropdown's icon/color per notification (spec: "different icon/color accent" per category). */
export const CATEGORY_LABEL: Record<CampaignCategory, string> = {
  transactional: "تراکنشی و امنیتی",
  promotional: "تشویقی و تخفیف",
  announcement: "اطلاعیه",
};

/** Icon-circle background/text color per category - kept to existing design-system colors (primary/warning/accent), no new tokens. */
export const CATEGORY_ACCENT_CLASSES: Record<CampaignCategory, string> = {
  transactional: "bg-primary-light text-primary-dark",
  promotional: "bg-warning/10 text-warning",
  announcement: "bg-accent/10 text-accent",
};

/**
 * Every automatic/system notification (`campaign` is `null`) is inherently
 * transactional in nature (OTP, payment, ticket updates) - never subject
 * to the marketing opt-out, same rule as the backend. Only rows fanned out
 * from an admin campaign carry a real `category`.
 */
export function categoryOf(notification: NotificationItem): CampaignCategory {
  return notification.campaign?.category ?? "transactional";
}

/**
 * Known customer-facing pages an admin can pick as a campaign's CTA
 * target - spec's frontend ask: "let the admin pick from a short list of
 * known app pages... don't require typing a raw URL." Deliberately just
 * the customer app's own routes (see `lib/navigation.tsx`'s `mainNavItems`
 * + the notification settings page) - a broadcast's CTA has no business
 * linking into `/admin/*`.
 */
export const CTA_LINK_OPTIONS: { label: string; value: string }[] = [
  { label: "داشبورد", value: "/dashboard" },
  { label: "قبض‌های من", value: "/bills" },
  { label: "خرید سریع برق", value: "/purchase" },
  { label: "کیف پول", value: "/wallet" },
  { label: "فاکتورها", value: "/invoices" },
  { label: "تراکنش‌ها", value: "/transactions" },
  { label: "پشتیبانی", value: "/support" },
  { label: "تنظیمات اعلان‌ها", value: "/notification-settings" },
];

/**
 * Renders a Persian title + short body for a notification, from its
 * `template_key` + `payload` - mirrors the (English) messages each
 * backend module hardcodes at send time (see notifications/service.py's
 * call sites), since the backend doesn't ship a translated message string.
 */
export function describeNotification(notification: NotificationItem): { title: string; body: string } {
  const { template_key, payload } = notification;

  switch (template_key) {
    case "otp_login":
      return { title: "ورود به حساب کاربری", body: "کد یکبارمصرف ورود برای شما ارسال شد." };
    case "otp_password_reset":
      return { title: "بازنشانی رمز عبور", body: "کد یکبارمصرف بازنشانی رمز عبور برای شما ارسال شد." };
    case "wallet_deposit_success":
      return {
        title: "واریز به کیف پول",
        body: payload.amount ? `واریز به مبلغ ${formatToman(payload.amount)} با موفقیت انجام شد.` : "واریز کیف پول با موفقیت انجام شد.",
      };
    case "order_payment_success":
      return {
        title: "پرداخت خرید برق",
        body: payload.amount ? `پرداخت به مبلغ ${formatToman(payload.amount)} با موفقیت انجام شد.` : "پرداخت خرید برق با موفقیت انجام شد.",
      };
    case "wallet_withdrawal_approved":
      return {
        title: "تایید درخواست برداشت",
        body: payload.amount ? `درخواست برداشت به مبلغ ${formatToman(payload.amount)} تایید شد.` : "درخواست برداشت شما تایید شد.",
      };
    case "ticket_status_changed":
      return {
        title: "بروزرسانی درخواست پشتیبانی",
        body: "وضعیت یکی از درخواست‌های پشتیبانی شما تغییر کرد.",
      };
    case "campaign":
      return {
        title: payload.title ?? "اعلان جدید",
        body: payload.body ?? "",
      };
    default:
      return { title: "اعلان جدید", body: "" };
  }
}
