export default function HomePage() {
  return (
    <main dir="rtl" className="flex min-h-screen flex-col items-center justify-center gap-6 bg-gray-50 p-8">
      <h1 className="text-3xl font-bold text-gray-800">پلتفرم برق - به‌زودی</h1>
      <a
        href="/login"
        className="rounded-lg bg-blue-600 px-6 py-2 font-medium text-white transition hover:bg-blue-700"
      >
        ورود به حساب کاربری
      </a>
    </main>
  );
}
