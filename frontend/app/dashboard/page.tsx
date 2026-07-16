"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { getMe, logout as apiLogout, type Me } from "@/lib/api";
import { clearTokens, getAccessToken, getRefreshToken } from "@/lib/auth-storage";

export default function DashboardPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    getMe(token)
      .then(setMe)
      .catch(() => router.replace("/login"))
      .finally(() => setLoading(false));
  }, [router]);

  async function handleLogout() {
    const refreshToken = getRefreshToken();
    if (refreshToken) {
      try {
        await apiLogout(refreshToken);
      } catch {
        // Even if this call fails (e.g. the token already expired), we
        // still want to clear the local tokens and send the user back to
        // the login page - "logout" should never appear to get stuck.
      }
    }
    clearTokens();
    router.push("/login");
  }

  if (loading) {
    return (
      <main dir="rtl" className="flex min-h-screen items-center justify-center bg-gray-50">
        <p className="text-gray-500">در حال بارگذاری...</p>
      </main>
    );
  }

  return (
    <main dir="rtl" className="flex min-h-screen flex-col items-center bg-gray-50 p-8">
      <div className="w-full max-w-md rounded-2xl bg-white p-8 shadow-sm">
        <h1 className="mb-4 text-2xl font-bold text-gray-800">
          خوش آمدید{me?.full_name ? `، ${me.full_name}` : ""}
        </h1>
        <p className="mb-1 text-gray-600">شماره موبایل: {me?.phone_number}</p>
        {me?.username && <p className="mb-1 text-gray-600">نام کاربری: {me.username}</p>}

        {!me?.has_password && (
          <div className="mt-4 rounded-lg bg-blue-50 p-4 text-sm text-blue-800">
            هنوز نام کاربری و رمز عبور تنظیم نکرده‌اید.{" "}
            <a href="/set-password" className="font-medium underline">
              همین حالا تنظیم کنید
            </a>{" "}
            تا دفعات بعد بدون کد تایید وارد شوید.
          </div>
        )}

        <button
          onClick={handleLogout}
          className="mt-6 w-full rounded-lg bg-gray-200 py-2 font-medium text-gray-700 transition hover:bg-gray-300"
        >
          خروج از حساب
        </button>
      </div>

      <p className="mt-8 text-sm text-gray-400">بقیه امکانات داشبورد به‌زودی اضافه می‌شود.</p>
    </main>
  );
}
