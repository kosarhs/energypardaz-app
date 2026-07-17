import { ReactNode } from "react";
import { ArrowDownRight, ArrowUpRight, ChevronLeft } from "lucide-react";
import { Card } from "./Card";
import { cn } from "@/lib/cn";

export interface KpiCardProps {
  icon?: ReactNode;
  label: string;
  sublabel?: string;
  value: string;
  trend?: { direction: "up" | "down"; label: string };
  footerLabel?: string;
  className?: string;
}

/** KPI stat card - modeled after the "Amazon $265,22 ↗16,3%" pattern from the reference dashboards, restyled with our own palette. */
export function KpiCard({ icon, label, sublabel, value, trend, footerLabel, className }: KpiCardProps) {
  return (
    <Card className={cn("flex flex-col gap-5", className)}>
      <div className="flex items-center gap-3">
        {icon && (
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary-light text-primary-dark">
            {icon}
          </span>
        )}
        <div>
          <p className="text-body font-semibold text-ink-900">{label}</p>
          {sublabel && <p className="text-caption text-ink-500">{sublabel}</p>}
        </div>
      </div>

      <div className="flex items-center justify-between">
        <span className="text-heading-1 text-ink-900">{value}</span>
        {trend && (
          <span
            className={cn(
              "flex items-center gap-1 rounded-full px-2 py-1 text-caption font-semibold",
              trend.direction === "up" ? "bg-success/10 text-success" : "bg-danger/10 text-danger"
            )}
          >
            {trend.direction === "up" ? <ArrowUpRight size={14} /> : <ArrowDownRight size={14} />}
            {trend.label}
          </span>
        )}
      </div>

      {footerLabel && (
        <button
          type="button"
          className="flex items-center justify-between text-body-sm font-medium text-primary hover:text-primary-dark"
        >
          {footerLabel}
          <ChevronLeft size={16} />
        </button>
      )}
    </Card>
  );
}
