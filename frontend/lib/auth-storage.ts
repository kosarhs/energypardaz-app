/**
 * Where we keep the two JWT tokens (access + refresh) in the browser.
 *
 * Why not httpOnly cookies (the ideal answer): a REAL httpOnly cookie can
 * only be set by the server via a `Set-Cookie` response header - client
 * JavaScript is physically unable to set one (that's the entire point of
 * `httpOnly`: it makes the cookie invisible to `document.cookie`/JS, so a
 * successful XSS attack still can't steal it). Our backend's auth
 * endpoints (`/auth/otp/verify`, `/auth/login`, ...) currently return the
 * tokens in the JSON response body, per the API spec - not via
 * `Set-Cookie`. Getting a real httpOnly cookie therefore needs one of:
 *
 *   1. Changing the backend to also set `Set-Cookie` on those endpoints
 *      (a public API contract change, and it would need CSRF protection
 *      added alongside it, since cookies are sent automatically by the
 *      browser on every request unlike a header the client adds itself), or
 *   2. Routing every authenticated API call through a Next.js
 *      server-side proxy ("BFF") that reads the httpOnly cookie itself
 *      and attaches the `Authorization` header server-side - client code
 *      would never see the raw token at all.
 *
 * Both are real, valid architectures - but every other already-built page
 * (dashboard, admin, support, finance, purchase, wallet...) currently
 * calls the backend directly from the browser with `Authorization: Bearer
 * <token>`, reading the token from here. Switching login's storage to an
 * httpOnly cookie without also migrating all of those pages to the proxy
 * pattern would just break them (they'd have no way to read the token to
 * put it in the header). That's a larger, cross-cutting refactor beyond
 * "update the authentication pages," so it's deliberately not done in
 * this pass - `localStorage` is used instead, matching what every other
 * already-built page already expects. This is the honest trade-off: it's
 * readable by any JS running on the page (i.e. vulnerable if the app ever
 * has an XSS bug), which a real httpOnly cookie would not be.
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
