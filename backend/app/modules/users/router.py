"""
Profile endpoints - spec §7 ("Profile").

Both endpoints operate on "myself" only - there is no way for a regular user
to view or edit anyone else's profile here. `get_current_user` (see
`app/core/deps.py`) is what enforces "you must send a valid access token,
and it must belong to this user" - this is the RBAC-at-the-API-layer rule
from spec §4.6, applied at its simplest: everyone is allowed to manage their
own profile, nobody is allowed to manage anyone else's through this route.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.rate_limit import rate_limiter
from app.core.security import hash_password, verify_password
from app.db.session import get_db
from app.modules.users.models import User
from app.modules.users.schemas import (
    MessageOut,
    NotificationPreferencesUpdate,
    SetPasswordIn,
    UserMeOut,
    UserMeUpdate,
)

router = APIRouter(prefix="/users", tags=["users"])

# Same spirit as the login rate limit in the auth module: someone guessing
# at `current_password` shouldn't get unlimited attempts.
_set_password_limiter = rate_limiter("set_password", max_requests=5, window_seconds=900)


@router.get("/me", response_model=UserMeOut)
def get_my_profile(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.patch("/me", response_model=UserMeOut)
def update_my_profile(
    payload: UserMeUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    # `exclude_unset` means: only touch fields the caller actually included
    # in the request body. A field left out entirely is untouched; a field
    # explicitly sent as empty/null clears it (see UserMeUpdate.blank_to_none).
    updates = payload.model_dump(exclude_unset=True)

    for field, value in updates.items():
            setattr(current_user, field, value)

    required_profile_fields = {
        "full_name": current_user.full_name,
        "company_name": current_user.company_name,
        "national_id_or_reg": current_user.national_id_or_reg,
        "email": current_user.email,
        "landline": current_user.landline,
        "address": current_user.address,
    }

    missing_fields = [
        field
        for field, value in required_profile_fields.items()
        if value is None or not value.strip()
    ]

    current_user.profile_completed = len(missing_fields) == 0


    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That username is already taken by another account.",
        )

    db.refresh(current_user)
    return current_user


@router.patch("/me/notification-preferences", response_model=UserMeOut)
def update_notification_preferences(
    payload: NotificationPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    """Spec §8: opt in/out of `promotional` broadcast campaigns. Never affects transactional (OTP, payment, ticket) or announcement sends - those always go through regardless of this flag."""
    current_user.marketing_opt_in = payload.marketing_opt_in
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/me/password", response_model=MessageOut)
def set_my_password(
    payload: SetPasswordIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageOut:
    """
    Lets an already-logged-in user create or change their own password,
    without needing another OTP round-trip - they already proved who they
    are to get the access token used to call this endpoint.
    """
    _set_password_limiter(str(current_user.id))

    if current_user.password_hash is not None:
        if not payload.current_password or not verify_password(payload.current_password, current_user.password_hash):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect.")

    current_user.password_hash = hash_password(payload.new_password)
    db.commit()

    return MessageOut(message="Password has been set successfully.")
