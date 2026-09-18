/**
 * The backend's error messages (`detail` field) are in English, since that's
 * an internal/developer-facing detail. This translates the handful of
 * errors a real user can actually run into on the login/profile screens
 * into plain Persian, so nobody ever sees a raw English technical message.
 * Anything not in this list falls back to a generic, friendly message.
 */

const KNOWN_MESSAGES: Record<string, string> = {
  "Invalid or expired verification code.": "کد وارد شده اشتباه یا منقضی شده است.",
  "Invalid or expired reset code.": "کد بازیابی اشتباه یا منقضی شده است.",
  "Invalid username or password.": "نام کاربری یا رمز عبور اشتباه است.",
  "This account has been deactivated.": "این حساب کاربری غیرفعال شده است.",
  "Too many requests. Please wait a bit before trying again.":
    "تعداد درخواست‌ها بیش از حد مجاز است. چند دقیقه صبر کنید و دوباره تلاش کنید.",
  "Current password is incorrect.": "رمز عبور فعلی اشتباه است.",
  "That username is already taken by another account.": "این نام کاربری قبلاً توسط شخص دیگری استفاده شده است.",
  "Phone number must be 10-15 digits, optionally starting with +":
    "شماره موبایل باید بین ۱۰ تا ۱۵ رقم باشد (می‌تواند با + شروع شود).",
  "Not authenticated.": "برای این کار باید وارد حساب کاربری شوید.",
  "User not found or inactive.": "کاربر یافت نشد یا این حساب غیرفعال است.",
  "Bill not found.": "قبض مورد نظر یافت نشد.",
  "Order not found.": "سفارش مورد نظر یافت نشد.",
  "At least one of off_peak_kwh, mid_peak_kwh, or peak_kwh must be greater than zero.":
    "حداقل یکی از مقادیر مصرف باید بزرگ‌تر از صفر باشد.",
  "period_end cannot be before period_start.": "تاریخ پایان نمی‌تواند قبل از تاریخ شروع باشد.",
  "Pricing configuration is missing. Please contact support.": "پیکربندی قیمت‌گذاری یافت نشد. با پشتیبانی تماس بگیرید.",
  "This field cannot be empty.": "این فیلد نمی‌تواند خالی باشد.",
  "Withdrawal amount exceeds available wallet balance.": "مبلغ برداشت بیشتر از موجودی کیف پول است.",
  "Wallet transaction not found.": "تراکنش کیف پول یافت نشد.",
  "Invoice not found.": "فاکتور مورد نظر یافت نشد.",
  "Provide either order_id (to invoice an existing order) or amount (for a manual proforma).":
    "یک سفارش را انتخاب کنید یا مبلغ دلخواه را وارد کنید.",
  "Ticket not found.": "درخواست پشتیبانی یافت نشد.",
  "You do not have permission to perform this action.": "شما اجازه انجام این عملیات را ندارید.",
  "User not found.": "کاربر مورد نظر یافت نشد.",
  "Only super_admin can change a user's role.": "فقط مدیر کل می‌تواند نقش کاربر را تغییر دهد.",
  "department_id can only be set for support_agent or dept_admin users.":
    "بخش فقط برای کارشناسان پشتیبانی یا مدیران بخش قابل تنظیم است.",
  "Department not found.": "بخش مورد نظر یافت نشد.",
  "A department with this name already exists.": "بخشی با این نام از قبل وجود دارد.",
  "Cannot reassign a closed ticket.": "امکان ارجاع مجدد درخواست بسته‌شده وجود ندارد.",
  "Wallet withdrawal not found.": "درخواست برداشت یافت نشد.",
  "Only image files are allowed.": "فقط فایل‌های تصویری مجاز هستند.",
  "Unsupported image extension. Allowed: ['.gif', '.jpeg', '.jpg', '.png', '.webp'].":
    "فرمت تصویر پشتیبانی نمی‌شود. فرمت‌های مجاز: PNG، JPG، GIF، WEBP.",
  "Image must be smaller than 5MB.": "حجم تصویر باید کمتر از ۵ مگابایت باشد.",
  "Campaign not found.": "کمپین مورد نظر یافت نشد.",
  "Target user not found.": "کاربر انتخاب‌شده یافت نشد.",
  "target_value must be a valid user id.": "شناسه کاربر نامعتبر است.",
  "Unable to send verification code. Please try again in a moment.":
    "ارسال پیامک کد تأیید با مشکل مواجه شد. لطفاً چند لحظه دیگر دوباره تلاش کنید.",
  "Unable to start the payment. Please try again in a moment.":
    "شروع فرآیند پرداخت با مشکل مواجه شد. لطفاً چند لحظه دیگر دوباره تلاش کنید.",
  "Not found.": "مورد درخواستی یافت نشد.",
  "Not Found": "مورد درخواستی یافت نشد.",
  "Credit account not found.": "حساب اعتباری یافت نشد.",
  "Credit limit exceeded.": "سقف اعتبار کافی نیست.",
};

const GENERIC_FALLBACK = "مشکلی رخ داد. لطفاً دوباره تلاش کنید.";

const PERSIAN_CHAR = /[\u0600-\u06FF]/;

export function toPersianMessage(message: string | undefined | null): string {
  if (!message) return GENERIC_FALLBACK;
  const exact = KNOWN_MESSAGES[message];
  if (exact) return exact;
  if (PERSIAN_CHAR.test(message)) return message;

  const lower = message.toLowerCase();
  if (lower.includes("bill not found")) return KNOWN_MESSAGES["Bill not found."];
  if (lower.includes("order not found")) return KNOWN_MESSAGES["Order not found."];
  if (lower.includes("credit account") && lower.includes("not found")) {
    return KNOWN_MESSAGES["Credit account not found."];
  }
  if (lower.includes("credit limit")) return KNOWN_MESSAGES["Credit limit exceeded."];
  if (lower.includes("pending") && lower.includes("credit")) {
    return "یک درخواست اعتبار در حال بررسی دارید.";
  }
  if (lower.includes("unable to start the payment")) {
    return KNOWN_MESSAGES["Unable to start the payment. Please try again in a moment."];
  }

  return GENERIC_FALLBACK;
}

export function formatApiError(status: number, message: string | undefined | null): string {
  const mapped = toPersianMessage(message);
  if (mapped !== GENERIC_FALLBACK) return mapped;
  if (message && message.trim()) return `خطای ${status}: ${message}`;
  return `خطای ${status}: ${GENERIC_FALLBACK}`;
}
