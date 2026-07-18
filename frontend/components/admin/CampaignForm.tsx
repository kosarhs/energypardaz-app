"use client";

import { useEffect, useRef, useState } from "react";
import { Eye, ImagePlus, Loader2, Search, UserRound, X } from "lucide-react";

import { NotificationCard } from "@/components/notifications/NotificationCard";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import {
  type AdminUser,
  ApiError,
  type CampaignCategory,
  type CampaignTargetType,
  createCampaign,
  getAdminUsers,
  type Me,
  type NotificationCampaign,
  uploadCampaignImage,
  type UserRole,
} from "@/lib/api";
import { CAMPAIGN_CHANNEL_LABEL, CAMPAIGN_TARGET_TYPE_LABEL, ROLE_LABEL } from "@/lib/adminLabels";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { CATEGORY_LABEL, CTA_LINK_OPTIONS } from "@/lib/notificationLabels";
import { CUSTOMER_ROLES } from "@/lib/roles";

const CATEGORY_OPTIONS: CampaignCategory[] = ["promotional", "announcement", "transactional"];
const CHANNEL_OPTIONS = ["in_app", "sms", "push"];
const TARGET_TYPE_OPTIONS: CampaignTargetType[] = ["single_user", "by_role", "all_users"];

function toIsoOrNull(datetimeLocalValue: string): string | null {
  if (!datetimeLocalValue) return null;
  const date = new Date(datetimeLocalValue);
  if (Number.isNaN(date.getTime())) return null;
  return date.toISOString();
}

export function CampaignForm({
  currentAdmin,
  onCreated,
  onCancel,
}: {
  /** Used for the "انتخاب خودم" shortcut so an admin can safely target only their own account while testing. */
  currentAdmin: Me;
  onCreated: (campaign: NotificationCampaign) => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [category, setCategory] = useState<CampaignCategory>("promotional");

  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [imageUploading, setImageUploading] = useState(false);
  const [imageError, setImageError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [ctaLabel, setCtaLabel] = useState("");
  const [ctaLink, setCtaLink] = useState("");

  const [channels, setChannels] = useState<string[]>(["in_app"]);

  const [targetType, setTargetType] = useState<CampaignTargetType>("single_user");
  const [targetRole, setTargetRole] = useState<UserRole>("customer");
  const [userSearch, setUserSearch] = useState("");
  const [userResults, setUserResults] = useState<AdminUser[]>([]);
  const [userSearchLoading, setUserSearchLoading] = useState(false);
  const [selectedUser, setSelectedUser] = useState<AdminUser | null>(null);

  const [scheduledAt, setScheduledAt] = useState("");
  const [expiresAt, setExpiresAt] = useState("");

  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [showLivePreview, setShowLivePreview] = useState(false);

  function selectMyself() {
    setTargetType("single_user");
    setSelectedUser({
      id: currentAdmin.id,
      phone_number: currentAdmin.phone_number,
      username: currentAdmin.username,
      national_id_or_reg: currentAdmin.national_id_or_reg,
      full_name: currentAdmin.full_name,
      company_name: currentAdmin.company_name,
      role: currentAdmin.role,
      department_id: currentAdmin.department_id,
      is_active: currentAdmin.is_active,
      has_password: currentAdmin.has_password,
      created_at: currentAdmin.created_at,
      updated_at: currentAdmin.updated_at,
    });
    setUserSearch("");
    setUserResults([]);
  }

  const previewExpired = (() => {
    if (!expiresAt) return false;
    const date = new Date(expiresAt);
    return !Number.isNaN(date.getTime()) && date.getTime() < Date.now();
  })();

  // Debounced admin-user search for the "single_user" target picker.
  useEffect(() => {
    if (targetType !== "single_user" || selectedUser || userSearch.trim().length < 2) {
      setUserResults([]);
      return;
    }
    const token = getAccessToken();
    if (!token) return;

    let cancelled = false;
    setUserSearchLoading(true);
    const timer = setTimeout(() => {
      getAdminUsers(token, { search: userSearch.trim() })
        .then((res) => {
          if (!cancelled) setUserResults(res.slice(0, 8));
        })
        .catch(() => {
          if (!cancelled) setUserResults([]);
        })
        .finally(() => {
          if (!cancelled) setUserSearchLoading(false);
        });
    }, 300);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [targetType, userSearch, selectedUser]);

  function toggleChannel(channel: string) {
    setChannels((prev) => (prev.includes(channel) ? prev.filter((c) => c !== channel) : [...prev, channel]));
  }

  async function handleImageChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const token = getAccessToken();
    if (!token) return;

    setImageError(null);
    setImageUploading(true);
    try {
      const { url } = await uploadCampaignImage(token, file);
      setImageUrl(url);
    } catch (err) {
      setImageError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setImageUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  function clearImage() {
    setImageUrl(null);
    setImageError(null);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);

    if (!title.trim() || !body.trim()) {
      setFormError("عنوان و متن پیام الزامی هستند.");
      return;
    }
    if (channels.length === 0) {
      setFormError("حداقل یک کانال ارسال را انتخاب کنید.");
      return;
    }
    if ((ctaLabel.trim() && !ctaLink) || (!ctaLabel.trim() && ctaLink)) {
      setFormError("برای افزودن دکمه CTA، هم متن دکمه و هم صفحه مقصد را مشخص کنید.");
      return;
    }
    let targetValue: string | null = null;
    if (targetType === "by_role") {
      targetValue = targetRole;
    } else if (targetType === "single_user") {
      if (!selectedUser) {
        setFormError("یک کاربر مشخص را از نتایج جست‌وجو انتخاب کنید.");
        return;
      }
      targetValue = selectedUser.id;
    }

    const token = getAccessToken();
    if (!token) return;

    setSubmitting(true);
    try {
      const created = await createCampaign(token, {
        title: title.trim(),
        body: body.trim(),
        category,
        image_url: imageUrl,
        cta_label: ctaLabel.trim() || null,
        cta_link: ctaLink || null,
        channels,
        target_type: targetType,
        target_value: targetValue,
        scheduled_at: toIsoOrNull(scheduledAt),
        expires_at: toIsoOrNull(expiresAt),
      });
      onCreated(created);
    } catch (err) {
      setFormError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-5">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Input label="عنوان اعلان" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} />
        <div className="flex flex-col gap-1.5">
          <label className="text-body-sm font-medium text-ink-700">دسته‌بندی</label>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value as CampaignCategory)}
            className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
          >
            {CATEGORY_OPTIONS.map((c) => (
              <option key={c} value={c}>
                {CATEGORY_LABEL[c]}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <label className="text-body-sm font-medium text-ink-700">متن پیام</label>
        <textarea
          value={body}
          onChange={(e) => setBody(e.target.value)}
          rows={3}
          className="rounded-xl border border-border bg-surface px-4 py-2.5 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
        />
      </div>

      <div className="flex flex-col gap-1.5">
        <label className="text-body-sm font-medium text-ink-700">تصویر بنر (اختیاری)</label>
        {imageUrl ? (
          <div className="relative w-full max-w-xs overflow-hidden rounded-xl border border-border">
            {/* eslint-disable-next-line @next/next/no-img-element -- freshly-uploaded banner, previewed immediately after upload. */}
            <img src={imageUrl} alt="پیش‌نمایش بنر" className="h-28 w-full object-cover" />
            <button
              type="button"
              onClick={clearImage}
              aria-label="حذف تصویر"
              className="absolute left-2 top-2 flex h-7 w-7 items-center justify-center rounded-full bg-ink-900/60 text-white hover:bg-ink-900/80"
            >
              <X size={14} />
            </button>
          </div>
        ) : (
          <label className="flex w-full max-w-xs cursor-pointer flex-col items-center gap-2 rounded-xl border border-dashed border-border bg-background px-4 py-6 text-center text-body-sm text-ink-500 transition-colors hover:border-primary-300 hover:bg-primary-light/30">
            {imageUploading ? <Loader2 size={20} className="animate-spin" /> : <ImagePlus size={20} />}
            {imageUploading ? "در حال آپلود..." : "برای انتخاب تصویر کلیک کنید"}
            <input
              ref={fileInputRef}
              type="file"
              accept="image/png,image/jpeg,image/gif,image/webp"
              onChange={handleImageChange}
              disabled={imageUploading}
              className="hidden"
            />
          </label>
        )}
        {imageError && <p className="text-caption text-danger">{imageError}</p>}
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Input
          label="متن دکمه CTA (اختیاری)"
          value={ctaLabel}
          onChange={(e) => setCtaLabel(e.target.value)}
          maxLength={100}
          placeholder="مثلاً: استفاده از تخفیف"
        />
        <div className="flex flex-col gap-1.5">
          <label className="text-body-sm font-medium text-ink-700">صفحه مقصد دکمه (اختیاری)</label>
          <select
            value={ctaLink}
            onChange={(e) => setCtaLink(e.target.value)}
            className="h-11 rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
          >
            <option value="">بدون صفحه مقصد</option>
            {CTA_LINK_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <label className="text-body-sm font-medium text-ink-700">کانال‌های ارسال</label>
        <div className="flex flex-wrap gap-3">
          {CHANNEL_OPTIONS.map((channel) => (
            <label
              key={channel}
              className="flex items-center gap-2 rounded-xl border border-border bg-surface px-4 py-2.5 text-body-sm text-ink-700"
            >
              <input
                type="checkbox"
                checked={channels.includes(channel)}
                onChange={() => toggleChannel(channel)}
                className="h-4 w-4 accent-primary"
              />
              {CAMPAIGN_CHANNEL_LABEL[channel]}
            </label>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-3 rounded-xl border border-border p-4">
        <label className="text-body-sm font-medium text-ink-700">مخاطبان کمپین</label>
        <div className="flex flex-wrap gap-3">
          {TARGET_TYPE_OPTIONS.map((t) => (
            <label key={t} className="flex items-center gap-2 text-body-sm text-ink-700">
              <input
                type="radio"
                name="target_type"
                checked={targetType === t}
                onChange={() => {
                  setTargetType(t);
                  setSelectedUser(null);
                  setUserSearch("");
                }}
                className="h-4 w-4 accent-primary"
              />
              {CAMPAIGN_TARGET_TYPE_LABEL[t]}
            </label>
          ))}
        </div>

        {targetType === "by_role" && (
          <select
            value={targetRole}
            onChange={(e) => setTargetRole(e.target.value as UserRole)}
            className="h-11 max-w-xs rounded-xl border border-border bg-surface px-4 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
          >
            {CUSTOMER_ROLES.map((role) => (
              <option key={role} value={role}>
                {ROLE_LABEL[role]}
              </option>
            ))}
          </select>
        )}

        {targetType === "single_user" && (
          <div className="flex flex-col gap-2">
            <p className="text-caption text-ink-500">
              برای آزمایش بدون ارسال به مشتریان واقعی، «انتخاب خودم» را بزنید یا یک کاربر آزمایشی (مثل{" "}
              <span className="font-semibold text-ink-700">testuser1</span>) را جست‌وجو کنید.
            </p>
            {selectedUser ? (
              <div className="flex max-w-sm items-center justify-between rounded-xl bg-primary-light px-4 py-2.5">
                <div className="text-body-sm">
                  <p className="font-semibold text-primary-dark">
                    {selectedUser.full_name || selectedUser.username || selectedUser.phone_number}
                  </p>
                  <p className="text-caption text-ink-500">{selectedUser.phone_number}</p>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setSelectedUser(null);
                    setUserSearch("");
                  }}
                >
                  تغییر
                </Button>
              </div>
            ) : (
              <>
                <Button type="button" variant="outline" size="sm" className="w-fit gap-2" onClick={selectMyself}>
                  <UserRound size={14} />
                  انتخاب خودم ({currentAdmin.username || currentAdmin.phone_number})
                </Button>
                <div className="relative max-w-sm">
                  <Search className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-ink-300" size={16} />
                  <input
                    type="text"
                    value={userSearch}
                    onChange={(e) => setUserSearch(e.target.value)}
                    placeholder="جست‌وجو با نام، نام کاربری یا شماره موبایل..."
                    className="h-11 w-full rounded-xl border border-border bg-surface px-4 pr-9 text-body text-ink-900 outline-none transition-colors duration-150 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
                  />
                  {(userSearchLoading || userResults.length > 0) && (
                    <div className="absolute z-10 mt-1 w-full overflow-hidden rounded-xl border border-border bg-surface shadow-card-hover">
                      {userSearchLoading ? (
                        <p className="p-3 text-caption text-ink-500">در حال جست‌وجو...</p>
                      ) : (
                        userResults.map((u) => (
                          <button
                            key={u.id}
                            type="button"
                            onClick={() => {
                              setSelectedUser(u);
                              setUserResults([]);
                            }}
                            className="flex w-full flex-col px-4 py-2.5 text-right text-body-sm hover:bg-primary-light/50"
                          >
                            <span className="font-medium text-ink-900">{u.full_name || u.username || "بدون نام"}</span>
                            <span className="text-caption text-ink-500">
                              {u.phone_number} · {ROLE_LABEL[u.role]}
                            </span>
                          </button>
                        ))
                      )}
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        )}

        {targetType === "all_users" && (
          <p className="rounded-xl bg-warning/10 px-4 py-2.5 text-caption text-warning">
            هشدار: این گزینه برای همه کاربران فعال ارسال می‌کند. برای آزمایش از «یک کاربر خاص» استفاده کنید.
          </p>
        )}
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Input
          label="زمان‌بندی ارسال (اختیاری)"
          type="datetime-local"
          value={scheduledAt}
          onChange={(e) => setScheduledAt(e.target.value)}
          hint="در صورت خالی‌گذاشتن، بلافاصله پس از تایید ارسال می‌شود."
        />
        <Input
          label="تاریخ انقضا (اختیاری)"
          type="datetime-local"
          value={expiresAt}
          onChange={(e) => setExpiresAt(e.target.value)}
          hint="پس از این زمان، دکمه CTA غیرفعال نمایش داده می‌شود."
        />
      </div>

      {formError && <p className="text-body-sm text-danger">{formError}</p>}

      {showLivePreview && (
        <div className="flex flex-col gap-3 rounded-xl border border-border bg-background p-4">
          <p className="text-body-sm font-semibold text-ink-900">پیش‌نمایش زنده (همان کارت اعلان کاربر)</p>
          <div className="max-w-sm rounded-2xl border border-border bg-surface p-3 shadow-card">
            <NotificationCard
              category={category}
              title={title.trim() || "عنوان اعلان"}
              body={body.trim() || "متن پیام اینجا نمایش داده می‌شود."}
              imageUrl={imageUrl}
              ctaLabel={ctaLabel.trim() || null}
              ctaLink={ctaLink || null}
              expired={previewExpired}
              timestamp="اکنون"
            />
          </div>
          <p className="text-caption text-ink-500">
            برای کارت غنی (بنر + دکمه)، تصویر بنر، متن دکمه و صفحه مقصد را همزمان پر کنید.
          </p>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={submitting || imageUploading} className="gap-2">
          {submitting ? "در حال ذخیره..." : "ذخیره به‌عنوان پیش‌نویس"}
        </Button>
        <Button
          type="button"
          variant="outline"
          className="gap-2"
          onClick={() => setShowLivePreview((v) => !v)}
        >
          <Eye size={16} />
          {showLivePreview ? "بستن پیش‌نمایش" : "پیش‌نمایش"}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          انصراف
        </Button>
      </div>
    </form>
  );
}
