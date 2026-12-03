from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core import messages, status_codes
from app.core.database import get_db
from app.core.dependencies import get_current_super_admin
from app.crud import vendor_crud
from app.crud.Settings import master_codes as master_codes_crud
from app.models.Settings.master_codes import MasterCodeCategory
from app.models.Users.auth_users_model import AuthUser
from app.models.Vendors.vendor_model import Vendor, VendorStatus
from app.schemas.Vendors.vendor_schema import VendorCreate, VendorResponse, VendorUpdate

# All routes in this router require Super Admin privileges.
router = APIRouter(
    prefix="/vendors",
    tags=["Vendors"],
    dependencies=[Depends(get_current_super_admin)],
)


def _get_vendor_or_404(db: Session, vendor_id: UUID) -> Vendor:
    vendor = vendor_crud.get_vendor_by_id(db, vendor_id)
    if not vendor:
        raise HTTPException(
            status_code=status_codes.HTTP_404_NOT_FOUND,
            detail=messages.VENDOR_NOT_FOUND,
        )
    return vendor


def _ensure_valid_supply(
    supplies_medicine: bool,
    supplies_equipment: bool,
    drug_license_no: Optional[str],
    drug_license_expiry,
) -> None:
    if not (supplies_medicine or supplies_equipment):
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.VENDOR_SUPPLY_REQUIRED,
        )
    if supplies_medicine and not (drug_license_no and drug_license_expiry):
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.VENDOR_DRUG_LICENSE_REQUIRED,
        )


def _ensure_unique(
    db: Session,
    email: str,
    country: str,
    tax_id: Optional[str],
    vendor_id: Optional[UUID] = None,
) -> None:
    """`vendor_id` is the vendor being updated, which may keep its own values."""
    existing = vendor_crud.get_vendor_by_email(db, email)
    if existing and existing.id != vendor_id:
        raise HTTPException(
            status_code=status_codes.HTTP_409_CONFLICT,
            detail=messages.VENDOR_EMAIL_EXISTS,
        )
    if tax_id:
        existing = vendor_crud.get_vendor_by_tax_id(db, country, tax_id)
        if existing and existing.id != vendor_id:
            raise HTTPException(
                status_code=status_codes.HTTP_409_CONFLICT,
                detail=messages.VENDOR_TAX_ID_EXISTS,
            )


@router.post("/", response_model=VendorResponse, status_code=status_codes.HTTP_201_CREATED)
def create_vendor(
    vendor_in: VendorCreate,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_super_admin),
):
    """Create a vendor. It starts as pending until approved."""
    _ensure_valid_supply(
        vendor_in.supplies_medicine,
        vendor_in.supplies_equipment,
        vendor_in.drug_license_no,
        vendor_in.drug_license_expiry,
    )
    _ensure_unique(db, vendor_in.email, vendor_in.country, vendor_in.tax_id)
    return vendor_crud.create_vendor(db, vendor_in, created_by=current_user.id)


@router.get("/", response_model=List[VendorResponse])
def get_vendors(
    status_code: Optional[int] = Query(
        None, description="6001 pending, 6002 approved, 6003 rejected, 6004 blacklisted"
    ),
    country: Optional[str] = Query(None, min_length=2, max_length=2),
    supplies_medicine: Optional[bool] = None,
    supplies_equipment: Optional[bool] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    active_only: bool = True,
    db: Session = Depends(get_db),
):
    return vendor_crud.get_vendors(
        db,
        status_code=status_code,
        country=country,
        supplies_medicine=supplies_medicine,
        supplies_equipment=supplies_equipment,
        skip=skip,
        limit=limit,
        active_only=active_only,
    )


@router.get("/{vendor_id}", response_model=VendorResponse)
def get_vendor(
    vendor_id: UUID,
    db: Session = Depends(get_db),
):
    return _get_vendor_or_404(db, vendor_id)


@router.put("/{vendor_id}", response_model=VendorResponse)
def update_vendor(
    vendor_id: UUID,
    vendor_update: VendorUpdate,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_super_admin),
):
    """Partially update a vendor: only the fields you send change."""
    vendor = _get_vendor_or_404(db, vendor_id)
    sent = vendor_update.model_dump(exclude_unset=True)

    def resulting(field: str):
        return sent[field] if field in sent else getattr(vendor, field)

    # A partial update may send only some fields; check the result
    _ensure_valid_supply(
        resulting("supplies_medicine"),
        resulting("supplies_equipment"),
        resulting("drug_license_no"),
        resulting("drug_license_expiry"),
    )
    _ensure_unique(
        db, resulting("email"), resulting("country"), resulting("tax_id"), vendor_id=vendor.id
    )
    return vendor_crud.update_vendor(db, vendor, vendor_update, updated_by=current_user.id)


@router.patch("/{vendor_id}/status", response_model=VendorResponse)
def set_vendor_status(
    vendor_id: UUID,
    status_code: int = Query(
        ..., description="6001 pending, 6002 approved, 6003 rejected, 6004 blacklisted"
    ),
    reason: Optional[str] = Query(
        None, max_length=1000, description="Required when rejecting or blacklisting"
    ),
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_super_admin),
):
    """Approve, reject or blacklist a vendor."""
    vendor = _get_vendor_or_404(db, vendor_id)
    status = master_codes_crud.get_master_code(db, status_code)
    if (
        not status
        or status.category_code != MasterCodeCategory.VENDOR_STATUS
        or not status.is_active
    ):
        raise HTTPException(
            status_code=status_codes.HTTP_400_BAD_REQUEST,
            detail=messages.INVALID_VENDOR_STATUS,
        )
    reason = (reason or "").strip() or None
    if status_code in (VendorStatus.REJECTED, VendorStatus.BLACKLISTED):
        if reason is None:
            raise HTTPException(
                status_code=status_codes.HTTP_400_BAD_REQUEST,
                detail=messages.VENDOR_STATUS_REASON_REQUIRED,
            )
    else:
        reason = None
    return vendor_crud.set_vendor_status(
        db, vendor, status_code, reason, updated_by=current_user.id
    )


@router.patch("/{vendor_id}/activation", response_model=VendorResponse)
def set_vendor_activation(
    vendor_id: UUID,
    is_active: bool = Query(..., description="Set active (true) or inactive (false)"),
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(get_current_super_admin),
):
    """Activate or deactivate a vendor. Inactive vendors are hidden from the list by default."""
    vendor = _get_vendor_or_404(db, vendor_id)
    return vendor_crud.set_vendor_active_status(db, vendor, is_active, updated_by=current_user.id)
