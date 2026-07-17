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
  role: string;
  organization_id: string | null;
  is_active: boolean;
  has_password: boolean;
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
  patch: Partial<{ username: string; full_name: string; company_name: string; national_id_or_reg: string }>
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

function authGet<T>(path: string, accessToken: string): Promise<T> {
  return request(path, { headers: { Authorization: `Bearer ${accessToken}` } });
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

export function getTransactions(accessToken: string): Promise<PaymentTransaction[]> {
  return authGet("/transactions", accessToken);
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
