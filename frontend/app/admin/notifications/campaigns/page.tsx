"use client";

import { useEffect, useState } from "react";
import { Eye, Plus, Send, Trash2 } from "lucide-react";

import { AdminShell } from "@/components/layout/AdminShell";
import { CampaignForm } from "@/components/admin/CampaignForm";
import { NotificationCard } from "@/components/notifications/NotificationCard";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Modal } from "@/components/ui/Modal";
import {
  ApiError,
  deleteCampaign,
  getCampaigns,
  type NotificationCampaignPreview,
  type NotificationCampaignStats,
  previewCampaign,
  sendCampaign,
} from "@/lib/api";
import {
  CAMPAIGN_STATUS_BADGE,
  CAMPAIGN_STATUS_LABEL,
  CAMPAIGN_TARGET_TYPE_LABEL,
  ROLE_LABEL,
} from "@/lib/adminLabels";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { formatDateTime, formatNumber } from "@/lib/format";
import { CATEGORY_LABEL } from "@/lib/notificationLabels";
import { AdminPermission } from "@/lib/roles";
import { useAdminGuard } from "@/lib/useAdminGuard";
import type { UserRole } from "@/lib/api";

function targetDescription(campaign: NotificationCampaignStats): string {
  if (campaign.target_type === "all_users") return CAMPAIGN_TARGET_TYPE_LABEL.all_users;
  if (campaign.target_type === "by_role") {
    const label = campaign.target_value ? ROLE_LABEL[campaign.target_value as UserRole] ?? campaign.target_value : "—";
    return `بر اساس نقش: ${label}`;
  }
  return `یک کاربر خاص (#${(campaign.target_value ?? "").slice(0, 8)})`;
}

function readStats(campaign: NotificationCampaignStats): string {
  if (campaign.recipient_count === 0) return "—";
  const rate = Math.round((campaign.read_count / campaign.recipient_count) * 100);
  return `${formatNumber(campaign.read_count)} از ${formatNumber(campaign.recipient_count)} (${formatNumber(rate)}٪)`;
}

export default function AdminNotificationCampaignsPage() {
  const { me, loading: guardLoading, error: guardError } = useAdminGuard(AdminPermission.notifications);

  const [campaigns, setCampaigns] = useState<NotificationCampaignStats[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);

  const [previewTarget, setPreviewTarget] = useState<NotificationCampaignStats | null>(null);
  const [previewData, setPreviewData] = useState<NotificationCampaignPreview | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const [sendTarget, setSendTarget] = useState<NotificationCampaignStats | null>(null);
  const [sendEstimate, setSendEstimate] = useState<number | null>(null);
  const [sendLoading, setSendLoading] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);

  const [deleteTarget, setDeleteTarget] = useState<NotificationCampaignStats | null>(null);
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  function refresh() {
    const token = getAccessToken();
    if (!token) return;
    setLoading(true);
    getCampaigns(token)
      .then((res) => setCampaigns(res))
      .catch((err) => {
        setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    if (!me) return;
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [me]);

  function openPreview(campaign: NotificationCampaignStats) {
    setPreviewTarget(campaign);
    setPreviewData(null);
    setPreviewError(null);
    setPreviewLoading(true);
    const token = getAccessToken();
    if (!token) return;
    previewCampaign(token, campaign.id)
      .then((res) => setPreviewData(res))
      .catch((err) => setPreviewError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null)))
      .finally(() => setPreviewLoading(false));
  }

  function openSendConfirm(campaign: NotificationCampaignStats) {
    setSendTarget(campaign);
    setSendEstimate(null);
    setSendError(null);
    setSendLoading(false);
    const token = getAccessToken();
    if (!token) return;
    previewCampaign(token, campaign.id)
      .then((res) => setSendEstimate(res.estimated_recipient_count))
      .catch((err) => setSendError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null)));
  }

  async function confirmSend() {
    if (!sendTarget) return;
    const token = getAccessToken();
    if (!token) return;
    setSendLoading(true);
    setSendError(null);
    try {
      await sendCampaign(token, sendTarget.id);
      setSendTarget(null);
      refresh();
    } catch (err) {
      setSendError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setSendLoading(false);
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    const token = getAccessToken();
    if (!token) return;
    setDeleteLoading(true);
    setDeleteError(null);
    try {
      await deleteCampaign(token, deleteTarget.id);
      setDeleteTarget(null);
      refresh();
    } catch (err) {
      setDeleteError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setDeleteLoading(false);
    }
  }

  if (guardLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  if (guardError || !me) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4">
        <p className="text-body text-danger">{guardError ?? "خطای نامشخص."}</p>
        <Button variant="outline" onClick={() => window.location.reload()}>
          تلاش دوباره
        </Button>
      </main>
    );
  }

  return (
    <AdminShell me={me} breadcrumb={<span>کمپین‌های اطلاع‌رسانی</span>}>
      <div className="flex flex-col gap-6">
        {showForm ? (
          <Card>
            <CardHeader
              title="کمپین جدید"
              description="پس از ذخیره، کمپین به‌صورت پیش‌نویس ذخیره می‌شود و باید جداگانه ارسال شود."
            />
            <CampaignForm
              currentAdmin={me}
              onCreated={() => {
                setShowForm(false);
                refresh();
              }}
              onCancel={() => setShowForm(false)}
            />
          </Card>
        ) : (
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-heading-2 text-ink-900">کمپین‌های اطلاع‌رسانی</h1>
              <p className="mt-1 text-body-sm text-ink-500">
                ارسال اعلان‌های تشویقی، اطلاعیه‌ها و پیام‌های گروهی به کاربران.
              </p>
            </div>
            <Button onClick={() => setShowForm(true)} className="gap-2">
              <Plus size={16} />
              کمپین جدید
            </Button>
          </div>
        )}

        <Card className="overflow-hidden p-0">
          <div className="p-6 pb-4">
            <CardHeader title={`کمپین‌ها (${campaigns?.length ?? 0})`} className="mb-0" />
          </div>
          {error && <p className="px-6 pb-4 text-body-sm text-danger">{error}</p>}
          {loading ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">در حال بارگذاری...</p>
          ) : !campaigns || campaigns.length === 0 ? (
            <p className="px-6 pb-6 text-body-sm text-ink-500">هنوز کمپینی ایجاد نشده است.</p>
          ) : (
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">عنوان</th>
                  <th className="px-6 py-3 font-medium">دسته‌بندی</th>
                  <th className="px-6 py-3 font-medium">مخاطبان</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                  <th className="px-6 py-3 font-medium">زمان‌بندی</th>
                  <th className="px-6 py-3 font-medium">گیرندگان</th>
                  <th className="px-6 py-3 font-medium">خوانده‌شده</th>
                  <th className="px-6 py-3 font-medium">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {campaigns.map((campaign) => {
                  const canModify = campaign.status === "draft" || campaign.status === "scheduled";
                  return (
                    <tr key={campaign.id}>
                      <td className="max-w-[220px] px-6 py-4 text-body-sm font-medium text-ink-900">
                        <p className="truncate">{campaign.title}</p>
                        {campaign.is_expired && (
                          <span className="text-caption text-danger">منقضی‌شده</span>
                        )}
                      </td>
                      <td className="px-6 py-4 text-body-sm text-ink-700">{CATEGORY_LABEL[campaign.category]}</td>
                      <td className="px-6 py-4 text-body-sm text-ink-500">{targetDescription(campaign)}</td>
                      <td className="px-6 py-4">
                        <Badge variant={CAMPAIGN_STATUS_BADGE[campaign.status]}>
                          {CAMPAIGN_STATUS_LABEL[campaign.status]}
                        </Badge>
                      </td>
                      <td className="px-6 py-4 text-body-sm text-ink-500">
                        {campaign.scheduled_at ? formatDateTime(campaign.scheduled_at) : "بلافاصله"}
                      </td>
                      <td className="px-6 py-4 text-body-sm text-ink-700">{formatNumber(campaign.recipient_count)}</td>
                      <td className="px-6 py-4 text-body-sm text-ink-700">{readStats(campaign)}</td>
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-2">
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            className="gap-1"
                            onClick={() => openPreview(campaign)}
                          >
                            <Eye size={14} />
                            پیش‌نمایش
                          </Button>
                          {canModify && (
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              className="gap-1 text-primary hover:border-primary hover:bg-primary-light/50"
                              onClick={() => openSendConfirm(campaign)}
                            >
                              <Send size={14} />
                              ارسال
                            </Button>
                          )}
                          {canModify && (
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              className="gap-1 text-danger hover:border-danger hover:bg-danger/10"
                              onClick={() => setDeleteTarget(campaign)}
                            >
                              <Trash2 size={14} />
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </Card>
      </div>

      <Modal open={!!previewTarget} onClose={() => setPreviewTarget(null)} title="پیش‌نمایش اعلان">
        {previewLoading ? (
          <p className="text-body-sm text-ink-500">در حال بارگذاری...</p>
        ) : previewError ? (
          <p className="text-body-sm text-danger">{previewError}</p>
        ) : previewData ? (
          <div className="flex flex-col gap-4">
            <p className="text-caption text-ink-500">
              دقیقاً همان چیزی که کاربر در اعلان‌های خود می‌بیند - برآورد گیرندگان:{" "}
              <span className="font-semibold text-ink-900">{formatNumber(previewData.estimated_recipient_count)}</span> نفر
            </p>
            <div className="max-w-sm">
              <NotificationCard
                category={previewData.category}
                title={previewData.title}
                body={previewData.body}
                imageUrl={previewData.image_url}
                ctaLabel={previewData.cta_label}
                ctaLink={previewData.cta_link}
                expired={previewData.cta_expired}
                timestamp="اکنون"
              />
            </div>
          </div>
        ) : null}
      </Modal>

      <Modal open={!!sendTarget} onClose={() => setSendTarget(null)} title="ارسال کمپین">
        {sendTarget && (
          <div className="flex flex-col gap-4">
            <p className="text-body-sm text-ink-700">
              {sendEstimate === null ? (
                "در حال برآورد تعداد گیرندگان..."
              ) : (
                <>
                  این پیام برای حدود{" "}
                  <span className="font-semibold text-ink-900">{formatNumber(sendEstimate)}</span> کاربر ارسال خواهد
                  شد. آیا مطمئن هستید؟
                </>
              )}
            </p>
            {sendTarget.scheduled_at && (
              <p className="text-caption text-ink-500">
                این کمپین برای زمان‌بندی‌شده ({formatDateTime(sendTarget.scheduled_at)}) تنظیم می‌شود و بلافاصله ارسال
                نخواهد شد.
              </p>
            )}
            {sendError && <p className="text-body-sm text-danger">{sendError}</p>}
            <div className="flex items-center gap-2">
              <Button
                type="button"
                disabled={sendEstimate === null || sendLoading}
                onClick={confirmSend}
                className="gap-2"
              >
                {sendLoading ? "در حال ارسال..." : "تایید و ارسال"}
              </Button>
              <Button type="button" variant="ghost" onClick={() => setSendTarget(null)}>
                انصراف
              </Button>
            </div>
          </div>
        )}
      </Modal>

      <Modal open={!!deleteTarget} onClose={() => setDeleteTarget(null)} title="حذف کمپین">
        {deleteTarget && (
          <div className="flex flex-col gap-4">
            <p className="text-body-sm text-ink-700">
              آیا از حذف کمپین «{deleteTarget.title}» مطمئن هستید؟ این عملیات غیرقابل بازگشت است.
            </p>
            {deleteError && <p className="text-body-sm text-danger">{deleteError}</p>}
            <div className="flex items-center gap-2">
              <Button type="button" variant="danger" disabled={deleteLoading} onClick={confirmDelete} className="gap-2">
                {deleteLoading ? "در حال حذف..." : "حذف کمپین"}
              </Button>
              <Button type="button" variant="ghost" onClick={() => setDeleteTarget(null)}>
                انصراف
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </AdminShell>
  );
}
