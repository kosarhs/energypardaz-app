import type { Metadata } from "next";
import "./globals.css";
import { PageBackground } from "@/components/ui/PageBackground";

export const metadata: Metadata = {
  title: "انرژی‌پرداز",
  description: "پلتفرم خرید و مدیریت برق برای مشتریان صنعتی",
};

// The whole app is right-to-left and only in Persian, configured once
// here at the root layout - no page should set its own `dir`/`lang`.
// This is a hosted web platform (a subdomain of the company site), never
// a packaged desktop app, so nothing here (or anywhere else in the
// frontend) should assume an Electron-style runtime.
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="fa" dir="rtl">
      <body>
        <PageBackground>{children}</PageBackground>
      </body>
    </html>
  );
}
