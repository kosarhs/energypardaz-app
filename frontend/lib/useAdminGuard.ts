"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, getMe, type Me } from "@/lib/api";
import { clearTokens, getAccessToken } from "@/lib/auth-storage";

const ADMIN_ROLES: Me["role"][] = ["dept_admin", "super_admin"];

/**
 * Every `/admin/*` page needs the exact same three checks before it can
 * render: signed in at all, session still valid, and role is
 * `dept_admin`/`super_admin` (spec §10 - admin panel is off-limits to
 * every other role, including `support_agent`). Centralized here instead
 * of repeated in all six admin pages.
 */
export function useAdminGuard() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    getMe(token)
      .then((meRes) => {
        if (cancelled) return;
        if (!ADMIN_ROLES.includes(meRes.role)) {
          router.replace("/dashboard");
          return;
        }
        setMe(meRes);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          clearTokens();
          router.replace("/login");
          return;
        }
        setError("در دریافت اطلاعات کاربری خطایی رخ داد. لطفاً صفحه را دوباره بار کنید.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [router]);

  return { me, loading, error };
}
