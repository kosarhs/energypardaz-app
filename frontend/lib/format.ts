/**
 * Persian (fa-IR) number/date formatting helpers. `Intl` with the `fa-IR`
 * locale gives Persian digits, Persian thousands separators, AND the
 * Jalali (Persian) calendar for dates automatically - no extra
 * calendar-conversion library needed.
 */

export function formatNumber(value: string | number): string {
  const num = typeof value === "string" ? Number(value) : value;
  return num.toLocaleString("fa-IR");
}

export function formatToman(value: string | number): string {
  return `${formatNumber(value)} تومان`;
}

/** "2026-07" -> "تیر ۱۴۰۵" (full Jalali month + year). */
export function formatMonthPeriod(period: string): string {
  const [year, month] = period.split("-").map(Number);
  return new Intl.DateTimeFormat("fa-IR", { year: "numeric", month: "long" }).format(new Date(year, month - 1, 1));
}

/** "2026-07" -> "تیر" - short form for tight chart axis labels. */
export function formatMonthShort(period: string): string {
  const [year, month] = period.split("-").map(Number);
  return new Intl.DateTimeFormat("fa-IR", { month: "short" }).format(new Date(year, month - 1, 1));
}

/** ISO datetime -> e.g. "۲۶ تیر ۱۴۰۵، ۱۴:۲۹". */
export function formatDateTime(iso: string): string {
  return new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));
}

/** ISO date/datetime -> e.g. "۲۶ تیر ۱۴۰۵". */
export function formatDate(iso: string): string {
  return new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium" }).format(new Date(iso));
}
