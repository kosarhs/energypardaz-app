"use client";

/**
 * JalaliDatePicker — Jalali (Shamsi/Persian) date picker for the purchase form.
 *
 * Interface contract (important for backend compatibility):
 * - `value`    : Gregorian "YYYY-MM-DD" string (or "") — exactly what the
 *                backend's `period_start`/`period_end` fields expect.
 * - `onChange` : called with a Gregorian "YYYY-MM-DD" string every time the
 *                user confirms a new date. The caller's state never sees
 *                Jalali values — they stay internal to this component.
 *
 * Conversion is done entirely client-side with jalaali-js so the backend,
 * database schema, and API types need no changes at all.
 *
 * Timezone safety: toJalaali/toGregorian work on plain year/month/day
 * integers — no Date object, no UTC conversion — so there is no
 * off-by-one-day risk from timezone offsets.
 */

import { useEffect, useRef, useState } from "react";
import {
  toJalaali,
  toGregorian,
  jalaaliMonthLength,
} from "jalaali-js";
import { ChevronDown } from "lucide-react";

import { cn } from "@/lib/cn";

// ─── Constants ────────────────────────────────────────────────────────────────

const JALALI_MONTH_NAMES = [
  "فروردین",  "اردیبهشت", "خرداد",
  "تیر",      "مرداد",    "شهریور",
  "مهر",      "آبان",     "آذر",
  "دی",       "بهمن",     "اسفند",
];

// Covers Gregorian 2016–2032, enough for purchase period selection.
const YEAR_OPTIONS = Array.from({ length: 16 }, (_, i) => 1395 + i);

// ─── Helpers ──────────────────────────────────────────────────────────────────

/** Converts a single ASCII digit to its Persian (Eastern Arabic) equivalent. */
function toFarsiDigits(value: number | string): string {
  return String(value).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[+d]);
}

function pad2(n: number): string {
  return String(n).padStart(2, "0");
}

/**
 * Parses a Gregorian ISO string ("YYYY-MM-DD") into Jalali parts.
 * Returns null for empty or malformed strings.
 */
function parseGregorian(iso: string): { jy: number; jm: number; jd: number } | null {
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return null;
  const [gy, gm, gd] = iso.split("-").map(Number);
  return toJalaali(gy, gm, gd);
}

/**
 * Converts Jalali year/month/day to a Gregorian "YYYY-MM-DD" string.
 * No Date object is constructed, so no timezone offset applies.
 */
function buildGregorianIso(jy: number, jm: number, jd: number): string {
  const { gy, gm, gd } = toGregorian(jy, jm, jd);
  return `${gy}-${pad2(gm)}-${pad2(gd)}`;
}

/** Returns today's date as local Jalali parts (not UTC). */
function todayJalali(): { jy: number; jm: number; jd: number } {
  const now = new Date();
  // Use local getFullYear/Month/Date (not UTC) to avoid timezone drift.
  return toJalaali(now.getFullYear(), now.getMonth() + 1, now.getDate());
}

// ─── Component ────────────────────────────────────────────────────────────────

export interface JalaliDatePickerProps {
  label?: string;
  /** Gregorian "YYYY-MM-DD" (or ""). This is the value passed to/from the API. */
  value: string;
  /** Called with a Gregorian "YYYY-MM-DD" string whenever the user picks a date. */
  onChange: (gregorianIso: string) => void;
}

export function JalaliDatePicker({ label, value, onChange }: JalaliDatePickerProps) {
  const [open, setOpen] = useState(false);
  const wrapperRef = useRef<HTMLDivElement>(null);

  // Derive initial Jalali state from the Gregorian `value` prop, or fall
  // back to today if the string is empty/invalid on first render.
  const initialJ = parseGregorian(value) ?? todayJalali();
  const [jy, setJy] = useState(initialJ.jy);
  const [jm, setJm] = useState(initialJ.jm);
  const [jd, setJd] = useState(initialJ.jd);

  // Keep picker knobs in sync when the parent changes `value` externally
  // (e.g. a reset, or the other date field updating a shared bound).
  useEffect(() => {
    const parsed = parseGregorian(value);
    if (parsed) {
      setJy(parsed.jy);
      setJm(parsed.jm);
      setJd(parsed.jd);
    }
  }, [value]);

  // Close the panel when the user clicks outside the widget.
  useEffect(() => {
    if (!open) return;
    function handleOutsideClick(e: MouseEvent) {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, [open]);

  const totalDays = jalaaliMonthLength(jy, jm);

  /**
   * Central update function: clamps the day so it never exceeds the new
   * month/year's length, then immediately converts to Gregorian and calls
   * onChange — the parent state always holds a valid Gregorian ISO string.
   */
  function emit(newJy: number, newJm: number, newJd: number) {
    const safeJd = Math.min(newJd, jalaaliMonthLength(newJy, newJm));
    setJy(newJy);
    setJm(newJm);
    setJd(safeJd);
    // ← This is where Jalali → Gregorian conversion happens.
    onChange(buildGregorianIso(newJy, newJm, safeJd));
  }

  // The Jalali display string shown on the trigger button, e.g. "۱۴۰۵/۰۶/۱۳".
  const parsedForDisplay = parseGregorian(value);
  const displayText = parsedForDisplay
    ? `${toFarsiDigits(parsedForDisplay.jy)}/${toFarsiDigits(pad2(parsedForDisplay.jm))}/${toFarsiDigits(pad2(parsedForDisplay.jd))}`
    : "انتخاب تاریخ";

  const selectClass =
    "h-10 w-full rounded-xl border border-border bg-surface px-2 text-center text-body text-ink-900 " +
    "outline-none transition-colors duration-150 " +
    "focus:border-primary-400 focus:ring-2 focus:ring-primary-100";

  return (
    <div className="relative flex flex-col gap-1.5" ref={wrapperRef}>
      {/* Label */}
      {label && (
        <span className="text-body-sm font-medium text-ink-700">{label}</span>
      )}

      {/* Trigger button — mimics the Input component's visual style */}
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="listbox"
        aria-expanded={open}
        className={cn(
          "flex h-11 w-full items-center justify-between rounded-xl border border-border bg-surface px-4 text-body",
          "outline-none transition-colors duration-150",
          "focus:border-primary-400 focus:ring-2 focus:ring-primary-100",
          open && "border-primary-400 ring-2 ring-primary-100",
          parsedForDisplay ? "text-ink-900" : "text-ink-300"
        )}
      >
        <span>{displayText}</span>
        <ChevronDown
          size={16}
          className={cn(
            "shrink-0 text-ink-500 transition-transform duration-150",
            open && "rotate-180"
          )}
        />
      </button>

      {/* Dropdown panel */}
      {open && (
        <div
          role="dialog"
          aria-label="انتخاب تاریخ شمسی"
          className="absolute top-full z-50 mt-1 w-full min-w-[240px] rounded-2xl border border-border bg-surface p-4 shadow-card-hover"
        >
          <div className="grid grid-cols-3 gap-2">
            {/* ── Year ── */}
            <div className="flex flex-col gap-1">
              <span className="text-center text-caption text-ink-500">سال</span>
              <select
                value={jy}
                onChange={(e) => emit(Number(e.target.value), jm, jd)}
                className={selectClass}
                dir="rtl"
                aria-label="سال"
              >
                {YEAR_OPTIONS.map((y) => (
                  <option key={y} value={y}>
                    {toFarsiDigits(y)}
                  </option>
                ))}
              </select>
            </div>

            {/* ── Month ── */}
            <div className="flex flex-col gap-1">
              <span className="text-center text-caption text-ink-500">ماه</span>
              <select
                value={jm}
                onChange={(e) => emit(jy, Number(e.target.value), jd)}
                className={selectClass}
                dir="rtl"
                aria-label="ماه"
              >
                {JALALI_MONTH_NAMES.map((name, i) => (
                  <option key={i + 1} value={i + 1}>
                    {name}
                  </option>
                ))}
              </select>
            </div>

            {/* ── Day ── */}
            <div className="flex flex-col gap-1">
              <span className="text-center text-caption text-ink-500">روز</span>
              <select
                value={jd}
                onChange={(e) => emit(jy, jm, Number(e.target.value))}
                className={selectClass}
                dir="rtl"
                aria-label="روز"
              >
                {Array.from({ length: totalDays }, (_, i) => i + 1).map((d) => (
                  <option key={d} value={d}>
                    {toFarsiDigits(d)}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Close button */}
          <button
            type="button"
            onClick={() => setOpen(false)}
            className="mt-3 h-9 w-full rounded-xl bg-primary-light text-body-sm font-medium text-primary-dark transition-colors hover:bg-primary-200"
          >
            بستن
          </button>
        </div>
      )}
    </div>
  );
}
