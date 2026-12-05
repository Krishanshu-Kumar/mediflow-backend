from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.vendor_api import _ensure_valid_supply
from app.core import messages, status_codes
from app.core.database import get_db
from app.core.dependencies import get_current_vendor_user
from app.core.exceptions import get_unique_violation_message
from app.core.security import (
    VENDOR_TOKEN_AUDIENCE,
    create_access_token,
    get_password_hash,
    verify_password,
)
from app.crud import vendor_crud, vendor_user_crud
from app.models.Vendors.vendor_user_model import VendorUser
from app.schemas.Users.auth_users_schema import Token
from app.schemas.Vendors.vendor_schema import VendorCreate, VendorResponse
from app.schemas.Vendors.vendor_user_schema import VendorLogin, VendorRegister

router = APIRouter(
    prefix="/vendor-auth",
    tags=["Vendor Authentication"],
)

# Checked when the email is unknown, so that case takes as long as a wrong password
_DUMMY_HASH = get_password_hash("not-a-real-password")

# Unique constraints whose message would reveal who is already registered
_IDENTITY_CONFLICTS = (messages.VENDOR_EMAIL_EXISTS, messages.VENDOR_TAX_ID_EXISTS)


def _registration_rejected() -> HTTPException:
    return HTTPException(
        status_code=status_codes.HTTP_409_CONFLICT,
        detail=messages.VENDOR_REGISTRATION_REJECTED,
    )


@router.post("/register", response_model=VendorResponse, status_code=status_codes.HTTP_201_CREATED)
def register_vendor(
    registration: VendorRegister,
    db: Session = Depends(get_db),
):
    """
    Public sign-up. Creates the vendor and its login together; the vendor
    starts as pending until a Super Admin approves it.
    """
    # Checked here, not in the schema: validation errors echo the rejected input.
    # bcrypt accepts at most 72 bytes.
    if len(registration.password) < 8 or len(registration.password.encode("utf-8")) > 72:
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.VENDOR_PASSWORD_LENGTH,
        )
    _ensure_valid_supply(
        registration.supplies_medicine,
        registration.supplies_equipment,
        registration.drug_license_no,
        registration.drug_license_expiry,
    )
    if vendor_crud.get_vendor_by_email(db, registration.email) or (
        registration.tax_id
        and vendor_crud.get_vendor_by_tax_id(db, registration.country, registration.tax_id)
    ):
        raise _registration_rejected()

    vendor_in = VendorCreate(**registration.model_dump(exclude={"password"}))
    try:
        return vendor_crud.create_vendor(
            db, vendor_in, hashed_password=get_password_hash(registration.password)
        )
    except IntegrityError as exc:
        # Another request took the email or tax ID after the check above
        if get_unique_violation_message(exc) in _IDENTITY_CONFLICTS:
            raise _registration_rejected()
        raise


@router.post("/login", response_model=Token)
def login_vendor(
    login_data: VendorLogin,
    db: Session = Depends(get_db),
):
    """
    Log in with email + password. Pending, rejected and blacklisted vendors can
    log in to see their status; deactivated vendors cannot.
    """
    vendor_user = vendor_user_crud.get_vendor_user_by_email(db, login_data.email.strip())
    password_ok = verify_password(
        login_data.password,
        vendor_user.hashed_password if vendor_user else _DUMMY_HASH,
    )
    if not vendor_user or not password_ok:
        raise HTTPException(
            status_code=status_codes.HTTP_401_UNAUTHORIZED,
            detail=messages.VENDOR_INVALID_CREDENTIALS,
        )
    # Only tell the caller about an inactive account after the password was right
    if not vendor_user.vendor.is_active:
        raise HTTPException(
            status_code=status_codes.HTTP_403_FORBIDDEN,
            detail=messages.INACTIVE_VENDOR,
        )

    vendor_user_crud.record_login(db, vendor_user)
    access_token = create_access_token(subject=vendor_user.id, audience=VENDOR_TOKEN_AUDIENCE)
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/me", response_model=VendorResponse)
def read_vendor_me(
    vendor_user: VendorUser = Depends(get_current_vendor_user),
):
    """The logged-in vendor's own record, including approval status."""
    return vendor_user.vendor
