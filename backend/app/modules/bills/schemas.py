"""Request/response shapes for the `bills` endpoints."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator


class BillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    label: str
    subscription_id: str
    meter_number: str | None
    is_active: bool
    created_at: datetime


class BillCreate(BaseModel):
    label: str
    subscription_id: str
    meter_number: str | None = None

    @field_validator("label", "subscription_id")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("This field cannot be empty.")
        return v.strip()


class BillUpdate(BaseModel):
    """All fields optional - only the ones sent in the request are changed."""

    label: str | None = None
    subscription_id: str | None = None
    meter_number: str | None = None
    is_active: bool | None = None

    @field_validator("label", "subscription_id")
    @classmethod
    def not_blank_if_provided(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("This field cannot be empty.")
        return v.strip() if v is not None else v


class MessageOut(BaseModel):
    message: str
