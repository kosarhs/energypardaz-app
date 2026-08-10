"""
FastAPI application entry point.

Real routers are added and included here one module at a time. So far:
- `auth` (§7): SMS OTP + username/password login, tokens, password reset.
- `users` (§7 "Profile"): view/edit your own profile.
- `bills` (§7 "Bills"): save/edit/remove your own electricity subscriptions.
- `purchase` (§7 "Purchase"): time-of-use price quotes, orders, mock pay stub.
- `wallet` (§7 "Wallet"): balance, deposit/withdraw, real Zarinpal payment requests.
- `invoices` (§7 "Invoices"): proforma invoices + on-demand PDF download.
- `transactions` (§7 "Transactions"): filterable payment-gateway audit log.
- `tickets` (§7 "Tickets"): support ticketing, threaded replies, admin routing.
- `admin` (§7 "Admin"): user/department/ticket/transaction/pricing-config
  management and wallet-withdrawal approval, restricted to admin roles.
- `notifications` (§7 "Notifications"): notification center + mark-as-read;
  rows are created by the other modules above whenever an OTP is sent, a
  payment succeeds, or a ticket status changes. Also owns admin-initiated
  broadcast campaigns (§7 "Admin - Notification Campaigns" / §8 "Admin
  broadcasts"), sent asynchronously via Celery - see
  `notifications/admin_router.py`.
- `dashboard` (§7 "Dashboard"): read-only KPI summary + consumption/payment
  history, aggregated from the modules above.
"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.security import validate_jwt_secret_config
from app.core.uploads import UPLOAD_ROOT
from app.modules.admin.router import router as admin_router
from app.modules.auth.router import router as auth_router
from app.modules.bills.router import router as bills_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.integrations.payment_gateway import validate_payment_gateway_config
from app.modules.integrations.sms_provider import validate_sms_provider_config
from app.modules.invoices.router import router as invoices_router
from app.modules.notifications.admin_router import router as notifications_admin_router
from app.modules.notifications.router import router as notifications_router
from app.modules.purchase.router import router as purchase_router
from app.modules.tickets.router import router as tickets_router
from app.modules.transactions.router import router as transactions_router
from app.modules.users.router import router as users_router
from app.modules.wallet.router import router as wallet_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

# SECURITY: fails the whole process at boot in production if JWT_SECRET is
# missing/still the public default placeholder - found during a security
# review to have no check at all, which would let anyone forge a valid JWT
# for any user (including super_admin) using that now-public default.
validate_jwt_secret_config()

# Fails the whole process at boot (not on the first login attempt) if the
# selected SMS provider is missing required configuration - e.g. a missing
# SMS_SENDER_LINE, which Kavenegar otherwise only reports at send time as
# "412: sender line number is not valid".
validate_sms_provider_config()

# Same idea for the payment gateway - e.g. a missing PAYMENT_GATEWAY_
# MERCHANT_ID would otherwise only surface the first time a real user
# tries to pay.
validate_payment_gateway_config()

app = FastAPI(title=settings.APP_NAME)

# Without this, a browser blocks every request from the frontend
# (http://localhost:3000) to this API (http://localhost:8000) - they're
# different addresses, and browsers refuse cross-address calls by default
# unless the API explicitly allows it. Command-line tools like curl/
# PowerShell don't enforce this rule, which is why backend-only testing
# doesn't catch this, but a real browser does.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(users_router)
app.include_router(bills_router)
app.include_router(purchase_router)
app.include_router(wallet_router)
app.include_router(invoices_router)
app.include_router(transactions_router)
app.include_router(tickets_router)
app.include_router(admin_router)
app.include_router(notifications_router)
app.include_router(notifications_admin_router)
app.include_router(dashboard_router)

# Serves uploaded campaign banner images back out - see `core/uploads.py`.
# Created eagerly (not just inside the upload endpoint) so this mount
# never 404s before the first image is ever uploaded.
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_ROOT), name="uploads")


@app.get("/health")
def health_check() -> dict[str, str]:
    """Simple liveness check used to verify the backend container is up."""
    return {"status": "ok"}
