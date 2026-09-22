/**
 * Single source of truth for the customer/staff split described in spec
 * ??10's role table. Every page-level guard (`useCustomerGuard`,
 * `useAdminGuard`) and every nav-visibility check in the admin shell reads
 * from here, so the three places a role could be checked (customer pages,
 * admin pages, admin nav) never drift out of sync with each other.
 */
import type { UserRole } from "@/lib/api";

/** Customer-facing app: dashboard, bills, purchase, wallet, invoices, transactions, support (own tickets). */
export const CUSTOMER_ROLES: UserRole[] = ["customer", "org_staff", "org_approver"];

/** Staff/admin-facing app (`/admin/*`), collectively - who even gets past the front door. */
export const STAFF_ROLES: UserRole[] = ["support_agent", "dept_admin", "super_admin"];

export function isStaffRole(role: UserRole): boolean {
  return STAFF_ROLES.includes(role);
}

export function isCustomerRole(role: UserRole): boolean {
  return CUSTOMER_ROLES.includes(role);
}

/** Where to send someone right after login/OTP-verify, based on their role - spec's customer vs. staff split. */
export function homeRouteForRole(role: UserRole): "/dashboard" | "/admin" {
  return isStaffRole(role) ? "/admin" : "/dashboard";
}

/**
 * Used inline in every customer-facing page's `getMe()` handler, right
 * after `setMe(meRes)` - if a staff member (`support_agent`/`dept_admin`/
 * `super_admin`) manually navigates to a customer URL like `/purchase` or
 * `/wallet`, this bounces them to `/admin` instead of rendering the
 * customer app. Returns `true` when it redirected, so the caller can
 * `return` immediately and skip setting any further state.
 */
export function redirectStaffAwayFromCustomerPage(
  role: UserRole,
  router: { replace: (href: string) => void }
): boolean {
  if (isStaffRole(role)) {
    router.replace("/admin");
    return true;
  }
  return false;
}

/**
 * Per-admin-PAGE permission matrix (nav visibility + page-level redirect).
 * This is the exact list the user asked for:
 *   "Users management (super_admin only), Departments management
 *   (super_admin only), Tickets (support_agent sees dept-assigned;
 *   dept_admin sees/manages dept-tickets; super_admin sees/manages all),
 *   Finance (super_admin ... ), Pricing Config (super_admin only), Reports,
 *   System Settings (super_admin only)."
 *
 * Note this is deliberately STRICTER than the backend's raw endpoint-level
 * gate in a couple of spots - e.g. `GET /admin/departments` is callable by
 * any staff role server-side (so the ticket page can label a ticket's
 * department in a dropdown), but the full "Departments management" PAGE
 * (create/rename departments) below is still `super_admin`-only, matching
 * what the user asked to see in the nav. Same idea for "Finance": the spec
 * (??10) never gave `dept_admin` a finance permission and there's no such
 * per-user flag in the data model to check, so - rather than invent one -
 * finance stays `super_admin`-only here, consistent with the backend's
 * actual enforcement (`admin/router.py`'s `SUPER_ADMIN_ONLY`).
 */
export const AdminPermission = {
  orders: (role: UserRole) => role === "super_admin",
  /** `/admin` - aggregate dashboard, visible to any staff role (each sees a scoped subset of the same metrics). */
  dashboard: (role: UserRole) => isStaffRole(role),
  /** `/admin/users` - user management, `super_admin` only. */
  users: (role: UserRole) => role === "super_admin",
  /** `/admin/departments` - full department management (create/rename), `super_admin` only. */
  departments: (role: UserRole) => role === "super_admin",
  /** `/admin/tickets` - view is any staff role; `support_agent` is read-only within the page (server-enforced too), scoped to their own department. */
  tickets: (role: UserRole) => isStaffRole(role),
  /** `/admin/finance` - transactions + wallet withdrawal approvals, `super_admin` only (see note above). */
  finance: (role: UserRole) => role === "super_admin",
  /** `/admin/pricing` - pricing_config edits, `super_admin` only. */
  pricing: (role: UserRole) => role === "super_admin",
  /** `/admin/reports` - sales tab is super_admin only, support tab is dept_admin+super_admin; the page itself is reachable by both and hides the sales tab per-role. */
  reports: (role: UserRole) => role === "dept_admin" || role === "super_admin",
  /** `/admin/settings` - system settings, `super_admin` only. */
  settings: (role: UserRole) => role === "super_admin",
  /** `/admin/notifications/campaigns` - matches the backend's `CAMPAIGN_ADMIN_ROLES` (notifications/admin_router.py) exactly - spec ??10 addendum. */
  notifications: (role: UserRole) => role === "dept_admin" || role === "super_admin",
  /** `/admin/customers` - Customer 360; dept_admin sees own-department customers, super_admin sees all. */
  customers: (role: UserRole) => role === "dept_admin" || role === "super_admin",
  creditRequests: (role: UserRole) => role === "dept_admin" || role === "super_admin",
} as const;

export const ROLE_HOME_LABEL: Record<UserRole, string> = {
  customer: "مشتری",
  org_staff: "کارمند سازمان",
  org_approver: "تأییدکننده سازمان",
  support_agent: "کارشناس پشتیبانی",
  dept_admin: "مدیر بخش",
  super_admin: "مدیر ارشد",
};


