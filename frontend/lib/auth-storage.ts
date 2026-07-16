/**
 * Where we keep the two JWT tokens (access + refresh) in the browser.
 *
 * We use the browser's `localStorage` for now - this is the simplest
 * approach and works fine for this stage of the project. A future
 * hardening pass could move to httpOnly cookies (safer against a class of
 * attacks called XSS, where malicious script injected into the page could
 * read localStorage) - that's a bigger change involving the backend too,
 * so it's deliberately not done yet.
 */

const ACCESS_TOKEN_KEY = "ep_access_token";
const REFRESH_TOKEN_KEY = "ep_refresh_token";

export function saveTokens(accessToken: string, refreshToken: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
  window.localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
}

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function clearTokens(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(ACCESS_TOKEN_KEY);
  window.localStorage.removeItem(REFRESH_TOKEN_KEY);
}
