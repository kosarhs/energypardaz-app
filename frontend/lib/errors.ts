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
};

const GENERIC_FALLBACK = "مشکلی رخ داد. لطفاً دوباره تلاش کنید.";

export function toPersianMessage(message: string | undefined | null): string {
  if (!message) return GENERIC_FALLBACK;
  return KNOWN_MESSAGES[message] ?? GENERIC_FALLBACK;
}
