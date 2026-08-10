"use client";

/**
 * Landing page the user's BROWSER is redirected to by Zarinpal after a
 * sandbox/production payment attempt (see backend's
 * `create_payment_redirect(..., callback_path=...)` in
 * `purchase/router.py` and `wallet/router.py`) - matches the exact path
 * those callback URLs use: `/payment/callback?kind=...&ref=...`, plus
 * Zarinpal's own `Authority`/`Status` query params.
 *
 * IMPORTANT / TEMPORARY: the backend does not have a real
 * server-to-server Zarinpal verify endpoint yet (that's a later step) -
 * only the existing DEV/TEST "mock" resolution endpoints
 * (`POST /purchase/orders/{id}/mock-confirm-payment`,
 * `POST /wallet/transactions/{id}/mock-callback`). Until the real verify
 * call exists, this page uses those as a bridge, driven by Zarinpal's own
 * `Status=OK|NOK` redirect param. This is NOT secure against a forged
 * redirect URL (a real verify must confirm server-to-server, never trust
 * the browser's own query params) - it only exists so the payment flow
 * doesn't 404, and must be replaced once real verify is built.
 */

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CheckCircle2, Loader2, XCircle } from "lucide-react";

import { AuthShell } from "@/components/layout/AuthShell";
import { Button } from "@/components/ui/Button";
import { ApiError, mockConfirmPayment, mockWalletCallback } from "@/lib/api";
import { getAccessToken } from "@/lib/auth-storage";
import { toPersianMessage } from "@/lib/errors";

const REDIRECT_DELAY_MS = 2000;

type CallbackState = "processing" | "success" | "failure" | "error";

// `useSearchParams()` opts this page out of static rendering, which Next.js
// requires wrapping in a Suspense boundary for - see the default export
// below.
function PaymentCallbackInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [state, setState] = useState<CallbackState>("processing");
  const [message, setMessage] = useState("در حال بررسی نتیجه پرداخت...");

  useEffect(() => {
    const kind = searchParams.get("kind");
    const ref = searchParams.get("ref");
    const zarinpalStatus = searchParams.get("Status");

    const token = getAccessToken();
    if (!token) {
      router.replace("/login");
      return;
    }

    if (!kind || !ref) {
      setState("error");
      setMessage("اطلاعات پرداخت ناقص است. لطفاً از طریق پیگیری سفارش‌ها یا کیف پول وضعیت را بررسی کنید.");
      return;
    }
    // Reassigned to non-nullable consts here (rather than relying on
    // narrowing to survive into the closure below) so `resolve()` doesn't
    // need non-null assertions on every use.
    const safeToken: string = token;
    const safeKind: string = kind;
    const safeRef: string = ref;

    const paid = zarinpalStatus === "OK";
    let destination = "/dashboard";
    let cancelled = false;

    async function resolve() {
      try {
        if (safeKind === "order") {
          destination = "/purchase";
          await mockConfirmPayment(safeToken, safeRef, paid ? "paid" : "failed");
        } else if (safeKind === "wallet_topup") {
          destination = "/wallet";
          await mockWalletCallback(safeToken, safeRef, paid ? "success" : "failed");
        } else {
          if (!cancelled) {
            setState("error");
            setMessage("نوع پرداخت نامشخص است.");
          }
          return;
        }

        if (cancelled) return;
        if (paid) {
          setState("success");
          setMessage("پرداخت شما با موفقیت انجام شد.");
        } else {
          setState("failure");
          setMessage("پرداخت ناموفق بود یا توسط شما لغو شد.");
        }
      } catch (err) {
        if (cancelled) return;
        setState("error");
        setMessage(err instanceof ApiError ? toPersianMessage(err.message) : toPersianMessage(null));
      } finally {
        if (!cancelled) {
          setTimeout(() => {
            if (!cancelled) router.replace(destination);
          }, REDIRECT_DELAY_MS);
        }
      }
    }

    resolve();

    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const icon =
    state === "processing" ? (
      <Loader2 size={40} className="animate-spin text-primary" />
    ) : state === "success" ? (
      <CheckCircle2 size={40} className="text-success" />
    ) : (
      <XCircle size={40} className="text-danger" />
    );

  const title =
    state === "processing"
      ? "در حال بررسی پرداخت"
      : state === "success"
        ? "پرداخت موفق"
        : state === "failure"
          ? "پرداخت ناموفق"
          : "خطا در بررسی پرداخت";

  return (
    <AuthShell title={title} description={message}>
      <div className="flex flex-col items-center gap-4 py-2">
        {icon}
        {state !== "processing" && (
          <p className="text-body-sm text-ink-500">در حال انتقال به صفحه مربوطه...</p>
        )}
        {state === "error" && (
          <Button variant="outline" onClick={() => router.replace("/dashboard")}>
            بازگشت به داشبورد
          </Button>
        )}
      </div>
    </AuthShell>
  );
}

export default function PaymentCallbackPage() {
  return (
    <Suspense
      fallback={
        <AuthShell title="در حال بررسی پرداخت" description="در حال بررسی نتیجه پرداخت...">
          <div className="flex justify-center py-2">
            <Loader2 size={40} className="animate-spin text-primary" />
          </div>
        </AuthShell>
      }
    >
      <PaymentCallbackInner />
    </Suspense>
  );
}
