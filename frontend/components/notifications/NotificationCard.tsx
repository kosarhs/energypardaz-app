import { Megaphone, Receipt, Tag } from "lucide-react";

import { Button } from "@/components/ui/Button";
import type { CampaignCategory } from "@/lib/api";
import { cn } from "@/lib/cn";
import { CATEGORY_ACCENT_CLASSES } from "@/lib/notificationLabels";

const CATEGORY_ICON = {
  transactional: <Receipt size={16} />,
  promotional: <Tag size={16} />,
  announcement: <Megaphone size={16} />,
} as const;

export interface NotificationCardProps {
  category: CampaignCategory;
  title: string;
  body: string;
  imageUrl?: string | null;
  ctaLabel?: string | null;
  ctaLink?: string | null;
  /** Greys out the card and disables the CTA - spec: an expired promotional offer stays viewable but not actionable. */
  expired?: boolean;
  /** Already-formatted (e.g. `formatDateTime(...)`) - kept as a plain string so this component has no date-formatting opinion of its own. */
  timestamp?: string;
  unread?: boolean;
  /** Omit entirely for a non-interactive preview (e.g. the admin campaign form) - the CTA still renders, just without a click handler. */
  onCtaClick?: (link: string) => void;
  /** Only used for the plain (non-rich) layout - clicking the row itself marks it read in the real bell. */
  onRowClick?: () => void;
}

/**
 * Renders one notification either as a rich card (banner image + CTA
 * button, once `imageUrl`/`ctaLabel`/`ctaLink` are ALL present) or as a
 * plain text row - the exact same presentation used by both the customer
 * notification bell dropdown and the admin campaign "Preview" modal, so
 * what an admin previews is pixel-for-pixel what a customer will see.
 */
export function NotificationCard({
  category,
  title,
  body,
  imageUrl,
  ctaLabel,
  ctaLink,
  expired = false,
  timestamp,
  unread = false,
  onCtaClick,
  onRowClick,
}: NotificationCardProps) {
  const isRich = !!(imageUrl && ctaLabel && ctaLink);

  if (isRich) {
    return (
      <div className={cn("overflow-hidden rounded-xl border border-border", expired && "opacity-60")}>
        {/* eslint-disable-next-line @next/next/no-img-element -- external/admin-uploaded campaign banner URLs; next/image's domain allowlist doesn't fit this use case. */}
        <img
          src={imageUrl!}
          alt=""
          className="h-28 w-full object-cover"
          onError={(e) => {
            e.currentTarget.style.display = "none";
          }}
        />
        <div className="flex flex-col gap-2 p-3">
          <div className="flex items-center gap-2">
            <CategoryChip category={category} />
            {unread && <span className="h-2 w-2 shrink-0 rounded-full bg-primary" />}
          </div>
          <p className="text-body-sm font-semibold text-ink-900">{title}</p>
          {body && <p className="text-caption text-ink-500">{body}</p>}
          <Button
            size="sm"
            disabled={expired}
            onClick={() => onCtaClick?.(ctaLink!)}
            className="mt-1 w-full justify-center"
          >
            {ctaLabel}
          </Button>
          {expired && <p className="text-caption text-danger">این پیشنهاد منقضی شده است.</p>}
          {timestamp && <p className="text-caption text-ink-300">{timestamp}</p>}
        </div>
      </div>
    );
  }

  return (
    <button type="button" onClick={onRowClick} className="flex w-full items-start gap-3 text-right">
      <CategoryIconCircle category={category} />
      <div className="min-w-0 flex-1">
        <p className="truncate text-body-sm font-medium text-ink-900">{title}</p>
        {body && <p className="mt-0.5 line-clamp-2 text-caption text-ink-500">{body}</p>}
        {timestamp && <p className="mt-1 text-caption text-ink-300">{timestamp}</p>}
      </div>
      {unread && <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-primary" />}
    </button>
  );
}

function CategoryIconCircle({ category }: { category: CampaignCategory }) {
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

function CategoryChip({ category }: { category: CampaignCategory }) {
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
