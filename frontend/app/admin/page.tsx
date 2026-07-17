"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

import { useAdminGuard } from "@/lib/useAdminGuard";

/** `/admin` itself is just an entry point - `useAdminGuard` already redirects non-admins away, so once it resolves we just land on the first real admin page. */
export default function AdminPage() {
  const router = useRouter();
  const { me, loading } = useAdminGuard();

  useEffect(() => {
    if (!loading && me) {
      router.replace("/admin/users");
    }
  }, [loading, me, router]);

  return (
    <main className="flex min-h-screen items-center justify-center">
      <p className="text-body text-ink-500">در حال بارگذاری...</p>
    </main>
  );
}
