"""Request/response shapes for the `wallet` endpoints - all money in Toman."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.wallet.models import WalletTransactionStatus, WalletTransactionType


class WalletOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    balance: Decimal
    updated_at: datetime


class WalletTransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    type: WalletTransactionType
    amount: Decimal
    status: WalletTransactionStatus
    gateway_ref: str | None
    created_at: datetime


class DepositIn(BaseModel):
    amount: Decimal = Field(gt=0)


class DepositOut(BaseModel):
    transaction: WalletTransactionOut
    redirect_url: str


class WithdrawIn(BaseModel):
    amount: Decimal = Field(gt=0)


class WithdrawOut(BaseModel):
    transaction: WalletTransactionOut
    message: str


class MockCallbackIn(BaseModel):
    """DEV/TEST ONLY - stands in for what a real gateway webhook payload would carry."""

    status: WalletTransactionStatus

    @model_validator(mode="after")
    def only_success_or_failed(self) -> "MockCallbackIn":
        if self.status not in (WalletTransactionStatus.success, WalletTransactionStatus.failed):
            raise ValueError("status must be 'success' or 'failed'.")
        return self


class MockCallbackOut(BaseModel):
    transaction: WalletTransactionOut
    wallet: WalletOut


class VerifyDepositIn(BaseModel):
    """
    Sent by our OWN frontend's `/payment/callback` page - `authority` is
    Zarinpal's `Authority` query param from the redirect, checked against
    what was actually issued for this deposit before ever trusting it.
    """

    authority: str


class VerifyDepositOut(BaseModel):
    transaction: WalletTransactionOut
    wallet: WalletOut
    verified: bool
    message: str
