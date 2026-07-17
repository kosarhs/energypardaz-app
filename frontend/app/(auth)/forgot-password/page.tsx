"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { AuthShell } from "@/components/layout/AuthShell";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { ApiError, requestPasswordReset, resetPassword } from "@/lib/api";
import { toPersianMessage } from "@/lib/errors";

type Step = "phone" | "reset" | "done";

function ErrorText({ message }: { message: string | null }) {
  if (!message) return null;
  return <p className="text-body-sm text-danger">{message}</p>;
}

export default function ForgotPasswordPage() {
  const [step, setStep] = useState<Step>("phone");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [code, setCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleRequestCode(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (!/^\+?[0-9]{10,15}$/.test(phoneNumber.trim())) {
      setError("شماره موبایل را به‌درستی وارد کنید (مثلاً 09121234567).");
      return;
    }

    setLoading(true);
    try {
      // Backend always returns the same generic message whether or not
      // the phone number is registered (so this can't be used to probe
      // which phone numbers have accounts) - we move to the next step
      // either way, exactly as the API intends.
      await requestPasswordReset(phoneNumber.trim());
      setStep("reset");
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setLoading(false);
    }
  }

  async function handleResetPassword(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (!code.trim()) {
      setError("کد بازیابی را وارد کنید.");
      return;
    }
    if (newPassword.length < 8) {
      setError("رمز عبور جدید باید حداقل ۸ کاراکتر باشد.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("رمز عبور و تکرار آن با هم یکسان نیستند.");
      return;
    }

    setLoading(true);
    try {
      await resetPassword(phoneNumber.trim(), code.trim(), newPassword);
      setStep("done");
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setLoading(false);
    }
  }

  if (step === "done") {
    return (
      <AuthShell title="رمز عبور تغییر کرد" description="رمز عبور جدید شما با موفقیت ثبت شد.">
        <Link href="/login">
          <Button className="w-full">بازگشت به صفحه ورود</Button>
        </Link>
      </AuthShell>
    );
  }

  if (step === "reset") {
    return (
      <AuthShell title="تنظیم رمز عبور جدید" description={`کد بازیابی برای شماره ${phoneNumber} ارسال شد.`}>
        <form onSubmit={handleResetPassword} className="flex flex-col gap-4">
          <Input
            label="کد بازیابی"
            type="text"
            inputMode="numeric"
            placeholder="کد ۶ رقمی"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            autoFocus
          />
          <Input
            label="رمز عبور جدید"
            type="password"
            placeholder="حداقل ۸ کاراکتر"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
          />
          <Input
            label="تکرار رمز عبور جدید"
            type="password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
          />
          <ErrorText message={error} />
          <Button type="submit" disabled={loading} className="w-full">
            {loading ? "در حال ثبت..." : "تنظیم رمز جدید"}
          </Button>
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
      </AuthShell>
    );
  }

  return (
    <AuthShell title="فراموشی رمز عبور" description="شماره موبایل خود را وارد کنید تا کد بازیابی برای شما ارسال شود.">
      <form onSubmit={handleRequestCode} className="flex flex-col gap-4">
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
          {loading ? "در حال ارسال..." : "ارسال کد بازیابی"}
        </Button>
        <Link href="/login" className="text-center text-body-sm font-medium text-primary hover:text-primary-dark">
          بازگشت به صفحه ورود
        </Link>
      </form>
    </AuthShell>
  );
}
