"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { AuthShell } from "@/components/layout/AuthShell";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Tabs } from "@/components/ui/Tabs";
import { ApiError, getMe, loginWithPassword, requestOtp, verifyOtp, type UserRole } from "@/lib/api";
import { saveTokens } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";
import { homeRouteForRole } from "@/lib/roles";

type Tab = "otp" | "password";

export default function LoginPage() {
  const router = useRouter();
  const [tab, setTab] = useState<Tab>("otp");

  /**
   * The one place every login path (OTP or password) converges - decides
   * where to send the user next. A staff role always goes to `/admin`
   * regardless of `hasPassword` (spec §10's staff branch has nothing to
   * do with `/set-password`, which is a customer-only onboarding nudge);
   * everyone else follows the existing has-password branch.
   */
  function afterLogin(
  accessToken: string,
  refreshToken: string,
  hasPassword: boolean,
  role: UserRole,
  profileCompleted: boolean
) {
  saveTokens(accessToken, refreshToken);

  if (homeRouteForRole(role) === "/admin") {
    router.push("/admin");
    return;
  }

  if (!profileCompleted) {
    router.push("/profile");
    return;
  }

  router.push(hasPassword ? "/dashboard" : "/set-password");
}

  return (
    <AuthShell
      title="ورود به حساب کاربری"
      description="برای ادامه، یکی از روش‌های زیر را انتخاب کنید."
      footer={
        <>
          حساب کاربری ندارید؟ کافی است با شماره موبایل خود کد یکبار مصرف دریافت کنید؛ حساب شما به‌صورت خودکار ساخته
          می‌شود.
        </>
      }
    >
      <Tabs
        value={tab}
        onChange={(id) => setTab(id as Tab)}
        items={[
          { id: "otp", label: "ورود با کد یکبار مصرف" },
          { id: "password", label: "ورود با نام کاربری و رمز عبور" },
        ]}
      />

      {tab === "otp" ? <OtpLoginForm onLoggedIn={afterLogin} /> : <PasswordLoginForm onLoggedIn={afterLogin} />}
    </AuthShell>
  );
}

function ErrorText({ message }: { message: string | null }) {
  if (!message) return null;
  return <p className="text-body-sm text-danger">{message}</p>;
}

function OtpLoginForm({
  onLoggedIn,
}: {
  onLoggedIn: (accessToken: string, refreshToken: string, hasPassword: boolean, role: UserRole ,profileCompleted: boolean
) => void;
}) {
  const [step, setStep] = useState<"phone" | "code">("phone");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resendCountdown, setResendCountdown] = useState(0);
  useEffect(() => {
  if (resendCountdown <= 0) return;

  const timer = setInterval(() => {
    setResendCountdown((prev) => Math.max(prev - 1, 0));
  }, 1000);

  return () => clearInterval(timer);
}, [resendCountdown]);

  async function handleSendCode(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (!/^\+?[0-9]{10,15}$/.test(phoneNumber.trim())) {
      setError("شماره موبایل را به‌درستی وارد کنید (مثلاً 09121234567).");
      return;
    }

    setLoading(true);
    try {
      await requestOtp(phoneNumber.trim());
      setStep("code");
      setResendCountdown(120);
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setLoading(false);
    }
  }

  async function handleVerify(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (!code.trim()) {
      setError("کد تایید را وارد کنید.");
      return;
    }

    setLoading(true);
    try {
      const tokens = await verifyOtp(phoneNumber.trim(), code.trim());
      const me = await getMe(tokens.access_token);
      onLoggedIn(
  tokens.access_token,
  tokens.refresh_token,
  me.has_password,
  me.role,
  me.profile_completed
);
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setLoading(false);
    }
  }

  if (step === "phone") {
  return (
    <form onSubmit={handleSendCode} className="flex flex-col gap-4">
      <Input
        label="شماره موبایل"
        type="tel"
        inputMode="tel"
        placeholder="مثلاً: 09121234567"
        value={phoneNumber}
        onChange={(e) => setPhoneNumber(e.target.value)}
      />
      <ErrorText message={error} />
      <Button type="submit" disabled={loading} className="w-full">
        {loading ? "در حال ارسال..." : "ارسال کد تایید"}
      </Button>
    </form>
  );
}

return (
  <form onSubmit={handleVerify} className="flex flex-col gap-4">
    <p className="text-body-sm text-ink-500">
      کد تایید به شماره <span className="font-medium text-ink-700">{phoneNumber}</span> ارسال شد.
    </p>

    <Input
      label="کد تایید"
      type="text"
      inputMode="numeric"
      placeholder="کد ۵ رقمی"
      value={code}
      onChange={(e) => setCode(e.target.value)}
      autoFocus
    />

    <ErrorText message={error} />

    <Button type="submit" disabled={loading} className="w-full">
      {loading ? "در حال بررسی..." : "تایید و ورود"}
    </Button>

    {resendCountdown > 0 ? (
      <p className="text-center text-body-sm text-ink-500">
        ارسال مجدد کد تا {Math.floor(resendCountdown / 60)}:
        {String(resendCountdown % 60).padStart(2, "0")} دقیقه دیگر
      </p>
    ) : (
      <Button
        type="button"
        variant="ghost"
        className="w-full"
        onClick={async () => {
          setError(null);
          setLoading(true);
          try {
            await requestOtp(phoneNumber.trim());
            setResendCountdown(120);
          } catch (err) {
            setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
          } finally {
            setLoading(false);
          }
        }}
        disabled={loading}
      >
        ارسال مجدد کد
      </Button>
    )}

    <Button
      type="button"
      variant="ghost"
      className="w-full"
      onClick={() => {
        setStep("phone");
        setCode("");
        setError(null);
      }}
    >
      تغییر شماره موبایل
    </Button>
  </form>
);

}

function PasswordLoginForm({
  onLoggedIn,
}: {
  onLoggedIn: (
    accessToken: string,
    refreshToken: string,
    hasPassword: boolean,
    role: UserRole,
    profileCompleted: boolean
  ) => void;
})  {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (!username.trim() || !password) {
      setError("نام کاربری و رمز عبور را وارد کنید.");
      return;
    }

    setLoading(true);
    try {
      const tokens = await loginWithPassword(username.trim(), password);
      // Password login is only reachable once a user already has a
      // password set, but role branching still requires knowing WHO just
      // logged in - one extra call, same as the OTP path above.
      const me = await getMe(tokens.access_token);
      onLoggedIn(
  tokens.access_token,
  tokens.refresh_token,
  true,
  me.role,
  me.profile_completed
);
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-4">
      <Input label="نام کاربری" type="text" value={username} onChange={(e) => setUsername(e.target.value)} />
      <Input label="رمز عبور" type="password" value={password} onChange={(e) => setPassword(e.target.value)} />

      <div className="flex justify-end">
        <Link href="/forgot-password" className="text-body-sm font-medium text-primary hover:text-primary-dark">
          رمز عبور را فراموش کرده‌اید؟
        </Link>
      </div>

      <ErrorText message={error} />
      <Button type="submit" disabled={loading} className="w-full">
        {loading ? "در حال ورود..." : "ورود"}
      </Button>
      <p className="text-center text-caption text-ink-500">
        اگر هنوز نام کاربری و رمز عبور نساخته‌اید، از «ورود با کد یکبار مصرف» استفاده کنید.
      </p>
    </form>
  );
}
