"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, getMe, setPassword, updateMe } from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";

/**
 * Shown right after a user logs in via OTP if their account doesn't have a
 * password yet. Entirely optional - "فعلاً رد شو" (skip for now) sends them
 * straight to the dashboard, where the same option is offered again later
 * (see the banner on the dashboard page).
 */
export default function SetPasswordPage() {
  const router = useRouter();
  const [checking, setChecking] = useState(true);
  const [username, setUsername] = useState("");
  const [password, setPasswordValue] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    getMe(token)
      .then((me) => {
        if (me.username) setUsername(me.username);
        if (me.has_password) {
          // Nothing to do here anymore - send them on to the dashboard.
          router.replace("/dashboard");
          return;
        }
        setChecking(false);
      })
      .catch(() => router.replace("/login"));
  }, [router]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (!username.trim()) {
      setError("لطفاً یک نام کاربری وارد کنید.");
      return;
    }
    if (password.length < 8) {
      setError("رمز عبور باید حداقل ۸ کاراکتر باشد.");
      return;
    }
    if (password !== confirmPassword) {
      setError("رمز عبور و تکرار آن با هم یکسان نیستند.");
      return;
    }

    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    setLoading(true);
    try {
      await updateMe(token, { username: username.trim() });
      await setPassword(token, password);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setLoading(false);
    }
  }

  if (checking) {
    return (
      <main dir="rtl" className="flex min-h-screen items-center justify-center bg-gray-50">
        <p className="text-gray-500">در حال بارگذاری...</p>
      </main>
    );
  }

  return (
    <main dir="rtl" className="flex min-h-screen items-center justify-center bg-gray-50 p-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-8 shadow-sm">
        <h1 className="mb-2 text-center text-2xl font-bold text-blue-700">ساخت نام کاربری و رمز عبور</h1>
        <p className="mb-6 text-center text-sm text-gray-500">
          با تنظیم این دو مورد، دفعات بعد می‌توانید بدون کد تایید و فقط با نام کاربری و رمز عبور وارد شوید.
        </p>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-sm text-gray-700">نام کاربری</label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="مثلاً: ali_rezaei"
              className="w-full rounded-lg border border-gray-300 p-2 text-right focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm text-gray-700">رمز عبور</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPasswordValue(e.target.value)}
              placeholder="حداقل ۸ کاراکتر"
              className="w-full rounded-lg border border-gray-300 p-2 text-right focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm text-gray-700">تکرار رمز عبور</label>
            <input
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="w-full rounded-lg border border-gray-300 p-2 text-right focus:border-blue-500 focus:outline-none"
            />
          </div>

          {error && <p className="text-sm text-red-600">{error}</p>}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-blue-600 py-2 font-medium text-white transition hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? "در حال ذخیره..." : "ذخیره و ادامه"}
          </button>

          <button
            type="button"
            onClick={() => router.push("/dashboard")}
            className="w-full rounded-lg py-2 text-sm text-gray-500 hover:text-gray-700"
          >
            فعلاً رد شو
          </button>
        </form>
      </div>
    </main>
  );
}
