"use client";

import { useEffect, useState, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";

import { getMe } from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";

export function ProfileCompletionGuard({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    const token = getAccessToken();

    if (!token) {
      setChecking(false);
      return;
    }

    if (pathname === "/profile") {
      setChecking(false);
      return;
    }

    getMe(token)
      .then((me) => {
        if (!me.profile_completed) {
          router.replace("/profile");
          return;
        }

        setChecking(false);
      })
      .catch(() => {
        setChecking(false);
      });
  }, [pathname, router]);

  if (checking) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بررسی اطلاعات حساب...</p>
      </main>
    );
  }

  return <>{children}</>;
}