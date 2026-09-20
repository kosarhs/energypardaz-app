import type { BadgeVariant } from "@/components/ui/Badge";
import type { CampaignStatus, CampaignTargetType, PaymentTransactionStatus, TicketPriority, TicketStatus, UserRole } from "@/lib/api";

export const ROLE_LABEL: Record<UserRole, string> = {
  customer: "مشتری",
  org_staff: "کارمند سازمان",
  org_approver: "تاییدکننده سازمان",
  support_agent: "کارشناس پشتیبانی",
  dept_admin: "مدیر بخش",
  super_admin: "مدیر کل",
};

/** Roles a department can be assigned TO (mirrors backend's `STAFF_ROLES_FOR_DEPARTMENT` in `admin/router.py`) - deliberately excludes `super_admin`, who isn't scoped to any single department. Not to be confused with `lib/roles.ts`'s `STAFF_ROLES`, which is "every role that gets the staff/admin app at all". */
export const DEPARTMENT_ASSIGNABLE_ROLES: UserRole[] = ["support_agent", "dept_admin"];

export const TICKET_STATUS_LABEL: Record<TicketStatus, string> = {
  open: "باز",
  in_review: "در حال بررسی",
  assigned: "ارجاع‌شده",
  closed: "بسته‌شده",
};

export const TICKET_STATUS_BADGE: Record<TicketStatus, BadgeVariant> = {
  open: "warning",
  in_review: "primary",
  assigned: "primary",
  closed: "neutral",
};

export const TICKET_PRIORITY_LABEL: Record<TicketPriority, string> = {
  normal: "عادی",
  urgent: "فوری",
};

export const TRANSACTION_STATUS_LABEL: Record<PaymentTransactionStatus, string> = {
  pending: "در انتظار",
  success: "موفق",
  failed: "ناموفق",
};

export const TRANSACTION_STATUS_BADGE: Record<PaymentTransactionStatus, BadgeVariant> = {
  pending: "warning",
  success: "success",
  failed: "danger",
};

export const RELATED_TYPE_LABEL: Record<"wallet_topup" | "order_payment", string> = {
  wallet_topup: "شارژ کیف پول",
  order_payment: "پرداخت سفارش",
};

/** Persian labels for the three known `pricing_config` keys - any other key falls back to showing the raw key. */
export const PRICING_KEY_LABEL: Record<string, string> = {
  rate_off_peak: "نرخ ساعات کم‌مصرف (Off-Peak)",
  rate_mid_peak: "نرخ ساعات میان‌مصرف (Mid-Peak)",
  rate_peak: "نرخ ساعات پرمصرف (Peak)",
  rate_green: "نرخ برق سبز (Green)",
  rate_uninterruptible: "نرخ برق قطع نشو (Uninterruptible)",
};

export const CAMPAIGN_STATUS_LABEL: Record<CampaignStatus, string> = {
  draft: "پیش‌نویس",
  scheduled: "زمان‌بندی‌شده",
  sending: "در حال ارسال",
  sent: "ارسال‌شده",
  failed: "ناموفق",
};

export const CAMPAIGN_STATUS_BADGE: Record<CampaignStatus, BadgeVariant> = {
  draft: "neutral",
  scheduled: "warning",
  sending: "primary",
  sent: "success",
  failed: "danger",
};

export const CAMPAIGN_TARGET_TYPE_LABEL: Record<CampaignTargetType, string> = {
  all_users: "همه کاربران",
  by_role: "بر اساس نقش",
  single_user: "یک کاربر خاص",
};

export const CAMPAIGN_CHANNEL_LABEL: Record<string, string> = {
  in_app: "درون‌برنامه‌ای",
  push: "اعلان Push",
  sms: "پیامک",
};
