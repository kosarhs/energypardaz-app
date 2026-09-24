"""
Bills endpoints - spec آ§7 ("Bills") and behavior notes in آ§8 ("My Bills").

Every endpoint here only ever touches the *current* user's own bills -
there is no way to view or edit someone else's bill through this router.
If a bill ID doesn't belong to the caller (or doesn't exist at all), we
return a plain 404 - never a 403 - so a caller can't use this endpoint to
figure out which bill IDs exist for other users.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.bills.models import Bill
from app.modules.bills.services.reference_lookup import find_reference_bill
from app.modules.bills.schemas import BillCreate, BillOut, BillUpdate, MessageOut, ReferenceInfo
from app.modules.users.models import User

router = APIRouter(prefix="/bills", tags=["bills"])


def _get_owned_bill_or_404(db: Session, bill_id: uuid.UUID, user_id: uuid.UUID) -> Bill:
    bill = db.scalar(select(Bill).where(Bill.id == bill_id, Bill.user_id == user_id))
    if bill is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bill not found.")
    return bill


@router.get("", response_model=list[BillOut])
def list_my_bills(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BillOut]:
    bills = list(
        db.scalars(
            select(Bill)
            .where(Bill.user_id == current_user.id)
            .order_by(Bill.created_at.desc())
        )
    )

    result = []
    for bill in bills:
        item = BillOut.model_validate(bill)
        reference = find_reference_bill(db, bill.subscription_id)
        item.reference = ReferenceInfo.model_validate(reference) if reference else None
        result.append(item)

    return result


@router.post("", response_model=BillOut, status_code=status.HTTP_201_CREATED)
def create_bill(
    payload: BillCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Bill:
    bill = Bill(
        user_id=current_user.id,
        label=payload.label,
        subscription_id=payload.subscription_id,
        meter_number=payload.meter_number,
    )

    db.add(bill)
    db.commit()
    db.refresh(bill)

    result = BillOut.model_validate(bill)
    reference = find_reference_bill(db, bill.subscription_id)

    if reference:
        result.reference = ReferenceInfo.model_validate(reference)

    return result


@router.patch("/{bill_id}", response_model=BillOut)
def update_bill(
    bill_id: uuid.UUID,
    payload: BillUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Bill:
    bill = _get_owned_bill_or_404(db, bill_id, current_user.id)

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(bill, field, value)

    db.commit()
    db.refresh(bill)
    return bill


@router.delete("/{bill_id}", response_model=MessageOut)
def delete_bill(
    bill_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageOut:
    bill = _get_owned_bill_or_404(db, bill_id, current_user.id)
    db.delete(bill)
    db.commit()
    return MessageOut(message="Bill deleted.")









