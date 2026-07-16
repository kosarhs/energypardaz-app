"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiError, getMe, loginWithPassword, requestOtp, verifyOtp } from "@/lib/api";
import { saveTokens } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";

type Tab = "otp" | "password";

export default function LoginPage() {
  const router = useRouter();
  const [tab, setTab] = useState<Tab>("otp");

  async function afterLogin(accessToken: string, refreshToken: string, hasPassword: boolean) {
    saveTokens(accessToken, refreshToken);
    router.push(hasPassword ? "/dashboard" : "/set-password");
  }

  return (
    <main dir="rtl" className="flex min-h-screen items-center justify-center bg-gray-50 p-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-8 shadow-sm">
        <h1 className="mb-6 text-center text-2xl font-bold text-blue-700">ورود به حساب کاربری</h1>

        <div className="mb-6 flex rounded-lg bg-gray-100 p-1">
          <button
            type="button"
            onClick={() => setTab("otp")}
            className={`flex-1 rounded-lg py-2 text-sm font-medium transition ${
              tab === "otp" ? "bg-blue-600 text-white" : "text-gray-600 hover:text-gray-800"
            }`}
          >
            ورود با کد یکبار مصرف
          </button>
          <button
            type="button"
            onClick={() => setTab("password")}
            className={`flex-1 rounded-lg py-2 text-sm font-medium transition ${
              tab === "password" ? "bg-blue-600 text-white" : "text-gray-600 hover:text-gray-800"
            }`}
          >
            ورود با رمز عبور
          </button>
        </div>

        {tab === "otp" ? <OtpLoginForm onLoggedIn={afterLogin} /> : <PasswordLoginForm onLoggedIn={afterLogin} />}
      </div>
    </main>
  );
}

function InputField({
  label,
  ...props
}: { label: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <div>
      <label className="mb-1 block text-sm text-gray-700">{label}</label>
      <input
        {...props}
        className="w-full rounded-lg border border-gray-300 p-2 text-right focus:border-blue-500 focus:outline-none"
      />
    </div>
  );
}

function ErrorText({ message }: { message: string | null }) {
  if (!message) return null;
  return <p className="text-sm text-red-600">{message}</p>;
}

function OtpLoginForm({
  onLoggedIn,
}: {
  onLoggedIn: (accessToken: string, refreshToken: string, hasPassword: boolean) => void;
}) {
  const [step, setStep] = useState<"phone" | "code">("phone");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSendCode(e: React.FormEvent) {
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
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setLoading(false);
    }
  }

  async function handleVerify(e: React.FormEvent) {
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
      onLoggedIn(tokens.access_token, tokens.refresh_token, me.has_password);
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setLoading(false);
    }
  }

  if (step === "phone") {
    return (
      <form onSubmit={handleSendCode} className="space-y-4">
        <InputField
          label="شماره موبایل"
          type="tel"
          inputMode="tel"
          placeholder="مثلاً: 09121234567"
          value={phoneNumber}
          onChange={(e) => setPhoneNumber(e.target.value)}
        />
        <ErrorText message={error} />
        <button
          type="submit"
          disabled={loading}
          className="w-full rounded-lg bg-blue-600 py-2 font-medium text-white transition hover:bg-blue-700 disabled:opacity-50"
        >
          {loading ? "در حال ارسال..." : "ارسال کد تایید"}
        </button>
      </form>
    );
  }

  return (
    <form onSubmit={handleVerify} className="space-y-4">
      <p className="text-sm text-gray-500">
        کد تایید به شماره <span className="font-medium text-gray-700">{phoneNumber}</span> ارسال شد.
      </p>
      <InputField
        label="کد تایید"
        type="text"
        inputMode="numeric"
        placeholder="کد ۶ رقمی"
        value={code}
        onChange={(e) => setCode(e.target.value)}
        autoFocus
      />
      <ErrorText message={error} />
      <button
        type="submit"
        disabled={loading}
        className="w-full rounded-lg bg-blue-600 py-2 font-medium text-white transition hover:bg-blue-700 disabled:opacity-50"
      >
        {loading ? "در حال بررسی..." : "تایید و ورود"}
      </button>
      <button
        type="button"
        onClick={() => {
          setStep("phone");
          setCode("");
          setError(null);
        }}
        className="w-full text-sm text-gray-500 hover:text-gray-700"
      >
        تغییر شماره موبایل
      </button>
    </form>
  );
}

function PasswordLoginForm({
  onLoggedIn,
}: {
  onLoggedIn: (accessToken: string, refreshToken: string, hasPassword: boolean) => void;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (!username.trim() || !password) {
      setError("نام کاربری و رمز عبور را وارد کنید.");
      return;
    }

    setLoading(true);
    try {
      const tokens = await loginWithPassword(username.trim(), password);
      onLoggedIn(tokens.access_token, tokens.refresh_token, true);
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <InputField
        label="نام کاربری"
        type="text"
        value={username}
        onChange={(e) => setUsername(e.target.value)}
      />
      <InputField
        label="رمز عبور"
        type="password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      <ErrorText message={error} />
      <button
        type="submit"
        disabled={loading}
        className="w-full rounded-lg bg-blue-600 py-2 font-medium text-white transition hover:bg-blue-700 disabled:opacity-50"
      >
        {loading ? "در حال ورود..." : "ورود"}
      </button>
      <p className="text-center text-xs text-gray-400">
        اگر هنوز نام کاربری و رمز عبور نساخته‌اید، از «ورود با کد یکبار مصرف» استفاده کنید.
      </p>
    </form>
  );
}
