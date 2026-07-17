import {
  Bell,
  Download,
  LayoutDashboard,
  LineChart,
  Plus,
  Settings,
  ShoppingBag,
  Users,
  Wallet,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/Button";
import { Card, CardFooter, CardHeader } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { KpiCard } from "@/components/ui/KpiCard";
import { Badge } from "@/components/ui/Badge";
import { SectionHero } from "@/components/ui/SectionHero";
import { Logo } from "@/components/ui/Logo";

const navItems = [
  { label: "داشبورد", href: "/design-preview", icon: <LayoutDashboard size={18} /> },
  { label: "تحلیل‌ها", href: "/design-preview#analytics", icon: <LineChart size={18} /> },
  { label: "اعلان‌ها", href: "/design-preview#notifications", icon: <Bell size={18} />, badge: 3 },
  { label: "مشتریان", href: "/design-preview#customers", icon: <Users size={18} /> },
  { label: "کیف پول", href: "/design-preview#wallet", icon: <Wallet size={18} /> },
  { label: "تنظیمات", href: "/design-preview#settings", icon: <Settings size={18} /> },
];

const colorSwatches: { name: string; className: string }[] = [
  { name: "primary-50", className: "bg-primary-50" },
  { name: "primary-100", className: "bg-primary-100" },
  { name: "primary-300", className: "bg-primary-300" },
  { name: "primary-500", className: "bg-primary-500" },
  { name: "primary (600)", className: "bg-primary" },
  { name: "primary-800", className: "bg-primary-800" },
  { name: "accent-100", className: "bg-accent-100" },
  { name: "accent-300", className: "bg-accent-300" },
  { name: "accent (500)", className: "bg-accent" },
  { name: "background", className: "bg-background" },
  { name: "surface", className: "bg-surface" },
  { name: "border", className: "bg-border" },
  { name: "success", className: "bg-success" },
  { name: "warning", className: "bg-warning" },
  { name: "danger", className: "bg-danger" },
];

export default function DesignPreviewPage() {
  return (
    <AppShell
      navItems={navItems}
      breadcrumb={<span>طراحی / پیش‌نمایش</span>}
      actions={
        <>
          <Button variant="outline" size="sm">
            <Download size={16} />
            خروجی PDF
          </Button>
          <Button variant="primary" size="sm">
            <Plus size={16} />
            مورد جدید
          </Button>
        </>
      }
      sidebarFooter={
        <div className="flex items-center gap-3 rounded-xl bg-primary-light p-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-full bg-primary text-body-sm font-bold text-white">
            ع پ
          </span>
          <div className="text-body-sm">
            <p className="font-semibold text-ink-900">عبدالله پارسا</p>
            <p className="text-caption text-ink-500">مدیر حساب</p>
          </div>
        </div>
      }
    >
      <div className="flex flex-col gap-10">
        {/* ------------------------------------------------------------ */}
        <section>
          <SectionHero
            title="پیش‌نمایش سیستم طراحی"
            description="این صفحه تمام رنگ‌ها، قلم، و کامپوننت‌های مشترک پروژه را در یک‌جا نمایش می‌دهد تا پیش از ساخت صفحات واقعی، ظاهر کلی را تأیید کنید."
            actions={
              <Button variant="secondary" size="md" className="bg-white text-primary-dark hover:bg-white/90">
                تأیید طراحی
              </Button>
            }
          />
        </section>

        {/* ------------------------------------------------------------ */}
        <section className="flex flex-col gap-4">
          <h2 className="text-heading-2 text-ink-900">پالت رنگی</h2>
          <Card>
            <div className="grid grid-cols-3 gap-4 sm:grid-cols-5">
              {colorSwatches.map((swatch) => (
                <div key={swatch.name} className="flex flex-col gap-2">
                  <div className={`h-16 w-full rounded-xl border border-border ${swatch.className}`} />
                  <span className="text-caption text-ink-500">{swatch.name}</span>
                </div>
              ))}
            </div>
          </Card>
        </section>

        {/* ------------------------------------------------------------ */}
        <section className="flex flex-col gap-4">
          <h2 className="text-heading-2 text-ink-900">تایپوگرافی</h2>
          <Card className="flex flex-col gap-4">
            <p className="text-display text-ink-900">عنوان Display</p>
            <p className="text-heading-1 text-ink-900">عنوان سطح یک - Heading 1</p>
            <p className="text-heading-2 text-ink-900">عنوان سطح دو - Heading 2</p>
            <p className="text-heading-3 text-ink-900">عنوان سطح سه - Heading 3</p>
            <p className="text-body text-ink-700">
              متن معمولی (Body) - برای پاراگراف‌ها و توضیحات اصلی صفحه استفاده می‌شود و با فونت ایران‌سنس رندر می‌شود.
            </p>
            <p className="text-body-sm text-ink-500">متن کوچک (Body Small) - برای توضیحات فرعی و برچسب‌ها.</p>
            <p className="text-caption text-ink-500">حروف کوچک (Caption) - برای برچسب‌ها و متادیتا.</p>
          </Card>
        </section>

        {/* ------------------------------------------------------------ */}
        <section id="analytics" className="flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <h2 className="text-heading-2 text-ink-900">کارت‌های شاخص (KPI)</h2>
            <Button variant="ghost" size="sm">
              مشاهده همه
            </Button>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <KpiCard
              icon={<ShoppingBag size={20} />}
              label="سفارش‌های امروز"
              sublabel="۱٬۰۰۰ سفارش"
              value="۲۶۵٬۲۲۰ ت"
              trend={{ direction: "up", label: "۱۶٫۳٪" }}
              footerLabel="مشاهده جزئیات"
            />
            <KpiCard
              icon={<Wallet size={20} />}
              label="درآمد کیف پول"
              sublabel="۱٬۲۰۰ تراکنش"
              value="۱۲۸٬۱۴۰ ت"
              trend={{ direction: "up", label: "۱۲٫۳٪" }}
              footerLabel="مشاهده جزئیات"
            />
            <KpiCard
              icon={<Users size={20} />}
              label="مشتریان جدید"
              sublabel="۲۰۰ مشتری"
              value="۸۷٬۱۶۰ ت"
              trend={{ direction: "down", label: "۴٫۲٪" }}
              footerLabel="مشاهده جزئیات"
            />
          </div>
        </section>

        {/* ------------------------------------------------------------ */}
        <section className="flex flex-col gap-4">
          <h2 className="text-heading-2 text-ink-900">دکمه‌ها</h2>
          <Card className="flex flex-col gap-6">
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="primary">اصلی</Button>
              <Button variant="secondary">ثانویه</Button>
              <Button variant="outline">حاشیه‌دار</Button>
              <Button variant="ghost">شبح</Button>
              <Button variant="danger">حذف</Button>
              <Button variant="primary" disabled>
                غیرفعال
              </Button>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="primary" size="sm">
                کوچک
              </Button>
              <Button variant="primary" size="md">
                متوسط
              </Button>
              <Button variant="primary" size="lg">
                بزرگ
              </Button>
            </div>
          </Card>
        </section>

        {/* ------------------------------------------------------------ */}
        <section className="flex flex-col gap-4">
          <h2 className="text-heading-2 text-ink-900">نشان‌ها (Badge)</h2>
          <Card className="flex flex-wrap items-center gap-3">
            <Badge variant="primary">جدید</Badge>
            <Badge variant="success">موفق</Badge>
            <Badge variant="warning">در انتظار</Badge>
            <Badge variant="danger">ناموفق</Badge>
            <Badge variant="neutral">بایگانی‌شده</Badge>
          </Card>
        </section>

        {/* ------------------------------------------------------------ */}
        <section id="customers" className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader title="ورودی‌ها (Input)" description="فیلدهای فرم با وضعیت‌های مختلف" />
            <div className="flex flex-col gap-4">
              <Input label="نام و نام خانوادگی" placeholder="مثال: علی رضایی" />
              <Input label="شماره موبایل" placeholder="۰۹۱۲۱۲۳۴۵۶۷" hint="برای دریافت کد تایید استفاده می‌شود." />
              <Input label="ایمیل" placeholder="name@example.com" defaultValue="ali@invalid" error="این ایمیل معتبر نیست." />
            </div>
          </Card>

          <Card>
            <CardHeader title="نمونه کارت با پاورقی" description="ساختار پایه کارت‌های سراسر پروژه" />
            <p className="text-body text-ink-700">
              این کارت نمونه شامل سربرگ، محتوا و پاورقی است و به‌عنوان الگوی پایه برای کارت‌های آماری، لیست‌ها و فرم‌ها در
              سراسر پروژه استفاده می‌شود.
            </p>
            <CardFooter>
              <span className="text-body-sm text-ink-500">آخرین به‌روزرسانی: امروز</span>
              <Button variant="outline" size="sm">
                مشاهده
              </Button>
            </CardFooter>
          </Card>
        </section>

        {/* ------------------------------------------------------------ */}
        <section id="wallet" className="flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <h2 className="text-heading-2 text-ink-900">فهرست نمونه</h2>
            <Button variant="outline" size="sm">
              فیلترها
            </Button>
          </div>
          <Card className="overflow-hidden p-0">
            <table className="w-full text-right">
              <thead className="border-b border-border bg-background">
                <tr className="text-caption text-ink-500">
                  <th className="px-6 py-3 font-medium">نام تامین‌کننده</th>
                  <th className="px-6 py-3 font-medium">تعداد تراکنش</th>
                  <th className="px-6 py-3 font-medium">رضایت</th>
                  <th className="px-6 py-3 font-medium">وضعیت</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                <tr>
                  <td className="px-6 py-4 text-body-sm font-medium text-ink-900">شرکت الف</td>
                  <td className="px-6 py-4 text-body-sm text-ink-700">۱۲٬۵۰۰</td>
                  <td className="px-6 py-4 text-body-sm text-ink-700">۹۷٪</td>
                  <td className="px-6 py-4">
                    <Badge variant="success">فعال</Badge>
                  </td>
                </tr>
                <tr>
                  <td className="px-6 py-4 text-body-sm font-medium text-ink-900">شرکت ب</td>
                  <td className="px-6 py-4 text-body-sm text-ink-700">۱۶٬۴۰۰</td>
                  <td className="px-6 py-4 text-body-sm text-ink-700">۹۲٪</td>
                  <td className="px-6 py-4">
                    <Badge variant="warning">در انتظار بررسی</Badge>
                  </td>
                </tr>
              </tbody>
            </table>
          </Card>
        </section>

        {/* ------------------------------------------------------------ */}
        <section id="settings" className="flex flex-col gap-4">
          <h2 className="text-heading-2 text-ink-900">نشان تجاری (Logo)</h2>
          <Card className="flex flex-wrap items-center gap-8">
            <Logo />
            <Logo showWordmark={false} />
          </Card>
        </section>
      </div>
    </AppShell>
  );
}
