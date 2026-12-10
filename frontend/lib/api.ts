export interface CreditRequest {
  phone_number?: string;
  full_name?: string | null;
  company_name?: string | null; id: string; off_peak_kwh: string; mid_peak_kwh: string; peak_kwh: string; period_start: string; period_end: string; total_price: string; pricing_breakdown: PricingBreakdown; status: string; created_at: string; updated_at: string; }

/**
 * Small, typed wrapper around calls to the backend API.
 *
 * `NEXT_PUBLIC_API_URL` is set in docker-compose.yml so the browser knows
 * where the backend lives (http://localhost:8000 during local development).
 */

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function extractErrorMessage(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
  }
  return `Request failed with status ${status}`;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
    });
  } catch {
    // Network-level failure (backend unreachable, no internet, etc.)
    throw new ApiError(0, "Network error");
  }

  if (!response.ok) {
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      // Response had no JSON body - fine, we just won't have a detail message.
    }
    throw new ApiError(response.status, extractErrorMessage(body, response.status));
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface Me {
  id: string;
  phone_number: string;
  username: string | null;
  national_id_or_reg: string | null;
  full_name: string | null;
  company_name: string | null;
  email: string | null;
  landline: string | null;
  address: string | null;
  profile_completed: boolean;
  role: UserRole;
  organization_id: string | null;
  department_id: string | null;
  is_active: boolean;
  has_password: boolean;
  // Promotional-broadcast opt-out - never affects transactional/announcement sends.
  marketing_opt_in: boolean;
  created_at: string;
  updated_at: string;
}

export function requestOtp(phoneNumber: string): Promise<{ message: string }> {
  return request("/auth/otp/request", {
    method: "POST",
    body: JSON.stringify({ phone_number: phoneNumber }),
  });
}

export function verifyOtp(phoneNumber: string, code: string): Promise<TokenPair> {
  return request("/auth/otp/verify", {
    method: "POST",
    body: JSON.stringify({ phone_number: phoneNumber, code }),
  });
}

export function loginWithPassword(username: string, password: string): Promise<TokenPair> {
  return request("/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}

export function logout(refreshToken: string): Promise<{ message: string }> {
  return request("/auth/logout", {
    method: "POST",
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
}

export function requestPasswordReset(phoneNumber: string): Promise<{ message: string }> {
  return request("/auth/password/forgot", {
    method: "POST",
    body: JSON.stringify({ phone_number: phoneNumber }),
  });
}

export function resetPassword(phoneNumber: string, code: string, newPassword: string): Promise<{ message: string }> {
  return request("/auth/password/reset", {
    method: "POST",
    body: JSON.stringify({ phone_number: phoneNumber, code, new_password: newPassword }),
  });
}

export function getMe(accessToken: string): Promise<Me> {
  return request("/users/me", {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
}

export function updateMe(
  accessToken: string,
  patch: Partial<{
    username: string;
    full_name: string;
    company_name: string;
    national_id_or_reg: string;
    email: string;
    landline: string;
    address: string;
  }>
): Promise<Me> {
  return request("/users/me", {
    method: "PATCH",
    headers: { Authorization: `Bearer ${accessToken}` },
    body: JSON.stringify(patch),
  });
}

export function setPassword(
  accessToken: string,
  newPassword: string,
  currentPassword?: string
): Promise<{ message: string }> {
  return request("/users/me/password", {
    method: "POST",
    headers: { Authorization: `Bearer ${accessToken}` },
    body: JSON.stringify({
      new_password: newPassword,
      current_password: currentPassword ?? null,
    }),
  });
}

export function updateNotificationPreferences(accessToken: string, marketingOptIn: boolean): Promise<Me> {
  return request("/users/me/notification-preferences", {
    method: "PATCH",
    headers: { Authorization: `Bearer ${accessToken}` },
    body: JSON.stringify({ marketing_opt_in: marketingOptIn }),
  });
}

function authGet<T>(path: string, accessToken: string): Promise<T> {
  return request(path, { headers: { Authorization: `Bearer ${accessToken}` } });
}

function authSend<T>(path: string, accessToken: string, method: string, body?: unknown): Promise<T> {
  return request(path, {
    method,
    headers: { Authorization: `Bearer ${accessToken}` },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
}

export interface DashboardSummary {
  monthly_savings: string;
  cumulative_savings: string;
  wallet_balance: string;
  open_ticket_count: number;
}

export interface ConsumptionHistoryPoint {
  period: string; // "YYYY-MM"
  off_peak_kwh: string;
  mid_peak_kwh: string;
  peak_kwh: string;
  green_kwh: string;
  uninterruptible_kwh: string;
  total_kwh: string;
}

export interface PaymentHistoryPoint {
  period: string; // "YYYY-MM"
  total_amount: string;
}

export function getDashboardSummary(accessToken: string): Promise<DashboardSummary> {
  return authGet("/dashboard/summary", accessToken);
}

export function getConsumptionHistory(accessToken: string, months = 6): Promise<ConsumptionHistoryPoint[]> {
  return authGet(`/dashboard/consumption-history?months=${months}`, accessToken);
}

export function getPaymentHistory(accessToken: string, months = 6): Promise<PaymentHistoryPoint[]> {
  return authGet(`/dashboard/payment-history?months=${months}`, accessToken);
}

export type PaymentTransactionStatus = "pending" | "success" | "failed";

export interface PaymentTransaction {
  id: string;
  related_type: "wallet_topup" | "order_payment";
  related_id: string;
  amount: string;
  gateway: string;
  gateway_ref: string;
  status: PaymentTransactionStatus;
  created_at: string;
}

export function getTransactions(
  accessToken: string,
  filters?: { status?: PaymentTransactionStatus; date_from?: string; date_to?: string }
): Promise<PaymentTransaction[]> {
  const params = new URLSearchParams();
  if (filters?.status) params.set("status", filters.status);
  if (filters?.date_from) params.set("date_from", filters.date_from);
  if (filters?.date_to) params.set("date_to", filters.date_to);
  const query = params.toString();
  return authGet(`/transactions${query ? `?${query}` : ""}`, accessToken);
}

export type InvoiceStatus = "open" | "closed" | "cancelled";

export interface Invoice {
  id: string;
  order_id: string | null;
  type: "proforma" | "final";
  number: string;
  amount: string;
  status: InvoiceStatus;
  pdf_url: string | null;
  valid_until: string | null;
  created_at: string;
}

export function getInvoices(accessToken: string): Promise<Invoice[]> {
  return authGet("/invoices", accessToken);
}

export function createProformaInvoice(
  accessToken: string,
  payload: { order_id?: string } | { amount: string }
): Promise<Invoice> {
  return authSend("/invoices/proforma", accessToken, "POST", payload);
}

/**
 * The PDF endpoint returns raw binary (not JSON), so this bypasses the
 * generic `request()` helper (which always calls `response.json()`) and
 * fetches directly instead.
 */
export async function fetchInvoicePdfBlob(accessToken: string, invoiceId: string): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}/invoices/${invoiceId}/pdf`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    });
  } catch {
    throw new ApiError(0, "Network error");
  }
  if (!response.ok) {
    throw new ApiError(response.status, `Request failed with status ${response.status}`);
  }
  return response.blob();
}
export async function fetchFinalInvoiceExcelBlob(
  accessToken: string,
  invoiceId: string
): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}/invoices/${invoiceId}/final-excel`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    });
  } catch {
    throw new ApiError(0, "Network error");
  }
  if (!response.ok) {
    throw new ApiError(response.status, `Request failed with status ${response.status}`);
  }
  return response.blob();
}

export async function fetchInvoiceProformaExcelBlob(
  accessToken: string,
  invoiceId: string
): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}/invoices/${invoiceId}/proforma-excel`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    });
  } catch {
    throw new ApiError(0, "Network error");
  }
  if (!response.ok) {
    throw new ApiError(response.status, `Request failed with status ${response.status}`);
  }
  return response.blob();
}
export interface ReferenceInfo {
  customer_name: string | null;
  subscription_id: string;
  contractual_power: string | null;
  tariff: string | null;
  grid_owner: string | null;
}

export interface Bill {
  id: string;
  label: string;
  subscription_id: string;
  meter_number: string | null;
  is_active: boolean;
  created_at: string;
  reference: ReferenceInfo | null;
}

export function getBills(accessToken: string): Promise<Bill[]> {
  return authGet("/bills", accessToken);
}

export function createBill(
  accessToken: string,
  payload: { label: string; subscription_id: string; meter_number?: string | null }
): Promise<Bill> {
  return authSend("/bills", accessToken, "POST", payload);
}

export function updateBill(
  accessToken: string,
  billId: string,
  payload: Partial<{ label: string; subscription_id: string; meter_number: string | null; is_active: boolean }>
): Promise<Bill> {
  return authSend(`/bills/${billId}`, accessToken, "PATCH", payload);
}

export function deleteBill(accessToken: string, billId: string): Promise<{ message: string }> {
  return authSend(`/bills/${billId}`, accessToken, "DELETE");
}

export interface PricingBreakdownItem {
  kwh: number;
  rate: number;
  subtotal: number;
}

export interface PricingBreakdown {
  off_peak: PricingBreakdownItem;
  mid_peak: PricingBreakdownItem;
  peak: PricingBreakdownItem;
  green: PricingBreakdownItem;
  uninterruptible: PricingBreakdownItem;
  total: number;
}

export interface PurchasePriceQuote {
  total_price: string;
  pricing_breakdown: PricingBreakdown;
}

export interface PurchaseQuote {
  cash: PurchasePriceQuote;
  credit: PurchasePriceQuote;
  green_eligibility_kwh: string;

}
export interface PurchaseRates {
  off_peak: string;
  mid_peak: string;
  peak: string;
  green: string;
  uninterruptible: string;
  updated_at: string;
}

export function getPurchaseRates(accessToken: string): Promise<PurchaseRates> {
  return authGet("/purchase/rates", accessToken);
}

export async function fetchQuoteProformaExcelBlob(accessToken: string, payload: { purchase_type: "cash" | "credit"; total_price: string; pricing_breakdown: PricingBreakdown }): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}/invoices/proforma/quote-excel`, {
      method: "POST",
      headers: { Authorization: `Bearer ${accessToken}`, "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new ApiError(0, "Network error");
  }
  if (!response.ok) {
    throw new ApiError(response.status, `Request failed with status ${response.status}`);
  }
  return response.blob();
}

export function getPurchaseQuote(
  accessToken: string,
  payload: { off_peak_kwh: string; mid_peak_kwh: string; peak_kwh: string; green_kwh: string; uninterruptible_kwh: string }
): Promise<PurchaseQuote> {
  return authSend("/purchase/quote", accessToken, "POST", payload);
}

export type OrderStatus = "draft" | "pending_payment" | "paid" | "failed" | "cancelled";

export interface Order {
  id: string;
  bill_id: string | null;
  off_peak_kwh: string;
  mid_peak_kwh: string;
  peak_kwh: string;
  green_kwh: string;
  uninterruptible_kwh: string;
  period_start: string;
  period_end: string;
  purchase_type: "cash" | "credit";
  total_price: string;
  pricing_breakdown: PricingBreakdown;
  status: OrderStatus;
  paid_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminOrder extends Order {
  customer_id: string;
  phone_number: string;
  full_name: string | null;
  company_name: string | null;
  bill_label: string | null;
  subscription_id: string | null;
  green_kwh: string;
  uninterruptible_kwh: string;
  purchase_type: "cash" | "credit";
}
export function createCreditRequest(accessToken: string, payload: { off_peak_kwh: string; mid_peak_kwh: string; peak_kwh: string; green_kwh: string; uninterruptible_kwh: string; period_start: string; period_end: string }): Promise<CreditRequest> {
  return authSend("/purchase/credit-requests", accessToken, "POST", payload);
}

export function createOrder(
  accessToken: string,
  payload: {
    bill_id: string | null;
    purchase_type: "cash" | "credit";
    off_peak_kwh: string;
    mid_peak_kwh: string;
    peak_kwh: string;
    green_kwh: string;
    uninterruptible_kwh: string;
    period_start: string;
    period_end: string;
  },
): Promise<Order> {
  return authSend("/purchase/orders", accessToken, "POST", payload);
}
export function getOrders(accessToken: string): Promise<Order[]> {
  return authGet("/purchase/orders", accessToken);
}

export function payOrder(accessToken: string, orderId: string): Promise<{ redirect_url: string; message: string }> {
  return authSend(`/purchase/orders/${orderId}/pay`, accessToken, "POST");
}

export function continueOrderPayment(
  accessToken: string,
  orderId: string,
): Promise<{ redirect_url: string; message: string }> {
  return authSend(
    `/purchase/orders/${orderId}/continue-payment`,
    accessToken,
    "POST",
  );
}

export function cancelOrder(
  accessToken: string,
  orderId: string,
): Promise<Order> {
  return authSend(
    `/purchase/orders/${orderId}/cancel`,
    accessToken,
    "POST",
  );
}
export function mockConfirmPayment(
  accessToken: string,
  orderId: string,
  status: "paid" | "failed"
): Promise<Order> {
  return authSend(`/purchase/orders/${orderId}/mock-confirm-payment`, accessToken, "POST", { status });
}

export interface OrderVerifyPaymentResult {
  order: Order;
  verified: boolean;
  message: string;
}

export function verifyOrderPayment(
  accessToken: string,
  orderId: string,
  authority: string
): Promise<OrderVerifyPaymentResult> {
  return authSend(`/purchase/orders/${orderId}/verify-payment`, accessToken, "POST", { authority });
}

export type WalletTransactionType = "deposit" | "withdraw";
export type WalletTransactionStatus = "pending" | "success" | "failed";

export interface Wallet {
  id: string;
  balance: string;
  updated_at: string;
}

export interface WalletTransaction {
  id: string;
  type: WalletTransactionType;
  amount: string;
  status: WalletTransactionStatus;
  gateway_ref: string | null;
  created_at: string;
}

export function getWallet(accessToken: string): Promise<Wallet> {
  return authGet("/wallet", accessToken);
}

export function getWalletTransactions(accessToken: string): Promise<WalletTransaction[]> {
  return authGet("/wallet/transactions", accessToken);
}

export function depositToWallet(
  accessToken: string,
  amount: string
): Promise<{ transaction: WalletTransaction; redirect_url: string }> {
  return authSend("/wallet/deposit", accessToken, "POST", { amount });
}

export function withdrawFromWallet(
  accessToken: string,
  amount: string
): Promise<{ transaction: WalletTransaction; message: string }> {
  return authSend("/wallet/withdraw", accessToken, "POST", { amount });
}

export function mockWalletCallback(
  accessToken: string,
  transactionId: string,
  status: "success" | "failed"
): Promise<{ transaction: WalletTransaction; wallet: Wallet }> {
  return authSend(`/wallet/transactions/${transactionId}/mock-callback`, accessToken, "POST", { status });
}

export interface WalletVerifyPaymentResult {
  transaction: WalletTransaction;
  wallet: Wallet;
  verified: boolean;
  message: string;
}

export function verifyWalletDeposit(
  accessToken: string,
  transactionId: string,
  authority: string
): Promise<WalletVerifyPaymentResult> {
  return authSend(`/wallet/transactions/${transactionId}/verify-payment`, accessToken, "POST", { authority });
}

export type TicketPriority = "normal" | "urgent";
export type TicketStatus = "open" | "in_review" | "assigned" | "closed";
export type TicketMessageSenderType = "user" | "agent";

export interface TicketMessage {
  id: string;
  sender_type: TicketMessageSenderType;
  message: string;
  attachment_url: string | null;
  created_at: string;
}

export interface Ticket {
  id: string;
  department_id: string | null;
  category: string;
  priority: TicketPriority;
  status: TicketStatus;
  subject: string;
  sla_due_at: string | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface TicketDetail extends Ticket {
  /** Display name of the ticket owner (customer). Built by the backend from
   *  full_name ط·آ£ط¢آ¢ط£آ¢أ¢â€ڑآ¬ط¢آ ط£آ¢أ¢â€ڑآ¬أ¢â€‍آ¢ username ط·آ£ط¢آ¢ط£آ¢أ¢â€ڑآ¬ط¢آ ط£آ¢أ¢â€ڑآ¬أ¢â€‍آ¢ phone_number. Used by staff to label customer
   *  messages in the conversation view. Customers only see their own ticket,
   *  so showing this to them is safe (they already know their own name). */
  user_display_name: string;
  messages: TicketMessage[];
}

export function getTickets(accessToken: string): Promise<Ticket[]> {
  return authGet("/tickets", accessToken);
}

export function getTicket(accessToken: string, ticketId: string): Promise<TicketDetail> {
  return authGet(`/tickets/${ticketId}`, accessToken);
}

export function createTicket(
  accessToken: string,
  payload: { subject: string; category: string; priority: TicketPriority; message: string }
): Promise<TicketDetail> {
  return authSend("/tickets", accessToken, "POST", payload);
}

export function addTicketMessage(
  accessToken: string,
  ticketId: string,
  message: string
): Promise<TicketMessage> {
  return authSend(`/tickets/${ticketId}/messages`, accessToken, "POST", { message });
}

export type NotificationChannel = "sms" | "push" | "email" | "in_app";
export type CampaignCategory = "transactional" | "promotional" | "announcement";

/**
 * Just enough of the parent broadcast campaign for the notification bell
 * to render a rich card (banner + CTA) and grey out an expired offer -
 * `null` on every automatic/system notification (OTP, payment, ticket).
 */
export interface NotificationCampaignSummary {
  id: string;
  category: CampaignCategory;
  image_url: string | null;
  cta_label: string | null;
  cta_link: string | null;
  is_expired: boolean;
}

export interface NotificationItem {
  id: string;
  channel: NotificationChannel;
  template_key: string;
  payload: Record<string, string | undefined>;
  status: string;
  sent_at: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
  campaign_id: string | null;
  campaign: NotificationCampaignSummary | null;
}

export function getNotifications(accessToken: string, filters?: { is_read?: boolean }): Promise<NotificationItem[]> {
  const params = new URLSearchParams();
  if (filters?.is_read !== undefined) params.set("is_read", String(filters.is_read));
  const query = params.toString();
  return authGet(`/notifications${query ? `?${query}` : ""}`, accessToken);
}

export function markNotificationRead(accessToken: string, notificationId: string): Promise<NotificationItem> {
  return authSend(`/notifications/${notificationId}/read`, accessToken, "PATCH");
}

// ---------------------------------------------------------------------------
// Admin - notification campaigns (broadcasts).
// ---------------------------------------------------------------------------

export type CampaignTargetType = "all_users" | "by_role" | "single_user";
export type CampaignStatus = "draft" | "scheduled" | "sending" | "sent" | "failed";

export interface NotificationCampaign {
  id: string;
  title: string;
  body: string;
  category: CampaignCategory;
  image_url: string | null;
  cta_label: string | null;
  cta_link: string | null;
  channels: string[];
  target_type: CampaignTargetType;
  // Role name for `by_role`, user id for `single_user`, `null` for `all_users`.
  target_value: string | null;
  scheduled_at: string | null;
  status: CampaignStatus;
  expires_at: string | null;
  created_by: string;
  created_at: string;
  updated_at: string;
  sent_at: string | null;
  is_expired: boolean;
}

export interface NotificationCampaignStats extends NotificationCampaign {
  recipient_count: number;
  delivered_count: number;
  read_count: number;
}

export interface NotificationCampaignPreview {
  title: string;
  body: string;
  image_url: string | null;
  cta_label: string | null;
  cta_link: string | null;
  cta_expired: boolean;
  channels: string[];
  category: CampaignCategory;
  estimated_recipient_count: number;
}

export interface NotificationCampaignCreateInput {
  title: string;
  body: string;
  category: CampaignCategory;
  image_url?: string | null;
  cta_label?: string | null;
  cta_link?: string | null;
  channels: string[];
  target_type: CampaignTargetType;
  target_value?: string | null;
  scheduled_at?: string | null;
  expires_at?: string | null;
}

export function getCampaigns(accessToken: string): Promise<NotificationCampaignStats[]> {
  return authGet("/admin/notifications/campaigns", accessToken);
}

export function getCampaign(accessToken: string, campaignId: string): Promise<NotificationCampaignStats> {
  return authGet(`/admin/notifications/campaigns/${campaignId}`, accessToken);
}

export function createCampaign(
  accessToken: string,
  payload: NotificationCampaignCreateInput
): Promise<NotificationCampaign> {
  return authSend("/admin/notifications/campaigns", accessToken, "POST", payload);
}

export function previewCampaign(accessToken: string, campaignId: string): Promise<NotificationCampaignPreview> {
  return authSend(`/admin/notifications/campaigns/${campaignId}/preview`, accessToken, "POST");
}

export function sendCampaign(accessToken: string, campaignId: string): Promise<NotificationCampaign> {
  return authSend(`/admin/notifications/campaigns/${campaignId}/send`, accessToken, "POST");
}

export function deleteCampaign(accessToken: string, campaignId: string): Promise<void> {
  return authSend(`/admin/notifications/campaigns/${campaignId}`, accessToken, "DELETE");
}

/**
 * Multipart upload, so - like `fetchInvoicePdfBlob` - this bypasses the
 * generic `request()` helper (which always sets `Content-Type: application/
 * json`) and posts a `FormData` body directly instead.
 */
export async function uploadCampaignImage(accessToken: string, file: File): Promise<{ url: string }> {
  const formData = new FormData();
  formData.append("file", file);

  let response: Response;
  try {
    response = await fetch(`${API_URL}/admin/notifications/campaigns/upload-image`, {
      method: "POST",
      headers: { Authorization: `Bearer ${accessToken}` },
      body: formData,
    });
  } catch {
    throw new ApiError(0, "Network error");
  }
  if (!response.ok) {
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      // No JSON body - fine, we just won't have a detail message.
    }
    throw new ApiError(response.status, extractErrorMessage(body, response.status));
  }
  return response.json();
}

export type UserRole = "customer" | "org_staff" | "org_approver" | "support_agent" | "dept_admin" | "super_admin";

export interface AdminUser {
  id: string;
  phone_number: string;
  username: string | null;
  national_id_or_reg: string | null;
  full_name: string | null;
  company_name: string | null;
  role: UserRole;
  department_id: string | null;
  is_active: boolean;
  has_password: boolean;
  created_at: string;
  updated_at: string;
}

export function getAdminUsers(
  accessToken: string,
  filters?: { role?: UserRole; is_active?: boolean; search?: string }
): Promise<AdminUser[]> {
  const params = new URLSearchParams();
  if (filters?.role) params.set("role", filters.role);
  if (filters?.is_active !== undefined) params.set("is_active", String(filters.is_active));
  if (filters?.search) params.set("search", filters.search);
  const query = params.toString();
  return authGet(`/admin/users${query ? `?${query}` : ""}`, accessToken);
}

export function updateAdminUser(
  accessToken: string,
  userId: string,
  payload: Partial<{
    full_name: string;
    company_name: string;
    national_id_or_reg: string;
    is_active: boolean;
    role: UserRole;
    department_id: string | null;
    new_password: string;
  }>
): Promise<AdminUser> {
  return authSend(`/admin/users/${userId}`, accessToken, "PATCH", payload);
}

export interface Department {
  id: string;
  name: string;
  created_at: string;
}

export function getDepartments(accessToken: string): Promise<Department[]> {
  return authGet("/admin/departments", accessToken);
}

export function createDepartment(accessToken: string, name: string): Promise<Department> {
  return authSend("/admin/departments", accessToken, "POST", { name });
}

export function updateDepartment(accessToken: string, departmentId: string, name: string): Promise<Department> {
  return authSend(`/admin/departments/${departmentId}`, accessToken, "PATCH", { name });
}

export interface AdminTicket {
  id: string;
  user_id: string;
  department_id: string | null;
  category: string;
  priority: TicketPriority;
  status: TicketStatus;
  subject: string;
  sla_due_at: string | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
}

export function getAdminTickets(
  accessToken: string,
  filters?: { status?: TicketStatus; department_id?: string }
): Promise<AdminTicket[]> {
  const params = new URLSearchParams();
  if (filters?.status) params.set("status", filters.status);
  if (filters?.department_id) params.set("department_id", filters.department_id);
  const query = params.toString();
  return authGet(`/admin/tickets${query ? `?${query}` : ""}`, accessToken);
}

export function updateAdminTicket(
  accessToken: string,
  ticketId: string,
  payload: Partial<{ status: TicketStatus; priority: TicketPriority; department_id: string; sla_due_at: string | null }>
): Promise<AdminTicket> {
  return authSend(`/admin/tickets/${ticketId}`, accessToken, "PATCH", payload);
}

export interface AdminTransaction {
  id: string;
  user_id: string;
  related_type: "wallet_topup" | "order_payment";
  related_id: string;
  amount: string;
  gateway: string;
  gateway_ref: string;
  status: PaymentTransactionStatus;
  created_at: string;
}

export function getAdminTransactions(
  accessToken: string,
  filters?: { status?: PaymentTransactionStatus; gateway?: string; user_id?: string; date_from?: string; date_to?: string }
): Promise<AdminTransaction[]> {
  const params = new URLSearchParams();
  if (filters?.status) params.set("status", filters.status);
  if (filters?.gateway) params.set("gateway", filters.gateway);
  if (filters?.user_id) params.set("user_id", filters.user_id);
  if (filters?.date_from) params.set("date_from", filters.date_from);
  if (filters?.date_to) params.set("date_to", filters.date_to);
  const query = params.toString();
  return authGet(`/admin/transactions${query ? `?${query}` : ""}`, accessToken);
}

export interface AdminWalletWithdrawal {
  id: string;
  wallet_id: string;
  user_id: string;
  amount: string;
  status: WalletTransactionStatus;
  created_at: string;
}

export function getWalletWithdrawals(
  accessToken: string,
  status?: WalletTransactionStatus
): Promise<AdminWalletWithdrawal[]> {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  const query = params.toString();
  return authGet(`/admin/wallet-withdrawals${query ? `?${query}` : ""}`, accessToken);
}

export function approveWithdrawal(accessToken: string, transactionId: string): Promise<AdminWalletWithdrawal> {
  return authSend(`/admin/wallet-withdrawals/${transactionId}/approve`, accessToken, "POST");
}

export function rejectWithdrawal(accessToken: string, transactionId: string): Promise<AdminWalletWithdrawal> {
  return authSend(`/admin/wallet-withdrawals/${transactionId}/reject`, accessToken, "POST");
}

export interface PricingConfigItem {
  key: string;
  value: Record<string, unknown>;
  updated_by: string | null;
  updated_at: string;
}

export function getPricingConfig(accessToken: string): Promise<PricingConfigItem[]> {
  return authGet("/admin/pricing-config", accessToken);
}

export function updatePricingConfig(
  accessToken: string,
  updates: Record<string, Record<string, unknown>>
): Promise<PricingConfigItem[]> {
  return authSend("/admin/pricing-config", accessToken, "PATCH", { updates });
}

export interface ReportPeriod {
  date_from: string | null;
  date_to: string | null;
}

export interface SalesReport {
  period: ReportPeriod;
  paid_order_count: number;
  total_revenue: string;
  average_order_value: string;
  consumption: {
    off_peak_kwh: string;
    mid_peak_kwh: string;
    peak_kwh: string;
    total_kwh: string;
  };
}

export interface SupportDepartmentBreakdown {
  department_id: string | null;
  department_name: string;
  ticket_count: number;
}

export interface SupportReport {
  period: ReportPeriod;
  total_tickets: number;
  open_tickets: number;
  closed_tickets: number;
  overdue_tickets: number;
  average_resolution_hours: number | null;
  by_department: SupportDepartmentBreakdown[];
}

export function getSalesReport(
  accessToken: string,
  filters?: { date_from?: string; date_to?: string }
): Promise<SalesReport> {
  const params = new URLSearchParams();
  if (filters?.date_from) params.set("date_from", filters.date_from);
  if (filters?.date_to) params.set("date_to", filters.date_to);
  const query = params.toString();
  return authGet(`/admin/reports/sales${query ? `?${query}` : ""}`, accessToken);
}

export function getSupportReport(
  accessToken: string,
  filters?: { date_from?: string; date_to?: string }
): Promise<SupportReport> {
  const params = new URLSearchParams();
  if (filters?.date_from) params.set("date_from", filters.date_from);
  if (filters?.date_to) params.set("date_to", filters.date_to);
  const query = params.toString();
  return authGet(`/admin/reports/support${query ? `?${query}` : ""}`, accessToken);
}

/**
 * Excel/PDF report exports return raw binary, so - like
 * `fetchInvoicePdfBlob` above - this bypasses the generic `request()`
 * helper and fetches directly instead.
 */
export async function fetchReportExportBlob(
  accessToken: string,
  reportType: "sales" | "support",
  format: "xlsx" | "pdf",
  filters?: { date_from?: string; date_to?: string }
): Promise<Blob> {
  const params = new URLSearchParams({ format });
  if (filters?.date_from) params.set("date_from", filters.date_from);
  if (filters?.date_to) params.set("date_to", filters.date_to);

  let response: Response;
  try {
    response = await fetch(`${API_URL}/admin/reports/${reportType}/export?${params.toString()}`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    });
  } catch {
    throw new ApiError(0, "Network error");
  }
  if (!response.ok) {
    throw new ApiError(response.status, `Request failed with status ${response.status}`);
  }
  return response.blob();
}

export interface SystemSettings {
  app_name: string;
  environment: string;
  sms_provider: string;
  payment_gateway: string;
  price_engine_mode: string;
  bill_extraction_mode: string;
  optimizer_mode: string;
  proforma_validity_days: number;
}

export function getSystemSettings(accessToken: string): Promise<SystemSettings> {
  return authGet("/admin/settings", accessToken);
}

// ---------------------------------------------------------------------------
// Customer 360 ط·آ£ط¢آ¢ط£آ¢أ¢â‚¬ع‘ط¢آ¬ط£آ¢أ¢â€ڑآ¬أ¢â‚¬إ’ types and API client functions
// ---------------------------------------------------------------------------

/** Minimal customer row for the list view. */
export interface AdminCustomerSummary {
  id: string;
  phone_number: string;
  username: string | null;
  full_name: string | null;
  company_name: string | null;
  national_id_or_reg: string | null;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

/** Full safe profile ط·آ£ط¢آ¢ط£آ¢أ¢â‚¬ع‘ط¢آ¬ط£آ¢أ¢â€ڑآ¬أ¢â‚¬إ’ never contains password_hash or auth credentials. */
export interface AdminCustomerProfile {
  id: string;
  phone_number: string;
  username: string | null;
  full_name: string | null;
  company_name: string | null;
  national_id_or_reg: string | null;
  role: UserRole;
  department_id: string | null;
  is_active: boolean;
  marketing_opt_in: boolean;
  created_at: string;
  updated_at: string;
}

export interface CustomerOverview {
  wallet_balance: string;
  open_ticket_count: number;
  monthly_savings: string;
  cumulative_savings: string;
}

export function getAdminCustomers(
  accessToken: string,
  filters?: { search?: string; is_active?: boolean }
): Promise<AdminCustomerSummary[]> {
  const params = new URLSearchParams();
  if (filters?.search) params.set("search", filters.search);
  if (filters?.is_active !== undefined) params.set("is_active", String(filters.is_active));
  const query = params.toString();
  return authGet(`/admin/customers${query ? `?${query}` : ""}`, accessToken);
}

export function getAdminCustomer(accessToken: string, customerId: string): Promise<AdminCustomerProfile> {
  return authGet(`/admin/customers/${customerId}`, accessToken);
}

export function getAdminCustomerOverview(accessToken: string, customerId: string): Promise<CustomerOverview> {
  return authGet(`/admin/customers/${customerId}/overview`, accessToken);
}

export function getAdminCustomerOrders(accessToken: string, customerId: string): Promise<Order[]> {
  return authGet(`/admin/customers/${customerId}/orders`, accessToken);
}
export function getAdminOrders(accessToken: string): Promise<AdminOrder[]> 
{  return authGet("/admin/orders", accessToken);
}
export function getAdminCustomerConsumption(
  accessToken: string,
  customerId: string,
  months = 6
): Promise<ConsumptionHistoryPoint[]> {
  return authGet(`/admin/customers/${customerId}/consumption?months=${months}`, accessToken);
}

export function getAdminCustomerWallet(accessToken: string, customerId: string): Promise<Wallet> {
  return authGet(`/admin/customers/${customerId}/wallet`, accessToken);
}

export function getAdminCustomerWalletTransactions(
  accessToken: string,
  customerId: string
): Promise<WalletTransaction[]> {
  return authGet(`/admin/customers/${customerId}/wallet/transactions`, accessToken);
}

export function getAdminCustomerTransactions(
  accessToken: string,
  customerId: string
): Promise<PaymentTransaction[]> {
  return authGet(`/admin/customers/${customerId}/transactions`, accessToken);
}

export function getAdminCustomerInvoices(accessToken: string, customerId: string): Promise<Invoice[]> {
  return authGet(`/admin/customers/${customerId}/invoices`, accessToken);
}

export function getAdminCustomerBills(accessToken: string, customerId: string): Promise<Bill[]> {
  return authGet(`/admin/customers/${customerId}/bills`, accessToken);
}

export function getAdminCustomerTickets(accessToken: string, customerId: string): Promise<AdminTicket[]> {
  return authGet(`/admin/customers/${customerId}/tickets`, accessToken);
}



export function getAdminCreditRequests(accessToken: string): Promise<CreditRequest[]> {
  return authGet("/admin/credit-requests", accessToken);
}


export interface CreditAccount {
  has_account: boolean;
  credit_limit: string;
  credit_used: string;
  credit_remaining: string;
  current_debt: string;
  overdue_debt: string;
  next_due_date: string | null;
  latest_request_status: string | null;
}

export interface AdminCustomerCreditRequest {
  id: string;
  off_peak_kwh: string;
  mid_peak_kwh: string;
  peak_kwh: string;
  period_start: string;
  period_end: string;
  total_price: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface AdminCustomerCreditDebt {
  id: string;
  order_id: string;
  amount: string;
  purchase_date: string;
  due_date: string;
  status: string;
  settled_at: string | null;
  delay_days: number;
}

export interface AdminCustomerCredit {
  has_account: boolean;
  credit_account_id: string | null;
  credit_limit: string;
  repayment_days: number | null;
  credit_used: string;
  credit_remaining: string;
  current_debt: string;
  overdue_debt: string;
  next_due_date: string | null;
  requests: AdminCustomerCreditRequest[];
  debts: AdminCustomerCreditDebt[];
}

export interface AdminCreditRequestAction {
  id: string;
  status: string;
  credit_limit: string;
  repayment_days: number | null;
  message: string;
}

export function getCreditAccount(accessToken: string): Promise<CreditAccount> { return authGet("/purchase/credit-account", accessToken); }
export function getAdminCustomerCredit(accessToken: string, customerId: string): Promise<AdminCustomerCredit> { return authGet(`/admin/customers/${customerId}/credit`, accessToken); }
export function updateAdminCustomerCredit(accessToken: string, customerId: string, payload: { credit_limit: string; repayment_days: number }): Promise<AdminCustomerCredit> { return authSend(`/admin/customers/${customerId}/credit`, accessToken, "PATCH", payload); }
export function approveAdminCreditRequest(accessToken: string, requestId: string, payload: { credit_limit: string; repayment_days: number; note?: string | null }): Promise<AdminCreditRequestAction> { return authSend(`/admin/credit-requests/${requestId}/approve`, accessToken, "POST", payload); }
export function rejectAdminCreditRequest(accessToken: string, requestId: string, note?: string | null): Promise<AdminCreditRequestAction> { const query = note ? `?note=${encodeURIComponent(note)}` : ""; return authSend(`/admin/credit-requests/${requestId}/reject${query}`, accessToken, "POST"); }






