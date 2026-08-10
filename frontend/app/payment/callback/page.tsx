"use client";

/**
 * Landing page the user's BROWSER is redirected to by Zarinpal after a
 * sandbox/production payment attempt (see backend's
 * `create_payment_redirect(..., callback_path=...)` in
 * `purchase/router.py` and `wallet/router.py`) - matches the exact path
 * those callback URLs use: `/payment/callback?kind=...&ref=...`, plus
 * Zarinpal's own `Authority`/`Status` query params.
 *
 * SECURITY NOTE: Zarinpal's own `Status=OK|NOK` param is only ever read to
 * pick a default/early-exit and is NEVER trusted as the actual outcome - a
 * forged redirect URL could claim `Status=OK` for a payment that never
 * happened. The real outcome always comes from the backend's
 * `verify-payment` endpoints, which call Zarinpal server-to-server and
 * check the stored `gateway_ref` (Authority) actually matches this
 * order/transaction before marking anything paid.
 */

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CheckCircle2, Loader2, XCircle } from "lucide-react";

import { AuthShell } from "@/components/layout/AuthShell";
import { Button } from "@/components/ui/Button";
import { ApiError, verifyOrderPayment, verifyWalletDeposit } from "@/lib/api";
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
    const authority = searchParams.get("Authority");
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

    let destination = "/dashboard";
    let cancelled = false;

    async function resolve() {
      // Zarinpal always includes an Authority, even when the user cancels
      // - if it's missing entirely, there's nothing to verify server-side.
      if (!authority) {
        if (!cancelled) {
          setState(zarinpalStatus === "OK" ? "error" : "failure");
          setMessage(
            zarinpalStatus === "OK"
              ? "اطلاعات پرداخت ناقص است. لطفاً از طریق پیگیری سفارش‌ها یا کیف پول وضعیت را بررسی کنید."
              : "پرداخت ناموفق بود یا توسط شما لغو شد."
          );
          setTimeout(() => {
            if (!cancelled) router.replace(safeKind === "order" ? "/purchase" : "/wallet");
          }, REDIRECT_DELAY_MS);
        }
        return;
      }

      try {
        // The backend's verify-payment endpoints are the ONLY source of
        // truth for `verified` - they confirm server-to-server with
        // Zarinpal and check the Authority actually matches this
        // order/transaction, never trusting this page's own query params.
        let verified: boolean;
        if (safeKind === "order") {
          destination = "/purchase";
          const result = await verifyOrderPayment(safeToken, safeRef, authority);
          verified = result.verified;
        } else if (safeKind === "wallet_topup") {
          destination = "/wallet";
          const result = await verifyWalletDeposit(safeToken, safeRef, authority);
          verified = result.verified;
        } else {
          if (!cancelled) {
            setState("error");
            setMessage("نوع پرداخت نامشخص است.");
          }
          return;
        }

        if (cancelled) return;
        if (verified) {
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
