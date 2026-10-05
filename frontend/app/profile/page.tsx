"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { mainNavItems } from "@/lib/navigation";
import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { ApiError, getMe, updateMe } from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";

export default function ProfilePage() {
  const router = useRouter();

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [fullName, setFullName] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [nationalIdOrReg, setNationalIdOrReg] = useState("");
  const [email, setEmail] = useState("");
  const [landline, setLandline] = useState("");
  const [address, setAddress] = useState("");

  useEffect(() => {
    const token = getAccessToken();

    if (!token) {
      router.replace("/login");
      return;
    }

    getMe(token)
      .then((me) => {
        setFullName(me.full_name ?? "");
        setCompanyName(me.company_name ?? "");
        setNationalIdOrReg(me.national_id_or_reg ?? "");
        setEmail(me.email ?? "");
        setLandline(me.landline ?? "");
        setAddress(me.address ?? "");
      })
      .catch((err) => {
        setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
      })
      .finally(() => setLoading(false));
  }, [router]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);

    const fields = [
      fullName,
      companyName,
      nationalIdOrReg,
      email,
      landline,
      address,
    ];

    if (fields.some((value) => !value.trim())) {
      setError("لطفاً همه اطلاعات الزامی را تکمیل کنید.");
      return;
    }

    const token = getAccessToken();

    if (!token) {
      router.replace("/login");
      return;
    }

    setSaving(true);

    try {
      await updateMe(token, {
        full_name: fullName.trim(),
        company_name: companyName.trim(),
        national_id_or_reg: nationalIdOrReg.trim(),
        email: email.trim(),
        landline: landline.trim(),
        address: address.trim(),
      });

      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-body text-ink-500">در حال بارگذاری...</p>
      </main>
    );
  }

  return (
    <AppShell navItems={mainNavItems}>
      <div className="mx-auto max-w-2xl">
        <div className="mb-6">
          <h1 className="text-heading-1">تکمیل اطلاعات حساب</h1>
          <p className="mt-2 text-body text-ink-500">
            برای ادامه استفاده از سامانه، لطفاً اطلاعات حساب خود را تکمیل کنید.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <Input
            label="نام و نام خانوادگی"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            required
          />

          <Input
            label="نام شرکت / سازمان"
            value={companyName}
            onChange={(e) => setCompanyName(e.target.value)}
            required
          />

          <Input
            label="شناسه ملی / شماره ثبت"
            value={nationalIdOrReg}
            onChange={(e) => setNationalIdOrReg(e.target.value)}
            required
          />

          <Input
            label="ایمیل"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />

          <Input
            label="تلفن ثابت"
            value={landline}
            onChange={(e) => setLandline(e.target.value)}
            required
          />

          <Input
            label="آدرس"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            required
          />

          {error && <p className="text-body-sm text-danger">{error}</p>}

          <Button type="submit" disabled={saving} className="w-full">
            {saving ? "در حال ذخیره..." : "ذخیره و ادامه"}
          </Button>
        </form>
      </div>
    </AppShell>
  );
}