import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "پلتفرم برق",
  description: "پلتفرم خرید و مدیریت برق برای مشتریان صنعتی",
};

// The whole app is right-to-left and in Persian, per the project's
// non-negotiable UI requirement (see rules/CURSOR_RULES.md) - the primary
// users are Iranian industrial/corporate customers.
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="fa" dir="rtl">
      <body>{children}</body>
    </html>
  );
}
