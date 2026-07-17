import { ReactNode } from "react";
import { Search } from "lucide-react";
import { Logo } from "@/components/ui/Logo";

export function Navbar({
  breadcrumb,
  actions,
}: {
  breadcrumb?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="flex h-20 items-center justify-between gap-4 border-b border-border bg-surface/80 px-6 backdrop-blur">
      <div className="flex items-center gap-4">
        <Logo />
        {breadcrumb && (
          <div className="hidden items-center gap-2 border-r border-border pr-4 text-body-sm text-ink-500 md:flex">
            {breadcrumb}
          </div>
        )}
      </div>

      <div className="hidden max-w-sm flex-1 md:flex">
        <div className="relative w-full">
          <Search className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-ink-300" size={18} />
          <input
            type="search"
            placeholder="جست‌وجو..."
            className="h-11 w-full rounded-xl border border-border bg-background px-4 pr-10 text-body-sm text-ink-900 outline-none placeholder:text-ink-300 focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
          />
        </div>
      </div>

      <div className="flex items-center gap-3">{actions}</div>
    </header>
  );
}
