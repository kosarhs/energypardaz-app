"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { AuthShell } from "@/components/layout/AuthShell";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { ApiError, getMe, setPassword, updateMe } from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { homeRouteForRole } from "@/lib/roles";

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
  // Staff accounts can land here too (first-ever OTP login), so "done,
  // where next" has to follow their role like everywhere else, not
  // hardcode `/dashboard`.
  const [homeRoute, setHomeRoute] = useState<"/dashboard" | "/admin">("/dashboard");

  useEffect(() => {
    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    getMe(token)
      .then((me) => {
        if (me.username) setUsername(me.username);
        const home = homeRouteForRole(me.role);
        setHomeRoute(home);
        if (me.has_password) {
          // Nothing to do here anymore - send them on to their home page.
          router.replace(home);
          return;
        }
        setChecking(false);
      })
      .catch(() => router.replace("/login"));
  }, [router]);

  async function handleSubmit(e: FormEvent) {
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
      router.push(homeRoute);
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setLoading(false);
    }
  }

  if (checking) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  return (
    <AuthShell
      title="ساخت نام کاربری و رمز عبور"
      description="با تنظیم این دو مورد، دفعات بعد می‌توانید بدون کد تایید و فقط با نام کاربری و رمز عبور وارد شوید."
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <Input
          label="نام کاربری"
          type="text"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          placeholder="مثلاً: ali_rezaei"
        />
        <Input
          label="رمز عبور"
          type="password"
          value={password}
          onChange={(e) => setPasswordValue(e.target.value)}
          placeholder="حداقل ۸ کاراکتر"
        />
        <Input
          label="تکرار رمز عبور"
          type="password"
          value={confirmPassword}
          onChange={(e) => setConfirmPassword(e.target.value)}
        />

        {error && <p className="text-body-sm text-danger">{error}</p>}

        <Button type="submit" disabled={loading} className="w-full">
          {loading ? "در حال ذخیره..." : "ذخیره و ادامه"}
        </Button>

        <Button type="button" variant="ghost" className="w-full" onClick={() => router.push(homeRoute)}>
          فعلاً رد شو
        </Button>
      </form>
    </AuthShell>
  );
}
