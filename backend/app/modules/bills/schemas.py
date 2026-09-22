from datetime import datetime
from uuid import UUID
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_validator


class ReferenceInfo(BaseModel):
    customer_name: str | None = None
    subscription_id: str
    contractual_power: Decimal | None = None
    tariff: str | None = None
    grid_owner: str | None = None


class BillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    label: str
    subscription_id: str
    meter_number: str | None
    is_active: bool
    created_at: datetime
    reference: ReferenceInfo | None = None


class BillCreate(BaseModel):
    label: str
    subscription_id: str
    meter_number: str | None = None

    @field_validator("label")
    @classmethod
    def not_blank_label(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("This field cannot be empty.")
        return v.strip()

    @field_validator("subscription_id")
    @classmethod
    def validate_subscription_id(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("This field cannot be empty.")
        if not v.isdigit() or len(v) != 13:
            raise ValueError("شناسه قبض باید دقیقاً ۱۳ رقم باشد.")
        if v[11] != "2":
            raise ValueError("رقم دوازدهم شناسه قبض باید ۲ باشد.")
        return v


class BillUpdate(BaseModel):
    """All fields optional - only the ones sent in the request are changed."""

    label: str | None = None
    subscription_id: str | None = None
    meter_number: str | None = None
    is_active: bool | None = None

    @field_validator("label")
    @classmethod
    def not_blank_label(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("This field cannot be empty.")
        return v.strip() if v is not None else v

    @field_validator("subscription_id")
    @classmethod
    def validate_subscription_id(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("This field cannot be empty.")
        if not v.isdigit() or len(v) != 13:
            raise ValueError("شناسه قبض باید دقیقاً ۱۳ رقم باشد.")
        if v[11] != "2":
            raise ValueError("رقم دوازدهم شناسه قبض باید ۲ باشد.")
        return v


class MessageOut(BaseModel):
    message: str
