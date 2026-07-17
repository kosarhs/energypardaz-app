"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, getMe, type Me, type UserRole } from "@/lib/api";
import { clearTokens, getAccessToken } from "@/lib/auth-storage";
import { isStaffRole } from "@/lib/roles";

/**
 * Guards every `/admin/*` page with two layered checks:
 *
 * 1. Base gate (always applied) - signed in, session valid, and role is
 *    ANY staff role (`support_agent`/`dept_admin`/`super_admin`). Anyone
 *    else (a `customer`/`org_staff`/`org_approver` who typed `/admin/...`
 *    by hand) is bounced to `/dashboard` - the customer/staff split from
 *    spec §10.
 * 2. Page-level permission (optional `permissionCheck` param, normally one
 *    of the `AdminPermission.*` functions from `lib/roles.ts`) - a staff
 *    member who passed check #1 but isn't allowed on THIS particular page
 *    (e.g. `support_agent` hitting `/admin/users`) is redirected to `/admin`
 *    instead, rather than the page rendering data they can't see or
 *    silently 403ing on every request.
 */
export function useAdminGuard(permissionCheck?: (role: UserRole) => boolean) {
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
        if (!isStaffRole(meRes.role)) {
          router.replace("/dashboard");
          return;
        }
        if (permissionCheck && !permissionCheck(meRes.role)) {
          router.replace("/admin");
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
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `permissionCheck` is expected to be a stable reference (e.g. `AdminPermission.users`) passed inline at each call site, not re-created per render in a way that should re-trigger this fetch.
  }, [router]);

  return { me, loading, error };
}
