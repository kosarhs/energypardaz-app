import { ReactNode } from "react";
import Link from "next/link";
import { Logo } from "@/components/ui/Logo";
import { Card } from "@/components/ui/Card";

/**
 * Shared centered-card layout for every unauthenticated auth page (login,
 * forgot password, set-password) - keeps them all visually identical
 * instead of each page inventing its own wrapper/spacing.
 */
export function AuthShell({
  title,
  description,
  children,
  footer,
}: {
  title: string;
  description?: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-md">
        <div className="mb-6 flex justify-center">
          <Link href="/">
            <Logo />
          </Link>
        </div>

        <Card className="flex flex-col gap-6">
          <div className="text-center">
            <h1 className="text-heading-2 text-ink-900">{title}</h1>
            {description && <p className="mt-1 text-body-sm text-ink-500">{description}</p>}
          </div>
          {children}
        </Card>

        {footer && <div className="mt-6 text-center text-body-sm text-ink-500">{footer}</div>}
      </div>
    </main>
  );
}
